"""thick 모듈 테스트용 Anthropic SDK 페이크 — 실제 API 호출 없이 인터페이스만 흉내낸다."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class FakeTextBlock:
    text: str
    type: str = "text"


@dataclass
class FakeResponse:
    content: list[FakeTextBlock]


class FakeMessages:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> FakeResponse:
        self.calls.append(kwargs)
        if not self._responses:
            raise AssertionError("FakeMessages: 준비된 응답보다 많은 create() 호출 발생")
        return self._responses.pop(0)


@dataclass
class FakeClient:
    messages: FakeMessages
    with_options_calls: list[dict[str, Any]] = field(default_factory=list)

    def with_options(self, **kwargs: Any) -> FakeClient:
        self.with_options_calls.append(kwargs)
        return self


def candidate_json_response(
    text: str,
    *,
    strategy_label: str = "정석형",
    tone_label: str = "정중",
    carnegie_principles: list[str] | None = None,
    rationale: str = "테스트 근거",
) -> FakeResponse:
    payload = {
        "text": text,
        "strategy_label": strategy_label,
        "tone_label": tone_label,
        "carnegie_principles": carnegie_principles or ["테스트 원칙"],
        "rationale": rationale,
    }
    return FakeResponse(content=[FakeTextBlock(text=json.dumps(payload, ensure_ascii=False))])


def candidates_json_response(texts: list[str]) -> FakeResponse:
    payload = {
        "candidates": [
            {
                "text": text,
                "strategy_label": "정석형",
                "tone_label": "정중",
                "carnegie_principles": ["테스트 원칙"],
                "rationale": "테스트 근거",
            }
            for text in texts
        ]
    }
    return FakeResponse(content=[FakeTextBlock(text=json.dumps(payload, ensure_ascii=False))])


def text_response(text: str) -> FakeResponse:
    return FakeResponse(content=[FakeTextBlock(text=text)])
