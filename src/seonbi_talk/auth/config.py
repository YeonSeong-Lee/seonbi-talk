"""env 기반 인증 설정 — 무저장 원칙: 매 호출마다 os.environ 에서 새로 읽는다.

인스턴스를 캐싱하지 않고 매번 `load_settings()` 를 호출하는 이유는 두 가지다:
1. 테스트에서 monkeypatch.setenv 로 값을 바꿔가며 검증하기 쉽다.
2. "서버 재시작 후에도 토큰이 유효하다"(AC6)는 요구를 새 프로세스가 다시
   env 를 읽어 동일한 JWT_SECRET 으로 TokenService 를 재구성하는 방식으로
   자연스럽게 만족시킨다 — 디스크/DB 상태가 전혀 없다.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_ACCESS_TOKEN_TTL_SECONDS = 3600
DEFAULT_AUTH_CODE_TTL_SECONDS = 60
LOGIN_RATE_LIMIT_MAX_ATTEMPTS = 5
LOGIN_RATE_LIMIT_WINDOW_SECONDS = 60.0
# F5: 헤더 회전(다른 XFF 값)으로 per-IP 버킷을 우회하는 brute-force 를 막기 위한
# 대상 계정 기준 전역 보조 상한 — per-IP 상한과 별개로 항상 함께 적용된다.
LOGIN_GLOBAL_RATE_LIMIT_MAX_ATTEMPTS = 20
LOGIN_GLOBAL_RATE_LIMIT_WINDOW_SECONDS = 3600.0

# F4: JWT_SECRET 최소 길이 및 플레이스홀더 패턴 — 약한 시크릿으로 기동을 거부한다.
MIN_JWT_SECRET_LENGTH = 32
_JWT_SECRET_PLACEHOLDER_MARKERS = (
    "change_me",
    "changeme",
    "replace_me",
    "your_secret",
    "example_secret",
)


class AuthConfigError(RuntimeError):
    """인증에 필요한 환경변수가 누락되었거나 잘못된 경우."""


def _validate_jwt_secret(secret: str) -> None:
    """JWT_SECRET 강도를 검증한다 (F4) — 약하면 AuthConfigError 로 기동을 거부한다."""
    if len(secret) < MIN_JWT_SECRET_LENGTH:
        raise AuthConfigError(
            f"JWT_SECRET 이 너무 짧습니다 (최소 {MIN_JWT_SECRET_LENGTH}자 필요, "
            f"현재 {len(secret)}자). `openssl rand -hex 32` 로 생성한 값을 사용하세요."
        )
    lowered = secret.lower()
    if any(marker in lowered for marker in _JWT_SECRET_PLACEHOLDER_MARKERS):
        raise AuthConfigError(
            "JWT_SECRET 이 플레이스홀더 값으로 보입니다. "
            "`openssl rand -hex 32` 로 생성한 무작위 값으로 교체하세요."
        )


@dataclass(frozen=True)
class AuthSettings:
    """프로세스 재시작 후에도 동일 env 라면 동일하게 재구성되는 무상태 설정."""

    jwt_secret: str
    issuer: str
    user_id: str
    password_hash: str
    access_token_ttl_seconds: int = DEFAULT_ACCESS_TOKEN_TTL_SECONDS
    auth_code_ttl_seconds: int = DEFAULT_AUTH_CODE_TTL_SECONDS


def load_settings() -> AuthSettings:
    """os.environ 에서 인증 설정을 읽는다. 필수 값이 없으면 AuthConfigError."""
    jwt_secret = os.environ.get("JWT_SECRET")
    if not jwt_secret:
        raise AuthConfigError("JWT_SECRET 환경변수가 설정되지 않았습니다.")
    _validate_jwt_secret(jwt_secret)

    user_id = os.environ.get("OAUTH_USER_ID")
    password_hash = os.environ.get("OAUTH_PASSWORD_HASH")
    if not user_id or not password_hash:
        raise AuthConfigError(
            "OAUTH_USER_ID / OAUTH_PASSWORD_HASH 환경변수가 설정되지 않았습니다."
        )

    issuer = os.environ.get("PUBLIC_URL", "http://localhost:8000").rstrip("/")

    access_ttl_raw = os.environ.get("OAUTH_ACCESS_TOKEN_TTL_SECONDS")
    access_ttl = (
        int(access_ttl_raw) if access_ttl_raw else DEFAULT_ACCESS_TOKEN_TTL_SECONDS
    )

    return AuthSettings(
        jwt_secret=jwt_secret,
        issuer=issuer,
        user_id=user_id,
        password_hash=password_hash,
        access_token_ttl_seconds=access_ttl,
    )
