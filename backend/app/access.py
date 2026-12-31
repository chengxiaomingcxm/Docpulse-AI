"""Per-account SQLite stores. Only a local desktop session may omit credentials."""
import base64
import binascii
import re
import secrets
from contextlib import ExitStack, contextmanager

from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool
from starlette.requests import Request
from starlette.responses import Response

from pathlib import Path
from app.models import Document
from app.config import PUBLIC_DEMO, STORAGE_DIR, settings, account_root
from app.database import Base, SessionLocal, engine
from app.seed import seed_builtin_templates


@contextmanager
def account_engines(users):
    stores = {}
    with ExitStack() as stack:
        for name, token in users.items():
            if not re.fullmatch(r"[a-z0-9_-]{1,64}", name) or len(token) < 24 or not token.isascii():
                raise ValueError("DOCPULSE_USERS requires lowercase account IDs and 24+ character ASCII tokens")
            path = STORAGE_DIR / f"account_{name}.db"
            root = STORAGE_DIR / f"account_{name}"
            for kind in ("uploads", "pages"):
                (root / kind).mkdir(exist_ok=True, parents=True)
            store = create_engine(f"sqlite:///{path.as_posix()}", connect_args={"check_same_thread": False})
            stack.callback(store.dispose)
            Base.metadata.create_all(store)
            with SessionLocal(bind=store) as db:
                seed_builtin_templates(db)
                # Resume interrupted moves by checking both locations on startup.
                for doc in db.query(Document).yield_per(100):
                    old = Path(doc.file_path)
                    if old.parent.resolve() != (STORAGE_DIR / "uploads").resolve() or old.stem != doc.id:
                        continue
                    target = root / "uploads" / old.name
                    for source, dest in ((old, target), (STORAGE_DIR / "pages" / doc.id, root / "pages" / doc.id)):
                        if source.exists():
                            if dest.exists():
                                raise RuntimeError(f"Conflicting files for {doc.id}")
                            source.rename(dest)
                    doc.file_path = str(target)
                db.commit()
            stores[name] = store
        yield stores


def authenticated_user(header: str) -> str | None:
    scheme, _, encoded = header.partition(" ")
    if scheme.lower() != "basic":
        return None
    try:
        name, _, token = base64.b64decode(encoded, validate=True).decode("ascii").partition(":")
    except (ValueError, binascii.Error):
        return None
    expected = settings.docpulse_users.get(name)
    if expected and secrets.compare_digest(token, expected):
        return name
    return None


class DemoSessions:
    """Single-process Railway demo. Never expose the desktop or account databases."""

    def __init__(self):
        self.sessions = {}

    async def serve(self, app, request, receive, send):
        import time
        from tempfile import TemporaryDirectory
        from starlette.datastructures import MutableHeaders

        now = time.monotonic()
        for key, record in list(self.sessions.items()):
            if not record["active"] and now - record["last"] > 3600:
                self.sessions.pop(key)
                if record["engine"] is not None:
                    record["engine"].dispose()
                    record["folder"].cleanup()

        cookie = "__Host-docpulse"
        key = request.cookies.get(cookie)
        probe = not key and request.url.path == "/api/health"
        if probe:
            key = ("health-probe",)
        elif key and key not in self.sessions and request.url.path not in {
            "/", "/index.html", "/api/documents/session/start",
        }:
            from starlette.responses import JSONResponse
            return await JSONResponse(
                {"detail": "演示会话已过期，请刷新页面。临时数据已失效。"}, 409,
                headers={"Cache-Control": "no-store"},
            )(request.scope, receive, send)
        fresh = key not in self.sessions
        if fresh:
            if len(self.sessions) >= 512:
                return await Response("Demo busy", 503)(request.scope, receive, send)
            if not probe:
                key = secrets.token_urlsafe(32)
            self.sessions[key] = dict(active=0, last=now, engine=None)
        record = self.sessions[key]

        async def respond(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "private, no-store"
                if fresh and not probe:
                    headers.append("Set-Cookie", f"{cookie}={key}; Path=/; Secure; HttpOnly; SameSite=Lax")
            await send(message)

        root = None
        if request.url.path.startswith(("/api/", "/static/pages/")):
            if record["engine"] is None:
                folder = TemporaryDirectory(prefix="docpulse-")
                root = Path(folder.name)
                for kind in ("uploads", "pages"):
                    (root / kind).mkdir()
                db_engine = create_engine(f"sqlite:///{(root / 'demo.db').as_posix()}",
                                          poolclass=NullPool, connect_args={"check_same_thread": False})
                Base.metadata.create_all(db_engine)
                with SessionLocal(bind=db_engine) as db:
                    seed_builtin_templates(db)
                record.update(engine=db_engine, folder=folder)
            root = Path(record["folder"].name)
            request.state.db_engine = record["engine"]
        record["active"] += 1
        token = account_root.set(root)
        try:
            await app(request.scope, receive, respond)
        finally:
            account_root.reset(token)
            record["active"] -= 1
            record["last"] = time.monotonic()


def _same_origin_candidates(request: Request) -> set[str]:
    """返回当前请求的同源 Origin 候选集合，兼容反向代理（Railway / Nginx / Cloudflare）后的 HTTPS 终止。"""
    candidates = {str(request.base_url).rstrip("/")}
    fwd_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    scheme = fwd_proto if fwd_proto in {"http", "https"} else request.url.scheme
    fwd_host = request.headers.get("x-forwarded-host", "").split(",")[0].strip()
    host = fwd_host or request.headers.get("host", "").strip() or request.url.netloc
    if scheme and host:
        candidates.add(f"{scheme}://{host}".rstrip("/"))
    return candidates


class AccountAccess:
    def __init__(self, app):
        self.app = app
        self.demo = DemoSessions()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope)
        if PUBLIC_DEMO:
            if request.method not in {"GET", "HEAD", "OPTIONS"}:
                origin = request.headers.get("origin")
                configured_origins = {
                    o.strip().rstrip("/")
                    for o in settings.docpulse_public_demo_origin.split(",")
                    if o.strip()
                }
                allowed_demo_origins = _same_origin_candidates(request) | configured_origins
                if origin and origin.rstrip("/") not in allowed_demo_origins:
                    return await Response(status_code=403)(scope, receive, send)
            if not (request.url.path in {"/", "/index.html"} or request.url.path.startswith(("/api/", "/static/pages/"))):
                return await self.app(scope, receive, send)
            return await self.demo.serve(self.app, request, receive, send)
        if settings.docpulse_users:
            name = authenticated_user(request.headers.get("authorization", ""))
            store = request.app.state.account_engines.get(name)
            if store is None:
                return await Response(status_code=401, headers={
                    "WWW-Authenticate": 'Basic realm="DocPulse"', "Cache-Control": "no-store"
                })(scope, receive, send)
            request.state.db_engine = store
        else:
            local = request.client and request.client.host in {"127.0.0.1", "::1"}
            testing = settings.app_env == "test" and request.client and request.client.host == "testclient"
            if settings.app_env == "production" or not (local or testing):
                return await Response("Configure DOCPULSE_USERS for network access.", 403)(scope, receive, send)
            request.state.db_engine = engine

        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            allowed = _same_origin_candidates(request)
            if not settings.docpulse_users and settings.app_env == "development":
                allowed.update({"http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000"})
            if origin and origin.rstrip("/") not in allowed:
                return await Response(status_code=403)(scope, receive, send)
        token = account_root.set(STORAGE_DIR / f"account_{name}" if settings.docpulse_users else None)
        try:
            await self.app(scope, receive, send)
        finally:
            account_root.reset(token)
