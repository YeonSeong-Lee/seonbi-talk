"""DCR → authorize(PKCE) → token → bearer 검증 전체 플로우 + 실패 케이스.

AC6("서버 재시작 후에도 토큰이 유효")는 동일 JWT_SECRET 으로 완전히 새로운
Starlette 앱/서비스 인스턴스를 만들어 검증(=새 프로세스 시뮬레이션)한다.
"""

from __future__ import annotations

import base64
import hashlib
import secrets

import bcrypt
import pytest
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from seonbi_talk.auth.config import AuthSettings, load_settings
from seonbi_talk.auth.middleware import BearerAuthMiddleware
from seonbi_talk.auth.routes import build_auth_routes

PASSWORD = "correct horse battery staple"
USER_ID = "seonbi"


def _password_hash(password: str = PASSWORD) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


@pytest.fixture
def settings() -> AuthSettings:
    return AuthSettings(
        jwt_secret="test-secret-key-do-not-use-in-prod",
        issuer="https://mcp.example.com",
        user_id=USER_ID,
        password_hash=_password_hash(),
        access_token_ttl_seconds=3600,
        auth_code_ttl_seconds=60,
    )


async def _protected_endpoint(request):
    return PlainTextResponse(f"hello {request.state.auth['sub']}")


def _build_app(settings: AuthSettings) -> Starlette:
    routes = [*build_auth_routes(settings), Route("/mcp/ping", _protected_endpoint)]
    middleware = [
        Middleware(
            BearerAuthMiddleware, settings=settings, protected_path_prefixes=("/mcp",)
        )
    ]
    return Starlette(routes=routes, middleware=middleware)


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:64]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _register_client(client: TestClient) -> dict:
    resp = client.post(
        "/register",
        json={
            "redirect_uris": ["https://claude.ai/api/mcp/callback"],
            "client_name": "claude-ai",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _run_full_flow(client: TestClient, *, password: str = PASSWORD) -> dict:
    registration = _register_client(client)
    client_id = registration["client_id"]
    redirect_uri = registration["redirect_uris"][0]
    verifier, challenge = _pkce_pair()

    authorize_resp = client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": "xyz",
            "scope": "mcp",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
    )
    assert authorize_resp.status_code == 200
    assert "user_id" in authorize_resp.text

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
            "password": password,
        },
        follow_redirects=False,
    )
    if login_resp.status_code != 302:
        return {"login_resp": login_resp}

    location = login_resp.headers["location"]
    assert location.startswith(redirect_uri)
    code = location.split("code=")[1].split("&")[0]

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
    return {
        "token_resp": token_resp,
        "code": code,
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "verifier": verifier,
    }


def test_dcr_register_returns_stateless_client_id(settings: AuthSettings) -> None:
    app = _build_app(settings)
    client = TestClient(app)
    registration = _register_client(client)
    assert registration["token_endpoint_auth_method"] == "none"
    assert registration["redirect_uris"] == ["https://claude.ai/api/mcp/callback"]


def test_full_flow_dcr_authorize_token_bearer(settings: AuthSettings) -> None:
    app = _build_app(settings)
    client = TestClient(app)
    result = _run_full_flow(client)

    token_resp = result["token_resp"]
    assert token_resp.status_code == 200, token_resp.text
    body = token_resp.json()
    assert body["token_type"] == "Bearer"
    access_token = body["access_token"]

    protected_resp = client.get(
        "/mcp/ping", headers={"Authorization": f"Bearer {access_token}"}
    )
    assert protected_resp.status_code == 200
    assert protected_resp.text == f"hello {USER_ID}"


def test_wrong_password_rejected(settings: AuthSettings) -> None:
    app = _build_app(settings)
    client = TestClient(app)
    result = _run_full_flow(client, password="wrong password")
    assert result["login_resp"].status_code == 401


def test_wrong_code_verifier_rejected(settings: AuthSettings) -> None:
    app = _build_app(settings)
    client = TestClient(app)
    registration = _register_client(client)
    client_id = registration["client_id"]
    redirect_uri = registration["redirect_uris"][0]
    _verifier, challenge = _pkce_pair()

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
            "code_verifier": "totally-wrong-verifier",
        },
    )
    assert token_resp.status_code == 400
    assert token_resp.json()["error"] == "invalid_grant"


def test_expired_token_rejected(settings: AuthSettings) -> None:
    from seonbi_talk.auth.jwt_tokens import TokenService

    app = _build_app(settings)
    client = TestClient(app)

    token_service = TokenService(secret=settings.jwt_secret, issuer=settings.issuer)
    expired_token, _ = token_service.issue_access_token(
        client_id="whatever", scope="mcp", subject=USER_ID, ttl_seconds=-10
    )

    resp = client.get("/mcp/ping", headers={"Authorization": f"Bearer {expired_token}"})
    assert resp.status_code == 401
    assert "WWW-Authenticate" in resp.headers


