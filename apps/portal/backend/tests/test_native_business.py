"""Business regression against new identities/native storage, never production.

Temporary SQLite, no app lifespan, mocked receipt; outbound HTTP fails the test.
Payment callbacks here are signed local simulations, not real VNPay payments.
"""
from datetime import timedelta
from urllib.parse import parse_qsl, urlparse

import pytest
import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.core.config import settings
from app.core.models import Plan, User, Order, utcnow
from app.core.security import hash_password, verify_password
from app.features.billing import service as billing
from app.features.payments import vnpay
from app.shared import mailer
from app.main import app

PASSWORD="Native-Business-Secret-827!"
USER_EMAIL="legacy.business@example.com"
ADMIN_EMAIL="admin.business@example.com"


@pytest.fixture
def business(tmp_path, monkeypatch, sandbox_head):
    engine=create_engine("sqlite:///"+str(tmp_path/"business.db"),connect_args={"check_same_thread":False})
    Base.metadata.create_all(engine)
    sessions=sessionmaker(bind=engine,expire_on_commit=False)
    with sessions() as db:
        free=Plan(code="free",name="Miễn phí",quota_gb=5,price_vnd=0,sort=0)
        basic=Plan(code="basic",name="Cơ bản",quota_gb=100,price_vnd=39000,sort=1)
        standard=Plan(code="standard",name="Tiêu chuẩn",quota_gb=500,price_vnd=89000,sort=2)
        db.add_all([free,basic,standard]);db.flush()
        db.add_all([
            User(email=USER_EMAIL,full_name="Existing paid customer",password_hash=hash_password(PASSWORD),
                 is_active=True,is_verified=True,role="user",plan_id=free.id,nc_username=USER_EMAIL),
            User(email=ADMIN_EMAIL,full_name="Administrator",password_hash=hash_password(PASSWORD),
                 is_active=True,is_verified=True,role="admin"),
            User(email="other.business@gmail.com",full_name="Other",password_hash=hash_password(PASSWORD),
                 is_active=True,is_verified=True,role="user",plan_id=free.id),
        ]);db.commit()
    def db_override():
        with sessions() as db: yield db
    app.dependency_overrides[get_db]=db_override
    monkeypatch.setattr(settings,"base_url","http://testserver")
    monkeypatch.setattr(settings,"vnpay_tmn_code","TEST-NATIVE")
    monkeypatch.setattr(settings,"vnpay_hash_secret","isolated-native-callback-key")
    monkeypatch.setattr(settings,"vnpay_pay_url","https://sandbox.vnpayment.vn/paymentv2/vpcpay.html")
    monkeypatch.setenv("STORAGE_ROOT",str(tmp_path/"blobs"))
    receipts=[]
    monkeypatch.setattr(mailer,"send_receipt",lambda *args: receipts.append(args) or True)
    original_send=httpx.Client.send
    def local_send(client,request,*args,**kwargs):
        if request.url.host != "testserver":
            raise AssertionError("Native business flow attempted outbound HTTP")
        return original_send(client,request,*args,**kwargs)
    monkeypatch.setattr(httpx.Client,"send",local_send)
    client=TestClient(app,follow_redirects=False)
    yield client,sessions,receipts
    client.close();app.dependency_overrides.pop(get_db,None);engine.dispose()


def login(client,email=USER_EMAIL,password=PASSWORD):
    return client.post("/login",data={"email":email,"password":password})


def order(sessions):
    with sessions() as db:
        return db.query(Order).order_by(Order.id.desc()).first()


def callback(row,amount=None,code="00"):
    params={"vnp_Amount":str(row.amount_vnd*100 if amount is None else amount),
            "vnp_BankCode":"NCB","vnp_ResponseCode":code,"vnp_TransactionStatus":code,
            "vnp_TmnCode":"TEST-NATIVE","vnp_TransactionNo":"NATIVE-LOCAL-001",
            "vnp_TxnRef":row.txn_ref,"vnp_OrderInfo":"CloudBox isolated test",
            "vnp_PayDate":"20261108120000"}
    params["vnp_SecureHash"]=vnpay.sign(params,settings.vnpay_hash_secret)
    return params


def test_sandbox_71_creates_no_pending_order_or_upgrade(business, sandbox_head):
    client, sessions, receipts = business
    login(client)
    conn = sandbox_head.return_value
    conn.getresponse.return_value.getheader.return_value = "/paymentv2/Payment/Error.html?code=71"
    for _ in range(2):
        result = client.post("/billing/checkout", data={"plan_code": "basic", "months": 1})
        assert result.headers["location"] == "/dashboard#plans"
        page = client.get("/dashboard").text
        assert "mã 71" in page and "Chưa tạo đơn" in page
        assert settings.vnpay_hash_secret not in page and "vnp_SecureHash" not in page
    assert order(sessions) is None and not receipts
    with sessions() as db:
        assert db.query(User).filter_by(email=USER_EMAIL).one().plan.code == "free"
    sandbox_head.assert_called_once_with("sandbox.vnpayment.vn", timeout=3)
    conn.close.assert_called_once()
    assert conn.request.call_args.kwargs["headers"]["User-Agent"].startswith("CloudBox/")
    method, path = conn.request.call_args.args
    assert method == "HEAD" and path.startswith("/paymentv2/vpcpay.html?")
    fields = dict(parse_qsl(urlparse(path).query))
    assert fields["vnp_TxnRef"].startswith("CBTEST") and vnpay.verify_response(fields)
    assert fields["vnp_IpAddr"] == "127.0.0.1"
    assert "basic" not in fields["vnp_OrderInfo"] and USER_EMAIL not in path


