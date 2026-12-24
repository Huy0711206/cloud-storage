import logging
from datetime import timedelta
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.models import BillingNotice, Order, Plan, PlanChange, User, utcnow

log = logging.getLogger("portal.services")

from app.features.storage.service import sync_quota

DEFAULT_PLANS = [
    ("free", "Miễn phí", 5, 0),
    ("basic", "Cơ bản", 100, 39_000),
    ("standard", "Tiêu chuẩn", 500, 89_000),
    ("premium", "Cao cấp", 2048, 199_000),
]


MONTH_CHOICES = {1: 1, 3: 3, 12: 10}


def calc_amount(plan: Plan, months: int) -> int:
    return plan.price_vnd * MONTH_CHOICES[months]


def free_plan(db: Session) -> Plan:
    return db.query(Plan).filter(Plan.price_vnd == 0).order_by(Plan.sort).first()


def activate_plan(db: Session, user: User, plan: Plan, months: int, *, commit: bool = True) -> None:
    user = db.query(User).filter_by(id=user.id).populate_existing().with_for_update().one()
    now = utcnow()
    if user.plan_id == plan.id and user.plan_expires_at and user.plan_expires_at > now:
        start = user.plan_expires_at  # gia hạn: cộng nối tiếp vào hạn cũ
    else:
        start = now
    user.plan_id = plan.id
    user.plan_expires_at = start + timedelta(days=settings.plan_days_per_month * months)
    user.quota_synced = True
    if commit:
        db.commit()


def set_free(db: Session, user: User, *, commit: bool = True) -> None:
    user.plan_id = free_plan(db).id
    user.plan_expires_at = None
    user.quota_synced = False
    sync_quota(db, user, commit=commit)


def scheduled_change(db: Session, user_id: int):
    return (db.query(PlanChange).join(Order).filter(
        Order.user_id == user_id, Order.status == "paid",
        PlanChange.starts_at.is_not(None), PlanChange.activated_at.is_(None),
    ).order_by(PlanChange.starts_at).first())


def apply_change(db: Session, user: User, change: PlanChange, now, *, early=False):
    if early:
        change.early_consent_at = now
    change.activated_at = now
    db.add(BillingNotice(event_key=f"activated-{change.order_id}", user_id=user.id,
                         message=f"Gói {change.order.plan.name} đã kích hoạt trong {change.order.months} tháng."))
    activate_plan(db, user, change.order.plan, change.order.months, commit=False)


def run_maintenance(db: Session) -> int:
    """Hạ gói các tài khoản hết hạn về Miễn phí và thử đồng bộ lại quota bị lỗi trước đó."""
    now = utcnow()
    expired = db.query(User).filter(User.plan_expires_at.is_not(None), User.plan_expires_at < now).populate_existing().with_for_update(skip_locked=True).all()
    free = free_plan(db)
    for u in expired:
        change = scheduled_change(db, u.id)
        if change and change.starts_at <= now:
            apply_change(db, u, change, now)
            continue
        db.add(BillingNotice(event_key=f"expired-{u.id}-{u.plan_expires_at.isoformat()}", user_id=u.id,
                             message="Gói trả phí đã hết hạn. Tài khoản hiện sử dụng gói miễn phí."))
        u.plan_id = free.id
        u.plan_expires_at = None
        u.quota_synced = False
    db.commit()
    pending = db.query(User).filter(User.quota_synced.is_(False),
                                    User.is_verified.is_(True)).all()
    for u in pending:
        sync_quota(db, u)
    return len(expired)



def send_billing_notices(db):
    from app.shared.mailer import MailDeliveryError, delivery_configured, send_mail
    from app.shared.http import dt
    if not delivery_configured():
        return
    now = utcnow()
    upcoming = db.query(User).filter(User.is_verified.is_(True), User.is_active.is_(True),
                                     User.plan_expires_at > now,
                                     User.plan_expires_at <= now + timedelta(days=7))
    for user in upcoming.with_for_update(skip_locked=True):
        days = (user.plan_expires_at - now).total_seconds() / 86400
        mark = 1 if days <= 1 else 3 if days <= 3 else 7
        key = f"reminder-{user.id}-{user.plan_expires_at.isoformat()}-{mark}"
        if not db.get(BillingNotice, key) and not scheduled_change(db, user.id):
            db.add(BillingNotice(event_key=key, user_id=user.id,
                                 message=f"Gói {user.plan.name} hết hạn vào {dt(user.plan_expires_at)}. "
                                         "Hãy kiểm tra dung lượng và gia hạn trong trang Gói dịch vụ."))
    db.commit()
    pending = (db.query(BillingNotice).filter_by(sent_at=None)
               .order_by(BillingNotice.created_at).limit(50).with_for_update(skip_locked=True))
    for notice in pending:
        recipient = db.get(User, notice.user_id)
        if not recipient or not recipient.is_active or not recipient.is_verified:
            continue
        if notice.event_key.startswith("reminder-") and (
            not recipient.plan_expires_at or recipient.plan_expires_at.isoformat() not in notice.event_key
            or scheduled_change(db, recipient.id)
        ):
            db.delete(notice)
            continue
        try:
            send_mail(recipient.email, "CloudBox — Gói dịch vụ", notice.message)
            notice.sent_at = utcnow()
        except MailDeliveryError:
            log.warning("Billing notice pending for account %s", recipient.id)
    db.commit()
