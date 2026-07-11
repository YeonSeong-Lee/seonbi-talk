"""ANTHROPIC_API_KEY 가 실제로 존재할 때만 조건부로 실행되는 실호출 테스트.

skip 마커를 사용하지 않고, 테스트 본문에서 키 존재 여부를 확인해 조건부로
pytest.skip() 한다 — CI/로컬에 키가 없으면 자동으로 건너뛰고, 키가 있으면
실제 Claude API 호출까지 검증한다.
"""

from __future__ import annotations

import os

import pytest

from seonbi_talk.schemas import RecommendRepliesRequest
from seonbi_talk.thick.client import get_client
from seonbi_talk.thick.generate import generate_candidates


def test_generate_candidates_live_call_when_api_key_present():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        pytest.skip("ANTHROPIC_API_KEY 미설정 — 실호출 테스트 건너뜀 (thick 모드는 옵션 기능)")

    client = get_client()
    request = RecommendRepliesRequest(
        conversation="교수님: 다음 주 미팅 가능하신가요?\n나: 네 가능합니다",
        situation="요청",
        candidate_count=2,
    )
    result = generate_candidates(
        client,
        request,
        model="claude-sonnet-5",
        timeout_seconds=60,
        daily_cap=100,
    )
    assert len(result.candidates) >= 1
    for candidate in result.candidates:
        assert candidate.text.strip()
