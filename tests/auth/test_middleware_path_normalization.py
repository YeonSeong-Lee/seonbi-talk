"""F7: BearerAuthMiddleware 경로 정규화 — 프리픽스 매칭 우회 방지(심층방어).

//mcp, /./mcp/foo 같은 변형이 원시 문자열 startswith("/mcp") 매칭을 우회해
보호 대상에서 빠지지 않는지 검증한다.
"""

from __future__ import annotations

import bcrypt
import pytest
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from seonbi_talk.auth.config import AuthSettings
from seonbi_talk.auth.middleware import BearerAuthMiddleware, _normalize_path


@pytest.fixture
def settings() -> AuthSettings:
    return AuthSettings(
        jwt_secret="test-secret-key-do-not-use-in-prod",
        issuer="https://mcp.example.com",
        user_id="seonbi",
        password_hash=bcrypt.hashpw(b"pw", bcrypt.gensalt()).decode("utf-8"),
    )


async def _ok(request):
    return PlainTextResponse("ok")


@pytest.mark.parametrize(
    ("raw_path", "expected"),
    [
        ("/mcp", "/mcp"),
        ("/mcp/foo", "/mcp/foo"),
        ("//mcp", "/mcp"),
        ("///mcp", "/mcp"),
        ("//mcp/ping", "/mcp/ping"),
        ("/./mcp/foo", "/mcp/foo"),
        ("/MCP/Foo", "/mcp/foo"),
    ],
)
def test_normalize_path(raw_path: str, expected: str) -> None:
    assert _normalize_path(raw_path) == expected


def test_double_slash_prefix_bypass_blocked(settings: AuthSettings) -> None:
    """정규화 전이었다면 startswith("/mcp") 를 피해 인증 없이 통과했을 경로."""
    routes = [
        Route("/mcp/ping", _ok),
        Route("//mcp/ping", _ok),
    ]
    middleware = [
        Middleware(BearerAuthMiddleware, settings=settings, protected_path_prefixes=("/mcp",))
    ]
    app = Starlette(routes=routes, middleware=middleware)
    client = TestClient(app)

    # 주의: client.get("//mcp/ping") 처럼 base_url 에 대한 상대 참조로 전달하면
    # httpx 가 RFC 3986 "network-path reference" 규칙에 따라 "//" 를 authority
    # 치환으로 해석해버려 실제로는 host="mcp", path="/ping" 요청이 되어버린다
    # (원하는 시나리오가 아님). 완전한 절대 URL로 넘겨야 raw path 의 "//" 가
    # 그대로 보존되어, 실제 서버가 받는 원시 요청 경로를 재현할 수 있다.
    resp = client.get("http://testserver//mcp/ping")
    assert resp.status_code == 401
    assert "WWW-Authenticate" in resp.headers


def test_dot_segment_prefix_still_protected(settings: AuthSettings) -> None:
    routes = [Route("/mcp/foo", _ok)]
    middleware = [
        Middleware(BearerAuthMiddleware, settings=settings, protected_path_prefixes=("/mcp",))
    ]
    app = Starlette(routes=routes, middleware=middleware)
    client = TestClient(app)

    resp = client.get("/./mcp/foo")
    assert resp.status_code == 401


def test_normal_path_still_works_with_valid_token(settings: AuthSettings) -> None:
    from seonbi_talk.auth.jwt_tokens import TokenService

    routes = [Route("/mcp/ping", _ok)]
    middleware = [
        Middleware(BearerAuthMiddleware, settings=settings, protected_path_prefixes=("/mcp",))
    ]
    app = Starlette(routes=routes, middleware=middleware)
    client = TestClient(app)

    token_service = TokenService(secret=settings.jwt_secret, issuer=settings.issuer)
    token, _ = token_service.issue_access_token(
        client_id="c", scope="mcp", subject=settings.user_id, ttl_seconds=60
    )
    resp = client.get("/mcp/ping", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
