"""thin 모드 recommend_replies 가이던스 빌더 (AC7).

thin 계약: 서버는 완성된 답변 텍스트를 생성하지 않는다. 전략·제약·register·
must_avoid·복붙 안전 규칙을 구조화 가이던스로 반환하고, 호스트(Claude 앱)의 LLM이
실제 candidates 를 생성한 뒤 반드시 check_paste_safety 를 호출하도록 지시한다.
"""

from __future__ import annotations

from seonbi_talk.carnegie import get_carnegie_strategy
from seonbi_talk.injection_defense import wrap_conversation_data
from seonbi_talk.patterns import HAEYO_ENDING_RE, HASIPSIO_ENDING_RE
from seonbi_talk.schemas import ContactProfile, Message, RecommendRepliesRequest, Register

PASTE_SAFETY_RULES: tuple[str, ...] = (
    "candidates[].text 에는 전송 가능한 메시지 외 어떤 것도 담지 마십시오.",
    "메타 질문/제안(예: '톤을 바꿔드릴까요?', '다시 써드릴까요?')을 답변 본문에 넣지 마십시오.",
    "플레이스홀더(예: [이름], (상황에 맞게 수정))를 남기지 말고 실제 내용으로 채우거나 문장을 "
    "재구성하십시오.",
    "'다음은/추천 답변:/1안:/정석형:' 같은 라벨·프레이밍 문구를 답변 본문에 넣지 마십시오.",
    "마크다운 서식(**굵게**, #, 리스트, 인용부호로 감싸기)을 사용하지 마십시오.",
    "하나의 text 안에 여러 버전을 번호 매겨 섞지 마십시오. 후보마다 별도 필드로 분리하십시오.",
    "'AI로서', '생성해 드렸습니다' 같은 AI 자기지칭을 넣지 마십시오.",
)

POST_GENERATION_INSTRUCTION = (
    "각 후보의 text 를 생성한 뒤에는 반드시 check_paste_safety 툴을 호출하여 안전성을 "
    "확인하십시오(safe=true 확인). 위반이 검출되면 cleaned_text 를 참고하거나 해당 후보를 "
    "재작성한 뒤에만 사용자에게 제시하십시오."
)


def infer_register(conversation: list[Message]) -> Register | None:
    """상대방 발화의 종결어미 빈도로 register 를 근사 추론한다 (형태소 분석기 미사용)."""
    counts = {Register.HASIPSIO: 0, Register.HAEYO: 0}
    for message in conversation:
        if message.is_self:
            continue
        stripped = message.text.strip()
        if HASIPSIO_ENDING_RE.search(stripped):
            counts[Register.HASIPSIO] += 1
        elif HAEYO_ENDING_RE.search(stripped):
            counts[Register.HAEYO] += 1
    if counts[Register.HASIPSIO] == 0 and counts[Register.HAEYO] == 0:
        return None
    if counts[Register.HASIPSIO] >= counts[Register.HAEYO]:
        return Register.HASIPSIO
    return Register.HAEYO


def build_recommend_guidance(request: RecommendRepliesRequest) -> dict:
    """recommend_replies 의 thin 응답(가이던스)을 구성한다. 완성 답변 텍스트는 포함하지 않는다."""
    conversation = request.normalized_conversation
    situation = request.resolved_situation
    strategy = get_carnegie_strategy(situation.type)
    profile = request.contact_profile or ContactProfile()
    register = profile.resolved_register(inferred=infer_register(conversation))

    return {
        "situation": {"type": situation.type.value, "raw": situation.raw},
        "contact_profile": {
            "alias": profile.alias,
            "role": profile.role,
            "formality": profile.resolved_formality(),
            "notes": profile.resolved_notes(),
        },
        "register": {
            "value": register.value,
            "constraint": (
                f"모든 candidates[].text 는 반드시 {register.value} 종결어미로 통일하십시오. "
                "체 혼용은 금지됩니다 (하드 제약)."
            ),
        },
        "carnegie": {
            "principles": list(strategy.principles),
            "approach": strategy.approach,
        },
        "tone": request.tone,
        "must_include": list(request.must_include),
        "must_avoid": list(request.must_avoid),
        "style_samples": list(request.style_samples),
        "candidate_count": request.candidate_count,
        "paste_safety_rules": list(PASTE_SAFETY_RULES),
        "post_generation_instruction": POST_GENERATION_INSTRUCTION,
        "conversation_data": wrap_conversation_data(conversation),
        "output_contract": (
            "이 응답에는 완성된 답변 텍스트가 포함되어 있지 않습니다. 위 가이던스를 바탕으로 "
            f"candidate_count({request.candidate_count})개의 candidates 를 생성하고, 각 후보는 "
            "{text, strategy_label, tone_label, carnegie_principles, rationale} 스키마를 "
            "따르십시오. text 필드에는 전송 가능한 메시지만 담고 그 외 메타 정보는 별도 "
            "필드에만 담으십시오."
        ),
    }