def test_missing_bearer_returns_401_with_www_authenticate(settings: AuthSettings) -> None:
    app = _build_app(settings)
    client = TestClient(app)
    resp = client.get("/mcp/ping")
    assert resp.status_code == 401
    assert resp.headers["WWW-Authenticate"].startswith("Bearer ")


def test_token_survives_new_process_simulation(settings: AuthSettings) -> None:
    """같은 JWT_SECRET 으로 완전히 새 앱/서비스 인스턴스를 만들어도 토큰이 유효해야 한다(AC6)."""
    app_a = _build_app(settings)
    client_a = TestClient(app_a)
    result = _run_full_flow(client_a)
    access_token = result["token_resp"].json()["access_token"]

    # "재시작"을 시뮬레이션: 완전히 새로운 설정 객체 + 새로운 Starlette 앱/미들웨어 인스턴스.
    restarted_settings = AuthSettings(
        jwt_secret=settings.jwt_secret,
        issuer=settings.issuer,
        user_id=settings.user_id,
        password_hash=settings.password_hash,
        access_token_ttl_seconds=settings.access_token_ttl_seconds,
        auth_code_ttl_seconds=settings.auth_code_ttl_seconds,
    )
    app_b = _build_app(restarted_settings)
    client_b = TestClient(app_b)

    resp = client_b.get("/mcp/ping", headers={"Authorization": f"Bearer {access_token}"})
    assert resp.status_code == 200
    assert resp.text == f"hello {USER_ID}"


def test_metadata_endpoints(settings: AuthSettings) -> None:
    app = _build_app(settings)
    client = TestClient(app)

    meta = client.get("/.well-known/oauth-authorization-server")
    assert meta.status_code == 200
    body = meta.json()
    assert body["issuer"] == settings.issuer
    assert body["code_challenge_methods_supported"] == ["S256"]

    resource = client.get("/.well-known/oauth-protected-resource")
    assert resource.status_code == 200
    assert resource.json()["authorization_servers"] == [settings.issuer]


def test_login_rate_limited(settings: AuthSettings) -> None:
    app = _build_app(settings)
    client = TestClient(app)
    registration = _register_client(client)
    client_id = registration["client_id"]
    redirect_uri = registration["redirect_uris"][0]
    _verifier, challenge = _pkce_pair()

    def attempt():
        return client.post(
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
                "password": "wrong",
            },
            follow_redirects=False,
        )

    statuses = [attempt().status_code for _ in range(10)]
    assert 429 in statuses


def test_load_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "s3cr3t" * 6  # 36자 — F4 최소 길이(32) 충족, 플레이스홀더 아님
    monkeypatch.setenv("JWT_SECRET", secret)
    monkeypatch.setenv("OAUTH_USER_ID", USER_ID)
    monkeypatch.setenv("OAUTH_PASSWORD_HASH", _password_hash())
    monkeypatch.setenv("PUBLIC_URL", "https://example.com/")

    loaded = load_settings()
    assert loaded.jwt_secret == secret
    assert loaded.issuer == "https://example.com"  # trailing slash 제거


def test_load_settings_missing_secret_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    from seonbi_talk.auth.config import AuthConfigError

    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(AuthConfigError):
        load_settings()


# ── F1: authorization code 1회용 강제 ──────────────────────────────────────


def test_authorization_code_replay_rejected(settings: AuthSettings) -> None:
    app = _build_app(settings)
    client = TestClient(app)
    result = _run_full_flow(client)
    assert result["token_resp"].status_code == 200, result["token_resp"].text

    replay_resp = client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": result["code"],
            "redirect_uri": result["redirect_uri"],
            "client_id": result["client_id"],
            "code_verifier": result["verifier"],
        },
    )
    assert replay_resp.status_code == 400
    assert replay_resp.json()["error"] == "invalid_grant"


# ── F2: redirect_uri 허용목록 + 동의 화면 ─────────────────────────────────


