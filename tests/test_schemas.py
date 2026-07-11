"""pydantic 스키마 테스트 — AC1(정규화), 우선순위 규약, candidate_count 클램프."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from seonbi_talk.schemas import (
    CANDIDATE_COUNT_DEFAULT,
    ContactProfile,
    RecommendRepliesRequest,
    Register,
    Situation,
    SituationType,
    clamp_candidate_count,
    normalize_conversation,
)


@pytest.mark.parametrize(
    "value,expected",
    [
        (None, CANDIDATE_COUNT_DEFAULT),
        (1, 2),
        (2, 2),
        (3, 3),
        (4, 4),
        (5, 4),
        (100, 4),
        (0, 2),
        (-5, 2),
    ],
)
def test_clamp_candidate_count(value, expected):
    assert clamp_candidate_count(value) == expected


def test_request_candidate_count_clamped_via_validator():
    req = RecommendRepliesRequest(conversation="나: 안녕", situation="요청", candidate_count=99)
    assert req.candidate_count == 4

    req_default = RecommendRepliesRequest(conversation="나: 안녕", situation="요청")
    assert req_default.candidate_count == CANDIDATE_COUNT_DEFAULT


def test_normalize_conversation_equivalence_structured_vs_raw_text():
    """AC1: 구조화 배열과 카톡 원문 문자열이 동일하게 정규화된다."""
    structured = [
        {"speaker": "교수님", "text": "안녕하세요"},
        {"speaker": "나", "text": "안녕하세요 교수님"},
    ]
    raw_text = "교수님: 안녕하세요\n나: 안녕하세요 교수님"

    from_structured = normalize_conversation(structured)
    from_text = normalize_conversation(raw_text)

    assert [(m.speaker, m.text) for m in from_structured] == [
        (m.speaker, m.text) for m in from_text
    ]


def test_situation_known_label_maps_to_enum():
    situation = Situation.from_text("거절")
    assert situation.type is SituationType.DECLINE
    assert situation.raw == "거절"


def test_situation_unknown_falls_back_to_free_text():
    situation = Situation.from_text("친구 생일 축하 메시지 부탁")
    assert situation.type is SituationType.FREE_TEXT
    assert situation.raw == "친구 생일 축하 메시지 부탁"


def test_contact_profile_register_priority_explicit_over_preset():
    profile = ContactProfile(preset="boss-casual", register=Register.HASIPSIO)
    # boss-casual 프리셋은 해요체지만, 명시 필드가 우선한다.
    assert profile.resolved_register() == Register.HASIPSIO


def test_contact_profile_register_priority_preset_over_inference():
    profile = ContactProfile(preset="professor-formal")
    assert profile.resolved_register(inferred=Register.HAEYO) == Register.HASIPSIO


def test_contact_profile_register_falls_back_to_inference():
    profile = ContactProfile()
    assert profile.resolved_register(inferred=Register.HAEYO) == Register.HAEYO


def test_contact_profile_register_default_when_nothing_given():
    profile = ContactProfile()
    assert profile.resolved_register() == Register.HASIPSIO


def test_contact_profile_unknown_preset_rejected():
    with pytest.raises(ValidationError):
        ContactProfile(preset="not-a-real-preset")


def test_contact_profile_notes_and_formality_from_preset():
    profile = ContactProfile(preset="professor-formal")
    assert profile.resolved_formality() == "격식강함"
    assert "이모티콘 금지" in (profile.resolved_notes() or "")


def test_conversation_text_size_cap_enforced_on_request():
    too_long = "나: " + "가" * 60_000
    with pytest.raises(ValidationError):
        RecommendRepliesRequest(conversation=too_long, situation="요청")