def test_sandbox_approval_is_rechecked_without_reusing_probe(business, sandbox_head, monkeypatch):
    from app.features.payments import sandbox
    client, sessions, receipts = business
    login(client)
    fields = {"plan_code": "basic", "months": 1}
    conn = sandbox_head.return_value
    response = conn.getresponse.return_value
    response.getheader.return_value = "https://sandbox.vnpayment.vn/paymentv2/Payment/Error.html?code=71"
    client.post("/billing/checkout", data=fields)
    assert order(sessions) is None
    response.getheader.return_value = "/paymentv2/Payment/SelectMethod.html"
    monkeypatch.setattr(sandbox, "monotonic", lambda: 121)
    link = client.post("/billing/checkout", data=fields).headers["location"]
    params = dict(parse_qsl(urlparse(link).query))
    row = order(sessions)
    assert row.txn_ref == params["vnp_TxnRef"] and row.status == "pending"
    assert row.txn_ref not in conn.request.call_args.args[1]
    assert vnpay.verify_response(params) and not receipts
    assert conn.request.call_count == 2


def test_sandbox_71_does_not_hide_behind_existing_order_or_extend_its_deadline(business, sandbox_head, monkeypatch):
    from app.features.billing import routes
    from app.features.payments import sandbox

    client, sessions, receipts = business
    login(client)
    fields = {"plan_code": "standard", "months": 1}
    link = client.post("/billing/checkout", data=fields).headers["location"]
    row = order(sessions)
    expires = row.created_at + timedelta(minutes=15)
    end_vn = expires + timedelta(hours=7)
    assert dict(parse_qsl(urlparse(link).query))["vnp_ExpireDate"] == end_vn.strftime("%Y%m%d%H%M%S")

    monkeypatch.setattr(routes, "utcnow", lambda: expires - timedelta(seconds=1))
    assert client.post("/billing/checkout", data=fields).headers["location"] == "/dashboard#orders"
    page = client.get("/dashboard").text
    assert end_vn.strftime("%H:%M:%S") in page and "mã 71" not in page

    monkeypatch.setattr(sandbox, "monotonic", lambda: 182)
    sandbox_head.return_value.getresponse.return_value.getheader.return_value = "/paymentv2/Payment/Error.html?code=71"
    assert client.post("/billing/checkout", data=fields).headers["location"] == "/dashboard#orders"
    page = client.get("/dashboard").text
    assert "mã 71" in page and end_vn.strftime("%H:%M:%S") in page

    monkeypatch.setattr(routes, "utcnow", lambda: expires)
    assert client.post("/billing/checkout", data=fields).headers["location"] == "/dashboard#plans"
    page = client.get("/dashboard").text
    assert "mã 71" in page and "Chưa tạo đơn" in page
    with sessions() as db:
        stored = db.get(Order, row.id)
        assert db.query(Order).count() == 1 and stored.status == "pending"
        assert stored.created_at == row.created_at and not receipts


@pytest.mark.parametrize("status, location", [
    (302, "//other.example/paymentv2/Payment/Error.html?code=71"),
    (302, "http://sandbox.vnpayment.vn/paymentv2/Payment/Error.html?code=71"),
    (302, "/paymentv2/Payment/Error.html?code=71&code=00"),
    (302, "/paymentv2/Payment/Error.html?code=97"),
    (302, "/paymentv2/Payment/SelectMethod.html?code=71"),
    (302, ""),
    (200, "/paymentv2/Payment/Error.html?code=71"),
])
def test_sandbox_probe_never_follows_or_mislabels_redirects(sandbox_head, monkeypatch, status, location):
    from app.features.payments import sandbox
    monkeypatch.setattr(settings, "vnpay_pay_url", vnpay.LEGACY_SANDBOX_PAY_URL)
    conn = sandbox_head.return_value
    conn.getresponse.return_value.status = status
    conn.getresponse.return_value.getheader.return_value = location
    assert sandbox.checkout_problem() != 'rejected'
    conn.request.assert_called_once()
    conn.close.assert_called_once()


def test_sandbox_probe_never_contacts_other_hosts_or_mislabels_timeouts(sandbox_head, monkeypatch):
    from app.features.payments import sandbox
    monkeypatch.setattr(settings, "vnpay_pay_url", "https://example.org/pay")
    assert sandbox.checkout_problem() is None
    sandbox_head.assert_not_called()
    monkeypatch.setattr(settings, "vnpay_pay_url", vnpay.SANDBOX_PAY_URL)
    conn = sandbox_head.return_value
    conn.request.side_effect = TimeoutError
    assert sandbox.checkout_problem() == 'unreachable'
    conn.close.assert_called_once()
    monkeypatch.setattr(sandbox, "monotonic", lambda: 121)
    sandbox_head.side_effect = OSError
    assert sandbox.checkout_problem() == 'unreachable'
    assert sandbox_head.call_count == 2


@pytest.mark.parametrize("failure", ["timeout", "error", "outage"])
def test_uncertain_sandbox_cannot_reserve_an_order(business, sandbox_head, failure):
    client, sessions, receipts = business
    login(client)
    conn = sandbox_head.return_value
    if failure == "timeout":
        conn.request.side_effect = TimeoutError
    elif failure == "error":
        conn.getresponse.return_value.getheader.return_value = "/paymentv2/Payment/Error.html?code=97"
    else:
        conn.getresponse.return_value.status = 503
    response = client.post("/billing/checkout", data={"plan_code": "basic", "months": 1})
    assert response.headers["location"] == "/dashboard#plans"
    page = client.get("/dashboard").text
    assert "VNPay" in page and "VNPay Sandbox" not in page and "Chưa tạo đơn" in page and "mã 71" not in page
    assert order(sessions) is None and not receipts


