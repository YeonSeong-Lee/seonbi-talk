"""recommend_replies thin 가이던스 빌더 테스트 (AC7)."""

from __future__ import annotations

from seonbi_talk.guidance import (
    PASTE_SAFETY_RULES,
    POST_GENERATION_INSTRUCTION,
    build_recommend_guidance,
    infer_register,
)
from seonbi_talk.injection_defense import DATA_END_PREFIX, DATA_START_PREFIX
from seonbi_talk.schemas import (
    ContactProfile,
    Message,
    RecommendRepliesRequest,
    Register,
)


def _request(**overrides) -> RecommendRepliesRequest:
    defaults = dict(
        conversation="교수님: 다음 주 미팅 가능하신가요?\n나: 네, 가능합니다.",
        situation="요청",
    )
    defaults.update(overrides)
    return RecommendRepliesRequest(**defaults)


def test_guidance_contains_no_completed_answer_text():
    """AC7: 응답에 완성 답변 텍스트(candidates)가 없어야 한다."""
    guidance = build_recommend_guidance(_request())
    assert "candidates" not in guidance
    assert "text" not in guidance  # 완성된 후보 text 필드가 최상위에 존재하면 안 됨


def test_guidance_instructs_check_paste_safety_followup():
    guidance = build_recommend_guidance(_request())
    assert "check_paste_safety" in guidance["post_generation_instruction"]
    assert guidance["post_generation_instruction"] == POST_GENERATION_INSTRUCTION


def test_guidance_includes_register_must_avoid_and_rules():
    guidance = build_recommend_guidance(
        _request(
            contact_profile=ContactProfile(preset="professor-formal"),
            must_avoid=["농담"],
        )
    )
    assert guidance["register"]["value"] == "하십시오체"
    assert "체 혼용" in guidance["register"]["constraint"]
    assert guidance["must_avoid"] == ["농담"]
    assert guidance["paste_safety_rules"] == list(PASTE_SAFETY_RULES)


def test_guidance_carnegie_matches_situation():
    guidance = build_recommend_guidance(_request(situation="거절"))
    joined = " ".join(guidance["carnegie"]["principles"]) + guidance["carnegie"]["approach"]
    assert "감사" in joined


def test_guidance_conversation_data_is_delimited():
    guidance = build_recommend_guidance(_request())
    data = guidance["conversation_data"]
    assert DATA_START_PREFIX in data
    assert DATA_END_PREFIX in data
    assert "다음 주 미팅 가능하신가요?" in data


def test_infer_register_prefers_hasipsio_when_majority():
    conversation = [
        Message(speaker="교수님", text="확인했습니다."),
        Message(speaker="교수님", text="감사합니다."),
        Message(speaker="나", text="네 알겠어요."),  # 자기 발화는 추론에서 제외
    ]
    assert infer_register(conversation) == Register.HASIPSIO


def test_infer_register_returns_none_when_no_signal():
    conversation = [Message(speaker="교수님", text="ㅇㅋ")]
    assert infer_register(conversation) is None


def test_register_priority_explicit_over_inference_in_guidance():
    guidance = build_recommend_guidance(
        _request(
            conversation="교수님: 확인했습니다.\n나: 네",
            contact_profile=ContactProfile(register=Register.HAEYO),
        )
    )
    assert guidance["register"]["value"] == "해요체"
