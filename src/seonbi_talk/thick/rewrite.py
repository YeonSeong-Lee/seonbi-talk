"""cleaned_text LLM 재작성 옵션 (thick 전용) — 룰 기반 클리닝 대신 자연스러운 재작성.

check_paste_safety 의 cleaned_text 는 룰 기반 best-effort 이다. thick 모드에서는
위반 사유를 모델에 전달해 자연스럽게 재작성하는 옵션을 추가로 제공한다.
"""

from __future__ import annotations

from typing import Any, Protocol

from seonbi_talk.lint import Violation
from seonbi_talk.schemas import Register


class _MessagesClient(Protocol):
    def create(self, **kwargs: Any) -> Any: ...


class _AnthropicLikeClient(Protocol):
    messages: _MessagesClient

    def with_options(self, **kwargs: Any) -> _AnthropicLikeClient: ...


def llm_rewrite_cleaned_text(
    client: _AnthropicLikeClient,
    draft: str,
    violations: list[Violation],
    *,
    register: Register | None,
    model: str,
    timeout_seconds: float,
) -> str:
    """위반 사유를 반영해 draft 를 자연스럽게 재작성한 텍스트를 반환한다."""
    reasons = "; ".join(f"{v.id}: {v.reason}" for v in violations)
    register_note = f" {register.value} 종결어미를 일관되게 유지하세요." if register else ""
    system_prompt = (
        "아래 초안에서 지적된 위반 요소만 제거·수정하고, 그 외 의미와 내용은 그대로 "
        "유지해 자연스러운 카카오톡 메시지로 재작성하세요. 메타 발화·라벨·설명 없이 "
        f"전송 가능한 메시지 본문만 반환하세요.{register_note}"
    )
    response = client.with_options(timeout=timeout_seconds).messages.create(
        model=model,
        max_tokens=1024,
        system=system_prompt,
        messages=[
            {
                "role": "user",
                "content": f"초안: {draft}\n위반 사유: {reasons}",
            }
        ],
    )
    for block in response.content:
        if getattr(block, "type", None) == "text":
            return block.text
    return draft
