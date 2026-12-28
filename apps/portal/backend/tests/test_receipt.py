import pytest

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
