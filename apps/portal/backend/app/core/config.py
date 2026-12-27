import os


SANDBOX_PAY_URL = "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html"
LEGACY_SANDBOX_PAY_URL = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
SANDBOX_HOSTS = {
    SANDBOX_PAY_URL: "sandbox.vnpaytest.vn",
    LEGACY_SANDBOX_PAY_URL: "sandbox.vnpayment.vn",
}

class Settings:
    """Đọc toàn bộ cấu hình từ biến môi trường (xem .env.example)."""

    def __init__(self) -> None:
        e = os.environ.get
        self.database_url = e("DATABASE_URL", "sqlite:///./portal.db")
        self.secret_key = e("SECRET_KEY", "dev-secret-change-me")
        self.base_url = e("BASE_URL", "http://localhost:8000").rstrip("/")

        self.nc_public_url = "/dashboard#storage"  # compatibility key; no external storage URL

        self.admin_email = (e("ADMIN_EMAIL", "") or "").strip().lower()
        self.admin_password = e("ADMIN_PASSWORD", "")

        self.google_preview = e("GOOGLE_PREVIEW") == "1"
        self.google_client_id = e("GOOGLE_CLIENT_ID", "").strip()
        self.smtp_host = e("SMTP_HOST", "")
        self.smtp_port = int(e("SMTP_PORT", "587") or 587)
        self.smtp_user = e("SMTP_USER", "")
        self.smtp_password = e("SMTP_PASSWORD", "")
        self.smtp_starttls = (e("SMTP_STARTTLS", "false") or "").lower() in ("1", "true", "yes")
        self.mail_from = e("MAIL_FROM", "CloudBox <no-reply@cloudbox.local>")

        self.vnpay_tmn_code = e("VNPAY_TMN_CODE", "")
        self.vnpay_hash_secret = e("VNPAY_HASH_SECRET", "")
        self.vnpay_pay_url = e("VNPAY_PAY_URL", SANDBOX_PAY_URL)
        self.previous_tmn = e("VNPAY_PREVIOUS_TMN_CODE", "")
        self.previous_secret = e("VNPAY_PREVIOUS_HASH_SECRET", "")
        self.previous_last_order = int(e("VNPAY_PREVIOUS_LAST_ORDER_ID", "0") or "0")
        if self.previous_last_order or self.previous_tmn or self.previous_secret:
            if (self.previous_last_order < 1 or not self.previous_tmn or not self.previous_secret
                    or not self.vnpay_tmn_code or not self.vnpay_hash_secret
                    or self.previous_tmn == self.vnpay_tmn_code
                    or self.previous_secret == self.vnpay_hash_secret
                    or self.vnpay_pay_url != SANDBOX_PAY_URL):
                raise ValueError("Invalid Sandbox merchant transition")

        self.plan_days_per_month = 30
        self.payment_link_minutes = 15


settings = Settings()
