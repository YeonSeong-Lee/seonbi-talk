"""thick 모드용 Anthropic 클라이언트 팩토리.

anthropic 패키지는 지연 임포트한다 — thin 전용 배포에서는 불필요한 의존성이므로
실제로 thick 모드가 활성화될 때(ANTHROPIC_API_KEY 존재)만 임포트한다.
"""

from __future__ import annotations

from typing import Any


def get_client() -> Any:
    """환경변수(ANTHROPIC_API_KEY)로 인증되는 기본 Anthropic 클라이언트를 생성한다."""
    import anthropic

    return anthropic.Anthropic()
