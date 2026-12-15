"""Immutable CloudBox contents. Storage for published objects."""
from base64 import b64encode
from contextlib import contextmanager
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import re
import shutil
import tempfile

from .native_service import StorageError, blob_path, storage_root

BLOCK = 1024 * 1024


def sha_stream(stream):
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(BLOCK), b""):
        digest.update(block)
    return digest.hexdigest()


class LocalBlobStore:
    def size(self, key):
        try:
            return blob_path(key).stat().st_size
        except FileNotFoundError:
            return None

    @contextmanager
    def open(self, key, start=None, end=None):
        with blob_path(key).open("rb") as stream:
            if start:
                stream.seek(start)
            if end is None:
                yield stream
            else:
                # The local preview caller reads a bounded interval explicitly.
                yield _Slice(stream, end - (start or 0) + 1)

    def publish_upload(self, key, path, size):
        target = blob_path(key)
        if path.is_file():
            if path.stat().st_size != size:
                raise StorageError(409, "Tệp tải lên không đầy đủ.")
            with path.open("rb") as stream:
                digest = sha_stream(stream)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(path, target)
            return digest
        if self.size(key) != size:
            raise StorageError(409, "Tệp tải lên không đầy đủ.")
        with self.open(key) as stream:
            return sha_stream(stream)

    def put_file(self, key, path, sha256):
        target = blob_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            staged = Path(tmp.name)
        try:
            with path.open("rb") as src, staged.open("wb") as dst:
                shutil.copyfileobj(src, dst, BLOCK)
                dst.flush()
                os.fsync(dst.fileno())
            with staged.open("rb") as src:
                if sha_stream(src) != sha256:
                    raise StorageError(409, "Nội dung nguồn đã thay đổi.")
            try:
                os.link(staged, target)
            except FileExistsError:
                with self.open(key) as src:
                    if sha_stream(src) != sha256:
                        raise StorageError(409, "Nội dung đã tồn tại với mã kiểm tra khác.")
        finally:
            staged.unlink(missing_ok=True)

    def copy(self, source, key, size, sha256):
        target = blob_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        with self.open(source) as src, target.open("xb") as dst:
            try:
                shutil.copyfileobj(src, dst, BLOCK)
                dst.flush()
                os.fsync(dst.fileno())
            except Exception:
                dst.close()
                target.unlink(missing_ok=True)
                raise
        if self.size(key) != size:
            target.unlink()
            raise StorageError(503, "Nội dung phiên bản không đầy đủ.")

    def delete(self, key):
        blob_path(key).unlink(missing_ok=True)

    def probe(self):
        return storage_root().is_dir()


class _Slice:
    def __init__(self, stream, length):
        self.stream = stream
        self.remaining = length

    def read(self, size=-1):
        size = self.remaining if size < 0 else min(size, self.remaining)
        data = self.stream.read(size)
        self.remaining -= len(data)
        return data


