"""에러 응답 형식을 통일하고, 내부 정보(스택트레이스·SQL·입력값)를 밖으로 내보내지 않는다.

응답 형식: {"error": {"code": "...", "message": "...", "request_id": "..."}}
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("haru.errors")

HTTP_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    429: "TOO_MANY_REQUESTS",
}


class AppError(Exception):
    """의도한 에러. code/message는 사용자에게 그대로 보여도 되는 값만 넣는다."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,
        **extra,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers
        self.extra = extra


def _body(request: Request, code: str, message: str, **extra) -> dict:
    request_id = getattr(request.state, "request_id", None)
    err = {"code": code, "message": message, "request_id": request_id}
    err.update(extra)
    return {"error": err}


def internal_error_response(request: Request) -> JSONResponse:
    """예상 못 한 예외: 자세한 내용은 서버 로그에만 남기고, 응답에는 request_id만 준다."""
    request_id = getattr(request.state, "request_id", None)
    logger.exception("unhandled error request_id=%s", request_id)
    body = _body(request, "INTERNAL_ERROR", "서버 오류가 발생했습니다.")
    return JSONResponse(body, status_code=500)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        return JSONResponse(
            _body(request, exc.code, exc.message, **exc.extra),
            status_code=exc.status_code,
            headers=exc.headers,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException):
        code = HTTP_CODES.get(exc.status_code, "HTTP_ERROR")
        message = exc.detail if isinstance(exc.detail, str) else code
        return JSONResponse(_body(request, code, message), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        # pydantic 기본 응답은 사용자가 보낸 값(input)을 그대로 되돌려준다 → 위치와 이유만 남긴다.
        fields = [
            {"loc": [str(p) for p in e.get("loc", ())], "reason": e.get("type", "invalid")}
            for e in exc.errors()
        ]
        return JSONResponse(
            _body(request, "VALIDATION_ERROR", "입력값을 확인해 주세요.", fields=fields),
            status_code=422,
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        # 보통은 SecurityHeadersMiddleware가 먼저 잡는다. 이 핸들러는 마지막 안전망.
        return internal_error_response(request)
