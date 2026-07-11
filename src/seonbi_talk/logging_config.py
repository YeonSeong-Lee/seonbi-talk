"""메타데이터 전용 구조적 로깅 설정 (계획서 §4 Phase5 #3, 무저장 원칙).

이 모듈이 만드는 로그 레코드는 요청 메타데이터(시각·메서드·경로·상태코드·
소요시간·클라이언트 IP)만 담는다. 대화 원문(conversation)·초안(draft)·
상대 프로필(contact_profile) 등 사용자 콘텐츠는 절대 로거에 전달하면 안
된다 — 이 파일은 그 값을 받는 인자 자체를 두지 않는 방식으로 강제한다.

통합 지점(server.py 는 이 워커가 직접 수정하지 않는다): 프로세스 시작 시
`configure_metadata_logging()` 을 한 번 호출하고, ASGI 미들웨어에서는
`log_request_metadata(...)` 처럼 메타데이터 필드만 넘기는 헬퍼를 사용한다.

    from seonbi_talk.logging_config import configure_metadata_logging

    configure_metadata_logging()
"""

from __future__ import annotations

import logging
import sys
import time

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

METADATA_LOGGER_NAME = "seonbi_talk.access"

# 로그에 담아도 되는 필드 화이트리스트 — 이 외 키(conversation, draft,
# contact_profile, text, style_samples 등 사용자 콘텐츠)는 여기에 추가하지 말 것.
ALLOWED_METADATA_FIELDS = frozenset(
    {"timestamp", "method", "path", "status_code", "duration_ms", "client_ip"}
)


class _StdoutProxy:
    """`sys.stdout` 을 매 write 호출 시점에 다시 조회하는 프록시.

    `logging.StreamHandler(stream=sys.stdout)` 처럼 참조를 그대로 넘기면 최초
    구성 시점의 stdout 객체에 영구히 고정된다 — app.py 가 기동(create_app())
    시마다 `configure_metadata_logging()` 을 호출하지만 핸들러는 최초 1회만
    등록되므로(멱등), 프로세스 내 여러 위치(예: pytest 의 caplog/capsys 등
    테스트별 stdout 치환)에서 다시 구성해도 항상 "현재" stdout 으로 기록된다.
    """

    def write(self, message: str) -> int:
        return sys.stdout.write(message)

    def flush(self) -> None:
        sys.stdout.flush()


def configure_metadata_logging(*, level: int = logging.INFO) -> logging.Logger:
    """stdout(JSON 유사 포맷)으로 메타데이터 전용 access 로거를 구성한다.

    컨테이너 환경(read-only rootfs, 볼륨 없음)을 전제로 파일 핸들러는 쓰지
    않고 stdout 으로만 출력한다 — 로그 수집은 컨테이너 런타임/오케스트레이터
    쪽 책임으로 위임한다.
    """
    logger = logging.getLogger(METADATA_LOGGER_NAME)
    logger.setLevel(level)
    logger.propagate = False

    if not logger.handlers:
        handler = logging.StreamHandler(stream=_StdoutProxy())
        handler.setFormatter(
            logging.Formatter('{"level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}')
        )
        logger.addHandler(handler)

    return logger


def log_request_metadata(
    *,
    method: str,
    path: str,
    status_code: int,
    duration_ms: float,
    client_ip: str,
    logger: logging.Logger | None = None,
) -> None:
    """요청 메타데이터만 로그에 남긴다. 사용자 콘텐츠 인자를 추가하지 말 것."""
    target = logger or logging.getLogger(METADATA_LOGGER_NAME)
    target.info(
        "request method=%s path=%s status=%s duration_ms=%.1f client_ip=%s",
        method,
        path,
        status_code,
        duration_ms,
        client_ip,
    )


class MetadataLoggingMiddleware(BaseHTTPMiddleware):
    """F6: 모든 요청에 메타데이터 전용 access 로그를 남기는 ASGI 미들웨어.

    `log_request_metadata` 에 메타데이터 필드만 넘기므로, 이 미들웨어를 거치는
    한 사용자 콘텐츠(요청 바디 등)는 절대 로그에 남지 않는다. 401 응답을 포함한
    모든 상태 코드를 기록할 수 있도록 다른 인증 미들웨어보다 바깥쪽에 둔다.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start = time.monotonic()
        response = await call_next(request)
        duration_ms = (time.monotonic() - start) * 1000
        log_request_metadata(
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
            client_ip=request.client.host if request.client else "unknown",
        )
        return response
