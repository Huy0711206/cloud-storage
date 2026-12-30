import logging
from datetime import timedelta
from sqlalchemy.orm import Session
from app.core.config import SANDBOX_HOSTS, settings
from app.core.models import BillingNotice, Order, Plan, PlanChange, ReceiptDelivery, User, utcnow
from app.shared import mailer
from app.shared.http import dt
from app.shared.receipt import Receipt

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


def resolve_review(db: Session, user: User, order: Order) -> str | None:
    """Called with the order and user locked. The caller commits the audit entry with the change."""
    if (order.status != "review" or order.user_id != user.id or not order.paid_at
            or not (order.gateway_txn_no or "").strip() or order.amount_vnd <= 0
            or order.months not in MONTH_CHOICES or (order.change and order.change.activated_at)):
        return "Đơn không còn chờ xử lý hoặc thiếu thông tin xác nhận thanh toán."
    if not user.is_active or not user.is_verified:
        return "Tài khoản chưa xác minh hoặc đang bị khóa."
    if scheduled_change(db, user.id):
        return "Đã có lịch kích hoạt gói. Hãy xử lý đơn này sau khi gói đó bắt đầu."
    now = utcnow()
    if user.plan and user.plan.price_vnd > 0 and user.plan_expires_at is None:
        return "Gói hiện tại chưa có ngày hết hạn. Hãy kiểm tra thời hạn trước khi xử lý đơn."
    if user.plan and user.plan.price_vnd > 0 and user.plan_expires_at > now:
        if not order.change:
            order.change = PlanChange(previous_plan_id=user.plan_id, timing="expiry", terms_version="admin-resolve-1")
        # Keep any original switch consent. Only adjust the actual activation date.
        order.change.starts_at = user.plan_expires_at
    else:
        activate_plan(db, user, order.plan, order.months, commit=False)
        if order.change:
            order.change.activated_at = now
    order.status = "paid"
    record_receipt(db, order)
    return None


def record_receipt(db: Session, order: Order) -> None:
    """Snapshot the terms before committing payment, even if the web worker exits."""
    scheduled = bool(order.change and order.change.starts_at and not order.change.activated_at)
    db.add(ReceiptDelivery(
        order_id=order.id, plan_name=order.plan.name, quota_gb=order.plan.quota_gb,
        scheduled=scheduled, sandbox=settings.vnpay_pay_url in SANDBOX_HOSTS,
        effective_at=order.change.starts_at if scheduled else order.user.plan_expires_at,
        next_attempt_at=utcnow(),
    ))


MAX_RECEIPT_ATTEMPTS = 3


def queue_receipt(background, db: Session, order: Order) -> None:
    # Never share a request session with a background thread.
    background.add_task(deliver_receipt, db.get_bind(), order.id)


def _due_receipts(db: Session, now):
    return db.query(ReceiptDelivery).filter(
        ReceiptDelivery.sent_at.is_(None), ReceiptDelivery.attempts < MAX_RECEIPT_ATTEMPTS,
        ReceiptDelivery.next_attempt_at <= now,
    )


def deliver_receipt(bind, order_id: int) -> None:
    now = utcnow()
    with Session(bind, expire_on_commit=False) as db:
        # Claim atomically across app instances. The lease survives a worker crash.
        claimed = _due_receipts(db, now).filter_by(order_id=order_id).update({
            ReceiptDelivery.attempts: ReceiptDelivery.attempts + 1,
            ReceiptDelivery.next_attempt_at: now + timedelta(minutes=15),
        }, synchronize_session=False)
        if not claimed:
            return
        job = db.get(ReceiptDelivery, order_id)
        if job.attempts == MAX_RECEIPT_ATTEMPTS:
            job.next_attempt_at = None
        order = job.order
        user = order.user
        if order.status != "paid" or not user.is_active or not user.is_verified:
            job.next_attempt_at = None
            db.commit()
            log.warning("Receipt delivery suspended for order %s", order_id)
            return
        receipt = Receipt(
            name=user.full_name, reference=order.txn_ref, plan=job.plan_name,
            quota_gb=job.quota_gb, months=order.months, amount=order.amount_vnd,
            paid_at=dt(order.paid_at), scheduled=job.scheduled,
            effective_date=dt(job.effective_at), sandbox=job.sandbox,
        )
        recipient = user.email
        db.commit()  # Release the DB connection before SMTP.
        try:
            accepted = mailer.send_receipt(recipient, receipt)
        except mailer.MailDeliveryError:
            accepted = False
        if accepted:
            job.sent_at = utcnow()
            job.next_attempt_at = None
            db.commit()
        else:
            log.warning("Receipt delivery failed for order %s (attempt %s)", order_id, job.attempts)


def retry_receipts(bind) -> None:
    if not mailer.delivery_configured():
        return
    with Session(bind) as db:
        pending = _due_receipts(db, utcnow()).order_by(ReceiptDelivery.next_attempt_at)
        ids = [row.order_id for row in pending.with_entities(ReceiptDelivery.order_id).limit(20)]
    for order_id in ids:
        deliver_receipt(bind, order_id)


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
