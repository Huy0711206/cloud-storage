from datetime import timedelta

import pytest

from app.core.models import Order, ReceiptDelivery, utcnow
from app.features.billing import service as billing
from app.features.payments import service as payments
from test_native_business import business, callback, login, order  # noqa: F401

from app.shared import mailer
from app.shared.receipt import Receipt


@pytest.mark.parametrize("scheduled", [False, True])
def test_receipt_email(monkeypatch, scheduled):
    sent = []
    monkeypatch.setattr(mailer, "send_mail", lambda *args, **kwargs: sent.append((args, kwargs)))
    monkeypatch.setattr(mailer.settings, "base_url", "https://example.org/")
    receipt = Receipt("Hà <img>", "CB&A", "Cơ bản", 100, 1, 39000,
                      "27/12/2026 09:10", "26/01/2027 09:10", scheduled, True)
    assert mailer.send_receipt("demo@example.org", receipt)
    (to, subject, text), options = sent[0]
    html = options["html"]
    assert "thử nghiệm" in subject
    assert "&lt;img&gt;" in html and "<img>" not in html and "CB&amp;A" in html
    for body in (text, html):
        assert "39.000 ₫" in body and "100 GB" in body and "VNPay Sandbox" in body
        assert "https://example.org/dashboard#orders" in body
        assert ("Dự kiến kích hoạt" in body) == scheduled
        assert ("Có hiệu lực đến" in body) != scheduled
        assert ("đã có hiệu lực" in body) != scheduled


def _pending(business):
    client, sessions, _ = business
    login(client)
    client.post("/billing/checkout", data={"plan_code": "basic", "months": 1})
    return order(sessions)


@pytest.mark.parametrize("recover", [True, False])
def test_retry_does_not_grant_again_or_exceed_limit(business, monkeypatch, recover):
    client, sessions, _ = business
    row = _pending(business)
    attempts = []

    def send(address, receipt):
        attempts.append(receipt)
        if len(attempts) == 1:
            raise mailer.MailDeliveryError("temporary failure")
        return recover

    monkeypatch.setattr(mailer, "send_receipt", send)
    monkeypatch.setattr(mailer, "delivery_configured", lambda: True)
    params = callback(row)
    assert client.get("/billing/vnpay/ipn", params=params).json()["RspCode"] == "00"
    assert client.get("/billing/vnpay/ipn", params=params).json()["RspCode"] == "02"
    with sessions() as db:
        bind = db.get_bind()
        job = db.get(ReceiptDelivery, row.id)
        assert job.attempts == 1 and not job.sent_at and job.order.status == "paid"
        expiry = job.order.user.plan_expires_at
        job.order.plan.quota_gb += 10
        db.commit()
    billing.retry_receipts(bind)
    assert len(attempts) == 1
    now = utcnow()
    for i in range(1, 5):
        now += timedelta(hours=1)
        monkeypatch.setattr(billing, "utcnow", lambda: now)
        billing.retry_receipts(bind)
    assert len(attempts) == (2 if recover else 3)
    assert all(item == attempts[0] for item in attempts)
    with sessions() as db:
        job = db.get(ReceiptDelivery, row.id)
        assert job.attempts == len(attempts) and bool(job.sent_at) == recover
        assert job.next_attempt_at is None
        assert job.order.user.plan_expires_at == expiry


def test_retry_after_worker_exit_without_background_task(business, monkeypatch):
    _, sessions, receipts = business
    row = _pending(business)
    with sessions() as db:
        assert payments.process_payment(db, callback(row))[3]
        bind = db.get_bind()
    assert not receipts
    monkeypatch.setattr(mailer, "delivery_configured", lambda: True)
    billing.retry_receipts(bind)
    billing.retry_receipts(bind)
    assert len(receipts) == 1
    with sessions() as db:
        assert db.get(ReceiptDelivery, row.id).sent_at
        assert db.get(Order, row.id).status == "paid"


def test_locked_recipient_does_not_receive_delayed_receipt(business, monkeypatch):
    _, sessions, receipts = business
    row = _pending(business)
    with sessions() as db:
        assert payments.process_payment(db, callback(row))[3]
        db.get(Order, row.id).user.is_active = False
        db.commit()
        bind = db.get_bind()
    monkeypatch.setattr(mailer, "delivery_configured", lambda: True)
    billing.retry_receipts(bind)
    with sessions() as db:
        job = db.get(ReceiptDelivery, row.id)
        assert not receipts and job.sent_at is None and job.next_attempt_at is None
        assert job.order.status == "paid"
