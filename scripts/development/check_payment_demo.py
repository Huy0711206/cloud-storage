"""End-to-end rehearsal checks. Run in an isolated interpreter after building the UI."""
import asyncio
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import httpx


def hidden(page, field):
    assert page.status_code == 200
    return re.search(r'name="' + field + r'" value="([^"]+)"', page.text)[1]


async def exercise(app, base):
    app.state.server = SimpleNamespace(should_exit=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=base,
                                 trust_env=False, headers={"Origin": base}) as client:
        async def dashboard():
            page = await client.get("/dashboard")
            assert page.status_code == 200
            data = json.loads(re.search(r'id="cloudbox-data" type="application/json">(.*?)</script>', page.text)[1])
            assert data["payment_demo"] is True and data["user"]["role"] == "user"
            return data

        async def checkout(plan="basic", months=1, **fields):
            response = await client.post("/billing/checkout", data={"plan_code": plan, "months": months, **fields})
            assert response.status_code == 303
            link = response.headers["location"]
            assert link.startswith(base + "/demo/gateway?")
            assert (await client.get(link + "&vnp_Amount=10")).status_code == 400
            page = await client.get(link)
            return {"csrf_token": hidden(page, "csrf_token"), "reference": hidden(page, "reference")}

        async def settle(fields, result):
            response = await client.post("/demo/result", data={**fields, "outcome": result})
            assert response.status_code == 303
            url = response.headers["location"]
            assert url.startswith("/billing/vnpay/return?")
            assert (await client.get(url)).status_code == 200
            return url

        assert (await client.get("/admin")).status_code == 404
        assert (await client.get("/demo", headers={"Host": "example.invalid"})).status_code == 403
        assert (await client.get("/demo", headers={"Sec-Fetch-Site": "cross-site"})).status_code == 403
        assert (await client.post("/demo/start", data={"csrf_token": "X" * 40})).status_code == 403
        navigation = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}
        token = hidden(await client.get("/demo", headers=navigation), "csrf_token")
        blocked = await client.post("/demo/start", headers=navigation, data={"csrf_token": token})
        assert blocked.status_code == 403
        assert (await client.post("/demo/start", data={"csrf_token": token})).status_code == 303
        assert (await dashboard())["user"]["plan"]["quota_gb"] == 5

        fields = await checkout()
        assert (await client.post("/demo/result", data={**fields, "outcome": "unknown"})).status_code == 400
        assert (await client.post("/demo/result", data={**fields, "csrf_token": "bad", "outcome": "paid"})).status_code == 403
        await settle(fields, "wait")
        data = await dashboard()
        assert data["orders"][0]["status"] == "pending" and data["user"]["plan"]["code"] == "free"
        assert data["orders"][0]["payment_expires_at"]
        assert hidden(await client.get("/demo/pending"), "reference") == fields["reference"]
        await settle(fields, "cancel")
        data = await dashboard()
        assert data["orders"][0]["status"] == "failed" and data["user"]["plan"]["code"] == "free"

        fields = await checkout()
        url = await settle(fields, "paid")
        data = await dashboard()
        assert data["orders"][0]["status"] == "paid" and data["orders"][0]["amount_vnd"] == 39000
        assert data["orders"][0]["payment_expires_at"] is None
        assert data["user"]["plan"]["quota_gb"] == 100
        assert (await client.get(url.replace("/return?", "/ipn?"))).json()["RspCode"] == "02"
        assert (await client.post("/demo/result", data={**fields, "outcome": "paid"})).status_code == 400
        assert (await dashboard())["user"]["plan_expires_at"] == data["user"]["plan_expires_at"]

        fields = await checkout("premium", 12, timing="expiry", consent="switch-1")
        await settle(fields, "paid")
        after = await dashboard()
        order = after["orders"][0]
        assert order["scheduled_at"] == data["user"]["plan_expires_at"] and order["amount_vnd"] == 1990000
        assert after["user"]["plan"]["code"] == "basic"
        response = await client.post(f'/billing/activate/{order["id"]}', data={"consent": "early-1"})
        assert response.status_code == 303
        assert (await dashboard())["user"]["plan"]["quota_gb"] == 2048
        csrf = hidden(await client.get("/demo"), "csrf_token")
        assert (await client.post("/demo/start", data={"csrf_token": csrf})).status_code == 303
        data = await dashboard()
        assert not data["orders"] and data["user"]["plan"]["code"] == "free"
        assert (await client.post("/demo/close", data={"csrf_token": csrf})).status_code == 403
        assert (await client.post("/demo/close", data={"csrf_token": data["csrf_token"]})).status_code == 200
        assert app.state.server.should_exit


def main():
    if not __debug__ or not sys.flags.isolated:
        raise RuntimeError("Use python -I scripts/development/check_payment_demo.py without -O.")
    sys.path.insert(0, str(Path(__file__).parent))
    import payment_demo
    parent = payment_demo.ROOT / "artifacts" / "harness"
    parent.mkdir(parents=True, exist_ok=True)
    os.environ.update(DATABASE_URL="postgresql://example.invalid", SMTP_HOST="example.invalid",
                      VNPAY_HASH_SECRET="not-used", AWS_PROFILE="ignored")
    with tempfile.TemporaryDirectory(dir=parent, prefix="test-demo-") as temp:
        with asyncio.Runner() as runner, patch("socket.socket.connect", side_effect=AssertionError("Outbound socket")):
            app, engine, base = payment_demo.build_demo(Path(temp), 54321)
            try:
                assert "SMTP_HOST" not in os.environ and "AWS_PROFILE" not in os.environ
                assert os.environ["VNPAY_HASH_SECRET"] != "not-used"
                runner.run(exercise(app, base))
            finally:
                engine.dispose()
    assert not Path(temp).exists()
    print("CloudBox demo OK: isolation, checkout, wait, cancel, success, IPN replay, schedule, activation, reset, cleanup")


if __name__ == "__main__":
    main()
