"""데일 카네기 「인간관계론」 설득 원칙 ↔ 상황유형 매핑 테이블 (스펙 §Carnegie Persuasion Layer).

우선순위: 존댓말/높임 정확성 > 카네기 설득 전략 > 사용자 페르소나.
"""

from __future__ import annotations

from dataclasses import dataclass

from seonbi_talk.schemas import SituationType

# 상황 무관 불변 원칙 — 모든 후보 생성에 항상 적용.
INVARIANT_PRINCIPLES: tuple[str, ...] = (
    "비판·비난·불평 금지",
    "진심어린 인정으로 시작",
    "상대 관점에서 보기",
    "상대의 체면을 세워주기",
)


@dataclass(frozen=True)
class CarnegieStrategy:
    situation: SituationType
    principles: tuple[str, ...]
    approach: str  # 실무 번역 — 텍스트에 어떻게 반영할지에 대한 지침


_CARNEGIE_MAP: dict[SituationType, CarnegieStrategy] = {
    SituationType.REQUEST: CarnegieStrategy(
        situation=SituationType.REQUEST,
        principles=(
            "상대의 관심사 관점에서 말하라",
            "고귀한 동기에 호소하라",
            "명령이 아닌 질문으로 제안하라",
        ),
        approach='"~해주시면 큰 도움이 되겠습니다" 식으로 상대 이득을 프레이밍한다.',
    ),
    SituationType.DECLINE: CarnegieStrategy(
        situation=SituationType.DECLINE,
        principles=(
            "먼저 진심어린 감사·인정을 표하라",
            "상대의 체면을 세워라",
            "논쟁을 피하라",
        ),
        approach="감사 → 제약 인정 → 대안 제시 순서로 구성한다. 단칼 거절은 금지.",
    ),
    SituationType.APOLOGY: CarnegieStrategy(
        situation=SituationType.APOLOGY,
        principles=("잘못을 빠르고 분명하게 인정하라", "내 실수를 먼저 말하라"),
        approach="변명 없이 즉시 인정하고 책임 소재를 명시한다.",
    ),
    SituationType.REPORT: CarnegieStrategy(
        situation=SituationType.REPORT,
        principles=("사소한 개선도 칭찬하라", "좋은 평판을 부여하라"),
        approach="진행 상황을 겸손히 부각하고 상대(팀/상사)의 기여를 인정한다.",
    ),
    SituationType.SCHEDULING: CarnegieStrategy(
        situation=SituationType.SCHEDULING,
        principles=('상대가 "네"라고 답하게 하라', "상대 관점에서 보라"),
        approach="복수 옵션을 제시하고 상대의 편의를 우선한다.",
    ),
    SituationType.PERSUASION: CarnegieStrategy(
        situation=SituationType.PERSUASION,
        principles=(
            "논쟁을 회피하라",
            '상대 의견을 존중하라 ("당신이 틀렸다" 금지)',
            "아이디어가 상대 것처럼 느끼게 하라",
        ),
        approach="반박 대신 공감 후 우회적으로 제안한다.",
    ),
    SituationType.GRATITUDE: CarnegieStrategy(
        situation=SituationType.GRATITUDE,
        principles=("진심으로, 구체적으로 감사하라", "상대의 기여를 구체적으로 인정하라"),
        approach="추상적 인사말이 아니라 무엇에 감사한지 구체적으로 언급한다.",
    ),
    SituationType.GREETING: CarnegieStrategy(
        situation=SituationType.GREETING,
        principles=("타인에게 진솔한 관심을 가져라", "미소 짓듯 따뜻하게 말하라"),
        approach="가벼운 안부와 함께 상대의 근황·수고에 대한 관심을 표한다.",
    ),
}

_FREE_TEXT_STRATEGY = CarnegieStrategy(
    situation=SituationType.FREE_TEXT,
    principles=INVARIANT_PRINCIPLES,
    approach=(
        "정의된 상황유형에 해당하지 않는 자유 서술 상황. 불변 원칙(비판 금지·인정으로 시작·"
        "상대 관점·체면 세우기)을 기본으로 적용하고, situation 원문 설명에 맞춰 구체화한다."
    ),
)


def get_carnegie_strategy(situation_type: SituationType) -> CarnegieStrategy:
    """상황유형에 대응하는 카네기 전략을 반환한다. free-text 는 불변 원칙 폴백."""
    return _CARNEGIE_MAP.get(situation_type, _FREE_TEXT_STRATEGY)
