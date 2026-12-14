"""Authenticated delivery of immutable file content, including bounded byte ranges."""
import re
from urllib.parse import quote

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from . import blobs
from .native_service import StorageError, blob_path

DOWNLOAD_HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'",
}


class BlobResponse(StreamingResponse):
    def __init__(self, store, key, interval, **kwargs):
        self.source = store.open(key, *interval)
        super().__init__(self.blocks(), **kwargs)

    def blocks(self):
        while block := self.stream.read(128 * 1024):
            yield block

    async def __call__(self, scope, receive, send):
        try:
            self.stream = await run_in_threadpool(self.source.__enter__)
        except (OSError, BotoCoreError, ClientError):
            response = JSONResponse({"detail": "Kho tệp tạm thời không khả dụng."},
                                    status_code=503, headers={"Cache-Control": "no-store"})
            return await response(scope, receive, send)
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.source.__exit__(None, None, None)


def file_response(node, request, *, media_type="application/octet-stream", disposition="attachment", headers=None):
    store = blobs.get_store()
    key = node.blob_key
    size = store.size(key)
    if size is None or size != node.size:
        raise StorageError(503, "Tệp tạm thời không khả dụng. Hãy liên hệ quản trị viên.")
    headers = dict(DOWNLOAD_HEADERS if headers is None else headers)
    if isinstance(store, blobs.LocalBlobStore):
        return FileResponse(blob_path(key), media_type=media_type, filename=node.name,
                            content_disposition_type=disposition, headers=headers)
    headers.update({"Accept-Ranges": "bytes",
                    "Content-Disposition": f"{disposition}; filename*=utf-8''{quote(node.name, safe='')}"})
    status = 200
    interval = (None, None)
    length = size
    range_header = request.headers.get("range", "")
    # Multi-range requests can legally receive the complete representation.
    if range_header.startswith("bytes=") and "," not in range_header and "if-range" not in request.headers:
        match = re.fullmatch(r"bytes=(\d{0,19})-(\d{0,19})", range_header)
        if match and any(match.groups()):
            left, right = match.groups()
            start = int(left) if left else max(0, size - int(right))
            end = min(size - 1, int(right)) if left and right else size - 1
            if start > end:
                return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{size}"})
            interval, status, length = (start, end), 206, end - start + 1
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    headers["Content-Length"] = str(length)
    if request.method == "HEAD":
        return Response(status_code=status, media_type=media_type, headers=headers)
    return BlobResponse(store, key, interval, status_code=status, media_type=media_type, headers=headers)
