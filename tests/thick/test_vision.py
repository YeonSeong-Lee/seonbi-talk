"""스크린샷 상한·전사 테스트 (AC9)."""

from __future__ import annotations

import base64

import pytest

from seonbi_talk.thick.vision import (
    Screenshot,
    ScreenshotLimitError,
    transcribe_screenshots,
    validate_screenshots,
)
from tests.thick.fakes import FakeClient, FakeMessages, text_response


def _shot(size_bytes: int = 10) -> Screenshot:
    return Screenshot(
        media_type="image/png",
        data_base64=base64.b64encode(b"x" * size_bytes).decode(),
    )


def test_validate_screenshots_ok_within_limits():
    validate_screenshots([_shot(), _shot(), _shot()])  # 3장, 통과해야 함


def test_validate_screenshots_rejects_too_many():
    with pytest.raises(ScreenshotLimitError, match="최대 3장"):
        validate_screenshots([_shot(), _shot(), _shot(), _shot()])


def test_validate_screenshots_rejects_oversized():
    oversized = _shot(size_bytes=6 * 1024 * 1024)
    with pytest.raises(ScreenshotLimitError, match="상한"):
        validate_screenshots([oversized])


def test_validate_screenshots_rejects_invalid_base64():
    bad = Screenshot(media_type="image/png", data_base64="not-valid-base64-!!!")
    with pytest.raises(ScreenshotLimitError):
        validate_screenshots([bad])


def test_transcribe_screenshots_returns_text():
    transcript = "교수님: 안녕하세요\n나: 네 안녕하세요"
    client = FakeClient(messages=FakeMessages([text_response(transcript)]))
    result = transcribe_screenshots(
        client, [_shot()], model="claude-sonnet-5", timeout_seconds=30
    )
    assert "교수님" in result
    assert client.with_options_calls == [{"timeout": 30}]
