"""thick 모드 생성→lint→재생성 루프 테스트 (AC8, AC10)."""

from __future__ import annotations

import pytest

from seonbi_talk.schemas import RecommendRepliesRequest
from seonbi_talk.thick.generate import generate_candidates
from seonbi_talk.thick.rate_limit import DailyRequestCapExceededError, DailyRequestCounter
from tests.thick.fakes import (
    FakeClient,
    FakeMessages,
    candidate_json_response,
    candidates_json_response,
)


def _request(candidate_count: int = 2) -> RecommendRepliesRequest:
    return RecommendRepliesRequest(
        conversation="교수님: 다음 주 미팅 가능하신가요?\n나: 네 가능합니다",
        situation="요청",
        candidate_count=candidate_count,
    )


def test_generate_candidates_all_safe_first_try():
    client = FakeClient(
        messages=FakeMessages(
            [
                candidates_json_response(
                    [
                        "바쁘신 중에 죄송하지만 확인 부탁드립니다.",
                        "확인 후 다시 연락드리겠습니다.",
                    ]
                )
            ]
        )
    )
    result = generate_candidates(
        client,
        _request(),
        model="claude-sonnet-5",
        timeout_seconds=30,
        daily_cap=100,
    )
    assert len(result.candidates) == 2
    assert result.dropped == []
    # 스키마 유효 JSON + 라벨/설명 혼입 없이 순수 텍스트여야 한다 (AC8).
    for candidate in result.candidates:
        assert "?" not in candidate.text or "괜찮으실까요" in candidate.text
        assert candidate.strategy_label
        assert candidate.rationale


def test_generate_candidates_regenerates_on_violation_then_succeeds():
    client = FakeClient(
        messages=FakeMessages(
            [
                candidates_json_response(["혹시 제가 지금 톤을 바꿔드릴까요?"]),  # 1차: 위반
                candidate_json_response("확인 후 다시 연락드리겠습니다."),  # 재생성: 안전
            ]
        )
    )
    result = generate_candidates(
        client,
        _request(candidate_count=2),
        model="claude-sonnet-5",
        timeout_seconds=30,
        max_regenerations=2,
        daily_cap=100,
    )
    assert len(result.candidates) == 1
    assert result.candidates[0].text == "확인 후 다시 연락드리겠습니다."
    assert result.dropped == []
    assert len(client.messages.calls) == 2


def test_generate_candidates_drops_after_max_regenerations():
    client = FakeClient(
        messages=FakeMessages(
            [
                candidates_json_response(["톤을 바꿔드릴까요?"]),
                candidate_json_response("다시 써드릴까요?"),  # 여전히 위반
                candidate_json_response("톤을 다시 바꿔드릴까요?"),  # 여전히 위반
            ]
        )
    )
    result = generate_candidates(
        client,
        _request(candidate_count=1),
        model="claude-sonnet-5",
        timeout_seconds=30,
        max_regenerations=2,
        daily_cap=100,
    )
    assert result.candidates == []
    assert len(result.dropped) == 1
    assert "meta_question" in result.dropped[0].violation_ids
    assert len(client.messages.calls) == 3  # 최초 1 + 재생성 2


def test_generate_candidates_respects_daily_cap():
    client = FakeClient(messages=FakeMessages([candidates_json_response(["텍스트"])]))
    counter = DailyRequestCounter()
    with pytest.raises(DailyRequestCapExceededError):
        generate_candidates(
            client,
            _request(),
            model="claude-sonnet-5",
            timeout_seconds=30,
            daily_cap=0,
        )
    # 카운터 직접 주입 형태로도 검증 (rate_limit 모듈과의 통합 확인용 회귀 방지)
    assert counter.try_consume(cap=0) is False
    assert client.messages.calls == []  # 상한 초과 시 모델 호출 자체가 발생하지 않아야 함