@pytest.mark.parametrize("kind", ["timeout", "bad-signature", "foreign-redirect", "valid"])
def test_new_sandbox_checks_the_merchant_host_before_checkout(business, monkeypatch, sandbox_head, kind):
    from app.shared import frontend
    client, sessions, receipts = business
    login(client)
    monkeypatch.setattr(settings, "vnpay_pay_url", vnpay.SANDBOX_PAY_URL)
    conn = sandbox_head.return_value
    if kind == "timeout":
        conn.request.side_effect = TimeoutError
    else:
        conn.getresponse.return_value.getheader.return_value = {
            "bad-signature": "/paymentv2/Payment/Error.html?code=70",
            "foreign-redirect": "https://sandbox.vnpayment.vn/paymentv2/Transaction/PaymentMethod.html",
            "valid": "https://sandbox.vnpaytest.vn/paymentv2/Transaction/PaymentMethod.html",
        }[kind]
    location = client.post("/billing/checkout", data={"plan_code": "basic", "months": 1}).headers["location"]
    sandbox_head.assert_called_once_with("sandbox.vnpaytest.vn", timeout=3)
    assert frontend.payload("dashboard.html", None, {}, [], "")["payment_sandbox"] is True
    if kind == "valid":
        assert location.startswith(vnpay.SANDBOX_PAY_URL + "?")
        assert vnpay.verify_response(dict(parse_qsl(urlparse(location).query)))
        assert order(sessions).status == "pending" and not receipts
    else:
        assert location == "/dashboard#plans" and order(sessions) is None
        page = client.get("/dashboard").text
        assert "Chưa tạo đơn" in page and ("mã 70" in page) == (kind == "bad-signature")


def test_multiple_payment_redirects_keep_the_latest_message(business, monkeypatch, sandbox_head):
    from app.features.payments import sandbox
    client, sessions, _ = business
    login(client)
    fields = {"plan_code": "basic", "months": 1}
    conn = sandbox_head.return_value
    conn.request.side_effect = TimeoutError
    assert client.post("/billing/checkout", data=fields).headers["location"] == "/dashboard#plans"
    monkeypatch.setattr(sandbox, "monotonic", lambda: 130)
    conn.request.side_effect = None
    conn.getresponse.return_value.getheader.return_value = "/paymentv2/Payment/Error.html?code=71"
    assert client.post("/billing/checkout", data=fields).headers["location"] == "/dashboard#plans"
    page = client.get("/dashboard").text
    assert "mã 71" in page and "chưa kết nối được" in page and order(sessions) is None
    assert "mã 71" not in client.get("/dashboard").text


def test_merchant_rotation_binds_both_callbacks_and_querydr_to_the_original_order(business, monkeypatch):
    from app.features.payments import service
    client, sessions, receipts = business
    login(client)
    fields = {"plan_code": "basic", "months": 1}
    client.post("/billing/checkout", data=fields)
    previous = order(sessions)
    old_signed = callback(previous)
    with sessions() as db:
        db.get(Order, previous.id).created_at -= timedelta(hours=1)
        db.commit()
    monkeypatch.setattr(settings, "previous_tmn", settings.vnpay_tmn_code)
    monkeypatch.setattr(settings, "previous_secret", settings.vnpay_hash_secret)
    monkeypatch.setattr(settings, "previous_last_order", previous.id)
    monkeypatch.setattr(settings, "vnpay_tmn_code", "NEW-TEST")
    monkeypatch.setattr(settings, "vnpay_hash_secret", "second-isolated-fixture")
    monkeypatch.setattr(settings, "vnpay_pay_url", vnpay.SANDBOX_PAY_URL)
    link = client.post("/billing/checkout", data=fields).headers["location"]
    current = order(sessions)
    assert current.id > previous.id and link.startswith(vnpay.SANDBOX_PAY_URL + "?")

    def signed(row, tmn, secret):
        params = callback(row)
        del params["vnp_SecureHash"]
        params["vnp_TmnCode"] = tmn
        params["vnp_SecureHash"] = vnpay.sign(params, secret)
        return params

    for wrong in (signed(previous, settings.vnpay_tmn_code, settings.vnpay_hash_secret),
                  signed(current, settings.previous_tmn, settings.previous_secret),
                  signed(current, settings.vnpay_tmn_code, settings.previous_secret)):
        assert client.get("/billing/vnpay/ipn", params=wrong).json()["RspCode"] == "97"
        assert client.get("/billing/vnpay/return", params=wrong).status_code == 400
    calls = []
    def stub(url, json, timeout):
        calls.append((urlparse(url).hostname, json["vnp_TmnCode"]))
        return httpx.Response(200, json={}, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx, "post", stub)
    for row in [previous, current]:
        with pytest.raises(ValueError, match="Unconfirmed"):
            vnpay.query_transaction(row, "127.0.0.1")
    assert calls == [("sandbox.vnpayment.vn", settings.previous_tmn),
                     ("sandbox.vnpaytest.vn", settings.vnpay_tmn_code)]
    assert client.get("/billing/vnpay/return", params=old_signed).status_code == 200
    assert not receipts
    with sessions() as db:
        assert db.query(Order).filter_by(status="pending").count() == 2
        assert service.settle_verified(db, signed(current, settings.previous_tmn, settings.previous_secret))[0] == "97"
    assert client.get("/billing/vnpay/ipn", params=old_signed).json()["RspCode"] == "00"
    new_signed = signed(current, settings.vnpay_tmn_code, settings.vnpay_hash_secret)
    assert client.get("/billing/vnpay/ipn", params=new_signed).json()["RspCode"] == "00"
    assert client.get("/billing/vnpay/ipn", params=new_signed).json()["RspCode"] == "02"
    assert len(receipts) == 2


@pytest.mark.parametrize("failure", ["duplicate", "unicode"])
def test_invalid_sandbox_callback_never_settles_or_raises(business, failure):
    client, sessions, receipts = business
    login(client)
    client.post("/billing/checkout", data={"plan_code": "basic", "months": 1})
    params = callback(order(sessions))
    if failure == "duplicate":
        params = [("vnp_Amount", "1"), *params.items()]
    else:
        params["vnp_SecureHash"] = "é" * 128
    assert client.get("/billing/vnpay/ipn", params=params).json()["RspCode"] == "97"
    assert client.get("/billing/vnpay/return", params=params).status_code == 400
    assert order(sessions).status == "pending" and not receipts


