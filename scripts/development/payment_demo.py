"""Local, isolated rehearsal of CloudBox billing. No route here ships in the portal image."""
import argparse
import logging
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "apps" / "portal" / "backend"
DIST = BACKEND.parent / "frontend" / "dist"
HOST = "127.0.0.1"


def build_demo(folder: Path, port: int):
    if "app" in sys.modules or list(folder.iterdir()):
        raise RuntimeError("Run the demo in a new process and an empty temporary directory.")
    # Never load .env, developer credentials, proxy settings or a shared DB.
    for key in list(os.environ):
        if key.upper() not in {"SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "USERPROFILE", "TMP", "TEMP"}:
            del os.environ[key]
    base = f"http://{HOST}:{port}"
    os.environ.update(
        BASE_URL=base, SECRET_KEY=secrets.token_hex(32),
        DATABASE_URL="sqlite:///" + (folder / "demo.sqlite").as_posix(),
        STORAGE_BACKEND="local", STORAGE_ROOT=str(folder / "files"),
        VNPAY_TMN_CODE="DEMOONLY", VNPAY_HASH_SECRET=secrets.token_hex(32),
        VNPAY_PAY_URL=base + "/demo/gateway", CLOUDBOX_QUOTA_POLICY="off",
        AWS_EC2_METADATA_DISABLED="true",
    )
    sys.path.insert(0, str(BACKEND))
    import httpx
    from fastapi import Depends, Form, HTTPException, Request
    from fastapi.responses import PlainTextResponse, RedirectResponse
    from fastapi.staticfiles import StaticFiles
    from fastapi.templating import Jinja2Templates
    from starlette.middleware.sessions import SessionMiddleware
    from starlette.routing import Mount
    from app.main import app
    from app.core import bootstrap
    from app.core.database import Base, engine, get_db, SessionLocal
    from app.core.config import settings
    from app.core.models import Order, Plan, User, utcnow
    from app.features.payments import vnpay
    from app.shared import frontend, mailer
    from app.shared.csrf import ensure_token, token_matches
    from app.shared.http import current_user, require_user, vnd, quota
    from app.shared.sessions import start_session

    if engine.url.get_backend_name() != "sqlite" or Path(engine.url.database) != folder / "demo.sqlite":
        raise RuntimeError("The rehearsal must use its own database.")
    frontend.STATIC_DIR = DIST
    assets = frontend.assets()
    if not assets or not all((DIST / url.removeprefix("/static/ui/")).is_file()
                             for url in [assets["js"], *assets["css"]]):
        raise RuntimeError("Chạy pnpm --dir apps/portal/frontend build trước khi trình diễn.")
    app.router.routes.insert(0, Mount("/static/ui", app=StaticFiles(directory=DIST)))
    for middleware in app.user_middleware:
        if middleware.cls is SessionMiddleware:
            middleware.kwargs["session_cookie"] = f"cloudbox_demo_{port}"
    original_payload = frontend.payload

    def demo_payload(*args, **kwargs):
        return {**original_payload(*args, **kwargs), "payment_demo": True}

    frontend.payload = demo_payload
    mailer.send_mail = mailer.send_receipt = lambda *args, **kwargs: None
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("portal.services").setLevel(logging.ERROR)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        bootstrap.seed(db)
    templates = Jinja2Templates(directory=str(Path(__file__).parent))
    templates.env.filters.update(vnd=vnd, quota=quota)
    allowed = {"/dashboard", "/api/plan-benefits", "/billing/checkout",
               "/billing/vnpay/return", "/billing/vnpay/ipn", "/demo"}

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        path = request.url.path
        if not request.client or request.client.host != HOST or request.headers.get("host") != f"{HOST}:{port}":
            return PlainTextResponse("Local host only", status_code=403)
        # Opening the launcher in an existing browser may be a cross-site top-level
        # navigation. Allow only the read-only entry page, never embedding or POST.
        welcome = (request.method == "GET" and path == "/demo"
                   and request.headers.get("sec-fetch-mode") == "navigate"
                   and request.headers.get("sec-fetch-dest") == "document")
        if not welcome and (request.headers.get("sec-fetch-site") in ("same-site", "cross-site")
                            or request.headers.get("origin", base) not in (base, "null")):
            return PlainTextResponse("Open the local demo directly", status_code=403)
        if path == "/" and request.method == "GET":
            return RedirectResponse("/dashboard", status_code=303)
        if path not in allowed and not path.startswith(("/demo/", "/static/ui/", "/billing/activate/")):
            return PlainTextResponse("Bản trình diễn chỉ mở các chức năng gói và thanh toán.", status_code=404)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; form-action 'self'; frame-ancestors 'self'; base-uri 'none'; object-src 'none'"
        )
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    def page(request, mode, **values):
        return templates.TemplateResponse(request, "payment_demo.html",
                                          dict(mode=mode, csrf=ensure_token(request), **values))

    def guard(request: Request, csrf_token: str = Form(...)):
        if not token_matches(request, csrf_token):
            raise HTTPException(403, "Hãy mở lại bản trình diễn.")

    @app.get("/demo")
    def home(request: Request, user=Depends(current_user)):
        return page(request, "workspace" if user else "welcome")

    @app.post("/demo/start", dependencies=[Depends(guard)])
    def start(request: Request, db=Depends(get_db)):
        user = User(email=f"demo-{secrets.token_hex(4)}@example.invalid", full_name="Khách trải nghiệm",
                    password_hash=secrets.token_hex(32), is_verified=True,
                    plan=db.query(Plan).filter_by(code="free").one())
        db.add(user)
        db.flush()
        start_session(db, request, user)
        return RedirectResponse("/demo", status_code=303)

    @app.get("/demo/gateway")
    def gateway(request: Request, user=Depends(require_user), db=Depends(get_db)):
        params = dict(request.query_params)
        if (len(params) != len(request.query_params.multi_items())
                or not vnpay.verify_response(params)
                or params.get("vnp_Command") != "pay"
                or params.get("vnp_TmnCode") != settings.vnpay_tmn_code
                or params.get("vnp_ReturnUrl") != base + "/billing/vnpay/return"):
            raise HTTPException(400, "Liên kết mẫu không hợp lệ.")
        order = db.query(Order).filter_by(user_id=user.id, status="pending", txn_ref=params.get("vnp_TxnRef")).first()
        if not order or params.get("vnp_Amount") != str(order.amount_vnd * 100):
            raise HTTPException(400, "Hãy kiểm tra lại đơn mẫu.")
        return page(request, "gateway", order=order)

    @app.get("/demo/pending")
    def pending(request: Request, user=Depends(require_user), db=Depends(get_db)):
        order = db.query(Order).filter_by(user_id=user.id, status="pending").order_by(Order.id.desc()).first()
        return page(request, "gateway" if order else "empty", order=order)

    @app.post("/demo/result", dependencies=[Depends(guard)])
    async def result(request: Request, reference: str = Form(...), outcome: str = Form(...),
                     user=Depends(require_user), db=Depends(get_db)):
        order = db.query(Order).filter_by(user_id=user.id, txn_ref=reference, status="pending").first()
        if not order or outcome not in {"paid", "cancel", "wait"}:
            raise HTTPException(400, "Đơn mẫu không còn chờ xác nhận.")
        if (utcnow() - order.created_at).total_seconds() >= 60 * vnpay.LINK_MINUTES:
            raise HTTPException(400, "Đã hết hạn mô phỏng. Hãy tạo một đơn khác.")
        params = {
            "vnp_TmnCode": settings.vnpay_tmn_code, "vnp_TxnRef": order.txn_ref,
            "vnp_Amount": str(order.amount_vnd * 100), "vnp_TransactionNo": str(100000 + order.id),
            "vnp_ResponseCode": "24" if outcome == "cancel" else "00",
            "vnp_TransactionStatus": "02" if outcome == "cancel" else "00",
        }
        params["vnp_SecureHash"] = vnpay.sign(params, settings.vnpay_hash_secret)
        if outcome != "wait":
            # The real IPN handler is the only path that can settle a demo order.
            # Call it inside this process, without a proxy, customer cookie or network socket.
            db.close()
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=base,
                                         trust_env=False) as client:
                response = await client.get("/billing/vnpay/ipn", params=params)
                if response.status_code != 200 or response.json().get("RspCode") != "00":
                    raise HTTPException(409, "Hãy kiểm tra lịch sử đơn mẫu.")
        return RedirectResponse("/billing/vnpay/return?" + urlencode(params), status_code=303)

    @app.post("/demo/close", dependencies=[Depends(guard)])
    def close(request: Request):
        request.session.clear()
        app.state.server.should_exit = True
        return page(request, "closed")

    return app, engine, base


def main():
    import uvicorn
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    parent = ROOT / "artifacts" / "harness"
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="billing-demo-", dir=parent) as temp, socket.socket() as sock:
        sock.bind((HOST, 0))
        sock.listen()
        app, engine, base = build_demo(Path(temp), sock.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(app, host=HOST, lifespan="off", proxy_headers=False,
                                               access_log=False, log_level="warning", loop="asyncio"))
        app.state.server = server
        print(f"CloudBox | DEMO | {base}/demo", flush=True)
        print("Ctrl+C de dong va xoa du lieu mau.", flush=True)
        try:
            if not args.no_browser:
                import webbrowser
                webbrowser.open(base + "/demo")
            server.run(sockets=[sock])
        except KeyboardInterrupt:
            pass
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
