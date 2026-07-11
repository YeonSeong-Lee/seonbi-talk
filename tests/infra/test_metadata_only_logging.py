"""메타데이터 전용 로깅 검증 (계획서 §4 Phase5 #3, 무저장 원칙).

1) logging_config 모듈 자체가 화이트리스트 필드만 로그로 내보내는지.
2) 회귀 가드: src/ 전체를 스캔해 conversation/draft/contact_profile/
   style_samples 등 사용자 콘텐츠로 보이는 변수명이 logging.*(...)/print(...)
   호출부 인자로 등장하지 않는지 — 향후 누군가 실수로 대화 내용을 로그에
   찍는 회귀를 잡아낸다.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from seonbi_talk.logging_config import (
    ALLOWED_METADATA_FIELDS,
    configure_metadata_logging,
    log_request_metadata,
)

SRC_ROOT = Path(__file__).resolve().parents[2] / "src" / "seonbi_talk"

# 사용자 콘텐츠로 간주해 로그 호출 인자에 등장하면 안 되는 이름들.
_SENSITIVE_NAMES = {
    "conversation",
    "draft",
    "contact_profile",
    "style_samples",
    "must_include",
    "must_avoid",
    "notes",
    "cleaned_text",
}
_LOG_CALL_ROOTS = {"logging", "logger", "print"}


def test_log_request_metadata_emits_only_whitelisted_fields(capsys) -> None:
    logger = configure_metadata_logging()
    log_request_metadata(
        method="POST",
        path="/mcp",
        status_code=200,
        duration_ms=12.3,
        client_ip="10.0.0.1",
        logger=logger,
    )
    output = capsys.readouterr().out
    for field in ("method=POST", "path=/mcp", "status=200", "client_ip=10.0.0.1"):
        assert field in output


def test_no_source_file_logs_user_content() -> None:
    offenders: list[str] = []
    for path in SRC_ROOT.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            callee = node.func
            root_name = None
            if isinstance(callee, ast.Attribute):
                cur = callee
                while isinstance(cur, ast.Attribute):
                    cur = cur.value
                if isinstance(cur, ast.Name):
                    root_name = cur.id
            elif isinstance(callee, ast.Name):
                root_name = callee.id
            if root_name not in _LOG_CALL_ROOTS:
                continue
            for arg in list(node.args) + [kw.value for kw in node.keywords]:
                if isinstance(arg, ast.Name) and arg.id in _SENSITIVE_NAMES:
                    offenders.append(f"{path}:{node.lineno}: {root_name}(...) passes {arg.id!r}")
                if isinstance(arg, ast.Attribute) and arg.attr in _SENSITIVE_NAMES:
                    offenders.append(f"{path}:{node.lineno}: {root_name}(...) passes .{arg.attr}")

    assert not offenders, "사용자 콘텐츠가 로그 호출에 전달됨:\n" + "\n".join(offenders)


def test_allowed_metadata_fields_has_no_content_fields() -> None:
    assert _SENSITIVE_NAMES.isdisjoint(ALLOWED_METADATA_FIELDS)


# ── F6: app.py 실통합 (죽은 코드가 아니라 실제로 호출되는지) ──────────────


@pytest.fixture(autouse=True)
def _reset_mcp_session_manager():
    """FastMCP 는 세션 매니저를 mcp_app 싱글턴에 lazy 캐싱하고 .run() 은 인스턴스당
    한 번만 허용한다 — 테스트마다 새 앱을 만들므로 매번 리셋해 격리한다."""
    from seonbi_talk.server import mcp_app

    mcp_app._session_manager = None
    yield
    mcp_app._session_manager = None


def test_create_app_calls_configure_metadata_logging(monkeypatch: pytest.MonkeyPatch) -> None:
    import seonbi_talk.app as app_module

    monkeypatch.setenv("PUBLIC_URL", "http://localhost:8000")
    calls: list[bool] = []
    monkeypatch.setattr(app_module, "configure_metadata_logging", lambda: calls.append(True))

    app_module.create_app(auth_mode="none")
    assert calls == [True]


def test_metadata_logging_middleware_logs_every_request(monkeypatch: pytest.MonkeyPatch) -> None:
    import seonbi_talk.logging_config as logging_config_module
    from seonbi_talk.app import create_app

    monkeypatch.setenv("PUBLIC_URL", "http://localhost:8000")
    logged: list[dict] = []
    monkeypatch.setattr(
        logging_config_module, "log_request_metadata", lambda **kwargs: logged.append(kwargs)
    )

    app = create_app(auth_mode="none")
    with TestClient(app) as client:
        client.get("/nonexistent-path")

    assert len(logged) == 1
    record = logged[0]
    assert record["method"] == "GET"
    assert record["path"] == "/nonexistent-path"
    assert record["status_code"] == 404
    assert isinstance(record["duration_ms"], float)
    assert "client_ip" in record