@pytest.mark.parametrize("months,multiplier",[(1,1),(3,3),(12,10)])
def test_checkout_uses_current_database_price_and_period(business,months,multiplier):
    client,sessions,_=business
    assert login(client).headers["location"]=="/dashboard"
    response=client.post("/billing/checkout",data={"plan_code":"basic","months":months})
    assert response.status_code==303
    url=urlparse(response.headers["location"])
    params=dict(parse_qsl(url.query))
    assert url.netloc=="sandbox.vnpayment.vn" and vnpay.verify_response(params)
    assert params["vnp_Amount"]==str(39000*multiplier*100)
    assert params["vnp_ReturnUrl"]=="http://testserver/billing/vnpay/return"
    row=order(sessions)
    assert row.amount_vnd==39000*multiplier and row.status=="pending" and row.months==months


def test_signed_payment_applies_plan_once_without_nextcloud(business):
    client,sessions,receipts=business
    login(client)
    client.post("/billing/checkout",data={"plan_code":"basic","months":3})
    row=order(sessions);params=callback(row)
    response=client.get("/billing/vnpay/return",params=params)
    assert response.status_code==200
    assert order(sessions).status == "pending" and not receipts
    assert client.get("/billing/vnpay/ipn", params=params).json()["RspCode"] == "00"
    with sessions() as db:
        user=db.query(User).filter_by(email=USER_EMAIL).one()
        expiry=user.plan_expires_at
        assert user.plan.quota_gb==100 and user.quota_synced
        assert utcnow()+timedelta(days=89)<expiry<utcnow()+timedelta(days=91)
        assert db.get(Order,row.id).status=="paid"
    assert len(receipts)==1
    ipn=client.get("/billing/vnpay/ipn",params=params)
    assert ipn.json()["RspCode"]=="02"
    assert client.get("/billing/vnpay/return",params=params).status_code==200
    with sessions() as db:
        assert db.query(User).filter_by(email=USER_EMAIL).one().plan_expires_at==expiry
        assert db.query(Order).count()==1
    assert len(receipts)==1


def _review_form(client):
    import base64, json

    assert client.get("/admin/orders").status_code == 200
    csrf = json.loads(base64.b64decode(client.cookies["session"].split(".")[0]))["_csrf"]
    return {"csrf_token": csrf, "confirm": "resolve-1", "reason": "Đã đối chiếu lịch kích hoạt"}


@pytest.fixture
def reviewed_order(business):
    client, sessions, receipts = business
    login(client)
    client.post("/billing/checkout", data={"plan_code": "basic", "months": 3})
    row = order(sessions)
    login(client, ADMIN_EMAIL)
    grant = client.post(f"/admin/users/{row.user_id}/grant", data={"plan_code": "standard", "months": 1})
    assert grant.status_code == 303
    assert client.get("/billing/vnpay/ipn", params=callback(row)).json()["RspCode"] == "00"
    saved = order(sessions)
    assert saved.status == "review" and saved.paid_at and saved.gateway_txn_no and not receipts
    return saved, f"/admin/orders/{row.id}/resolve", _review_form(client)


def test_review_preserves_active_plan_and_schedules_paid_order_once(business, reviewed_order):
    from app.features.administration.audit import AdminAuditEntry

    client, sessions, receipts = business
    row, path, data = reviewed_order
    with sessions() as db:
        expires = db.get(User, row.user_id).plan_expires_at
    page = client.get("/billing/vnpay/return", params=callback(row))
    assert "Đã ghi nhận thanh toán" in page.text and "không cần thanh toán lại" in page.text
    assert order(sessions).status == "review" and not receipts
    for _ in range(2):
        result = client.post(path, data=data)
        assert result.status_code == 303 and result.headers["location"] == "/admin/orders"
    assert client.get("/billing/vnpay/ipn", params=callback(row)).json()["RspCode"] == "02"
    assert len(receipts) == 1 and receipts[0][0] == USER_EMAIL and receipts[0][1].scheduled
    assert receipts[0][1].amount == row.amount_vnd
    audit_page = client.get("/admin/audit")
    assert "Xử lý đơn đã thanh toán" in audit_page.text and data["reason"] in audit_page.text
    with sessions() as db:
        saved = db.get(Order, row.id)
        assert saved.status == "paid" and saved.paid_at == row.paid_at and saved.gateway_txn_no == row.gateway_txn_no
        assert saved.user.plan.code == "standard" and saved.user.plan_expires_at == expires
        assert saved.change.starts_at == expires and saved.change.activated_at is None
        entry = db.query(AdminAuditEntry).filter_by(action="order_review").one()
        assert entry.actor_id == db.query(User).filter_by(email=ADMIN_EMAIL).one().id
        assert entry.subject_id == row.id and entry.before["status"] == "review"
        assert entry.after["reason"] == data["reason"] and entry.after["status"] == "paid"
        saved.user.plan_expires_at = saved.change.starts_at = utcnow() - timedelta(seconds=1)
        db.commit()
        billing.run_maintenance(db)
        billing.run_maintenance(db)
    with sessions() as db:
        user = db.get(User, row.user_id)
        assert user.plan.code == "basic" and db.get(Order, row.id).change.activated_at
        assert utcnow() + timedelta(days=89) < user.plan_expires_at <= utcnow() + timedelta(days=90)


def test_review_rejects_bad_requests_and_duplicate_checkout(business, reviewed_order):
    client, sessions, receipts = business
    row, path, data = reviewed_order
    assert client.post(path, data={**data, "csrf_token": ""}).status_code == 403
    assert client.post(path, data=data, headers={"Origin": "https://other.invalid"}).status_code == 403
    for invalid in [{"confirm": ""}, {"reason": "  a  "}, {"reason": "a" * 251}]:
        assert client.post(path, data={**data, **invalid}).status_code == 303
    login(client)
    assert client.post(path, data=data).status_code == 403
    new = client.post("/billing/checkout", data={"plan_code": "standard", "months": 1})
    assert new.headers["location"] == "/dashboard#orders" and "không thanh toán lại" in client.get("/dashboard").text
    assert order(sessions).id == row.id and order(sessions).status == "review" and not receipts


