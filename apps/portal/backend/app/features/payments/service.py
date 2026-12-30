import logging
from sqlalchemy.orm import Session
from app.core.models import Order, User, utcnow

log = logging.getLogger("portal.services")

from app.features.payments import vnpay
from app.features.billing.service import activate_plan, record_receipt, scheduled_change

def process_payment(db: Session, params: dict, *, display_only=False) -> tuple[str, str, Order | None, bool]:
    """Xử lý kết quả VNPay (Return URL hoặc IPN). Idempotent: gọi nhiều lần không cộng gói nhiều lần.

    Trả về (RspCode, Message, order, vừa_thanh_toán_xong).
    RspCode theo quy ước IPN của VNPay: 00 thành công, 01 không thấy đơn, 02 đơn đã xác nhận,
    04 sai số tiền, 97 sai chữ ký, 99 lỗi khác.
    """
    if not vnpay.verify_response(params):
        return "97", "Invalid signature", None, False
    return settle_verified(db, params, display_only=display_only)


def settle_verified(db, params, *, display_only=False):
    order = (db.query(Order).filter_by(txn_ref=params.get("vnp_TxnRef", "")).with_for_update().first())
    if not order:
        return "01", "Order not found", None, False
    try:
        amount_ok = int(params.get("vnp_Amount", "")) == order.amount_vnd * 100
    except (ValueError, TypeError):
        amount_ok = False
    if not amount_ok:
        return "04", "Invalid amount", order, False
    if params.get("vnp_TmnCode") != vnpay.merchant_for(order)[0]:
        return "97", "Invalid merchant", None, False
    if display_only:
        return "00", "Display only", order, False
    if not params.get("vnp_TransactionStatus") or not params.get("vnp_ResponseCode"):
        return "99", "Missing status", order, False
    if params["vnp_ResponseCode"] == "00" and not params.get("vnp_TransactionNo"):
        return "99", "Missing transaction number", order, False
    if order.status != "pending":
        return "02", "Order already confirmed", order, False

    success = params.get("vnp_ResponseCode") == "00" and params["vnp_TransactionStatus"] == "00"
    if not success and params["vnp_ResponseCode"] == "00":
        return "99", "Awaiting final status", order, False
    if not success:
        order.status = "failed"
        db.commit()
        return "00", "Confirm Success", order, False

    order.status = "paid"
    order.paid_at = utcnow()
    order.gateway_txn_no = params.get("vnp_TransactionNo")
    user = db.query(User).filter_by(id=order.user_id).populate_existing().with_for_update().one()
    change = order.change
    if (not change and user.plan_id != order.plan_id and user.plan.price_vnd > 0) or scheduled_change(db, user.id) not in (None, change) or (
        change and user.plan_id != change.previous_plan_id and user.plan.price_vnd > 0
    ):
        order.status = "review"
        db.commit()
        return "00", "Review required", order, False
    if change and change.timing == "expiry" and user.plan_expires_at and user.plan_expires_at > utcnow():
        change.starts_at = user.plan_expires_at
    else:
        activate_plan(db, user, order.plan, order.months, commit=False)
        if change:
            change.activated_at = utcnow()
    record_receipt(db, order)
    db.commit()
    return "00", "Confirm Success", order, True

