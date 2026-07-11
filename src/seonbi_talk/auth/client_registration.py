"""DCR(RFC 7591) — 저장소 없는 동적 클라이언트 등록.

일반적인 DCR 구현은 등록된 클라이언트 레코드(redirect_uris 등)를 DB에
저장하고 발급한 client_id 로 그 레코드를 조회한다. 무저장 원칙을 지키기
위해 여기서는 반대로 한다: 등록 메타데이터 자체를 서버가 서명한 JWT로
인코딩해 그 값을 client_id 로 돌려준다. 이후 /authorize, /token 요청에서
들어온 client_id 를 다시 검증(서명 확인)하기만 하면 메타데이터를 그대로
복원할 수 있어, 어떤 디스크/DB 레코드도 필요하지 않다.
"""

from __future__ import annotations

import os
import time
from typing import Any
from urllib.parse import urlparse

import jwt as pyjwt

from seonbi_talk.auth.jwt_tokens import ALGORITHM

# F2: redirect_uri 호스트 허용목록 — 기본값은 claude.ai/claude.com 커넥터 콜백 호스트
# (connector-facts.md) + localhost/127.0.0.1(개발용). env ALLOWED_REDIRECT_HOSTS(콤마
# 구분)로 재정의할 수 있다. 무저장 원칙에 맞춰 매 호출마다 os.environ 에서 새로 읽는다.
_DEFAULT_ALLOWED_REDIRECT_HOSTS = "claude.ai,claude.com,localhost,127.0.0.1"
_LOCAL_REDIRECT_HOSTS = frozenset({"localhost", "127.0.0.1"})


class ClientRegistrationError(ValueError):
    """DCR 등록 요청 검증 실패 또는 client_id 복원 실패."""


def _allowed_redirect_hosts() -> frozenset[str]:
    raw = os.environ.get("ALLOWED_REDIRECT_HOSTS", _DEFAULT_ALLOWED_REDIRECT_HOSTS)
    return frozenset(host.strip().lower() for host in raw.split(",") if host.strip())


def _is_allowed_redirect_uri(uri: str) -> bool:
    if not isinstance(uri, str) or not uri:
        return False
    # 심층방어: 백슬래시·공백·제어문자가 든 URI 는 파서마다(urlparse vs 브라우저의
    # WHATWG) authority 해석이 갈릴 수 있다 — 예: "https://evil.com\@claude.ai/cb"
    # 를 urlparse 는 host=claude.ai 로 본다. 응답 단계의 헤더 인코딩에 안전을
    # 의존하지 않도록 등록 시점에 거부한다. 정상 redirect_uri 에는 이런 문자가
    # 등장할 일이 없다.
    if any(ch == "\\" or ch.isspace() or ord(ch) < 0x20 for ch in uri):
        return False
    parsed = urlparse(uri)
    host = (parsed.hostname or "").lower()
    if host not in _allowed_redirect_hosts():
        return False
    if parsed.scheme == "https":
        return True
    return parsed.scheme == "http" and host in _LOCAL_REDIRECT_HOSTS


class ClientRegistry:
    def __init__(self, secret: str, issuer: str) -> None:
        self._secret = secret
        self._issuer = issuer

    def register(self, metadata: dict[str, Any]) -> dict[str, Any]:
        """RFC 7591 §3.1 클라이언트 메타데이터를 받아 등록 응답을 만든다."""
        redirect_uris = metadata.get("redirect_uris")
        if not redirect_uris or not isinstance(redirect_uris, list):
            raise ClientRegistrationError(
                "redirect_uris 는 최소 1개 이상의 URI 배열이어야 합니다."
            )
        for uri in redirect_uris:
            if not _is_allowed_redirect_uri(uri):
                raise ClientRegistrationError(f"허용되지 않는 redirect_uri: {uri!r}")

        client_name = metadata.get("client_name")
        issued_at = int(time.time())
        payload = {
            "iss": self._issuer,
            "typ": "client",
            "redirect_uris": redirect_uris,
            "client_name": client_name,
            "iat": issued_at,
        }
        client_id = pyjwt.encode(payload, self._secret, algorithm=ALGORITHM)

        return {
            "client_id": client_id,
            "client_id_issued_at": issued_at,
            "redirect_uris": redirect_uris,
            "client_name": client_name,
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code"],
            "response_types": ["code"],
        }

    def resolve(self, client_id: str) -> dict[str, Any]:
        """client_id(JWT)를 검증하고 원래 등록 메타데이터를 복원한다."""
        try:
            payload = pyjwt.decode(
                client_id,
                self._secret,
                algorithms=[ALGORITHM],
                issuer=self._issuer,
                options={"require": ["iat", "typ"]},
            )
        except pyjwt.PyJWTError as exc:
            raise ClientRegistrationError(f"유효하지 않은 client_id: {exc}") from exc
        if payload.get("typ") != "client":
            raise ClientRegistrationError("client_id 타입이 아닙니다.")
        return payload

    def validate_redirect_uri(self, client_id: str, redirect_uri: str) -> None:
        payload = self.resolve(client_id)
        if redirect_uri not in payload.get("redirect_uris", []):
            raise ClientRegistrationError(
                f"redirect_uri({redirect_uri!r})가 등록된 값과 일치하지 않습니다."
            )