def test_review_requires_gateway_confirmation(business, reviewed_order):
    client, sessions, receipts = business
    row, path, data = reviewed_order
    for status, paid_at, txn in [("pending", None, None), ("failed", None, None),
                                 ("review", None, row.gateway_txn_no), ("review", row.paid_at, "")]:
        with sessions() as db:
            saved = db.get(Order, row.id)
            saved.status, saved.paid_at, saved.gateway_txn_no = status, paid_at, txn
            db.commit()
        assert client.post(path, data=data).status_code == 303
        assert order(sessions).status == status and not receipts


def test_review_expired_plan_activates_once_and_rolls_back_with_audit(business, reviewed_order):
    from sqlalchemy import event
    from app.features.administration.audit import AdminAuditEntry

    client, sessions, receipts = business
    row, path, data = reviewed_order
    with sessions() as db:
        db.get(User, row.user_id).plan_expires_at = utcnow() - timedelta(seconds=1)
        db.commit()

    def interrupt(session, *args):
        if any(isinstance(item, AdminAuditEntry) for item in session.new):
            raise RuntimeError("audit interrupted")

    event.listen(sessions, "before_flush", interrupt)
    try:
        with pytest.raises(RuntimeError, match="audit interrupted"):
            client.post(path, data=data)
    finally:
        event.remove(sessions, "before_flush", interrupt)
    with sessions() as db:
        assert db.get(Order, row.id).status == "review" and db.get(User, row.user_id).plan.code == "standard"
        assert not db.query(AdminAuditEntry).filter_by(action="order_review").count() and not receipts
    for _ in range(2):
        assert client.post(path, data=data).status_code == 303
    with sessions() as db:
        user = db.get(User, row.user_id)
        assert db.get(Order, row.id).status == "paid" and user.plan.code == "basic"
        assert utcnow() + timedelta(days=89) < user.plan_expires_at <= utcnow() + timedelta(days=90)
        assert len(receipts) == 1 and not receipts[0][1].scheduled


def test_review_keeps_existing_schedule_and_old_review_visible(business, reviewed_order):
    from app.core.models import PlanChange

    client, sessions, receipts = business
    row, path, data = reviewed_order
    with sessions() as db:
        user = db.get(User, row.user_id)
        future = Order(user_id=row.user_id, plan_id=row.plan_id, months=1, amount_vnd=39_000, status="paid",
                       txn_ref="SCHEDULED-OLD-ORDER", paid_at=utcnow(), gateway_txn_no="different")
        future.change = PlanChange(previous_plan_id=user.plan_id, timing="expiry", terms_version="switch-1",
                                   starts_at=user.plan_expires_at)
        db.add(future)
        db.add_all(Order(user_id=row.user_id, plan_id=row.plan_id, months=1, amount_vnd=39_000,
                         status="failed", txn_ref=f"recent-{index}") for index in range(200))
        db.commit()
    assert row.txn_ref in client.get("/admin/orders").text
    assert client.post(path, data=data).status_code == 303
    with sessions() as db:
        assert db.get(Order, row.id).status == "review" and not receipts
        assert billing.scheduled_change(db, row.user_id).order_id == future.id
    client.cookies.clear()
    login(client)
    for url in ("/dashboard", "/files"):
        page = client.get(url).text
        assert row.txn_ref in page and "SCHEDULED-OLD-ORDER" in page
        assert "recent-199" in page and "recent-100" not in page


def test_amount_and_signature_tampering_never_upgrades(business):
    client,sessions,receipts=business
    login(client);client.post("/billing/checkout",data={"plan_code":"basic","months":1})
    row=order(sessions)
    signed_wrong_amount=callback(row,amount=100)
    assert client.get("/billing/vnpay/ipn",params=signed_wrong_amount).json()["RspCode"]=="04"
    params=callback(row);params["vnp_Amount"]="100"
    assert client.get("/billing/vnpay/ipn",params=params).json()["RspCode"]=="97"
    with sessions() as db:
        assert db.get(Order,row.id).status=="pending"
        assert db.query(User).filter_by(email=USER_EMAIL).one().plan.code=="free"
    assert not receipts


def test_failed_callback_keeps_free_plan(business):
    client,sessions,receipts=business
    login(client);client.post("/billing/checkout",data={"plan_code":"basic","months":1})
    row=order(sessions)
    assert client.get("/billing/vnpay/ipn",params=callback(row,code="24")).json()["RspCode"]=="00"
    with sessions() as db:
        assert db.get(Order,row.id).status=="failed"
        assert db.query(User).filter_by(email=USER_EMAIL).one().plan.code=="free"
    assert not receipts


def test_admin_grant_renew_expire_and_sync_native_quota(business):
    client,sessions,_=business
    assert login(client,ADMIN_EMAIL).headers["location"]=="/admin"
    with sessions() as db:
        uid=db.query(User).filter_by(email=USER_EMAIL).one().id
    for _ in range(2):
        response=client.post(f"/admin/users/{uid}/grant",data={"plan_code":"basic","months":1})
        assert response.status_code==303
    with sessions() as db:
        user=db.get(User,uid)
        assert user.plan.quota_gb==100 and user.quota_synced
        assert utcnow()+timedelta(days=59)<user.plan_expires_at<utcnow()+timedelta(days=61)
        user.plan_expires_at=utcnow()-timedelta(seconds=1);db.commit()
        assert billing.run_maintenance(db)==1
        db.expire_all();user=db.get(User,uid)
        assert user.plan.code=="free" and user.plan_expires_at is None and user.quota_synced
    assert client.post(f"/admin/users/{uid}/sync").status_code==303


def test_non_admin_cannot_grant_or_change_prices(business):
    client,sessions,_=business
    login(client)
    with sessions() as db:
        uid=db.query(User).filter_by(email="other.business@gmail.com").one().id
        plan_id=db.query(Plan).filter_by(code="basic").one().id
    assert client.post(f"/admin/users/{uid}/grant",data={"plan_code":"basic","months":12}).status_code==403
    assert client.post(f"/admin/plans/{plan_id}",data={"name":"Cheap","price_vnd":1,"quota_gb":999}).status_code==403
    with sessions() as db:
        assert db.get(User,uid).plan.code=="free"
        assert db.get(Plan,plan_id).price_vnd==39000


