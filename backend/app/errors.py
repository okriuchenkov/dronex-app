from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic.alias_generators import to_camel
from starlette.exceptions import HTTPException

BODY_METHODS = {"POST", "PATCH", "PUT", "DELETE"}


class ApiError(Exception):
    def __init__(self, status: int, message: str, field: str | None = None, headers: dict[str, str] | None = None):
        self.status, self.message, self.field, self.headers = status, message, field, headers


def _err(status: int, message: str, field: str | None = None, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"message": message, "field": field}, status_code=status, headers=headers)


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api(_: Request, e: ApiError):
        return _err(e.status, e.message, e.field, e.headers)

    @app.exception_handler(HTTPException)
    async def _http(_: Request, e: HTTPException):
        return _err(e.status_code, "Not found" if e.status_code == 404 else str(e.detail))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, e: RequestValidationError):
        first = e.errors()[0]
        loc = [p for p in first["loc"] if isinstance(p, str) and p not in ("body", "query", "path")]  # no JSON offsets
        field = to_camel(str(loc[-1])) if loc else None
        return _err(422, first["msg"].removeprefix("Value error, "), field)

    @app.middleware("http")
    async def _json_only(request: Request, call_next):
        h = request.headers
        has_body = int(h.get("content-length", 0) or 0) > 0 or "transfer-encoding" in h
        if request.method in BODY_METHODS and has_body and not h.get("content-type", "").startswith("application/json"):
            return _err(415, "Content-Type must be application/json")
        return await call_next(request)
