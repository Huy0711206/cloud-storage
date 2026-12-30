from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.models import Order, Plan, PlanChange, User
from app.shared.http import render, require_user
from app.features.billing import service as services

router = APIRouter()


def _visible_orders(db: Session, user_id: int):
    # Keep both blockers visible even when a late callback settles an older order.
    scheduled = (Order.status == "paid") & Order.change.has(
        PlanChange.starts_at.is_not(None) & PlanChange.activated_at.is_(None)
    )
    return (db.query(Order).filter_by(user_id=user_id)
            .order_by(scheduled.desc(), (Order.status == "review").desc(), Order.id.desc())
            .limit(20).all())


@router.get("/dashboard")
def dashboard(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    if user.role == "admin":
        return RedirectResponse("/admin", status_code=303)

    return _workspace(request, db, user)


@router.get("/files")
def files_workspace(request: Request, db: Session = Depends(get_db), user: User = Depends(require_user)):
    return _workspace(request, db, user)


def _workspace(request: Request, db: Session, user: User):
    from app.features.storage.native_service import quota_usage
    plans = db.query(Plan).filter(Plan.is_active.is_(True)).order_by(Plan.sort).all()
    return render(request, "dashboard.html", user, usage=quota_usage(db, user), plans=plans,
                  orders=_visible_orders(db, user.id), month_choices=services.MONTH_CHOICES,
                  calc_amount=services.calc_amount)