def test_admin_lock_blocks_existing_session_and_keeps_account(business):
    client,sessions,_=business
    login(client)
    cookies=dict(client.cookies)
    login(client,ADMIN_EMAIL)
    with sessions() as db:
        uid=db.query(User).filter_by(email=USER_EMAIL).one().id
    assert client.post(f"/admin/users/{uid}/toggle").status_code==303
    other=TestClient(app,follow_redirects=False);other.cookies.update(cookies)
    assert other.get("/dashboard").headers["location"]=="/login"
    assert other.post("/login",data={"email":USER_EMAIL,"password":PASSWORD}).status_code==400
    assert client.post(f"/admin/users/{uid}/toggle").status_code==303
    assert other.post("/login",data={"email":USER_EMAIL,"password":PASSWORD}).headers["location"]=="/dashboard"
    other.close()
    with sessions() as db:
        assert db.get(User,uid).email==USER_EMAIL and db.get(User,uid).is_active


def test_password_change_uses_cloudbox_hash_only(business):
    client,sessions,_=business
    login(client)
    new="New-Native-Password-82731"
    client.post("/account/password",data={"current":"incorrect","new":new,"new2":new})
    with sessions() as db:
        assert verify_password(PASSWORD,db.query(User).filter_by(email=USER_EMAIL).one().password_hash)
    response=client.post("/account/password",data={"current":PASSWORD,"new":new,"new2":new})
    assert response.status_code==303
    with sessions() as db:
        user=db.query(User).filter_by(email=USER_EMAIL).one()
        assert verify_password(new,user.password_hash) and not verify_password(PASSWORD,user.password_hash)
    client.post("/logout")
    assert login(client,password=new).headers["location"]=="/dashboard"
    assert login(client,password=PASSWORD).status_code==400


def test_admin_pages_never_expose_password_hashes(business):
    client,sessions,_=business
    login(client,ADMIN_EMAIL)
    with sessions() as db:
        hashes=[u.password_hash for u in db.query(User)]
    for path in ("/admin","/admin/users","/admin/orders","/admin/plans"):
        response=client.get(path)
        assert response.status_code==200
        assert all(value not in response.text for value in hashes)


def test_activation_failure_rolls_back_paid_order_and_allows_retry(business,monkeypatch):
    from app.features.payments import service as payment
    client,sessions,receipts=business
    login(client);client.post("/billing/checkout",data={"plan_code":"basic","months":1})
    row=order(sessions);params=callback(row)
    actual_activate=payment.activate_plan
    def interrupted_activation(db,user,plan,months,**kwargs):
        actual_activate(db,user,plan,months,commit=False)
        db.flush()  # Prove rollback even after SQL for both order and user reached SQLite.
        raise RuntimeError("injected interruption before commit")
    monkeypatch.setattr(payment,"activate_plan",interrupted_activation)
    with pytest.raises(RuntimeError,match="injected interruption"):
        with sessions() as db:
            payment.process_payment(db,params)
    with sessions() as db:
        saved=db.get(Order,row.id)
        user=db.query(User).filter_by(email=USER_EMAIL).one()
        assert saved.status=="pending" and saved.paid_at is None and saved.gateway_txn_no is None
        assert user.plan.code=="free" and user.plan_expires_at is None
    monkeypatch.setattr(payment,"activate_plan",actual_activate)
    assert client.get("/billing/vnpay/ipn",params=params).json()["RspCode"]=="00"
    with sessions() as db:
        assert db.get(Order,row.id).status=="paid"
        assert db.query(User).filter_by(email=USER_EMAIL).one().plan.code=="basic"
    assert len(receipts)==1


def test_historical_versions_restricted_to_owner_and_exact_node(business):
    import hashlib
    from app.features.storage.native_models import FileNode,identifier
    from app.features.storage.migration_models import FileVersion
    from app.features.storage.native_service import blob_path
    client,sessions,_=business
    login(client)
    content=b"retained historical version bytes"
    key=identifier();path=blob_path(key);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(content)
    with sessions() as db:
        uid=db.query(User).filter_by(email=USER_EMAIL).one().id
        node=FileNode(owner_id=uid,name="document.txt",is_folder=False,size=0)
        other_node=FileNode(owner_id=uid,name="different.txt",is_folder=False,size=0)
        db.add_all([node,other_node]);db.flush()
        version=FileVersion(owner_id=uid,node_id=node.id,source_key="test-only:version:1",
                            name="document.txt",size=len(content),blob_key=key,
                            sha256=hashlib.sha256(content).hexdigest())
        db.add(version);db.commit()
        node_id,other_id,version_id=node.id,other_node.id,version.id
    listed=client.get(f"/api/files/{node_id}/versions")
    assert listed.status_code==200 and listed.json()["items"][0]["id"]==version_id
    assert "blob_key" not in listed.text and key not in listed.text
    download=client.get(f"/api/files/{node_id}/versions/{version_id}/download")
    assert download.status_code==200 and download.content==content
    assert "attachment" in download.headers["content-disposition"]
    assert client.get(f"/api/files/{other_id}/versions/{version_id}/download").status_code==404
    login(client,"other.business@gmail.com")
    assert client.get(f"/api/files/{node_id}/versions").status_code==404
    assert client.get(f"/api/files/{node_id}/versions/{version_id}/download").status_code==404
    client.post("/logout")
    assert client.get(f"/api/files/{node_id}/versions").status_code==401


