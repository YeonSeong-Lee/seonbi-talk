"""단일 사용자 크리덴셜 검증 — env(OAUTH_USER_ID / OAUTH_PASSWORD_HASH) 기반.

비밀번호는 평문으로 저장/비교하지 않는다. OAUTH_PASSWORD_HASH 는 bcrypt 해시
문자열(예: `bcrypt.hashpw(...).decode()`)이어야 한다.
"""

from __future__ import annotations

import hmac

import bcrypt


def verify_credentials(
    *, user_id: str, password: str, expected_user_id: str, expected_password_hash: str
) -> bool:
    """user_id 는 상수시간 비교, password 는 bcrypt.checkpw 로 검증."""
    if not hmac.compare_digest(user_id, expected_user_id):
        # 사용자 불일치라도 타이밍 사이드채널을 줄이기 위해 bcrypt 비교는 계속 수행한다.
        _ = verify_password(password, expected_password_hash)
        return False
    return verify_password(password, expected_password_hash)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False
