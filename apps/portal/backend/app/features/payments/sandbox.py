"""Check the Sandbox gateway before reserving a CloudBox order."""

import secrets
from contextlib import closing
from functools import lru_cache
from http.client import HTTPException, HTTPSConnection
from time import monotonic
from urllib.parse import parse_qs, urljoin, urlsplit

from app.core.config import SANDBOX_HOSTS, settings
from app.features.payments.vnpay import build_payment_url


def checkout_problem() -> str | None:
    host = SANDBOX_HOSTS.get(settings.vnpay_pay_url)
    if host is None:
        return None
    return _probe(host, settings.vnpay_tmn_code, settings.base_url, int(monotonic() // 60))


# Cache by merchant and return site for one clock bucket, without retaining the signing key.
@lru_cache(maxsize=1)
def _probe(host: str, merchant: str, base_url: str, minute: int) -> str | None:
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
        if url.scheme != "https" or url.netloc != host:
            return "unavailable"
        with closing(HTTPSConnection(host, timeout=3)) as connection:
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
                return None if response.status == 200 else "unavailable"
            location = response.getheader("Location") or ""
            target = urlsplit(urljoin(probe, location))
            if not location or target.scheme != "https" or target.netloc != host:
                return "unavailable"
            if target.path == "/paymentv2/Payment/Error.html":
                code = parse_qs(target.query, keep_blank_values=True).get("code")
                if code == ["70"]:
                    return "signature"
                return "rejected" if code == ["71"] else "unavailable"
            return None
    except (OSError, HTTPException):
        return "unreachable"
    except ValueError:
        return "unavailable"