def test_embedded_login_and_file_mutation_replay_form_body_with_csrf(business):
    import re,json
    client,sessions,_=business
    def token(response):
        hidden=re.search(r'name="csrf_token" value="([^"]+)"',response.text)
        if hidden:return hidden.group(1)
        payload=re.search(r'<script id="cloudbox-data" type="application/json">(.*?)</script>',response.text,re.S)
        return json.loads(payload.group(1))['csrf_token']
    csrf=token(client.get('/login'))
    headers={'Origin':'null','Sec-Fetch-Site':'same-origin'}
    response=client.post('/login',data={'email':USER_EMAIL,'password':PASSWORD,'csrf_token':csrf},headers=headers)
    assert response.status_code==303 and response.headers['location']=='/dashboard'
    csrf=token(client.get('/dashboard'))
    response=client.post('/api/files/folders',json={'name':'Embedded-browser-folder'},headers={**headers,'X-CSRF-Token':csrf})
    assert response.status_code==201


def test_native_business_fixture_blocks_outbound_http(business):
    with pytest.raises(AssertionError,match="outbound HTTP"):
        httpx.get("https://nextcloud.invalid")


def test_device_revocation(business):
    import base64, json
    client, _, _ = business
    other = TestClient(app, follow_redirects=False)
    login(client)
    login(other)
    client.get("/dashboard")
    token = json.loads(base64.b64decode(client.cookies["session"].split(".")[0]))["_csrf"]
    rows = client.get("/account/sessions").json()
    assert len(rows) == 2
    data = {"session_id": next(r["id"] for r in rows if not r["current"])}
    url = "/account/sessions/revoke"
    assert client.post(url, data=data).status_code == 403
    headers = {"x-csrf-token": token}
    assert client.post(url, data=data, headers=headers).status_code == 200
    assert other.get("/dashboard").headers["location"] == "/login"
    login(other)
    assert client.post(url, data={"session_id": 0}, headers=headers).status_code == 200
    assert other.get("/dashboard").headers["location"] == "/login"
    assert client.get("/account/sessions").json()[0]["current"]
    saved = dict(client.cookies)
    client.post("/logout")
    other.cookies.update(saved)
    assert other.get("/dashboard").headers["location"] == "/login"


def test_revocation_on_password_reset_change_and_unlock(business):
    from datetime import timedelta
    from app.core.models import utcnow
    from app.features.authentication import otp
    from app.features.authentication.auth_models import PasswordReset
    client, sessions, _ = business
    other = TestClient(app, follow_redirects=False)
    login(client)
    login(other)
    with sessions() as db:
        uid = db.query(User).filter_by(email=USER_EMAIL).one().id
        db.add(PasswordReset(id=otp.digest("reset:qa-reset"), user_id=uid,
                             expires_at=utcnow()+timedelta(minutes=5)))
        db.commit()
    new = "New-Password-98765"
    result = client.post("/reset-password", data={"token":"qa-reset","password":new,"password2":new})
    assert result.status_code == 200
    assert other.get("/api/files").status_code == 401
    login(client, password=new)
    login(other, password=new)
    assert other.get("/account/sessions").status_code == 200
    client.post("/account/password", data={"current":new,"new":PASSWORD,"new2":PASSWORD})
    assert other.get("/api/files").status_code == 401
    login(client, ADMIN_EMAIL)
    login(other)
    assert other.get("/account/sessions").status_code == 200
    for _ in range(2):
        assert client.post(f"/admin/users/{uid}/toggle").status_code == 303
    assert other.get("/api/files").status_code == 401


def test_cross_account_revoke_and_expiration(business):
    import base64, json
    from app.core.models import WebSession, utcnow
    client, sessions, _ = business
    other = TestClient(app, follow_redirects=False)
    login(client)
    login(other, ADMIN_EMAIL)
    client.get("/dashboard")
    token = json.loads(base64.b64decode(client.cookies["session"].split(".")[0]))["_csrf"]
    target = other.get("/account/sessions").json()[0]["id"]
    assert client.post("/account/sessions/revoke", data={"session_id":target},
                       headers={"x-csrf-token":token}).status_code == 200
    assert other.get("/account/sessions").status_code == 200
    with sessions() as db:
        db.get(WebSession, target).expires_at = utcnow()
        db.commit()
    assert other.get("/admin").headers["location"] == "/login"


@pytest.mark.parametrize("timing", ["now", "expiry", "early"])
def test_switch_consent_schedule_and_activation(business, monkeypatch, timing):
    client, sessions, _ = business
    monkeypatch.setattr(mailer, "send_mail", lambda *args: None)
    login(client)
    with sessions() as db:
        user = db.query(User).filter_by(email=USER_EMAIL).one()
        user.plan_id = db.query(Plan).filter_by(code="basic").one().id
        user.plan_expires_at = utcnow() + timedelta(days=20)
        db.commit()
    fields = {"plan_code": "standard", "months": 1, "timing": "now" if timing == "now" else "expiry"}
    client.post("/billing/checkout", data=fields)
    with sessions() as db:
        assert db.query(Order).count() == 0
    fields["consent"] = "switch-1"
    client.post("/billing/checkout", data=fields)
    client.post("/billing/checkout", data=fields)
    row = order(sessions)
    params = callback(row)
    assert client.get("/billing/vnpay/ipn", params=params).json()["RspCode"] == "00"
    with sessions() as db:
        assert db.query(Order).count() == 1
        user = db.query(User).filter_by(email=USER_EMAIL).one()
        if timing != "now":
            assert user.plan.code == "basic"
        if timing == "expiry":
            user.plan_expires_at = db.get(Order, row.id).change.starts_at = utcnow() - timedelta(seconds=3)
            db.commit()
            billing.run_maintenance(db)
    if timing == "early":
        client.post(f"/billing/activate/{row.id}", data={"consent": "early-1"})
    with sessions() as db:
        user = db.query(User).filter_by(email=USER_EMAIL).one()
        assert user.plan.code == "standard"
        assert utcnow() + timedelta(days=29) < user.plan_expires_at <= utcnow() + timedelta(days=30)


