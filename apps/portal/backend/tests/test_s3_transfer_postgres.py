"""Final transfer fails closed if another process is mutating the QA database."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.features.storage.transfer_s3 import transfer
from app.features.storage.blobs import LocalBlobStore
from test_native_postgres import pg


def test_final_fence_rejects_concurrent_writer_then_releases(pg):
    sessions, owner_id = pg
    store = LocalBlobStore()
    with sessions() as writer, sessions() as transfer_db:
        writer.execute(text("LOCK TABLE storage_versions IN ROW EXCLUSIVE MODE"))
        with pytest.raises(OperationalError):
            transfer(transfer_db, store, store, "to-s3", "final")
        transfer_db.rollback()
        writer.rollback()
        report = transfer(transfer_db, store, store, "to-s3", "final")
        assert report["counts"]["unique_objects"] == 0
        assert owner_id
