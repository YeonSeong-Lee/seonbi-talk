"""app.create_app() — OAuth + MCP 통합 앱 검증.

server.py 는 수정하지 않고, seonbi_talk.app 이 build_auth_routes +
BearerAuthMiddleware 를 FastMCP streamable_http_app() 위에 올바르게 얹는지
확인한다: 미인증 401, 정상 발급 토큰으로 MCP initialize 핸드셰이크 성공,
AUTH_MODE=none 폴백 동작.
"""

from __future__ import annotations

import base64
import hashlib
import secrets

import bcrypt
import pytest
from starlette.testclient import TestClient

USER_ID = "seonbi"
PASSWORD = "correct horse battery staple"


@pytest.fixture(autouse=True)
def _reset_mcp_session_manager():
    """FastMCP 는 세션 매니저를 `mcp_app` 싱글턴에 lazy 캐싱하고 `.run()` 은 인스턴스당
    한 번만 허용한다. 프로덕션에서는 프로세스당 create_app() 이 정확히 한 번만
    호출되므로 문제가 없지만, 테스트에서 여러 앱 인스턴스를 만들면 충돌한다 —
    테스트 격리를 위해 매 테스트마다 리셋한다."""
    from seonbi_talk.server import mcp_app

    mcp_app._session_manager = None
    yield
    mcp_app._session_manager = None


@pytest.fixture
def app_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET", "asgi-test-secret-at-least-32-bytes-long!!")
    monkeypatch.setenv("OAUTH_USER_ID", USER_ID)
    monkeypatch.setenv(
        "OAUTH_PASSWORD_HASH",
        bcrypt.hashpw(PASSWORD.encode("utf-8"), bcrypt.gensalt()).decode("utf-8"),
    )
    monkeypatch.setenv("PUBLIC_URL", "https://mcp.example.com")


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:64]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _issue_access_token(client: TestClient) -> str:
    registration = client.post(
        "/register",
        json={"redirect_uris": ["https://claude.ai/api/mcp/callback"]},
    ).json()
    client_id = registration["client_id"]
    redirect_uri = registration["redirect_uris"][0]
    verifier, challenge = _pkce_pair()

    login_resp = client.post(
        "/authorize",
        data={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": "xyz",
            "scope": "mcp",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "user_id": USER_ID,
            "password": PASSWORD,
        },
        follow_redirects=False,
    )
    assert login_resp.status_code == 302
    code = login_resp.headers["location"].split("code=")[1].split("&")[0]

    token_resp = client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "code_verifier": verifier,
        },
    )
    assert token_resp.status_code == 200, token_resp.text
    return token_resp.json()["access_token"]


def test_mcp_endpoint_requires_bearer(app_env) -> None:
    from seonbi_talk.app import create_app

    client = TestClient(create_app())
    resp = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
        headers={"Accept": "application/json, text/event-stream"},
    )
    assert resp.status_code == 401
    assert "WWW-Authenticate" in resp.headers


def test_mcp_endpoint_accepts_valid_token_and_handshakes(app_env) -> None:
    from seonbi_talk.app import create_app

    with TestClient(create_app()) as client:
        access_token = _issue_access_token(client)

        resp = client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "0"},
                },
            },
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json, text/event-stream",
                # FastMCP 는 loopback host 바인딩 시 DNS-rebinding 방지로 Host 헤더를
                # 127.0.0.1/localhost 로만 허용한다 (deploy/Caddyfile 의 `header_up
                # Host localhost:8000` 재작성과 동일한 이유로 테스트에서도 맞춰준다).
                "Host": "localhost:8000",
            },
        )
        assert resp.status_code == 200, resp.text
        assert "seonbi-talk" in resp.text


def test_oauth_routes_reachable_without_bearer(app_env) -> None:
    from seonbi_talk.app import create_app

    client = TestClient(create_app())
    resp = client.get("/.well-known/oauth-authorization-server")
    assert resp.status_code == 200


def test_auth_mode_none_exposes_mcp_without_bearer(caplog: pytest.LogCaptureFixture) -> None:
    """AUTH_MODE=none 이면 OAuth 라우트 없이 MCP 가 무인증으로 열린다 (경고 로그 필수)."""
    from seonbi_talk.app import create_app

    with caplog.at_level("WARNING", logger="seonbi_talk.app"):
        app = create_app(auth_mode="none")
    assert any("AUTH_MODE=none" in record.message for record in caplog.records)

    with TestClient(app) as client:
        resp = client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "0"},
                },
            },
            headers={
                "Accept": "application/json, text/event-stream",
                "Host": "localhost:8000",
            },
        )
        assert resp.status_code == 200, resp.text

        # OAuth 라우트는 이 모드에서 아예 등록되지 않는다.
        assert client.get("/register").status_code == 404


def test_unknown_auth_mode_rejected() -> None:
    from seonbi_talk.app import create_app

    with pytest.raises(ValueError, match="AUTH_MODE"):
        create_app(auth_mode="bogus")
