"""내장 역할 프리셋 — 실명 없는 일반 템플릿 (사용자 데이터 아님, 코드에 내장).

우선순위 규약: 명시 필드(ContactProfile 직접 지정) > preset > 대화 추론.
프리셋은 register/formality/notes 세 필드에 대한 기본값만 제공한다.
"""

from __future__ import annotations

from typing import TypedDict


class PresetFields(TypedDict, total=False):
    register: str
    formality: str
    notes: str


# register 값은 schemas.Register 의 문자열 값("하십시오체"/"해요체")과 일치해야 한다.
ROLE_PRESETS: dict[str, PresetFields] = {
    "professor-formal": {
        "register": "하십시오체",
        "formality": "격식강함",
        "notes": "이모티콘 금지, 두괄식 선호, 존칭 각별히 유의",
    },
    "boss-formal": {
        "register": "하십시오체",
        "formality": "격식강함",
        "notes": "군더더기 없이 간결하게, 보고체 유지",
    },
    "boss-casual": {
        "register": "해요체",
        "formality": "보통",
        "notes": "이모티콘 허용, 부드러운 어투 선호",
    },
    "executive-formal": {
        "register": "하십시오체",
        "formality": "격식강함",
        "notes": "핵심만 간결하게, 두괄식",
    },
    "senior-colleague": {
        "register": "해요체",
        "formality": "보통",
        "notes": "동료 간 예의 유지, 과도한 격식 불필요",
    },
    "client-formal": {
        "register": "하십시오체",
        "formality": "격식강함",
        "notes": "외부 관계자 대상, 감정 표현 절제",
    },
}


def get_preset(name: str) -> PresetFields | None:
    """프리셋 이름으로 필드 딕셔너리를 조회한다. 없으면 None."""
    return ROLE_PRESETS.get(name)


def is_known_preset(name: str) -> bool:
    return name in ROLE_PRESETS
