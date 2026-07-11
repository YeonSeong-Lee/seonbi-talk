"""FastMCP 가 올라가는 ASGI(Starlette) 앱에 마운트 가능한 OAuth 라우트 모음.

통합 방법(서버 진입점 통합 지점 — server.py 는 이 워커가 직접 수정하지
않는다):

    from starlette.applications import Starlette
    from seonbi_talk.auth.config import load_settings
    from seonbi_talk.auth.routes import build_auth_routes
    from seonbi_talk.auth.middleware import BearerAuthMiddleware

    settings = load_settings()
    app = Starlette(
        routes=[*build_auth_routes(settings), *mcp_routes],
        middleware=[
            Middleware(BearerAuthMiddleware, settings=settings,
                       protected_path_prefixes=("/mcp",)),
        ],
    )

엔드포인트:
- POST /register                             — DCR (RFC 7591)
- GET  /authorize                             — 로그인 폼 렌더
- POST /authorize                             — 로그인 처리 → redirect_uri 로 code 리다이렉트
- POST /token                                 — code(+PKCE) 또는 검증 → access_token
- GET  /.well-known/oauth-authorization-server — OAuth 서버 메타데이터
- GET  /.well-known/oauth-protected-resource   — MCP 보호 리소스 메타데이터
"""

from __future__ import annotations

from html import escape

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from seonbi_talk.auth.client_registration import ClientRegistrationError, ClientRegistry
from seonbi_talk.auth.config import (
    LOGIN_GLOBAL_RATE_LIMIT_MAX_ATTEMPTS,
    LOGIN_GLOBAL_RATE_LIMIT_WINDOW_SECONDS,
    LOGIN_RATE_LIMIT_MAX_ATTEMPTS,
    LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    AuthSettings,
)
from seonbi_talk.auth.credentials import verify_credentials
from seonbi_talk.auth.jwt_tokens import TokenError, TokenService, UsedCodeStore
from seonbi_talk.auth.pkce import SUPPORTED_CODE_CHALLENGE_METHOD, verify_pkce_s256
from seonbi_talk.auth.rate_limit import RateLimiter

