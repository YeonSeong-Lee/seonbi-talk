"""무상태 서명 JWT 발급/검증 (HS256).

TokenService 는 secret/issuer 외에 어떤 가변 상태도 갖지 않는다 — 토큰
저장소(디스크/DB/메모리 캐시)가 없으므로, 같은 JWT_SECRET 으로 새로 만든
인스턴스는 이전 인스턴스가 발급한 토큰을 그대로 검증할 수 있다. 이 성질이
AC6("서버 재시작 후에도 토큰 유효")를 만족시키는 근거다.

"code"(authorization code)도 별도 저장소 없이, 매우 짧은 TTL(기본 60초)의
서명 JWT로 발급한다 — DCR 클라이언트 등록 정보를 client_id 에 인코딩하는
것과 동일한 발상.
"""

from __future__ import annotations

import time
import uuid
from threading import Lock
from typing import Any, Literal

import jwt as pyjwt

ALGORITHM = "HS256"
TokenType = Literal["code", "access"]


class TokenError(ValueError):
    """JWT 인코딩/디코딩 실패 (서명 불일치, 만료, 타입 불일치 등)."""


class UsedCodeStore:
    """authorization code 1회용 강제 (F1) — jti(랜덤 uuid) 만 인메모리에 보관한다.

    jti 는 사용자 콘텐츠가 아닌 무작위 식별자이므로 무저장 원칙과 무관하다.
    항목은 code 의 만료 시각(exp)까지만 보관하고, 이후 접근 시 지연 정리(lazy
    cleanup)한다 — 별도 백그라운드 타이머 없이도 메모리가 무한히 늘지 않는다.
    """

    def __init__(self) -> None:
        self._used_until: dict[str, float] = {}
        self._lock = Lock()

    def use_once(self, jti: str, *, expires_at: float) -> bool:
        """처음 소비되는 jti면 True, 이미 소비된 적 있으면 False(replay)."""
        now = time.time()
        with self._lock:
            expired = [key for key, until in self._used_until.items() if until <= now]
            for key in expired:
                del self._used_until[key]
            if jti in self._used_until:
                return False
            self._used_until[jti] = expires_at
            return True


class TokenService:
    def __init__(self, secret: str, issuer: str) -> None:
        self._secret = secret
        self._issuer = issuer

    def issue_auth_code(
        self,
        *,
        client_id: str,
        redirect_uri: str,
        code_challenge: str,
        scope: str,
        subject: str,
        ttl_seconds: int,
    ) -> str:
        now = int(time.time())
        payload = {
            "iss": self._issuer,
            "typ": "code",
            "sub": subject,
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code_challenge": code_challenge,
            "scope": scope,
            "iat": now,
            "exp": now + ttl_seconds,
            "jti": uuid.uuid4().hex,
        }
        return pyjwt.encode(payload, self._secret, algorithm=ALGORITHM)

    def decode_auth_code(self, code: str) -> dict[str, Any]:
        return self._decode(code, expected_typ="code")

    def issue_access_token(
        self, *, client_id: str, scope: str, subject: str, ttl_seconds: int
    ) -> tuple[str, int]:
        now = int(time.time())
        exp = now + ttl_seconds
        payload = {
            "iss": self._issuer,
            "typ": "access",
            "sub": subject,
            "client_id": client_id,
            "scope": scope,
            "iat": now,
            "exp": exp,
        }
        token = pyjwt.encode(payload, self._secret, algorithm=ALGORITHM)
        return token, exp

    def decode_access_token(self, token: str) -> dict[str, Any]:
        return self._decode(token, expected_typ="access")

    def _decode(self, token: str, *, expected_typ: str) -> dict[str, Any]:
        try:
            payload = pyjwt.decode(
                token,
                self._secret,
                algorithms=[ALGORITHM],
                issuer=self._issuer,
                options={"require": ["exp", "iat", "typ"]},
            )
        except pyjwt.PyJWTError as exc:
            raise TokenError(str(exc)) from exc
        if payload.get("typ") != expected_typ:
            raise TokenError(
                f"토큰 타입 불일치: expected={expected_typ!r} actual={payload.get('typ')!r}"
            )
        return payload
