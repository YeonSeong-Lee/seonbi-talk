"""MCP 엔드포인트 보호용 Bearer 토큰 검증 미들웨어.

독립 모듈 — server.py 는 이 워커가 수정하지 않는다. 통합은 다음과 같이
Starlette 앱 생성 시 middleware 리스트에 추가하면 된다:

    from starlette.middleware import Middleware
    from seonbi_talk.auth.config import load_settings
    from seonbi_talk.auth.middleware import BearerAuthMiddleware

    app = Starlette(
        routes=[...],
        middleware=[
            Middleware(
                BearerAuthMiddleware,
                settings=load_settings(),
                protected_path_prefixes=("/mcp",),  # MCP 엔드포인트 경로에 맞게 조정
            )
        ],
    )
"""

from __future__ import annotations

import posixpath
from collections.abc import Iterable

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from seonbi_talk.auth.config import AuthSettings
from seonbi_talk.auth.jwt_tokens import TokenError, TokenService


def _normalize_path(path: str) -> str:
    """F7: 프리픽스 매칭 전에 경로를 정규화한다 (심층방어).

    `//mcp`, `/./mcp/foo` 같은 변형이 원시 문자열 `startswith` 매칭을 우회해
    보호 프리픽스를 빠져나가지 않도록, POSIX 규칙으로 `.`/`..` 세그먼트를
    해소하고 중복 슬래시를 접은 뒤 소문자로 비교한다.
    """
    candidate = path if path.startswith("/") else f"/{path}"
    normalized = posixpath.normpath(candidate)
    # posixpath.normpath 는 POSIX 관례상 선행 "//" 를 의도적으로 보존하므로
    # (정확히 2개일 때만) 별도로 한 번 더 접어준다.
    while normalized.startswith("//"):
        normalized = normalized[1:]
    return normalized.lower()


def _unauthorized(*, realm: str, error: str, description: str) -> Response:
    return JSONResponse(
        {"error": error, "error_description": description},
        status_code=401,
        headers={
            "WWW-Authenticate": (
                f'Bearer realm="{realm}", error="{error}", error_description="{description}"'
            )
        },
    )


class BearerAuthMiddleware(BaseHTTPMiddleware):
    """`protected_path_prefixes` 로 시작하는 경로만 Bearer 토큰을 요구한다."""

    def __init__(
        self,
        app,
        *,
        settings: AuthSettings,
        protected_path_prefixes: Iterable[str],
    ) -> None:
        super().__init__(app)
        self._token_service = TokenService(secret=settings.jwt_secret, issuer=settings.issuer)
        self._realm = settings.issuer
        self._protected_prefixes = tuple(p.lower() for p in protected_path_prefixes)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        normalized_path = _normalize_path(request.url.path)
        if not any(normalized_path.startswith(p) for p in self._protected_prefixes):
            return await call_next(request)

        auth_header = request.headers.get("authorization", "")
        if not auth_header.startswith("Bearer "):
            return _unauthorized(
                realm=self._realm,
                error="invalid_request",
                description="Authorization: Bearer <token> header is required.",
            )

        token = auth_header[len("Bearer ") :].strip()
        try:
            payload = self._token_service.decode_access_token(token)
        except TokenError:
            return _unauthorized(
                realm=self._realm, error="invalid_token", description="invalid or expired token"
            )

        request.state.auth = payload
        return await call_next(request)