_LOGIN_FORM_TEMPLATE = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><title>선비톡 로그인</title></head>
<body>
<h1>선비톡 로그인</h1>
<p>
<strong>{client_name}</strong> 이(가) 로그인 후 다음 주소로 인가 코드를 전달받습니다:<br>
<code>{redirect_uri}</code>
</p>
<p>요청한 애플리케이션과 리디렉션 주소가 맞는지 확인한 뒤 로그인하세요.</p>
<form method="post" action="/authorize">
<input type="hidden" name="response_type" value="{response_type}">
<input type="hidden" name="client_id" value="{client_id}">
<input type="hidden" name="redirect_uri" value="{redirect_uri}">
<input type="hidden" name="state" value="{state}">
<input type="hidden" name="scope" value="{scope}">
<input type="hidden" name="code_challenge" value="{code_challenge}">
<input type="hidden" name="code_challenge_method" value="{code_challenge_method}">
<label>ID <input type="text" name="user_id" required></label><br>
<label>Password <input type="password" name="password" required></label><br>
<button type="submit">로그인</button>
</form>
</body></html>"""


def _client_ip(request: Request) -> str:
    """F5: 실제 클라이언트 IP. app.py 의 `run()` 이 uvicorn 에 forwarded_allow_ips 를
    설정해 두면(Caddy 만 신뢰 가능한 발신지), `request.client.host` 는 이미
    Caddy 가 붙인 X-Forwarded-For 값으로 치환되어 있다 — 이 함수 자체는 헤더를
    직접 다루지 않는다."""
    return request.client.host if request.client else "unknown"


def build_auth_routes(settings: AuthSettings) -> list[Route]:
    """settings 로부터 독립된 서비스 인스턴스들을 구성해 라우트 목록을 만든다."""
    token_service = TokenService(secret=settings.jwt_secret, issuer=settings.issuer)
    client_registry = ClientRegistry(secret=settings.jwt_secret, issuer=settings.issuer)
    login_rate_limiter = RateLimiter(
        max_attempts=LOGIN_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    )
    # F5: 헤더 회전으로 per-IP 버킷을 우회하는 brute-force 를 막는 대상 계정 기준
    # 전역 보조 상한(예: 시간당 20회) — per-IP 상한과 항상 함께 적용된다.
    global_login_rate_limiter = RateLimiter(
        max_attempts=LOGIN_GLOBAL_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=LOGIN_GLOBAL_RATE_LIMIT_WINDOW_SECONDS,
    )
    # F1: authorization code 1회용 강제 — jti 재사용(replay) 차단.
    used_code_store = UsedCodeStore()

    async def register(request: Request) -> Response:
        try:
            metadata = await request.json()
        except Exception:
            return JSONResponse(
                {
                    "error": "invalid_client_metadata",
                    "error_description": "본문이 유효한 JSON이 아닙니다.",
                },
                status_code=400,
            )
        try:
            result = client_registry.register(metadata)
        except ClientRegistrationError as exc:
            return JSONResponse(
                {"error": "invalid_client_metadata", "error_description": str(exc)},
                status_code=400,
            )
        return JSONResponse(result, status_code=201)

    async def authorize_get(request: Request) -> Response:
        q = request.query_params
        response_type = q.get("response_type", "")
        client_id = q.get("client_id", "")
        redirect_uri = q.get("redirect_uri", "")
        code_challenge_method = q.get("code_challenge_method", "")

        if response_type != "code":
            return JSONResponse(
                {"error": "unsupported_response_type"}, status_code=400
            )
        if code_challenge_method and code_challenge_method != SUPPORTED_CODE_CHALLENGE_METHOD:
            return JSONResponse(
                {
                    "error": "invalid_request",
                    "error_description": "code_challenge_method 는 S256 만 지원합니다.",
                },
                status_code=400,
            )
        try:
            client_registry.validate_redirect_uri(client_id, redirect_uri)
            client_metadata = client_registry.resolve(client_id)
        except ClientRegistrationError as exc:
            return JSONResponse(
                {"error": "invalid_request", "error_description": str(exc)}, status_code=400
            )

        # F2: 동의 화면 — 로그인 전에 인가 대상(client_name)과 redirect_uri 를
        # 사용자에게 가시적으로 노출해 피싱성 인가 요청을 알아챌 수 있게 한다.
        client_name = str(client_metadata.get("client_name") or client_id)

        html = _LOGIN_FORM_TEMPLATE.format(
            client_name=escape(client_name),
            response_type=escape(response_type),
            client_id=escape(client_id),
            redirect_uri=escape(redirect_uri),
            state=escape(q.get("state", "")),
            scope=escape(q.get("scope", "")),
            code_challenge=escape(q.get("code_challenge", "")),
            code_challenge_method=escape(code_challenge_method or SUPPORTED_CODE_CHALLENGE_METHOD),
        )
        return HTMLResponse(html)

    async def authorize_post(request: Request) -> Response:
        form = await request.form()
        client_id = str(form.get("client_id", ""))
        redirect_uri = str(form.get("redirect_uri", ""))
        state = str(form.get("state", ""))
        scope = str(form.get("scope", ""))
        code_challenge = str(form.get("code_challenge", ""))
        code_challenge_method = str(form.get("code_challenge_method", ""))
        user_id = str(form.get("user_id", ""))
        password = str(form.get("password", ""))

        if not login_rate_limiter.check(_client_ip(request)):
            return JSONResponse(
                {
                    "error": "temporarily_unavailable",
                    "error_description": "로그인 시도 횟수를 초과했습니다.",
                },
                status_code=429,
            )
        # F5: X-Forwarded-For 헤더를 바꿔가며 per-IP 상한을 우회하는 brute-force 를
        # 막기 위해, 대상 계정(user_id) 기준 전역 상한도 함께 검사한다.
        if not global_login_rate_limiter.check(user_id or "unknown"):
            return JSONResponse(
                {
                    "error": "temporarily_unavailable",
                    "error_description": "이 계정에 대한 로그인 시도 횟수를 초과했습니다.",
                },
                status_code=429,
            )

        try:
            client_registry.validate_redirect_uri(client_id, redirect_uri)
        except ClientRegistrationError as exc:
            return JSONResponse(
                {"error": "invalid_request", "error_description": str(exc)}, status_code=400
            )

        if code_challenge_method != SUPPORTED_CODE_CHALLENGE_METHOD or not code_challenge:
            return JSONResponse(
                {
                    "error": "invalid_request",
                    "error_description": "code_challenge_method 는 S256 만 지원합니다.",
                },
                status_code=400,
            )

        if not verify_credentials(
            user_id=user_id,
            password=password,
            expected_user_id=settings.user_id,
            expected_password_hash=settings.password_hash,
        ):
            return JSONResponse(
                {
                    "error": "access_denied",
                    "error_description": "ID 또는 비밀번호가 올바르지 않습니다.",
                },
                status_code=401,
            )

        code = token_service.issue_auth_code(
            client_id=client_id,
            redirect_uri=redirect_uri,
            code_challenge=code_challenge,
            scope=scope,
            subject=settings.user_id,
            ttl_seconds=settings.auth_code_ttl_seconds,
        )
        separator = "&" if "?" in redirect_uri else "?"
        location = f"{redirect_uri}{separator}code={code}"
        if state:
            location += f"&state={state}"
        return RedirectResponse(location, status_code=302)

    async def token(request: Request) -> Response:
        form = await request.form()
        grant_type = str(form.get("grant_type", ""))
        if grant_type != "authorization_code":
            return JSONResponse({"error": "unsupported_grant_type"}, status_code=400)

        code = str(form.get("code", ""))
        redirect_uri = str(form.get("redirect_uri", ""))
        client_id = str(form.get("client_id", ""))
        code_verifier = str(form.get("code_verifier", ""))

        try:
            payload = token_service.decode_auth_code(code)
        except TokenError as exc:
            return JSONResponse(
                {"error": "invalid_grant", "error_description": str(exc)}, status_code=400
            )

        if payload.get("client_id") != client_id or payload.get("redirect_uri") != redirect_uri:
            return JSONResponse(
                {
                    "error": "invalid_grant",
                    "error_description": "client_id 또는 redirect_uri 가 일치하지 않습니다.",
                },
                status_code=400,
            )

        if not verify_pkce_s256(code_verifier, str(payload.get("code_challenge", ""))):
            return JSONResponse(
                {
                    "error": "invalid_grant",
                    "error_description": "code_verifier 가 code_challenge 와 일치하지 않습니다.",
                },
                status_code=400,
            )

        # F1: authorization code 1회용 강제 — 같은 code(jti)의 재사용(replay)을 거부한다.
        jti = payload.get("jti")
        if not jti or not used_code_store.use_once(str(jti), expires_at=float(payload["exp"])):
            return JSONResponse(
                {
                    "error": "invalid_grant",
                    "error_description": "authorization code 가 이미 사용되었습니다.",
                },
                status_code=400,
            )

        access_token, expires_at = token_service.issue_access_token(
            client_id=client_id,
            scope=str(payload.get("scope", "")),
            subject=str(payload.get("sub", settings.user_id)),
            ttl_seconds=settings.access_token_ttl_seconds,
        )
        return JSONResponse(
            {
                "access_token": access_token,
                "token_type": "Bearer",
                "expires_in": settings.access_token_ttl_seconds,
                "scope": payload.get("scope", ""),
            }
        )

    async def authorization_server_metadata(request: Request) -> Response:
        issuer = settings.issuer
        return JSONResponse(
            {
                "issuer": issuer,
                "authorization_endpoint": f"{issuer}/authorize",
                "token_endpoint": f"{issuer}/token",
                "registration_endpoint": f"{issuer}/register",
                "response_types_supported": ["code"],
                "grant_types_supported": ["authorization_code"],
                "code_challenge_methods_supported": [SUPPORTED_CODE_CHALLENGE_METHOD],
                "token_endpoint_auth_methods_supported": ["none"],
            }
        )

    async def protected_resource_metadata(request: Request) -> Response:
        issuer = settings.issuer
        return JSONResponse(
            {
                "resource": issuer,
                "authorization_servers": [issuer],
            }
        )

    return [
        Route("/register", register, methods=["POST"]),
        Route("/authorize", authorize_get, methods=["GET"]),
        Route("/authorize", authorize_post, methods=["POST"]),
        Route("/token", token, methods=["POST"]),
        Route(
            "/.well-known/oauth-authorization-server",
            authorization_server_metadata,
            methods=["GET"],
        ),
        Route(
            "/.well-known/oauth-protected-resource",
            protected_resource_metadata,
            methods=["GET"],
        ),
    ]
