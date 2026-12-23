import json
import re
from unittest.mock import MagicMock
import pytest
from test_otp import env, EMAIL, PASSWORD
from app.core.config import settings
from app.core.models import User
from app.core.security import hash_password, verify_password
from app.features.authentication.auth_models import GoogleIdentity
from app.features.authentication import google_login
from app.shared import frontend, mailer


@pytest.fixture
def google(env, monkeypatch):
    client, sessions, *_ = env
    monkeypatch.setattr(settings, "google_client_id", "test.apps.googleusercontent.com")
    monkeypatch.setattr(frontend, "assets", lambda: {"js":"/test.js","css":[]})
    def login(password="", invalid=False):
        page = client.get("/login").text
        data = json.loads(re.search(r'id="cloudbox-data"[^>]*>(.*?)</script>',page).group(1))
        claims = dict(nonce="wrong" if invalid else data["google_nonce"], sub="one",
                      email_verified=True,email=EMAIL,name="CloudBox Test")
        monkeypatch.setattr(google_login, "verify_google", lambda token, audience: claims)
        return client.post("/auth/google",data={"credential":"mock","password":password},
                           headers={"X-CSRF-Token":data["csrf_token"]})
    return client, sessions, login


def test_google_create_and_return(google):
    client, sessions, login = google
    assert client.post("/auth/google",data={"credential":"mock"}).status_code == 403
    assert login(invalid=True).status_code == 401
    assert login().status_code == 200
    client.post("/logout")
    assert login().status_code == 200
    with sessions() as db:
        user = db.query(User).one()
        assert user.id == db.query(GoogleIdentity).one().user_id
        assert not verify_password("!google",user.password_hash)
        assert user.is_verified and user.role == "user" and user.plan_id
        user.is_active = False
        db.commit()
    client.post("/logout")
    assert login().status_code == 403


def test_link_requires_password(google):
    _, sessions, login = google
    with sessions() as db:
        db.add(User(email=EMAIL,full_name="Existing",password_hash=hash_password(PASSWORD),
                    role="user",is_verified=True,plan_id=1))
        db.commit()
    assert login().status_code == 409
    assert login("wrong").status_code == 409
    with sessions() as db:
        assert not db.query(GoogleIdentity).count()
    assert login(PASSWORD).status_code == 200
    with sessions() as db:
        assert verify_password(PASSWORD,db.query(User).one().password_hash)


def test_sender(monkeypatch):
    for key,value in dict(smtp_host="smtp.example.test",smtp_user=EMAIL,smtp_port=465,
                          mail_from="Old Name <"+EMAIL+">").items():
        monkeypatch.setattr(settings,key,value)
    server = MagicMock()
    send = server.return_value.__enter__.return_value.send_message
    send.return_value = {}
    monkeypatch.setattr(mailer.smtplib,"SMTP_SSL",server)
    mailer.send_verification_code(EMAIL,"Example","000000")
    assert str(send.call_args.args[0]["From"]) == "CloudBox <"+EMAIL+">"


def test_invalid_google_credential_is_rejected(google, monkeypatch):
    from google.auth.transport.requests import Request as GoogleRequest
    from types import SimpleNamespace

    client, sessions, _ = google
    page = client.get("/login").text
    data = json.loads(re.search(r'id="cloudbox-data"[^>]*>(.*?)</script>', page).group(1))
    # Keep the actual Google verifier, replace only its outbound certificate request.
    monkeypatch.setattr(GoogleRequest, "__call__", lambda *a, **kw: SimpleNamespace(status=200, data=b"{}"))
    result = client.post("/auth/google", data={"credential":"not-an-id-token"},
                         headers={"X-CSRF-Token":data["csrf_token"]})
    assert result.status_code == 401
    with sessions() as db:
        assert db.query(User).count() == 0
        assert db.query(GoogleIdentity).count() == 0


def test_otp_then_google_uses_same_account(google, env):
    from test_otp import register
    client, sessions, login = google
    sent = env[2]
    register(client)
    assert client.post("/verify", data={"code": sent[-1][1]}).headers["location"] == "/dashboard"
    client.post("/logout")
    assert login().status_code == 409
    assert login(PASSWORD).status_code == 200
    with sessions() as db:
        user = db.query(User).one()
        assert db.query(GoogleIdentity).one().user_id == user.id
        assert verify_password(PASSWORD, user.password_hash)