class S3BlobStore:
    def __init__(self, bucket, region, client=None):
        if not bucket or not region:
            raise StorageError(503, "Thiếu cấu hình vùng hoặc bucket của kho S3.")
        if client is None:
            import boto3
            from botocore.config import Config
            client = boto3.client("s3", region_name=region, config=Config(
                signature_version="s3v4", connect_timeout=3, read_timeout=60, retries={"total_max_attempts": 3, "mode": "standard"}))
        self.client = client
        self.bucket = bucket

    def _args(self, key):
        if not re.fullmatch("[a-f0-9]{32}", key or ""):
            raise StorageError(400, "Mã tệp không hợp lệ.")
        return {"Bucket": self.bucket, "Key": f"blobs/{key[:2]}/{key}"}

    def size(self, key):
        from botocore.exceptions import ClientError
        try:
            return self.client.head_object(**self._args(key))["ContentLength"]
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                return None
            raise

    @contextmanager
    def open(self, key, start=None, end=None):
        args = self._args(key)
        if start is not None or end is not None:
            args["Range"] = f"bytes={start or 0}-{end if end is not None else ''}"
        body = self.client.get_object(**args)["Body"]
        try:
            yield body
        finally:
            body.close()

    def publish_upload(self, key, path, size):
        if path.is_file():
            if path.stat().st_size != size:
                raise StorageError(409, "Tệp tải lên không đầy đủ.")
            with path.open("rb") as stream:
                digest = sha_stream(stream)
            self.put_file(key, path, digest)
            path.unlink()
            return digest
        if self.size(key) != size:
            raise StorageError(409, "Tệp tải lên không đầy đủ.")
        with self.open(key) as stream:
            return sha_stream(stream)

    def put_file(self, key, path, sha256):
        from botocore.exceptions import ClientError
        args = self._args(key)
        with path.open("rb") as stream:
            try:
                size = os.fstat(stream.fileno()).st_size
                if size <= 16 * BLOCK:
                    self.client.put_object(**args, Body=stream, ContentLength=size,
                        IfNoneMatch="*", ChecksumSHA256=b64encode(bytes.fromhex(sha256)).decode(),
                        ServerSideEncryption="AES256")
                else:
                    self._multipart(args, stream, size, sha256)
                return
            except ClientError as exc:
                if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
                    raise
        # An interrupted previous run can have published this immutable key already.
        with self.open(key) as existing:
            if sha_stream(existing) != sha256:
                raise StorageError(409, "Nội dung đã tồn tại với mã kiểm tra khác.")

    def _multipart(self, args, stream, size, sha256):
        # At most 10,000 parts in S3. Part checksums validate in-flight bytes.
        part_size = max(16 * BLOCK, (size + 9999) // 10000)
        upload = self.client.create_multipart_upload(**args,
            ServerSideEncryption="AES256", ChecksumAlgorithm="SHA256")["UploadId"]
        parts = []
        digest = hashlib.sha256()
        try:
            for block in iter(lambda: stream.read(part_size), b""):
                digest.update(block)
                part = len(parts) + 1
                checksum = b64encode(hashlib.sha256(block).digest()).decode()
                result = self.client.upload_part(**args, UploadId=upload, PartNumber=part,
                    Body=block, ChecksumSHA256=checksum)
                parts.append({"PartNumber": part, "ETag": result["ETag"], "ChecksumSHA256": checksum})
            if digest.hexdigest() != sha256:
                raise StorageError(409, "Nội dung nguồn đã thay đổi.")
            self.client.complete_multipart_upload(**args, UploadId=upload,
                MultipartUpload={"Parts": parts}, IfNoneMatch="*")
        except Exception:
            from botocore.exceptions import BotoCoreError, ClientError
            try:
                self.client.abort_multipart_upload(**args, UploadId=upload)
            except (BotoCoreError, ClientError):
                # If completion succeeded but its acknowledgement was lost the object
                # stays intact. Bucket lifecycle reaps abandoned multipart parts.
                pass
            raise

    def copy(self, source, key, size, sha256):
        # boto3 switches to multipart copy for large objects.
        self.client.copy(self._args(source), self.bucket, self._args(key)["Key"],
                         ExtraArgs={"ServerSideEncryption": "AES256"})
        if self.size(key) != size:
            self.delete(key)
            raise StorageError(503, "Nội dung phiên bản không đầy đủ.")

    def delete(self, key):
        self.client.delete_object(**self._args(key))

    def probe(self):
        self.client.head_bucket(Bucket=self.bucket)
        return True


@lru_cache(maxsize=4)
def _store(backend, bucket, region):
    if backend == "local":
        return LocalBlobStore()
    if backend == "s3":
        return S3BlobStore(bucket, region)
    raise StorageError(503, "Cấu hình nơi lưu tệp không hợp lệ.")


def get_store():
    return _store(os.getenv("STORAGE_BACKEND", "local"), os.getenv("S3_BUCKET"),
                  os.getenv("AWS_REGION", "us-east-1"))
