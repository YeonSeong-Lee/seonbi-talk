"""FastMCP 서버 — thin 모드 recommend_replies / check_paste_safety 툴 등록.

전송은 Streamable HTTP 단일 지원(배포용)이며, stdio 는 로컬 개발용 진입점으로만
분리 제공한다 (구형 HTTP+SSE 미지원, 계획서 §4 Phase2 결정).
"""

from __future__ import annotations

import os
import sys
from typing import Any

from mcp.server.fastmcp import FastMCP

from seonbi_talk.guidance import build_recommend_guidance
from seonbi_talk.lint import check_paste_safety as run_paste_safety_lint
from seonbi_talk.schemas import ContactProfile, RecommendRepliesRequest
from seonbi_talk.thick.client import get_client
from seonbi_talk.thick.config import (
    get_daily_request_cap,
    get_request_timeout_seconds,
    get_thick_model,
    is_thick_mode_enabled,
)
from seonbi_talk.thick.generate import generate_candidates
from seonbi_talk.thick.rate_limit import DailyRequestCapExceededError

mcp_app: FastMCP = FastMCP(
    "seonbi-talk",
    instructions=(
        "카카오톡 등 격식 있는 상대와의 대화에서 존댓말 정확성과 데일 카네기 설득 원칙을 "
        "적용한 답변 후보를 추천하는 thin 가이던스 서버입니다. recommend_replies 는 완성된 "
        "답변을 반환하지 않고 가이던스만 반환하므로, 호출 후 호스트 LLM 이 candidates 를 "
        "직접 생성하고 반드시 check_paste_safety 를 호출해 안전성을 확인해야 합니다."
    ),
)


@mcp_app.tool(
    name="recommend_replies",
    description=(
        "격식 있는 상대(상사/교수 등)와의 카톡 대화에 대해 존댓말 정확성과 카네기 설득 "
        "원칙을 적용한 답변 가이던스를 반환한다. thin 계약: 완성된 답변 텍스트는 포함하지 "
        "않으며, 생성 후 check_paste_safety 호출을 지시한다."
    ),
)
def recommend_replies(
    conversation: list[dict[str, Any]] | str,
    situation: str,
    contact_profile: dict[str, Any] | None = None,
    tone: str | None = None,
    must_include: list[str] | None = None,
    must_avoid: list[str] | None = None,
    style_samples: list[str] | None = None,
    candidate_count: int | None = None,
) -> dict[str, Any]:
    request = RecommendRepliesRequest(
        conversation=conversation,
        contact_profile=(
            ContactProfile.model_validate(contact_profile) if contact_profile else None
        ),
        situation=situation,
        tone=tone,
        must_include=must_include or [],
        must_avoid=must_avoid or [],
        style_samples=style_samples or [],
        candidate_count=candidate_count,
    )

    if is_thick_mode_enabled():
        try:
            result = generate_candidates(
                get_client(),
                request,
                model=get_thick_model(),
                timeout_seconds=get_request_timeout_seconds(),
                daily_cap=get_daily_request_cap(),
            )
        except DailyRequestCapExceededError as exc:
            # AC10: 일일 요청 상한 도달 시 생성 거부 + 안내 메시지 (폴백하지 않음).
            return {"mode": "thick", "error": str(exc), "candidates": []}
        except Exception:  # noqa: BLE001 - thick 실패 시 thin 가이던스로 안전하게 폴백
            return build_recommend_guidance(request)
        return {
            "mode": "thick",
            "candidates": [candidate.model_dump() for candidate in result.candidates],
            "dropped_count": len(result.dropped),
        }

    return build_recommend_guidance(request)


@mcp_app.tool(
    name="check_paste_safety",
    description=(
        "초안 텍스트(본 서버 산출물뿐 아니라 타 AI 초안 포함)를 검사해 복붙 참사 위험 "
        "요소를 탐지하고, 위반을 제거한 클리닝본을 반환하는 독립 안전망 툴."
    ),
)
def check_paste_safety_tool(
    draft: str,
    contact_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    profile = ContactProfile.model_validate(contact_profile) if contact_profile else None
    register = profile.resolved_register() if profile is not None else None
    result = run_paste_safety_lint(draft, register=register)
    return result.model_dump()


def run_stdio() -> None:
    """로컬 개발용 stdio 진입점."""
    mcp_app.run(transport="stdio")


def run_http() -> None:
    """Streamable HTTP 진입점 (배포용, 단일 지원 전송)."""
    mcp_app.run(transport="streamable-http")


def main() -> None:
    transport = os.environ.get("SEONBI_TALK_TRANSPORT", "stdio")
    if len(sys.argv) > 1:
        transport = sys.argv[1]
    if transport == "stdio":
        run_stdio()
    elif transport in ("http", "streamable-http"):
        run_http()
    else:
        raise SystemExit(f"알 수 없는 transport: {transport} (stdio|http 중 선택)")


if __name__ == "__main__":
    main()
