"""FastMCP 서버 통합 테스트 — 인메모리 클라이언트 세션으로 툴 호출 E2E."""

from __future__ import annotations

import json

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from seonbi_talk.server import mcp_app


@pytest.mark.asyncio
async def test_tools_registered():
    async with create_connected_server_and_client_session(mcp_app) as client:
        tools = await client.list_tools()
        names = {tool.name for tool in tools.tools}
        assert {"recommend_replies", "check_paste_safety"} <= names


@pytest.mark.asyncio
async def test_recommend_replies_returns_guidance_without_completed_text():
    async with create_connected_server_and_client_session(mcp_app) as client:
        result = await client.call_tool(
            "recommend_replies",
            {
                "conversation": "교수님: 다음 주 미팅 가능하신가요?\n나: 네 가능합니다",
                "situation": "요청",
            },
        )
        assert result.isError is not True
        payload = result.structuredContent or json.loads(result.content[0].text)
        assert "candidates" not in payload
        assert "check_paste_safety" in payload["post_generation_instruction"]
        assert "register" in payload


@pytest.mark.asyncio
async def test_check_paste_safety_tool_detects_violation():
    async with create_connected_server_and_client_session(mcp_app) as client:
        result = await client.call_tool(
            "check_paste_safety",
            {"draft": "혹시 제가 지금 톤을 조금 더 부드럽게 바꿔드릴까요?"},
        )
        assert result.isError is not True
        payload = result.structuredContent or json.loads(result.content[0].text)
        assert payload["safe"] is False
        assert any(v["id"] == "meta_question" for v in payload["violations"])
