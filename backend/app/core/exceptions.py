import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

logger = logging.getLogger(__name__)


def _format_loc(loc) -> str:
    if not loc:
        return ""
    parts = [str(p) for p in loc if str(p) not in ("body", "query", "path")]
    if not parts:
        return ""
    return " > ".join(p.replace("_", " ").title() for p in parts)


def _format_validation_errors(errors: list[dict]) -> tuple[str, list[dict]]:
    readable: list[str] = []
    structured: list[dict] = []
    for err in errors:
        field = _format_loc(err.get("loc", []))
        raw_msg = str(err.get("msg", "Invalid value"))
        clean_msg = raw_msg.removeprefix("Value error, ").strip()
        readable.append(f"{field}: {clean_msg}" if field else clean_msg)
        structured.append({"field": field or "input", "message": clean_msg})
    detail = "; ".join(readable) if readable else "Invalid input. Please check the form fields."
    return detail, structured


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, exc: RequestValidationError):
        detail, structured = _format_validation_errors(exc.errors())
        return JSONResponse(
            status_code=422,
            content={"detail": detail, "errors": structured},
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(_: Request, exc: IntegrityError):
        raw = str(getattr(exc, "orig", exc)).lower()
        if "unique" in raw or "duplicate" in raw:
            detail = "A record with this code, email, or unique value already exists."
        elif "foreign key" in raw:
            detail = "Referenced record does not exist or is still linked to other data."
        else:
            detail = "Data conflict: duplicate unique value or invalid foreign key reference."
        return JSONResponse(status_code=409, content={"detail": detail})

    @app.exception_handler(SQLAlchemyError)
    async def sqlalchemy_error_handler(request: Request, exc: SQLAlchemyError):
        logger.exception("Database error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "A database error occurred. Please try again later."},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled server error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "An unexpected server error occurred. Please try again later."},
        )
