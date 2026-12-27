"""Detect an explicit Sandbox merchant rejection before reserving a CloudBox order."""

import secrets
from contextlib import closing
from functools import lru_cache
from http.client import HTTPException, HTTPSConnection
from time import monotonic
from urllib.parse import parse_qs, urljoin, urlsplit

from app.core.config import settings
from app.features.payments.vnpay import SANDBOX_PAY_URL, build_payment_url


def website_not_approved() -> bool:
    if settings.vnpay_pay_url != SANDBOX_PAY_URL:
        return False
    return _rejected(settings.vnpay_tmn_code, settings.base_url, int(monotonic() // 60))


# Cache by merchant and return site for one clock bucket, without retaining the signing key.
@lru_cache(maxsize=1)
def _rejected(merchant: str, base_url: str, minute: int) -> bool:
    # A separate reference prevents consuming the customer's one-time payment link.
    # Never send a real order, card, client IP or cookie, and never follow redirects.
    probe = build_payment_url(
        txn_ref="CBTEST" + secrets.token_hex(8).upper(),
        amount_vnd=10000,
        order_info="Kiem tra cau hinh Sandbox",
        ip_addr="127.0.0.1",
        return_url=base_url + "/billing/vnpay/return",
    )
    url = urlsplit(probe)
    try:
        with closing(HTTPSConnection("sandbox.vnpayment.vn", timeout=3)) as connection:
            # Avoid HTTP client info logs containing the signed URL.
            connection.request(
                "HEAD",
                url.path + "?" + url.query,
                headers={
                    "User-Agent": "CloudBox/1.0 (Sandbox integration check)",
                    "Accept": "*/*",
                },
            )
            response = connection.getresponse()
            if response.status not in (301, 302, 303, 307, 308):
                return False
            location = response.getheader("Location") or ""
            target = urlsplit(urljoin(SANDBOX_PAY_URL, location))
            return (
                target.scheme == "https"
                and target.netloc == "sandbox.vnpayment.vn"
                and target.path == "/paymentv2/Payment/Error.html"
                and parse_qs(target.query, keep_blank_values=True).get("code") == ["71"]
            )
    except (OSError, HTTPException, ValueError):
        # HEAD is advisory. Only an explicit 71 suppresses normal checkout.
        return False
