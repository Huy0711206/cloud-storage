"""Exercise the existing HTTP upload protocol on independent QA transactions."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from threading import Barrier

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import settings
from app.core.database import get_db
from app.core.models import User
from app.features.storage.routes import router
from app.shared.http import current_user
from test_native_postgres import pg


def test_parallel_resumable_roundtrips(pg, monkeypatch):
    sessions, uid = pg
    monkeypatch.setattr(settings, "base_url", "http://testserver")
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="disposable")
    app.include_router(router)

    def database():
        with sessions() as db:
            yield db

    def owner(db=Depends(get_db)):
        return db.get(User, uid)

    app.dependency_overrides.update({get_db: database, current_user: owner})
    barrier = Barrier(3, timeout=30)

    def transfer(index):
        data = bytes([index]) * 1024 * 1024
        with TestClient(app) as client:
            barrier.wait()
            r = client.post("/api/uploads", json={"name": f"{index}.bin", "size": len(data)})
            assert r.status_code == 201
            path = "/api/uploads/" + r.json()["id"]
            for offset in (0, 524288):
                assert client.get(path).json()["received"] == offset
                part = data[offset:offset+524288]
                assert client.put(path, content=part, headers={"Upload-Offset": str(offset)}).is_success
            barrier.wait()
            item = client.post(path + "/complete").json()["id"]
            assert client.post(path + "/complete").json()["id"] == item
            barrier.wait()
            result = client.get(f"/api/files/{item}/download")
            assert result.status_code == 200
            assert sha256(result.content).digest() == sha256(data).digest()
            return item

    with ThreadPoolExecutor(3) as pool:
        assert len(set(pool.map(transfer, range(3)))) == 3
    with TestClient(app) as client:
        usage = client.get("/api/files").json()["usage"]
        assert usage["used"] == 3 * 1024 * 1024
        assert usage["reserved"] == 0
