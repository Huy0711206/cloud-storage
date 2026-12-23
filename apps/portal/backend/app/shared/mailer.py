"""SMTP delivery: never log messages, verification codes, or credentials."""
import logging
import os
import smtplib
import ssl
from html import escape
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

from app.core.config import settings

log = logging.getLogger("portal.email")


class MailDeliveryError(RuntimeError):
    pass


def delivery_configured() -> bool:
    host = settings.smtp_host.strip().lower()
    development = os.environ.get("MAIL_DELIVERY_MODE", "production").lower() == "development"
    if not host:
        return False
    if not development and host in {"mailpit", "localhost", "127.0.0.1", "::1"}:
        return False
    if not development and not (settings.smtp_starttls or settings.smtp_port == 465):
        return False
    return bool(parseaddr(settings.mail_from)[1] and (development or settings.smtp_user))


def send_mail(to: str, subject: str, body: str, *, verification: bool = False, html: str | None = None) -> None:
    if not delivery_configured():
        raise MailDeliveryError("Cấu hình gửi email chưa sẵn sàng.")
    msg = EmailMessage()
    msg["From"] = formataddr(("CloudBox", parseaddr(settings.mail_from)[1])) if verification else settings.mail_from
    msg["To"], msg["Subject"] = to, subject
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")
    try:
        connection = smtplib.SMTP_SSL if settings.smtp_port == 465 else smtplib.SMTP
        kwargs = {"timeout": 12}
        if settings.smtp_port == 465:
            kwargs["context"] = ssl.create_default_context()
        with connection(settings.smtp_host, settings.smtp_port, **kwargs) as smtp:
            if settings.smtp_starttls and settings.smtp_port != 465:
                smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            refused = smtp.send_message(msg)
            if refused:
                raise MailDeliveryError("Máy chủ email từ chối người nhận.")
    except Exception:
        # Server exception strings may contain identifiers or parts of a message.
        log.warning("Email delivery failed; check SMTP configuration locally.")
        raise MailDeliveryError("Chưa gửi được email. Hãy thử lại sau.") from None


def send_verification_code(to: str, name: str, code: str) -> None:
    html = f"""<!doctype html><html lang="vi"><body style="margin:0;background:#edf5ff;padding:24px 10px">
    <div style="max-width:490px;margin:auto;background:white;border-radius:18px;font:16px/1.55 Arial,sans-serif;color:#123466">
      <div style="background:#155ac7;color:white;border-radius:18px 18px 0 0;padding:18px 24px;font-size:23px;font-weight:bold">CloudBox</div>
      <div style="padding:24px">
        <h1 style="font-size:22px;margin:0 0 16px">Xác minh tài khoản</h1>
        Xin chào {escape(name)},<p>Nhập mã sau vào trang đăng ký CloudBox để hoàn tất tạo tài khoản.</p>
        <div style="background:#edf5ff;color:#155ac7;padding:18px 0;border-radius:12px;text-align:center;font:bold 32px monospace;letter-spacing:5px">{escape(code)}</div>
        <p>Mã chỉ dùng một lần và có hiệu lực trong <strong>10 phút</strong>.</p>
        <div style="border-top:1px solid #dce9ff;padding-top:16px;font-size:14px;color:#415e84">
        Không chia sẻ mã với bất kỳ ai. Nếu bạn không đăng ký CloudBox, hãy bỏ qua thư này.</div>
      </div>
    </div></body></html>"""
    send_mail(to, "Mã xác minh tài khoản CloudBox",
              f"Xin chào {name},\n\nMã xác minh CloudBox của bạn là: {code}\n\n"
              "Mã có hiệu lực 10 phút và chỉ dùng một lần. Không chia sẻ mã này.\n"
              "Nếu bạn không đăng ký, hãy bỏ qua email này.\n\nCloudBox", verification=True, html=html)


def send_password_reset(to: str, name: str, link: str) -> None:
    send_mail(to, "Đặt lại mật khẩu CloudBox",
              f"Xin chào {name},\n\nDùng liên kết sau để đặt lại mật khẩu CloudBox (30 phút):\n"
              f"{link}\n\nLiên kết chỉ dùng một lần. Nếu bạn không yêu cầu, hãy bỏ qua.\nCloudBox")


def send_receipt(to: str, name: str, plan_name: str, months: int, amount: int, expires: str) -> bool:
    try:
        send_mail(to, "CloudBox - Xác nhận thanh toán",
                  f"Xin chào {name},\n\nChúng tôi đã nhận thanh toán {amount:,} VND cho gói {plan_name} "
                  f"({months} tháng).\nGói có hiệu lực đến {expires}.\n\nCloudBox".replace(",", "."))
        return True
    except MailDeliveryError:
        # Receipt delivery must not roll back a confirmed payment or claim delivery.
        log.warning("Payment confirmed but receipt email could not be delivered.")
        return False
