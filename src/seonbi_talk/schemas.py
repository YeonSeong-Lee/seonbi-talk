"""pydantic 스키마 — Conversation/ContactProfile/situation/candidate_count 등.

우선순위 규약(스펙 §Core Decisions 2, 계획서 #7): register 등 격식 필드는
"명시 필드 > preset > 대화 추론" 순으로 해석한다.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from seonbi_talk import presets

# 화자 규약: "나"/"me"(대소문자 무관) = 사용자 본인. 그 외는 상대방.
_SELF_SPEAKER_ALIASES = {"나", "me"}

CANDIDATE_COUNT_MIN = 2
CANDIDATE_COUNT_MAX = 4
CANDIDATE_COUNT_DEFAULT = 3

# 카톡 원문 문자열 입력 크기 상한 (문자 수 기준, 대략 50KB)
CONVERSATION_TEXT_MAX_CHARS = 50_000


def is_self_speaker(speaker: str) -> bool:
    """speaker 문자열이 사용자 본인 화자 규약("나"/"me")에 해당하는지 판정."""
    return speaker.strip().lower() in _SELF_SPEAKER_ALIASES


class Message(BaseModel):
    """구조화된 대화 메시지 한 건."""

    speaker: str
    text: str
    timestamp: str | None = None

    @property
    def is_self(self) -> bool:
        return is_self_speaker(self.speaker)


class Register(StrEnum):
    """존댓말 체 — recommend_replies 후보 전체에 하드 제약으로 적용된다."""

    HASIPSIO = "하십시오체"
    HAEYO = "해요체"


class SituationType(StrEnum):
    REQUEST = "요청"
    DECLINE = "거절"
    APOLOGY = "사과"
    REPORT = "보고"
    SCHEDULING = "일정조율"
    PERSUASION = "설득"
    GRATITUDE = "감사"
    GREETING = "안부"
    FREE_TEXT = "free_text"


_KNOWN_SITUATION_LABELS: dict[str, SituationType] = {
    member.value: member for member in SituationType if member is not SituationType.FREE_TEXT
}


class Situation(BaseModel):
    """situation 입력 문자열을 정규화한 결과. 알려지지 않은 값은 free-text 폴백."""

    type: SituationType
    raw: str

    @classmethod
    def from_text(cls, value: str) -> Situation:
        known = _KNOWN_SITUATION_LABELS.get(value.strip())
        if known is not None:
            return cls(type=known, raw=value)
        return cls(type=SituationType.FREE_TEXT, raw=value)


class ContactProfile(BaseModel):
    """상대 프로필 — 인라인 전달 전용, 서버에 저장되지 않음.

    우선순위: 이 모델의 명시 필드 > preset 필드 > (외부에서) 대화 추론.
    """

    alias: str | None = None
    role: str | None = None
    register: Register | None = None
    formality: str | None = None
    notes: str | None = None
    preset: str | None = None

    @field_validator("preset")
    @classmethod
    def _validate_preset(cls, value: str | None) -> str | None:
        if value is not None and not presets.is_known_preset(value):
            known = ", ".join(sorted(presets.ROLE_PRESETS))
            raise ValueError(f"알 수 없는 preset '{value}'. 사용 가능: {known}")
        return value

    def resolved_register(self, *, inferred: Register | None = None) -> Register:
        """명시 register > preset register > 추론 register > 안전 기본값(하십시오체)."""
        if self.register is not None:
            return self.register
        if self.preset is not None:
            preset_fields = presets.get_preset(self.preset)
            if preset_fields and "register" in preset_fields:
                return Register(preset_fields["register"])
        if inferred is not None:
            return inferred
        return Register.HASIPSIO

    def resolved_formality(self) -> str | None:
        if self.formality is not None:
            return self.formality
        if self.preset is not None:
            preset_fields = presets.get_preset(self.preset)
            if preset_fields and "formality" in preset_fields:
                return preset_fields["formality"]
        return None

    def resolved_notes(self) -> str | None:
        if self.notes is not None:
            return self.notes
        if self.preset is not None:
            preset_fields = presets.get_preset(self.preset)
            if preset_fields and "notes" in preset_fields:
                return preset_fields["notes"]
        return None


def clamp_candidate_count(value: int | None) -> int:
    """candidate_count 를 2~4 범위로 클램프한다. None 이면 기본값 3."""
    if value is None:
        return CANDIDATE_COUNT_DEFAULT
    return max(CANDIDATE_COUNT_MIN, min(CANDIDATE_COUNT_MAX, value))


def normalize_conversation(value: list[Message] | list[dict] | str) -> list[Message]:
    """구조화 배열 또는 카톡 원문 문자열을 동일한 list[Message] 로 정규화한다 (AC1)."""
    # 순환 임포트 회피: parser 모듈은 schemas.Message 를 가져다 쓰므로 지연 임포트.
    from seonbi_talk.parser import parse_kakao_text

    if isinstance(value, str):
        return parse_kakao_text(value)
    return [m if isinstance(m, Message) else Message.model_validate(m) for m in value]


class RecommendRepliesRequest(BaseModel):
    """recommend_replies 툴 입력 스키마."""

    conversation: list[Message] | str
    contact_profile: ContactProfile | None = None
    situation: str
    tone: str | None = None
    must_include: list[str] = Field(default_factory=list)
    must_avoid: list[str] = Field(default_factory=list)
    style_samples: list[str] = Field(default_factory=list)
    candidate_count: int | None = CANDIDATE_COUNT_DEFAULT

    @field_validator("candidate_count", mode="after")
    @classmethod
    def _clamp_candidate_count(cls, value: int | None) -> int:
        return clamp_candidate_count(value)

    @field_validator("conversation", mode="after")
    @classmethod
    def _check_conversation_size(
        cls, value: list[Message] | str
    ) -> list[Message] | str:
        if isinstance(value, str) and len(value) > CONVERSATION_TEXT_MAX_CHARS:
            raise ValueError(
                f"conversation 원문이 상한({CONVERSATION_TEXT_MAX_CHARS}자)을 초과했습니다."
            )
        return value

    @model_validator(mode="after")
    def _resolve_situation(self) -> RecommendRepliesRequest:
        # situation 은 원본 문자열 그대로 저장하되, 아래 헬퍼로 언제든 정규화 가능.
        return self

    @property
    def normalized_conversation(self) -> list[Message]:
        return normalize_conversation(self.conversation)

    @property
    def resolved_situation(self) -> Situation:
        return Situation.from_text(self.situation)


class CheckPasteSafetyRequest(BaseModel):
    """check_paste_safety 툴 입력 스키마."""

    draft: str
    contact_profile: ContactProfile | None = None


Severity = Literal["S1", "S2", "S3"]
