from ipaddress import ip_address

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.models import Order
from app.shared import mailer as emailer
from app.shared.http import dt, render, require_admin, flash
from app.features.payments import service as payment_services

router = APIRouter(prefix='/billing')

def _queue_receipt(background, order):
    # Resolve ORM relationships before the request session closes.
    scheduled = order.change and order.change.starts_at and not order.change.activated_at
    if scheduled:
        background.add_task(_send_receipt, order.id, emailer.send_mail, order.user.email,
                            "CloudBox - Đã nhận thanh toán",
                            f"Gói {order.plan.name} đã thanh toán {order.amount_vnd:,} VND. "
                            f"Dự kiến kích hoạt từ {dt(order.change.starts_at)} trong {order.months} tháng.")
    else:
        background.add_task(_send_receipt, order.id, emailer.send_receipt, order.user.email,
                            order.user.full_name, order.plan.name, order.months,
                            order.amount_vnd, dt(order.user.plan_expires_at))


def _send_receipt(order_id, deliver, *args):
    try:
        deliver(*args)
    except emailer.MailDeliveryError:
        import logging
        logging.getLogger(__name__).warning("Payment receipt failed for order %s", order_id)


def _callback_params(request: Request) -> dict[str, str]:
    """Reject ambiguous VNPay fields before verifying either callback."""
    params = {}
    for key, value in request.query_params.multi_items():
        if key.startswith("vnp_"):
            if key in params:
                return {}
            params[key] = value
    return params


@router.get("/vnpay/return")
def vnpay_return(request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Trình duyệt của khách được VNPay chuyển về đây sau khi thanh toán."""
    code, _, order, _ = payment_services.process_payment(db, _callback_params(request), display_only=True)

    if code == "97":
        return render(request, "message.html", None, status_code=400, title="Không xác minh được giao dịch",
                      text="Chữ ký giao dịch không hợp lệ.", kind="error")
    if order is None or code in ("01", "04"):
        return render(request, "message.html", None, status_code=400, title="Giao dịch không hợp lệ",
                      text="Không tìm thấy đơn hàng khớp với giao dịch này.", kind="error")
    if order.status in ("pending", "review"):
        return render(request, "message.html", None, title="Đang xác nhận giao dịch",
                      text="Hãy kiểm tra lịch sử đơn hàng trước khi thanh toán lại.",
                      kind="info", link=("/dashboard#orders", "Xem đơn hàng"))
    if order.status == "paid" and order.change and not order.change.activated_at:
        return render(request, "message.html", None, title="Đã thanh toán",
                      text=f"Gói {order.plan.name} sẽ bắt đầu từ {dt(order.change.starts_at)}.",
                      kind="ok", link=("/dashboard#plans", "Xem lịch kích hoạt"))
    if order.status == "paid":
        return render(request, "message.html", None, title="Thanh toán thành công",
                      text=f"Gói {order.plan.name} ({order.months} tháng) đã được kích hoạt. "
                           f"Dung lượng mới sẽ có hiệu lực ngay trong kho lưu trữ của bạn.",
                      kind="ok", link=("/dashboard", "Về trang của tôi"))
    return render(request, "message.html", None, title="Thanh toán chưa hoàn tất",
                  text="Giao dịch đã bị hủy hoặc không thành công. Kiểm tra lịch sử giao dịch trước khi thử lại.", kind="error",
                  link=("/dashboard", "Thử lại"))


@router.get("/vnpay/ipn")
def vnpay_ipn(request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """VNPay gọi máy chủ-tới-máy chủ để xác nhận kết quả. Cần địa chỉ công khai (ví dụ qua ngrok)."""
    code, message, order, newly_paid = payment_services.process_payment(db, _callback_params(request))
    if newly_paid:
        _queue_receipt(background, order)
    return JSONResponse({"RspCode": code, "Message": message})


def _query_server_ip(request: Request) -> str:
    # QueryDR needs the server address, never the operator's IP or proxy headers.
    address = request.scope.get("server")
    try:
        return str(ip_address(address[0])) if address else "127.0.0.1"
    except ValueError:
        return "127.0.0.1"


@router.post("/vnpay/reconcile/{order_id}")
def reconcile(order_id: int, request: Request, background: BackgroundTasks,
              db: Session = Depends(get_db), admin=Depends(require_admin)):
    import httpx
    from fastapi.responses import RedirectResponse
    from .vnpay import query_transaction
    order = db.get(Order, order_id)
    if not order or order.status != "pending":
        flash(request, "Đơn không còn chờ xác nhận.", "error")
    else:
        try:
            data = query_transaction(order, _query_server_ip(request))
            db.expire_all()
            _, _, confirmed, paid = payment_services.settle_verified(db, data)
            if paid:
                _queue_receipt(background, confirmed)
                flash(request, "Đã đối soát và xác nhận thanh toán.", "success")
            else:
                flash(request, "Hãy kiểm tra lại trạng thái đơn.", "error")
        except (httpx.HTTPError, ValueError):
            flash(request, "Chưa xác nhận được kết quả từ VNPay Sandbox.", "error")
    return RedirectResponse("/admin/orders", status_code=303)
