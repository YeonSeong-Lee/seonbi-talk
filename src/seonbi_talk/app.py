"""프로덕션 ASGI 진입점 — OAuth 인증을 포함한 HTTP 배포용.

`server.py` 는 import 로만 사용하고 수정하지 않는다(worker-core 가 그 파일을
따로 작업 중). `server.py` 의 `run_stdio()`/`run_http()` 는 인증 없는 순수 MCP
앱이라 로컬 개발/직접 호출용으로만 쓰고, 실제 공개 배포(Docker/compose)는 이
모듈이 만드는 앱을 사용한다.

구성:
- `/register`, `/authorize`, `/token`, `/.well-known/*`  — OAuth(무상태 JWT, DCR)
- `{mcp_app.settings.streamable_http_path}`(기본 `/mcp`) — FastMCP 세션 매니저,
  기본적으로 `BearerAuthMiddleware` 로 보호되어 미인증 요청은 401 +
  WWW-Authenticate

env:
- `AUTH_MODE` — `oauth`(기본) | `none`. `none` 은 OAuth 라우트/미들웨어를 모두
  걷어내 MCP 엔드포인트를 무인증으로 노출한다(connector-facts.md 상 no-auth
  커넥터도 공식 지원되므로 초기 배포/로컬 테스트용 폴백으로 유효하다). 반드시
  기동 로그에 경고를 남긴다.
- `SEONBI_TALK_HOST`(기본 `0.0.0.0`), `SEONBI_TALK_PORT`(기본 `8000`) — 이
  모듈이 직접 uvicorn 을 구동하므로, `server.py`(FastMCP 생성 시 하드코딩된
  `127.0.0.1`)와 무관하게 바인딩 주소를 자유롭게 정할 수 있다. 이 덕분에
  compose.yaml 에서 일반 브리지 네트워크(서비스명으로 통신)를 쓸 수 있고,
  더 이상 `network_mode: "service:app"` 사이드카 우회가 필요 없다 — 단,
  FastMCP 의 DNS-rebinding 방지는 여전히 요청의 Host 헤더가
  `127.0.0.1`/`localhost` 패턴이어야 통과하므로(bind 주소와 무관), 프록시
  단에서 Host 헤더를 재작성해야 한다(deploy/Caddyfile 참고).

실행: `python -m seonbi_talk.app` (Dockerfile CMD 가 사용).
"""

from __future__ import annotations

import logging
import os
from urllib.parse import urlparse

import uvicorn
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.routing import Mount

from seonbi_talk.auth.config import AuthConfigError, load_settings
from seonbi_talk.auth.middleware import BearerAuthMiddleware
from seonbi_talk.auth.routes import build_auth_routes
from seonbi_talk.logging_config import MetadataLoggingMiddleware, configure_metadata_logging
from seonbi_talk.server import mcp_app

DEFAULT_HOST = "0.0.0.0"  # noqa: S104 -- 컨테이너 내부에서 리버스 프록시가 접근해야 함
DEFAULT_PORT = 8000
_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1"})

logger = logging.getLogger("seonbi_talk.app")


def _is_local_url(url: str) -> bool:
    return (urlparse(url).hostname or "").lower() in _LOCAL_HOSTS


def _guard_public_auth_none(mode: str) -> None:
    """F8: 공개 배포(PUBLIC_URL 이 localhost/127.0.0.1 이 아님)에서 AUTH_MODE=none 이면
    기동을 거부한다. I_UNDERSTAND_NO_AUTH=1 로만 명시적으로 override 할 수 있다."""
    if mode != "none":
        return
    public_url = os.environ.get("PUBLIC_URL", "http://localhost:8000")
    if _is_local_url(public_url):
        return
    if os.environ.get("I_UNDERSTAND_NO_AUTH") != "1":
        raise AuthConfigError(
            f"PUBLIC_URL({public_url!r})이 공개 주소인데 AUTH_MODE=none 입니다. "
            "MCP 엔드포인트가 인증 없이 인터넷에 노출되므로 기동을 거부합니다. "
            "정말 의도한 것이라면 I_UNDERSTAND_NO_AUTH=1 을 설정하세요."
        )
    logger.warning(
        "I_UNDERSTAND_NO_AUTH=1 로 공개 주소(%s)에서 AUTH_MODE=none 이 강제 허용되었습니다 "
        "— MCP 엔드포인트가 인증 없이 인터넷에 노출됩니다.",
        public_url,
    )


