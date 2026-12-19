import hmac
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic.alias_generators import to_camel
from sqlalchemy.exc import IntegrityError, TimeoutError as PoolTimeout
from starlette.datastructures import Headers, MutableHeaders
from starlette.websockets import WebSocketClose
from starlette.exceptions import HTTPException

from app.models import User
from app.settings import settings

BODY_METHODS = {"POST", "PATCH", "PUT", "DELETE"}
MAX_BODY = 16 * 1024


class ApiError(Exception):
    def __init__(self, status: int, message: str, field: str | None = None, headers: dict[str, str] | None = None,
                 code: str | None = None, extra: dict | None = None):
        self.status, self.message, self.field, self.headers, self.code = status, message, field, headers, code
        self.extra = extra or {}  # more keys of the JSON body (cart_other_shop: shop, out_of_stock: lines)


# The foreign keys to users.id. Unnamed in the models, so Postgres named them <table>_<column>_fkey.
USER_FKS = frozenset(fk.constraint.name or f"{t.name}_{fk.parent.name}_fkey" for t in User.metadata.tables.values()
                     for fk in t.foreign_keys if fk.column.table is User.__table__)


def user_gone(e: IntegrityError) -> bool:
    """A foreign key to users.id failed: the account was deleted after this request had authenticated. By the
    constraint's name (asyncpg's error carries it), not the message text, which follows the server's lc_messages."""
    return getattr(e.orig.__cause__, "constraint_name", None) in USER_FKS


def _err(status: int, message: str, field: str | None = None, headers: dict[str, str] | None = None,
         code: str | None = None, extra: dict | None = None) -> JSONResponse:
    # code: a machine-readable reason where the client must tell errors of one status apart (assistant_*)
    body = {**(extra or {}), "message": message, "field": field, "code": code}
    return JSONResponse(body, status_code=status, headers=headers)


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api(_: Request, e: ApiError):
        return _err(e.status, e.message, e.field, e.headers, e.code, e.extra)

    @app.exception_handler(HTTPException)
    async def _http(_: Request, e: HTTPException):
        return _err(e.status_code, "Not found" if e.status_code == 404 else str(e.detail))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, e: RequestValidationError):
        first = e.errors()[0]
        loc = [p for p in first["loc"] if isinstance(p, str) and p not in ("body", "query", "path")]  # no JSON offsets
        field = to_camel(str(loc[-1])) if loc else None
        return _err(422, first["msg"].removeprefix("Value error, "), field)

    @app.exception_handler(IntegrityError)
    async def _integrity(_: Request, e: IntegrityError):
        if user_gone(e):  # an insert of a request that authenticated before the account deletion committed
            return _err(401, "Sign in again")
        raise e  # any other: a 500 from _crash, logged

    @app.exception_handler(PoolTimeout)
    async def _pool_busy(_: Request, __: PoolTimeout):  # every pooled connection stayed taken for pool_timeout
        return _err(503, "The service is busy, try again", headers={"Retry-After": "5"})

    @app.exception_handler(Exception)
    async def _crash(_: Request, __: Exception):
        # Sent by ServerErrorMiddleware, outside _Boundaries: set its headers here. The error is still logged.
        return _err(500, "Internal server error",
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    app.add_middleware(_Boundaries)


def _allowed_origins() -> set[str]:
    if settings.allowed_origins.strip():
        return {o.strip().rstrip("/").lower() for o in settings.allowed_origins.split(",") if o.strip()}
    u = urlsplit(settings.app_url)
    return {f"{u.scheme}://{u.netloc}".lower()}  # browsers send Origin in lower case


class _Boundaries:
    """Pure ASGI middleware (BaseHTTPMiddleware would wrap errors from `receive` in an ExceptionGroup):
    no-store/nosniff on every response, proxy secret, Origin check, JSON-only bodies, 16 KB body cap.

    The body is counted chunk by chunk as the app pulls it from `receive`, so a streamed body without
    Content-Length is cut off at the limit instead of being read into memory.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            # /ws is the one path that comes straight from the browser, not through the proxy: no secret, so the
            # page's Origin must be ours. Anything else is closed before accept (uvicorn answers the handshake 403).
            if scope["path"] != "/ws" or Headers(scope=scope).get("origin") not in _allowed_origins():
                return await WebSocketClose(code=1008)(scope, receive, send)
            return await self.app(scope, receive, send)
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                h = MutableHeaders(scope=message)
                h["cache-control"] = "no-store"
                h["x-content-type-options"] = "nosniff"
            await send(message)

        h = Headers(scope=scope)
        if settings.proxy_secret:  # first: without the secret nothing else is looked at
            if hmac.compare_digest(h.get("x-proxy-secret", "").encode(), settings.proxy_secret.encode()):
                scope.setdefault("state", {})["via_proxy"] = True  # limits.client_ip trusts X-Client-IP
            elif not (scope["method"] == "GET" and scope["path"] == "/api/health"):
                return await _err(403, "Forbidden")(scope, receive, send_with_headers)
        try:
            length = int(h.get("content-length") or 0)
        except ValueError:
            length = -1
        if length < 0:  # uvicorn/h11 already rejects these; this guards other servers and test transports
            return await _err(400, "Invalid Content-Length")(scope, receive, send_with_headers)
        if scope["method"] in BODY_METHODS:
            origin = h.get("origin")
            if origin is not None and origin not in _allowed_origins():  # no Origin = not a browser, no CSRF
                return await _err(403, "Forbidden origin")(scope, receive, send_with_headers)
            has_body = length > 0 or "transfer-encoding" in h
            if has_body and not h.get("content-type", "").startswith("application/json"):
                return await _err(415, "Content-Type must be application/json")(scope, receive, send_with_headers)
        if length > MAX_BODY:
            return await _err(413, "Request is too large")(scope, receive, send_with_headers)

        received = 0

        async def capped_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > MAX_BODY:  # FastAPI re-raises HTTPException from body reading; _http renders it
                    raise HTTPException(413, "Request is too large")
            return message

        await self.app(scope, capped_receive, send_with_headers)