def test_register_rejects_disallowed_redirect_host(settings: AuthSettings) -> None:
    app = _build_app(settings)
    client = TestClient(app)
    resp = client.post(
        "/register",
        json={"redirect_uris": ["https://evil.example.com/callback"], "client_name": "evil"},
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "invalid_client_metadata"


def test_register_rejects_redirect_uri_with_parser_confusing_characters(
    settings: AuthSettings,
) -> None:
    """백슬래시/공백/제어문자 URI 는 urlparse 와 브라우저(WHATWG)의 authority 해석이
    갈릴 수 있으므로 등록 시점에 거부한다 — Location 헤더 인코딩에 의존하지 않는다."""
    app = _build_app(settings)
    client = TestClient(app)
    for uri in (
        "https://evil.com\\@claude.ai/cb",
        "https://claude.ai/cb\\x",
        "https://claude.ai/cb path",
        "https://claude.ai/cb\tx",
        "https://claude.ai/cb\nx",
    ):
        resp = client.post(
            "/register", json={"redirect_uris": [uri], "client_name": "confusing"}
        )
        assert resp.status_code == 400, uri
        assert resp.json()["error"] == "invalid_client_metadata"


def test_register_allows_localhost_dev_redirect(settings: AuthSettings) -> None:
    app = _build_app(settings)
    client = TestClient(app)
    resp = client.post(
        "/register",
        json={"redirect_uris": ["http://localhost:3000/callback"], "client_name": "dev"},
    )
    assert resp.status_code == 201, resp.text


def test_register_respects_allowed_redirect_hosts_env_override(
    settings: AuthSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ALLOWED_REDIRECT_HOSTS", "my-custom-host.example.com")
    app = _build_app(settings)
    client = TestClient(app)

    default_host_resp = client.post(
        "/register", json={"redirect_uris": ["https://claude.ai/api/mcp/callback"]}
    )
    assert default_host_resp.status_code == 400

    custom_host_resp = client.post(
        "/register", json={"redirect_uris": ["https://my-custom-host.example.com/cb"]}
    )
    assert custom_host_resp.status_code == 201


def test_authorize_get_shows_client_name_and_redirect_uri(settings: AuthSettings) -> None:
    app = _build_app(settings)
    client = TestClient(app)
    registration = _register_client(client)
    client_id = registration["client_id"]
    redirect_uri = registration["redirect_uris"][0]
    _verifier, challenge = _pkce_pair()

    resp = client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": "xyz",
            "scope": "mcp",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
    )
    assert resp.status_code == 200
    assert "claude-ai" in resp.text
    assert redirect_uri in resp.text


# ── F5: 로그인 rate limit 키 교정 (per-IP 버킷 분리 + 전역 보조 상한) ───────


def _attempt_login(
    client: TestClient, *, client_id: str, redirect_uri: str, xff_ip: str, password: str = "wrong"
):
    _verifier, challenge = _pkce_pair()
    return client.post(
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
            "password": password,
        },
        headers={"X-Forwarded-For": xff_ip},
        follow_redirects=False,
    )


def test_forwarded_for_separates_per_ip_login_buckets(settings: AuthSettings) -> None:
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    app = _build_app(settings)
    # app.py 의 run() 이 uvicorn 에 forwarded_allow_ips 를 넘기는 것과 동일한 효과를
    # 내도록, uvicorn 의 ProxyHeadersMiddleware 로 감싸 X-Forwarded-For 를 신뢰한다.
    wrapped = ProxyHeadersMiddleware(app, trusted_hosts="*")
    client = TestClient(wrapped)
    registration = _register_client(client)
    client_id = registration["client_id"]
    redirect_uri = registration["redirect_uris"][0]

    statuses_ip1 = [
        _attempt_login(
            client, client_id=client_id, redirect_uri=redirect_uri, xff_ip="1.1.1.1"
        ).status_code
        for _ in range(6)
    ]
    assert statuses_ip1[:5] == [401] * 5
    assert statuses_ip1[5] == 429

    # 다른 XFF IP 는 별개의 per-IP 버킷을 가져야 한다 (교정 전에는 Caddy IP 로만
    # 뭉뚱그려져 이미 차단된 상태였을 것).
    statuses_ip2 = [
        _attempt_login(
            client, client_id=client_id, redirect_uri=redirect_uri, xff_ip="2.2.2.2"
        ).status_code
        for _ in range(5)
    ]
    assert statuses_ip2 == [401] * 5


def test_global_login_rate_limit_caps_attempts_across_rotated_ips(
    settings: AuthSettings,
) -> None:
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    app = _build_app(settings)
    wrapped = ProxyHeadersMiddleware(app, trusted_hosts="*")
    client = TestClient(wrapped)
    registration = _register_client(client)
    client_id = registration["client_id"]
    redirect_uri = registration["redirect_uris"][0]

    # 매번 새로운 XFF IP 를 써서 per-IP 상한(5)은 절대 걸리지 않게 하되, 계정
    # 기준 전역 상한(20)은 총 시도 횟수로 누적되어 21번째에 걸려야 한다.
    statuses = [
        _attempt_login(
            client,
            client_id=client_id,
            redirect_uri=redirect_uri,
            xff_ip=f"10.0.{i}.{i}",
        ).status_code
        for i in range(21)
    ]
    assert statuses[:20] == [401] * 20
    assert statuses[20] == 429