def create_app(*, auth_mode: str | None = None) -> Starlette:
    """MCP 앱을 만들고, `auth_mode` 에 따라 OAuth 보호를 얹거나 무인증으로 둔다."""
    mode = (auth_mode or os.environ.get("AUTH_MODE", "oauth")).strip().lower()

    # F6: 요청 메타데이터 전용 access 로거를 프로세스(앱 생성) 시점에 구성한다.
    configure_metadata_logging()

    if mode not in ("none", "oauth"):
        raise ValueError(f"알 수 없는 AUTH_MODE: {mode!r} (oauth|none 중 선택)")

    _guard_public_auth_none(mode)

    mcp_asgi_app = mcp_app.streamable_http_app()

    if mode == "none":
        logger.warning(
            "AUTH_MODE=none — MCP 엔드포인트가 인증 없이 노출됩니다. "
            "프로덕션에서는 권장하지 않습니다 (기본값 oauth 사용 권장)."
        )
        return Starlette(
            routes=[Mount("/", app=mcp_asgi_app)],
            middleware=[Middleware(MetadataLoggingMiddleware)],
            lifespan=mcp_asgi_app.router.lifespan_context,
        )

    settings = load_settings()
    return Starlette(
        routes=[
            *build_auth_routes(settings),
            Mount("/", app=mcp_asgi_app),
        ],
        middleware=[
            # 바깥쪽에 둬서 BearerAuthMiddleware 가 반환하는 401 도 그대로 로깅된다.
            Middleware(MetadataLoggingMiddleware),
            Middleware(
                BearerAuthMiddleware,
                settings=settings,
                protected_path_prefixes=(mcp_app.settings.streamable_http_path,),
            ),
        ],
        # FastMCP 의 StreamableHTTP 세션 매니저는 mcp_asgi_app 자체의 lifespan 에서
        # 시작/종료된다. Starlette 의 Mount 는 하위 앱 lifespan 을 자동 전파하지
        # 않으므로, 바깥 앱의 lifespan 으로 동일한 lifespan_context 를 재사용해
        # 세션 매니저가 실제로 기동되도록 한다.
        lifespan=mcp_asgi_app.router.lifespan_context,
    )


def run() -> None:
    """uvicorn 으로 프로덕션 앱을 구동한다."""
    app = create_app()
    host = os.environ.get("SEONBI_TALK_HOST", DEFAULT_HOST)
    port = int(os.environ.get("SEONBI_TALK_PORT", str(DEFAULT_PORT)))
    # F5: uvicorn 기본 forwarded_allow_ips=127.0.0.1 이면 Caddy(별도 컨테이너 IP)의
    # X-Forwarded-For 가 무시되어 모든 요청이 Caddy IP 단일 버킷으로 취급된다.
    # compose.yaml 에서 app 컨테이너 포트는 expose 로만 노출되어 Caddy 리버스
    # 프록시 컨테이너만 도달 가능하므로(직접 공인 인터넷 노출 없음), 유일한
    # 신뢰 가능 발신지는 Caddy 뿐이라 기본값 "*"(전부 신뢰)가 안전하다는 전제가
    # 성립한다 — 이 전제가 깨지면(app 포트를 직접 publish 하면) 반드시
    # TRUSTED_PROXY_IPS 를 Caddy 컨테이너 IP 로 좁혀야 한다.
    trusted_proxy_ips = os.environ.get("TRUSTED_PROXY_IPS", "*")
    uvicorn.run(
        app,
        host=host,
        port=port,
        proxy_headers=True,
        forwarded_allow_ips=trusted_proxy_ips,
        # 쿼리스트링에 redirect_uri/state/code_challenge 가 남는 uvicorn 기본
        # access log 를 끈다 — 요청 메타데이터는 MetadataLoggingMiddleware(F6)가
        # 화이트리스트 필드만 골라 대신 로깅한다.
        access_log=False,
    )


if __name__ == "__main__":
    run()
