"""Revocable browser sessions shared by every application instance."""
import hashlib
import secrets
from datetime import timedelta

from fastapi import HTTPException
from app.core.models import User, WebSession, utcnow


def digest(request):
    return hashlib.sha256(request.session.get("sid", "").encode()).hexdigest()


def device(request):
    agent = request.headers.get("user-agent", "")
    platform = next((p for p in ("Android", "iPhone", "iPad", "Windows", "Macintosh", "Linux")
                     if p in agent), "Thiết bị khác")
    browser = next((name for marker, name in (
        ("coc_coc_browser", "Cốc Cốc"), ("Edg/", "Edge"), ("Firefox/", "Firefox"),
        ("Chrome/", "Chrome"), ("Safari/", "Safari")) if marker in agent), "Trình duyệt khác")
    return f"{platform} · {browser}"


def revoke_all(db, uid):
    db.query(WebSession).filter_by(user_id=uid).delete(synchronize_session=False)


def start_session(db, request, user):
    # Serialize against password changes and account locks.
    row = db.query(User.password_hash, User.is_active).filter_by(id=user.id).with_for_update().one()
    if not row.is_active or row.password_hash != user.password_hash:
        raise HTTPException(401, "Vui lòng đăng nhập lại.")
    db.query(WebSession).filter(WebSession.expires_at <= utcnow()).delete(synchronize_session=False)
    if request.session.get("sid"):
        db.query(WebSession).filter_by(digest=digest(request)).delete(synchronize_session=False)
    sid = secrets.token_urlsafe(32)
    db.add(WebSession(user_id=user.id, digest=hashlib.sha256(sid.encode()).hexdigest(),
                      device=device(request), expires_at=utcnow() + timedelta(days=7)))
    db.commit()
    request.session.clear()
    request.session.update(uid=user.id, sid=sid)
