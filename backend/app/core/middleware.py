"""모든 응답에 붙는 보안 헤더와 요청 ID."""

import re
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.errors import internal_error_response

_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{8,64}$")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    # API는 HTML을 내보내지 않으므로 아무 리소스도 허용하지 않는다.
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    # 개인 사진·정보가 담긴 응답이 브라우저·프록시 캐시에 남지 않게 한다.
    "Cache-Control": "no-store",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        incoming = request.headers.get("x-request-id", "")
        # 외부에서 온 ID는 형식이 맞을 때만 사용 (로그 위조·주입 방지)
        request.state.request_id = (
            incoming if _REQUEST_ID_PATTERN.match(incoming) else uuid.uuid4().hex
        )
        try:
            response = await call_next(request)
        except Exception:
            # 여기서 잡아야 500 응답에도 보안 헤더가 붙는다.
            # (Starlette는 처리 안 된 예외를 이 미들웨어 바깥에서 처리하기 때문)
            response = internal_error_response(request)
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        response.headers["X-Request-ID"] = request.state.request_id
        return response
