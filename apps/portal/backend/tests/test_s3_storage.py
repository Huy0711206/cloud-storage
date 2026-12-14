"""Exercise CloudBox's HTTP routes against a disposable, in-process S3 service."""
from pathlib import Path
from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import boto3
import pytest
from moto import mock_aws

from app.core.models import User
from app.features.storage import native_service as storage
from app.features.storage.blobs import S3BlobStore
from app.features.storage.native_models import FileNode
from test_collaboration_features import env, join, request, team
from test_native_postgres import pg
from test_storage_lifecycle import append, send, start


@pytest.fixture
def bucket(monkeypatch):
    name = "cloudbox-qa-private"
    for variable in ("AWS_ENDPOINT_URL", "AWS_ENDPOINT_URL_S3", "AWS_PROFILE", "AWS_SESSION_TOKEN"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    monkeypatch.setenv("S3_BUCKET", name)
    with mock_aws():
        service = boto3.client("s3", region_name="us-east-1")
        service.create_bucket(Bucket=name)
        yield service, name


def test_personal_resume_preview_share_trash_restore(bucket, env, tmp_path):
    client, _ = env
    s3, name = bucket
    payload = b"Tien do CloudBox"
    base = "/api/uploads"
    session = start(client, base, payload, "progress.txt")
    append(client, base, session, payload[:4])
    assert client.get(f"{base}/{session}").json()["received"] == 4
    append(client, base, session, payload[4:], offset=4)
    finish = f"{base}/{session}/complete"
    result = client.post(finish)
    assert result.status_code == 200, result.text
    file_id = result.json()["id"]
    assert client.post(finish).json()["id"] == file_id
    assert client.get("/api/storage/usage").json()["used"] == len(payload)
    assert not any(path.is_file() for path in Path(tmp_path / "storage" / "blobs").rglob("*"))
    objects = s3.list_objects_v2(Bucket=name)["Contents"]
    assert len(objects) == 1
    response = s3.get_object(Bucket=name, Key=objects[0]["Key"])
    with response["Body"] as body:
        assert body.read() == payload
    file = f"/api/files/{file_id}"
    assert client.get(file + "/preview").content == payload
    assert client.get(file + "/download", headers={"Range": "bytes=1-3"}).content == payload[1:4]
    share = client.post(file + "/shares").json()
    public = f"/s/{share['token']}/download/{file_id}"
    assert client.get(public).content == payload
    assert client.get(file + "/preview", headers={"x-user": "2"}).status_code == 404
    assert client.post(file + "/trash").status_code == 200
    assert client.get(public).status_code == 404
    assert client.post(file + "/restore").status_code == 200
    assert client.get(file + "/download").content == payload


def test_team_versions_archived_restored_and_private(bucket, env):
    client, _ = env
    t = team(client)
    prefix = f"/api/teams/{t['id']}"
    original, _ = send(client, prefix + "/uploads", b"old", "revision.txt")
    item = original["id"]
    send(client, prefix + "/uploads", b"new", "revision.txt", replace_node_id=item)
    file = prefix + f"/files/{item}"
    revision = client.get(file + "/versions").json()["items"][0]["id"]
    endpoint = file + "/versions/" + revision
    assert client.get(file + "/preview").content == b"new"
    assert client.get(endpoint + "/download").content == b"old"
    assert client.get(file + "/preview", headers={"x-user": "3"}).status_code == 404
    assert client.get(endpoint + "/download", headers={"x-user": "3"}).status_code == 404
    join(client, t, role="viewer")
    assert client.get(file + "/preview").content == b"new"
    assert client.post(endpoint + "/restore").status_code == 403
    client.headers["x-user"] = "1"
    assert client.post(endpoint + "/restore").status_code == 200
    assert client.get(file + "/download").content == b"old"


def test_request_s3_completion_cannot_be_read_by_guest(bucket, env):
    client, _ = env
    req, token = request(client)
    del client.headers["x-user"]
    base = f"/api/requests/{token}/uploads"
    completed, session = send(client, base, b"guest", "guest.txt")
    assert completed == {"ok": True, "name": "guest.txt", "size": 5}
    assert client.post(f"{base}/{session}/complete").json() == completed
    assert client.get("/api/files").status_code == 401
    client.headers["x-user"] = "1"
    listing = client.get("/api/files", params={"parent": req["parent_id"]}).json()["items"]
    assert len(listing) == 1
    assert client.get(f"/api/files/{listing[0]['id']}/download").content == b"guest"


def test_s3_outage_does_not_commit_or_double_charge(bucket, env):
    client, sessions = env
    s3, bucket_name = bucket
    session = start(client, "/api/uploads", b"payload", "upload.txt")
    append(client, "/api/uploads", session)
    s3.delete_bucket(Bucket=bucket_name)
    finish = f"/api/uploads/{session}/complete"
    failure = client.post(finish)
    assert failure.status_code >= 500
    with sessions() as db:
        assert db.query(FileNode).count() == 0
    usage = client.get("/api/storage/usage").json()
    assert usage["used"] == 0 and usage["reserved"] == len(b"payload")
    s3.create_bucket(Bucket=bucket_name)
    result = client.post(finish)
    assert result.status_code == 200, result.text
    assert client.post(finish).json()["id"] == result.json()["id"]
    usage = client.get("/api/storage/usage").json()
    assert usage["used"] == len(b"payload") and usage["reserved"] == 0
    assert client.get(f"/api/files/{result.json()['id']}/download").content == b"payload"


def test_pg_concurrent_s3_uploads_obey_shared_pool(pg, bucket, monkeypatch):
    sessions, user_id = pg
    service, name = bucket
    monkeypatch.setenv("STORAGE_POOL_LIMIT_BYTES", "8")
    payload = b"sample"
    barrier = Barrier(2)

    def reserve(filename):
        with sessions() as db:
            user = db.get(User, user_id)
            barrier.wait(timeout=10)
            try:
                return storage.start_upload(db, user, filename, None, len(payload))["id"]
            except storage.StorageError as exc:
                assert exc.status == 507
                return None

    with ThreadPoolExecutor(2) as workers:
        results = list(workers.map(reserve, ("a.txt", "b.txt")))
    winners = [session for session in results if session is not None]
    assert len(winners) == 1
    with sessions() as db:
        user = db.get(User, user_id)
        storage.append_chunk(db, user, winners[0], payload, 0)
        written = storage.finish_upload(db, user, winners[0])
        assert storage.finish_upload(db, user, winners[0])["id"] == written["id"]
        assert db.query(FileNode).count() == 1
    objects = service.list_objects_v2(Bucket=name)
    assert objects["KeyCount"] == 1
    with service.get_object(Bucket=name, Key=objects["Contents"][0]["Key"])["Body"] as body:
        assert body.read() == payload


def test_large_blob_uses_multipart_and_preserves_the_key_on_retry(bucket, tmp_path):
    client, name = bucket
    store = S3BlobStore(name, "us-east-1", client=client)
    path = tmp_path / "large.bin"
    payload = b"cloudbox" * (2 * 1024 * 1024 + 1)
    path.write_bytes(payload)
    key = "b" * 32
    digest = sha256(payload).hexdigest()

    store.put_file(key, path, digest)
    store.put_file(key, path, digest)
    assert store.size(key) == len(payload)
    with store.open(key, 16, 1023) as stream:
        assert stream.read() == payload[16:1024]
    assert client.list_objects_v2(Bucket=name)["KeyCount"] == 1
    assert not client.list_multipart_uploads(Bucket=name).get("Uploads")
