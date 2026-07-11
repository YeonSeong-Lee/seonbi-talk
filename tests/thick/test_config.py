"""thick 모드 설정 (환경변수 기반) 테스트."""

from __future__ import annotations

from seonbi_talk.thick import config


def test_thick_mode_disabled_without_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert config.is_thick_mode_enabled() is False


def test_thick_mode_enabled_with_api_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-key")
    assert config.is_thick_mode_enabled() is True


def test_thick_model_default(monkeypatch):
    monkeypatch.delenv("THICK_MODEL", raising=False)
    assert config.get_thick_model() == config.THICK_MODEL_DEFAULT


def test_thick_model_override(monkeypatch):
    monkeypatch.setenv("THICK_MODEL", "claude-opus-4-8")
    assert config.get_thick_model() == "claude-opus-4-8"


def test_daily_request_cap_default(monkeypatch):
    monkeypatch.delenv("DAILY_REQUEST_CAP", raising=False)
    assert config.get_daily_request_cap() == config.DAILY_REQUEST_CAP_DEFAULT


def test_daily_request_cap_override(monkeypatch):
    monkeypatch.setenv("DAILY_REQUEST_CAP", "5")
    assert config.get_daily_request_cap() == 5


def test_daily_request_cap_invalid_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("DAILY_REQUEST_CAP", "not-a-number")
    assert config.get_daily_request_cap() == config.DAILY_REQUEST_CAP_DEFAULT


def test_request_timeout_override(monkeypatch):
    monkeypatch.setenv("THICK_TIMEOUT_SECONDS", "30")
    assert config.get_request_timeout_seconds() == 30.0
