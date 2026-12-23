"""Sign in via Google Identity Services. Identity keys never depend on mutable email."""
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.core.models import User, utcnow
from app.core.security import verify_password
from app.features.billing.service import free_plan
from app.shared.csrf import token_matches
from app.shared.sessions import start_session
from . import otp
from .auth_models import GoogleIdentity, PendingRegistration

router = APIRouter()


def verify_google(credential, audience):
    from google.auth.transport.requests import Request as GoogleRequest
    from google.oauth2.id_token import verify_oauth2_token

    def certificates(*args, **kwargs):
        kwargs["timeout"] = 6
        return GoogleRequest()(*args, **kwargs)

    return verify_oauth2_token(credential, certificates, audience=audience)


@router.post("/auth/google")
def google_login(request: Request, credential: str = Form(..., max_length=8192),
                 password: str = Form("", max_length=1024), db: Session = Depends(get_db)):
    def fail(message, status=400):
        return JSONResponse({"detail": message}, status_code=status)

    otp.same_origin(request)
    nonce = request.session.get("google_nonce")
    if not settings.google_client_id or not nonce or not token_matches(request, request.headers.get("x-csrf-token", "")):
        return fail("Phiên đăng nhập chưa sẵn sàng. Hãy tải lại trang.", 403)
    if request.session.get("uid"):
        return fail("Hãy đăng xuất trước khi đổi tài khoản.")
    otp.lock(db, "google-rate")
    allowed = otp.consume_rate(db, "google:"+otp.source_key(request), 20)
    db.commit()
    if not allowed:
        return fail("Bạn đã thử quá nhiều lần. Vui lòng thử lại sau.", 429)
    try:
        claims = verify_google(credential, settings.google_client_id)
    except ValueError:
        return fail("Google chưa xác nhận phiên này. Vui lòng đăng nhập lại.", 401)
    except Exception:
        return fail("Chưa kết nối được với Google. Hãy thử lại sau.", 503)
    sub = claims.get("sub")
    email = (claims.get("email") or "").strip().lower()
    if (claims.get("nonce") != nonce or not isinstance(sub, str) or not 0 < len(sub) <= 255
            or claims.get("email_verified") is not True or not email.endswith("@gmail.com") or len(email)>200):
        return fail("Vui lòng chọn tài khoản Gmail đã xác minh và thử lại.", 401)

    otp.lock(db, "auth-identity")
    identity = db.get(GoogleIdentity, sub)
    if identity:
        user = db.query(User).filter_by(id=identity.user_id).with_for_update().first()
        if not user or user.email != email:
            return fail("Hãy đăng nhập bằng email và kiểm tra liên kết Google.", 403)
    else:
        user = db.query(User).filter_by(email=email).with_for_update().first()
    if user and (not user.is_active or not user.is_verified or user.role != "user"):
        return fail("Tài khoản này không khả dụng cho đăng nhập Google.", 403)
    if not identity:
        if user:
            if db.query(GoogleIdentity).filter_by(user_id=user.id).first():
                return fail("Tài khoản đã liên kết với danh tính khác.", 403)
            if not password or not verify_password(password, user.password_hash):
                return fail("Nhập đúng mật khẩu CloudBox hiện tại để xác nhận liên kết.", 409)
        else:
            if password:
                return fail("Tài khoản đã thay đổi. Hãy bắt đầu lại.")
            user = User(email=email, full_name=(claims.get("name") or "").strip()[:120] or email.split("@")[0][:120],
                        password_hash="!google", is_verified=True, role="user",
                        plan_id=free_plan(db).id, quota_synced=True)
            db.add(user)
            db.flush()
        db.add(GoogleIdentity(subject=sub, user_id=user.id))
        db.query(PendingRegistration).filter_by(email=email, consumed_at=None).update(
            {"consumed_at": utcnow(), "password_hash": "", "code_hash": None})
    db.commit()
    start_session(db, request, user)
    return {"redirect": "/dashboard"}
