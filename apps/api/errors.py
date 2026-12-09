from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class DomainError(Exception):
    """An expected error, like 'not found' or 'unauthorized', with an HTTP status."""

    def __init__(self, status_code: int, code: str, message: str, extra: dict | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        # Optional extra keys inside detail (the finalise gate uses this for "failures")
        self.extra = extra or {}


def register_error_handlers(app: FastAPI) -> None:
    """Make every DomainError come out as JSON: {"detail": {"code": ..., "message": ...}}."""

    @app.exception_handler(DomainError)
    async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
        detail = {"code": exc.code, "message": exc.message, **exc.extra}
        return JSONResponse(status_code=exc.status_code, content={"detail": detail})