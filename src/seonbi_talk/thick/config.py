"""thick 모드 설정 — 전부 환경변수로 제어 (계획서 §3, §4 Phase4)."""

from __future__ import annotations

import os

THICK_MODEL_DEFAULT = "claude-sonnet-5"
DAILY_REQUEST_CAP_DEFAULT = 50
REQUEST_TIMEOUT_SECONDS_DEFAULT = 60
MAX_REGENERATIONS = 2

MAX_SCREENSHOTS = 3
MAX_SCREENSHOT_BYTES = 5 * 1024 * 1024  # 장당 5MB 상한


def is_thick_mode_enabled() -> bool:
    """ANTHROPIC_API_KEY 존재 여부로 thick 모드 활성화를 판정한다."""
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def get_thick_model() -> str:
    return os.environ.get("THICK_MODEL", THICK_MODEL_DEFAULT)


def get_daily_request_cap() -> int:
    raw = os.environ.get("DAILY_REQUEST_CAP")
    if raw is None:
        return DAILY_REQUEST_CAP_DEFAULT
    try:
        return int(raw)
    except ValueError:
        return DAILY_REQUEST_CAP_DEFAULT


def get_request_timeout_seconds() -> float:
    raw = os.environ.get("THICK_TIMEOUT_SECONDS")
    if raw is None:
        return float(REQUEST_TIMEOUT_SECONDS_DEFAULT)
    try:
        return float(raw)
    except ValueError:
        return float(REQUEST_TIMEOUT_SECONDS_DEFAULT)
