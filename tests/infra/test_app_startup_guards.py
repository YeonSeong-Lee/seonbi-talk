"""F5(forwarded_allow_ips/access_log) + F8(AUTH_MODE=none 공개배포 가드) — app.py."""

from __future__ import annotations

import pytest

from seonbi_talk.auth.config import AuthConfigError


@pytest.fixture(autouse=True)
def _reset_mcp_session_manager():
    """FastMCP 는 세션 매니저를 mcp_app 싱글턴에 lazy 캐싱하고 .run() 은 인스턴스당
    한 번만 허용한다 — 테스트마다 새 앱을 만들므로 매번 리셋해 격리한다."""
    from seonbi_talk.server import mcp_app

    mcp_app._session_manager = None
    yield
    mcp_app._session_manager = None


# ── F8: AUTH_MODE=none 공개배포 가드 ───────────────────────────────────────


def test_auth_mode_none_with_public_url_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    from seonbi_talk.app import create_app

    monkeypatch.setenv("PUBLIC_URL", "https://seonbi.example.com")
    monkeypatch.delenv("I_UNDERSTAND_NO_AUTH", raising=False)
    with pytest.raises(AuthConfigError):
        create_app(auth_mode="none")


def test_auth_mode_none_with_public_url_override_allowed(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from seonbi_talk.app import create_app

    monkeypatch.setenv("PUBLIC_URL", "https://seonbi.example.com")
    monkeypatch.setenv("I_UNDERSTAND_NO_AUTH", "1")
    with caplog.at_level("WARNING", logger="seonbi_talk.app"):
        create_app(auth_mode="none")
    assert any("I_UNDERSTAND_NO_AUTH" in record.message for record in caplog.records)


def test_auth_mode_none_with_localhost_public_url_allowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from seonbi_talk.app import create_app

    monkeypatch.setenv("PUBLIC_URL", "http://localhost:8000")
    monkeypatch.delenv("I_UNDERSTAND_NO_AUTH", raising=False)
    create_app(auth_mode="none")  # 로컬 주소면 가드 없이 통과해야 한다.


def test_auth_mode_none_without_public_url_defaults_to_local(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from seonbi_talk.app import create_app

    monkeypatch.delenv("PUBLIC_URL", raising=False)
    monkeypatch.delenv("I_UNDERSTAND_NO_AUTH", raising=False)
    create_app(auth_mode="none")  # PUBLIC_URL 미설정 시 기본값(localhost) 이라 통과.


# ── F5: uvicorn.run 에 forwarded_allow_ips / access_log 전달 ──────────────


def test_run_passes_trusted_proxy_ips_and_disables_access_log(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import seonbi_talk.app as app_module

    monkeypatch.setenv("AUTH_MODE", "none")
    monkeypatch.delenv("PUBLIC_URL", raising=False)
    monkeypatch.delenv("TRUSTED_PROXY_IPS", raising=False)

    captured: dict = {}

    def fake_run(app, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(app_module.uvicorn, "run", fake_run)

    app_module.run()

    assert captured["access_log"] is False
    assert captured["proxy_headers"] is True
    assert captured["forwarded_allow_ips"] == "*"


def test_run_respects_trusted_proxy_ips_override(monkeypatch: pytest.MonkeyPatch) -> None:
    import seonbi_talk.app as app_module

    monkeypatch.setenv("AUTH_MODE", "none")
    monkeypatch.delenv("PUBLIC_URL", raising=False)
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "10.0.0.5")

    captured: dict = {}

    def fake_run(app, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(app_module.uvicorn, "run", fake_run)

    app_module.run()

    assert captured["forwarded_allow_ips"] == "10.0.0.5"
