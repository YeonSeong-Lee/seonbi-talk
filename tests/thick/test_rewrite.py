"""cleaned_text LLM 재작성 옵션 테스트."""

from __future__ import annotations

from seonbi_talk.lint import check_paste_safety
from seonbi_talk.schemas import Register
from seonbi_talk.thick.rewrite import llm_rewrite_cleaned_text
from tests.thick.fakes import FakeClient, FakeMessages, text_response


def test_llm_rewrite_cleaned_text_uses_violation_reasons():
    draft = "혹시 제가 지금 톤을 바꿔드릴까요? 확인 부탁드립니다."
    lint_result = check_paste_safety(draft)
    client = FakeClient(
        messages=FakeMessages([text_response("확인 부탁드립니다.")])
    )

    rewritten = llm_rewrite_cleaned_text(
        client,
        draft,
        lint_result.violations,
        register=Register.HASIPSIO,
        model="claude-sonnet-5",
        timeout_seconds=20,
    )

    assert rewritten == "확인 부탁드립니다."
    call = client.messages.calls[0]
    assert "meta_question" in call["messages"][0]["content"]
    assert "하십시오체" in call["system"]
    assert client.with_options_calls == [{"timeout": 20}]
