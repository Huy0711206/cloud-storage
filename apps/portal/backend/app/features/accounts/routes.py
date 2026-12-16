from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.models import User, WebSession, utcnow
from app.shared.sessions import digest, revoke_all
from app.core.security import hash_password, verify_password
from app.shared.http import flash, require_user
from app.features.authentication.validation import _password_error

router = APIRouter()

@router.post("/account/password")
def change_password(request: Request, current: str = Form(...), new: str = Form(...), new2: str = Form(...),
                    db: Session = Depends(get_db), user: User = Depends(require_user)):
    if not verify_password(current, user.password_hash):
        flash(request, "Mật khẩu hiện tại không đúng.", "error")
    elif new != new2:
        flash(request, "Hai mật khẩu mới không khớp.", "error")
    elif len(new) > 1024:
        flash(request, "Mật khẩu quá dài.", "error")
    elif (err := _password_error(new)):
        flash(request, err, "error")
    else:
        user.password_hash = hash_password(new)
        db.flush()
        revoke_all(db, user.id)
        db.commit()
        request.session.clear()
        flash(request, "Đã đổi mật khẩu. Vui lòng đăng nhập lại.", "ok")
        return RedirectResponse("/login", status_code=303)
    return RedirectResponse("/dashboard#settings", status_code=303)


@router.get("/account/sessions")
def sessions(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    rows = db.query(WebSession).filter(WebSession.user_id == user.id,
                                       WebSession.expires_at > utcnow()).order_by(WebSession.id.desc())
    return [{"id": row.id, "device": row.device, "created": row.created_at.isoformat() + "Z",
             "current": row.digest == digest(request)} for row in rows]


@router.post("/account/sessions/revoke")
def revoke(request: Request, session_id: int = Form(...), db: Session = Depends(get_db),
           user: User = Depends(require_user)):
    from app.shared.csrf import token_matches
    from fastapi import HTTPException
    if not token_matches(request, request.headers.get("x-csrf-token", "")):
        raise HTTPException(403, "Phiên biểu mẫu không hợp lệ.")
    targets = db.query(WebSession).filter(WebSession.user_id == user.id,
                                          WebSession.digest != digest(request))
    if session_id != 0:
        targets = targets.filter(WebSession.id == session_id)
    targets.delete(synchronize_session=False)
    db.commit()
    return {"ok": True}
