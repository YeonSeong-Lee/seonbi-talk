"""OAuth 2.0 (Authorization Code + PKCE + DCR) — 무상태 JWT 인증 패키지.

server.py(FastMCP/Starlette ASGI 앱) 통합 지점은 `routes.build_auth_routes`
와 `middleware.BearerAuthMiddleware` 의 모듈 docstring을 참고.
"""

from __future__ import annotations

from seonbi_talk.auth.config import AuthConfigError, AuthSettings, load_settings
from seonbi_talk.auth.middleware import BearerAuthMiddleware
from seonbi_talk.auth.routes import build_auth_routes

__all__ = [
    "AuthConfigError",
    "AuthSettings",
    "load_settings",
    "BearerAuthMiddleware",
    "build_auth_routes",
]
