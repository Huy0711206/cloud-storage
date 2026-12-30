from datetime import timedelta, timezone
import re
import secrets
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.core.models import Order, Plan, PlanChange, User, utcnow
from app.shared.http import flash, require_user
from app.features.billing import service as services
from app.features.payments import sandbox, vnpay

router = APIRouter(prefix='/billing')
IPV4 = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")

def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    ip = forwarded or (request.client.host if request.client else "")
    return ip if IPV4.match(ip) else "127.0.0.1"  # VNPay yêu cầu IPv4


@router.post("/checkout")
def checkout(request: Request, plan_code: str = Form(...), months: int = Form(...),
             timing: str = Form("now"), consent: str = Form(""),
             db: Session = Depends(get_db), user: User = Depends(require_user)):
    plan = db.query(Plan).filter_by(code=plan_code, is_active=True).first()
    if not plan or plan.price_vnd <= 0 or months not in services.MONTH_CHOICES:
        flash(request, "Gói hoặc thời hạn không hợp lệ.", "error")
        return RedirectResponse("/dashboard", status_code=303)
    if not settings.vnpay_tmn_code or not settings.vnpay_hash_secret:
        flash(request, "Thanh toán qua VNPay hiện chưa khả dụng. Vui lòng thử lại sau.", "error")
        return RedirectResponse("/dashboard", status_code=303)

    # Never wait for the gateway while holding the user's row lock.
    problem = sandbox.checkout_problem()
    user = db.query(User).filter_by(id=user.id).populate_existing().with_for_update().one()
    if db.query(Order.id).filter_by(user_id=user.id, status="review").first():
        flash(request, "Đã ghi nhận thanh toán. Vui lòng chờ xử lý đơn hàng, không thanh toán lại.", "info")
        return RedirectResponse("/dashboard#orders", status_code=303)
    now = utcnow()
    changing = user.plan_id != plan.id and user.plan_expires_at and user.plan_expires_at > now
    if changing:
        if consent != "switch-1" or timing not in ("now", "expiry"):
            flash(request, "Vui lòng xác nhận điều khoản chuyển gói.", "error")
            return RedirectResponse("/dashboard#plans", status_code=303)
        if plan.quota_gb < user.plan.quota_gb and timing != "expiry":
            flash(request, "Gói thấp hơn sẽ bắt đầu khi gói hiện tại hết hạn.", "error")
            return RedirectResponse("/dashboard#plans", status_code=303)
    else:
        timing = "now"
    if services.scheduled_change(db, user.id):
        flash(request, "Bạn đã có một gói chờ kích hoạt.", "error")
        return RedirectResponse("/dashboard#plans", status_code=303)
    window = timedelta(minutes=vnpay.LINK_MINUTES)
    pending = db.query(Order).filter(
        Order.user_id == user.id, Order.status == "pending", Order.created_at > now - window
    ).order_by(Order.created_at.desc()).first()
    if pending or problem:
        messages = []
        if problem == "rejected":
            messages.append("VNPay chưa phê duyệt website này (mã 71).")
        elif problem == "signature":
            messages.append("VNPay không xác nhận được chữ ký (mã 70). Vui lòng báo quản trị viên.")
        elif problem:
            messages.append("CloudBox chưa kết nối được với VNPay. Vui lòng thử lại sau ít phút.")
        if pending:
            expires = (pending.created_at + window).replace(tzinfo=timezone.utc).astimezone(vnpay.VN_TZ)
            messages.append(f"Đơn đang chờ có hạn thanh toán đến {expires:%H:%M:%S ngày %d/%m/%Y} (giờ Việt Nam).")
        messages.append("Chưa tạo đơn hàng mới.")
        if problem == "rejected":
            messages.append("Vui lòng thử lại sau khi website được duyệt.")
        flash(request, " ".join(messages), "error")
        return RedirectResponse("/dashboard#orders" if pending else "/dashboard#plans", status_code=303)
    order = Order(user_id=user.id, plan_id=plan.id, months=months,
                  amount_vnd=services.calc_amount(plan, months), txn_ref=secrets.token_hex(8).upper())
    if changing:
        order.change = PlanChange(previous_plan_id=user.plan_id, timing=timing,
                                  terms_version=consent, starts_at=user.plan_expires_at if timing == "expiry" else None)
    db.add(order)
    db.commit()

    url = vnpay.build_payment_url(
        txn_ref=order.txn_ref, created_at=order.created_at,
        amount_vnd=order.amount_vnd,
        order_info=f"Thanh toan goi {plan.code} {months} thang don {order.id}",  # không dấu theo khuyến nghị VNPay
        ip_addr=_client_ip(request),
        return_url=f"{settings.base_url}/billing/vnpay/return",
    )
    return RedirectResponse(url, status_code=303)



@router.post("/activate/{order_id}")
def activate_early(order_id: int, request: Request, consent: str = Form(""),
                   db: Session = Depends(get_db), user: User = Depends(require_user)):
    user = db.query(User).filter_by(id=user.id).populate_existing().with_for_update().one()
    change = services.scheduled_change(db, user.id)
    if (not change or change.order_id != order_id or consent != "early-1"
            or change.order.plan.quota_gb <= user.plan.quota_gb):
        flash(request, "Không thể kích hoạt sớm gói này.", "error")
    else:
        services.apply_change(db, user, change, utcnow(), early=True)
        db.commit()
        flash(request, "Đã kích hoạt gói mới.", "success")
    return RedirectResponse("/dashboard#plans", status_code=303)
