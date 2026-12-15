import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import pytest
from app.features.storage import blobs
from test_s3_storage import bucket
from test_collaboration_features import env


@pytest.fixture
def api(env, bucket, monkeypatch):
    monkeypatch.setenv("CLOUDBOX_MULTIPART", "1")
    monkeypatch.setenv("CLOUDBOX_DIRECT", "1")
    monkeypatch.setattr("app.features.storage.native_service.upload_path",
                        lambda *args: pytest.fail("unexpected local staging"))
    return env[0]


def begin(api, size):
    res = api.post("/api/uploads", json={"name": "qa.bin", "size": size})
    assert res.status_code == 201, res.text
    return "/api/uploads/" + res.json()["id"]


@pytest.mark.parametrize("size", [0, 12, 8388608, 8388612])
def test_legacy_s3_no_disk(api, size):
    path = begin(api, size)
    data = b"a" * size
    for i in range(0, size, 3000000):
        result = api.put(path, content=data[i:i+3000000], headers={"Upload-Offset":str(i)})
        assert result.status_code == 200, result.text
    result = api.post(path + "/complete")
    assert result.status_code == 200, result.text
    assert api.post(path + "/complete").json()["id"] == result.json()["id"]
    assert api.get("/api/files/" + result.json()["id"] + "/download").content == data


@pytest.mark.parametrize("size", [4096, 8388612])
def test_direct(api, size):
    path = begin(api, size)
    data = b"z" * size
    store = blobs.get_store()
    parts = [data[i:i+8388608] for i in range(0, size, 8388608)]
    for number, block in reversed(list(enumerate(parts, 1))):
        digest = base64.b64encode(hashlib.sha256(block).digest()).decode()
        body = {"number":number, "checksum": digest}
        url = path + "/parts/presign"
        assert api.post(url, json=body, headers={"x-user":"2"}).status_code == 404
        assert api.post(url, json={**body, "number":9999}).status_code == 409
        ticket = api.post(url, json=body).json()
        query = parse_qs(urlsplit(ticket["url"]).query)
        assert "content-length" in query["X-Amz-SignedHeaders"][0]
        assert ticket["size"] == len(block)
        args = dict(**store._args(path.split("/")[-1]), Body=block, ChecksumSHA256=digest)
        if len(parts) > 1:
            store.client.upload_part(**args, UploadId=query["uploadId"][0], PartNumber=number)
        else:
            store.client.put_object(**args, IfNoneMatch="*")
    result = api.post(path + "/parts/confirm")
    assert result.status_code == 200, result.text
    assert result.json()["received"] == size
    item = api.post(path + "/complete")
    assert item.status_code == 200, item.text
    assert api.get("/api/files/" + item.json()["id"] + "/download").content == data


def test_abort(api):
    path = begin(api, 10000000)
    assert api.delete(path).is_success
    store = blobs.get_store()
    assert not store.client.list_multipart_uploads(Bucket=store.bucket).get("Uploads")
