"""F4: JWT_SECRET 강도/플레이스홀더 검증 (auth/config.py) — 약한 시크릿으로 기동 거부."""

from __future__ import annotations

import pytest

from seonbi_talk.auth.config import AuthConfigError, load_settings


def _set_base_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OAUTH_USER_ID", "admin")
    monkeypatch.setenv(
        "OAUTH_PASSWORD_HASH",
        "$2b$12$abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRS",
    )


def test_short_jwt_secret_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_base_env(monkeypatch)
    monkeypatch.setenv("JWT_SECRET", "too-short")
    with pytest.raises(AuthConfigError):
        load_settings()


def test_placeholder_jwt_secret_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_base_env(monkeypatch)
    # .env.example 의 기본 플레이스홀더 값과 동일한 패턴 (길이는 32자 이상이어도 거부되어야 함).
    monkeypatch.setenv("JWT_SECRET", "CHANGE_ME_use_openssl_rand_hex_32")
    with pytest.raises(AuthConfigError):
        load_settings()


def test_placeholder_jwt_secret_rejected_case_insensitive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_base_env(monkeypatch)
    monkeypatch.setenv("JWT_SECRET", "change_me_" + "x" * 30)
    with pytest.raises(AuthConfigError):
        load_settings()


def test_valid_jwt_secret_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_base_env(monkeypatch)
    secret = "a" * 32
    monkeypatch.setenv("JWT_SECRET", secret)
    settings = load_settings()
    assert settings.jwt_secret == secret
