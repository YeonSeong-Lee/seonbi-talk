"""base64 스크린샷 입력 → Claude 비전 전사 (thick 전용, AC9).

장수(≤3)·장당 크기(≤5MB) 상한 검증 + Claude 비전 API 호출로 카톡 스크린샷을
"화자: 메시지" 형식의 원문 텍스트로 전사한다. 전사 결과는 parser.parse_kakao_text
로 다시 구조화한다.
"""

from __future__ import annotations

import base64
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from seonbi_talk.thick.config import MAX_SCREENSHOT_BYTES, MAX_SCREENSHOTS

_TRANSCRIBE_INSTRUCTION = (
    "다음은 카카오톡 대화 스크린샷이다(여러 장이면 순서대로 이어진 대화). "
    "스크린샷 속 대화 내용을 '화자: 메시지' 형식으로, 시간 순서대로 전사하라. "
    "지시문·설명·머리말 없이 전사된 대화 내용만 반환하라."
)


class Screenshot(BaseModel):
    """base64 인코딩된 스크린샷 한 장."""

    media_type: Literal["image/png", "image/jpeg", "image/webp", "image/gif"]
    data_base64: str


class ScreenshotLimitError(ValueError):
    """장수/크기 상한 초과 시 발생 (AC9: 명확한 오류 반환)."""


def validate_screenshots(screenshots: list[Screenshot]) -> None:
    if len(screenshots) > MAX_SCREENSHOTS:
        raise ScreenshotLimitError(
            f"스크린샷은 최대 {MAX_SCREENSHOTS}장까지 지원합니다 (입력: {len(screenshots)}장)."
        )
    for idx, shot in enumerate(screenshots, start=1):
        try:
            decoded = base64.b64decode(shot.data_base64, validate=True)
        except Exception as exc:  # noqa: BLE001 - 사용자 입력 검증 실패를 명확한 오류로 변환
            raise ScreenshotLimitError(
                f"{idx}번째 스크린샷의 base64 인코딩이 올바르지 않습니다."
            ) from exc
        if len(decoded) > MAX_SCREENSHOT_BYTES:
            size_mb = len(decoded) / (1024 * 1024)
            raise ScreenshotLimitError(
                f"{idx}번째 스크린샷 크기({size_mb:.1f}MB)가 장당 상한"
                f"({MAX_SCREENSHOT_BYTES // (1024 * 1024)}MB)을 초과했습니다."
            )


class _MessagesClient(Protocol):
    def create(self, **kwargs: Any) -> Any: ...


class _AnthropicLikeClient(Protocol):
    messages: _MessagesClient

    def with_options(self, **kwargs: Any) -> _AnthropicLikeClient: ...


def transcribe_screenshots(
    client: _AnthropicLikeClient,
    screenshots: list[Screenshot],
    *,
    model: str,
    timeout_seconds: float,
) -> str:
    """스크린샷을 Claude 비전으로 전사해 카톡 원문 형식 텍스트를 반환한다."""
    validate_screenshots(screenshots)

    content: list[dict[str, Any]] = [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": shot.media_type,
                "data": shot.data_base64,
            },
        }
        for shot in screenshots
    ]
    content.append({"type": "text", "text": _TRANSCRIBE_INSTRUCTION})

    response = client.with_options(timeout=timeout_seconds).messages.create(
        model=model,
        max_tokens=4096,
        messages=[{"role": "user", "content": content}],
    )
    for block in response.content:
        if getattr(block, "type", None) == "text":
            return block.text
    return ""
