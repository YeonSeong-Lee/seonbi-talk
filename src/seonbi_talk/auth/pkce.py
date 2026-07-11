"""PKCE(RFC 7636) 검증 — S256 만 지원한다 (claude.ai 커넥터가 S256 을 사용).

connector-facts.md: "Claude includes a PKCE code_challenge with
code_challenge_method=S256 on every authorization request."
"""

from __future__ import annotations

import base64
import hashlib
import hmac

SUPPORTED_CODE_CHALLENGE_METHOD = "S256"


def compute_s256_challenge(code_verifier: str) -> str:
    """code_verifier 로부터 S256 code_challenge 를 계산한다 (base64url, 패딩 없음)."""
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def verify_pkce_s256(code_verifier: str, code_challenge: str) -> bool:
    """code_verifier 가 저장된 S256 code_challenge 와 일치하는지 상수시간 비교."""
    if not code_verifier or not code_challenge:
        return False
    computed = compute_s256_challenge(code_verifier)
    return hmac.compare_digest(computed, code_challenge)