def test_querydr_signature_and_incomplete_ipn(business, monkeypatch):
    import hmac
    client, sessions, receipts = business
    login(client)
    client.post("/billing/checkout", data={"plan_code":"basic","months":1})
    row = order(sessions)
    for status in ("", "01"):
        params = callback(row)
        del params["vnp_SecureHash"]
        params["vnp_TransactionStatus"] = status
        params["vnp_SecureHash"] = vnpay.sign(params, settings.vnpay_hash_secret)
        assert client.get("/billing/vnpay/ipn", params=params).json()["RspCode"] == "99"
    assert order(sessions).status == "pending" and not receipts
    data = dict(vnp_ResponseId="1", vnp_Command="querydr", vnp_ResponseCode="00",
                vnp_Message="ok", vnp_TmnCode="TEST-NATIVE", vnp_TxnRef=row.txn_ref,
                vnp_Amount=str(row.amount_vnd*100), vnp_BankCode="NCB", vnp_PayDate="20261224120000",
                vnp_TransactionNo="123", vnp_TransactionType="01", vnp_TransactionStatus="00",
                vnp_OrderInfo="test", vnp_PromotionCode="", vnp_PromotionAmount="")
    payload = "|".join(data.values()).encode()
    data["vnp_SecureHash"] = hmac.digest(settings.vnpay_hash_secret.encode(), payload, "sha512").hex()
    def reply(url, json, timeout):
        assert json["vnp_TxnRef"] == row.txn_ref and json["vnp_Command"] == "querydr"
        return httpx.Response(200, json=data, request=httpx.Request("POST",url))
    monkeypatch.setattr(httpx, "post", reply)
    assert vnpay.query_transaction(row,"127.0.0.1") == data
    data["vnp_PromotionAmount"] = 0
    data["vnp_SecureHash"] = hmac.digest(
        settings.vnpay_hash_secret.encode(), payload + b"0", "sha512"
    ).hex()
    assert vnpay.query_transaction(row, "127.0.0.1") == data
    for name, invalid in (("vnp_TmnCode", "OTHER"), ("vnp_TransactionStatus", ""), ("vnp_TxnRef", "OTHER")):
        original = data[name]
        data[name] = invalid
        raw = "|".join(str(value) for key, value in data.items() if key != "vnp_SecureHash")
        data["vnp_SecureHash"] = hmac.digest(settings.vnpay_hash_secret.encode(), raw.encode(), "sha512").hex()
        with pytest.raises(ValueError, match="Unconfirmed payment"):
            vnpay.query_transaction(row, "127.0.0.1")
        data[name] = original
    data["vnp_SecureHash"] = hmac.digest(settings.vnpay_hash_secret.encode(), payload + b"0", "sha512").hex()
    data["vnp_Amount"] = "1"
    with pytest.raises(ValueError):
        vnpay.query_transaction(row,"127.0.0.1")
    assert order(sessions).status == "pending" and not receipts


def test_sandbox_querydr_uses_numeric_server_address():
    from fastapi import Request
    from app.features.payments.routes import _query_server_ip

    request = Request({"type": "http", "server": ("192.0.2.17", 8000), "client": ("192.0.2.1", 1234),
                       "headers": [(b"x-forwarded-for", b"203.0.113.9")]})
    assert _query_server_ip(request) == "192.0.2.17"


def test_sandbox_reconcile_uses_server_ip_and_settles_only_once(business, monkeypatch):
    import hmac
    client, sessions, receipts = business
    login(client)
    payment = client.post("/billing/checkout", data={"plan_code": "basic", "months": 1})
    row = order(sessions)
    created = dict(parse_qsl(urlparse(payment.headers["location"]).query))["vnp_CreateDate"]
    path = f"/billing/vnpay/reconcile/{row.id}"
    assert client.post(path).status_code == 403
    login(client, ADMIN_EMAIL)
    requests = []

    def reply(url, json, timeout):
        requests.append(json)
        assert json["vnp_IpAddr"] == "127.0.0.1"  # TestClient has no numeric server address.
        assert json["vnp_TransactionDate"] == created
        request_keys = "RequestId Version Command TmnCode TxnRef TransactionDate CreateDate IpAddr OrderInfo"
        raw = "|".join(json["vnp_" + name] for name in request_keys.split())
        key = settings.vnpay_hash_secret.encode()
        assert hmac.digest(key, raw.encode(), "sha512").hex() == json["vnp_SecureHash"]
        data = dict(vnp_ResponseId="1", vnp_Command="querydr", vnp_ResponseCode="00",
                    vnp_Message="ok", vnp_TmnCode=settings.vnpay_tmn_code, vnp_TxnRef=row.txn_ref,
                    vnp_Amount=row.amount_vnd * 100, vnp_BankCode="NCB", vnp_PayDate=created,
                    vnp_TransactionNo="12345", vnp_TransactionType="01", vnp_TransactionStatus="00",
                    vnp_OrderInfo="test", vnp_PromotionCode="", vnp_PromotionAmount=0)
        raw = "|".join(str(value) for value in data.values())
        data["vnp_SecureHash"] = hmac.digest(key, raw.encode(), "sha512").hex()
        return httpx.Response(200, json=data, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", reply)
    for _ in range(2):
        response = client.post(path, headers={"X-Forwarded-For": "203.0.113.9"})
        assert response.headers["location"] == "/admin/orders"
    assert order(sessions).status == "paid"
    assert client.get("/billing/vnpay/ipn", params=callback(row)).json()["RspCode"] == "02"
    assert len(receipts) == len(requests) == 1


def test_expiry_reminder_is_sent_once(business, monkeypatch):
    _, sessions, _ = business
    sent = []
    monkeypatch.setattr(mailer, "delivery_configured", lambda: True)
    monkeypatch.setattr(mailer, "send_mail", lambda *args: sent.append(args))
    with sessions() as db:
        user = db.query(User).filter_by(email=USER_EMAIL).one()
        user.plan_id = db.query(Plan).filter_by(code="basic").one().id
        user.plan_expires_at = utcnow()+timedelta(days=3)
        db.commit()
        billing.send_billing_notices(db)
        billing.send_billing_notices(db)
        assert len(sent) == 1
