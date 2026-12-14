"""Rehearse migration with isolated SQL metadata and an independent object store."""
from contextlib import contextmanager
from datetime import timedelta
import hashlib
import io
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import User, utcnow
from app.features.storage import transfer_s3 as move
from app.features.storage.blobs import LocalBlobStore
from app.features.storage.collaboration_models import Team
from app.features.storage.migration_models import FileVersion
from app.features.storage.native_models import FileNode, UploadSession
from app.features.storage.native_service import blob_path, upload_path


class TestObjects:
    __test__ = False

    def __init__(self):
        self.objects = {}

    def size(self, key):
        return len(self.objects[key]) if key in self.objects else None

    @contextmanager
    def open(self, key):
        with io.BytesIO(self.objects[key]) as content:
            yield content

    def put_file(self, key, path, sha256):
        assert key not in self.objects
        self.objects[key] = path.read_bytes()


def add_file(db, data, **kwargs):
    key = uuid.uuid4().hex
    node = FileNode(name="sample", owner_id=1, size=len(data), blob_key=key,
                    sha256=hashlib.sha256(data).hexdigest(), **kwargs)
    db.add(node)
    db.flush()
    return node


def store_local(key, data):
    path = blob_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


@pytest.fixture
def stores(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path))
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(id=1, email="qa@example.test", full_name="QA", password_hash="fake"))
        db.commit()
        yield db, LocalBlobStore(), TestObjects()
    engine.dispose()


def test_forward_incremental_and_reverse_after_new_s3_write(stores):
    db, local, remote = stores
    root = FileNode(name="Team", owner_id=1, is_folder=True)
    db.add(root)
    db.flush()
    db.add(Team(name="Team", root_id=root.id, owner_id=1))
    node = add_file(db, b"team", parent_id=root.id)
    trash = add_file(db, b"trash", deleted_at=utcnow())
    duplicate = FileVersion(owner_id=1, node_id=node.id, source_key="snapshot",
                            name="snapshot", size=node.size, blob_key=node.blob_key, sha256=node.sha256)
    archived = FileVersion(owner_id=1, node_id=None, source_key="trash-version:test", name="original",
                           size=0, blob_key=uuid.uuid4().hex, sha256=hashlib.sha256(b"").hexdigest())
    db.add_all([duplicate, archived])
    db.commit()
    for key, data in [(node.blob_key, b"team"), (trash.blob_key, b"trash"), (archived.blob_key, b"")]:
        store_local(key, data)
    unrelated = uuid.uuid4().hex
    store_local(unrelated, b"historic unreferenced bytes")

    copy = move.transfer(db, local, remote, "to-s3", "precopy")
    assert copy["copied"] == 3 and copy["counts"]["team_references"] == 2
    assert copy["counts"]["trashed_references"] == 2
    assert copy["counts"]["unique_bytes"] == 9
    assert unrelated not in remote.objects and blob_path(unrelated).is_file()
    added = add_file(db, b"arrived during precopy")
    store_local(added.blob_key, b"arrived during precopy")
    db.commit()
    final = move.transfer(db, local, remote, "to-s3", "final", postgres_fence=False)
    assert final["copied"] == 1 and final["verified_on_both_stores"] == 4
    assert move.transfer(db, local, remote, "to-s3", "precopy")["copied"] == 0

    new = add_file(db, b"only on S3")
    db.commit()
    remote.objects[new.blob_key] = b"only on S3"
    assert not blob_path(new.blob_key).exists()
    restored = move.transfer(db, local, remote, "to-local", "final", postgres_fence=False)
    assert restored["copied"] == 1 and restored["verified_on_both_stores"] == 5
    assert blob_path(new.blob_key).read_bytes() == b"only on S3"
    assert remote.objects[new.blob_key] == b"only on S3"


def test_bad_source_or_destination_blocks_without_overwrite(stores):
    db, local, remote = stores
    node = add_file(db, b"AB")
    store_local(node.blob_key, b"ab")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        move.transfer(db, local, remote, "to-s3", "precopy")
    assert remote.objects == {}
    store_local(node.blob_key, b"AB")
    remote.objects[node.blob_key] = b"ab"
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        move.transfer(db, local, remote, "to-s3", "precopy")
    assert remote.objects[node.blob_key] == b"ab"


def test_active_uploads_require_intact_local_staging_at_cutover(stores):
    db, local, remote = stores
    pending = UploadSession(name="in progress", owner_id=1, received=1, size=3,
                            expires_at=utcnow() + timedelta(hours=1))
    db.add(pending)
    db.flush()
    with pytest.raises(ValueError, match="must finish"):
        move.transfer(db, local, remote, "to-s3", "final", postgres_fence=False)
    path = upload_path(pending.id)
    path.parent.mkdir()
    path.write_bytes(b"A")
    report = move.transfer(db, local, remote, "to-s3", "final", postgres_fence=False)
    assert report["counts"]["reserved_bytes"] == 3 and path.read_bytes() == b"A"
    with pytest.raises(ValueError, match="requires PostgreSQL"):
        move.transfer(db, local, remote, "to-s3", "final")
