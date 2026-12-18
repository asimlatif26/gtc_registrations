from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Rendered as {"error": {"code", "message", "fields"}} (API.md)."""

    def __init__(self, code: str, message: str, status: int = 400, fields: dict | None = None):
        super().__init__(message)
        self.code, self.message, self.status, self.fields = code, message, status, fields or {}


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status, content={"error": {"code": exc.code, "message": exc.message, "fields": exc.fields}}
    )


async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Pydantic errors in the same shape: fields keyed by dotted path (body prefix dropped)."""
    fields = {}
    for err in exc.errors():
        loc = [str(p) for p in err["loc"] if p != "body"]
        fields[".".join(loc) or "body"] = err["msg"].removeprefix("Value error, ")
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "VALIDATION", "message": "Please check the highlighted fields.", "fields": fields}},
    )
