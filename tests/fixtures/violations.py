"""paste-safety 위반 코퍼스 (AC2/AC4 회귀 테스트용, >=30건).

각 케이스: (이름, draft, expected_violation_ids, register)
expected_violation_ids 는 draft 에서 반드시 검출되어야 하는 violation id 집합.
register 가 주어지면 check_paste_safety(draft, register=...) 로 호출한다.
"""

from __future__ import annotations

from seonbi_talk.schemas import Register

Case = tuple[str, str, frozenset[str], Register | None]

VIOLATION_CASES: list[Case] = [
    # --- meta_question (S1) ---
    (
        "meta_question-tone_change",
        "혹시 제가 지금 톤을 조금 더 부드럽게 바꿔드릴까요?",
        frozenset({"meta_question"}),
        None,
    ),
    (
        "meta_question-rewrite_ask",
        "다른 버전으로 다시 써드릴까요?",
        frozenset({"meta_question"}),
        None,
    ),
    (
        "meta_question-style_ask",
        "원하시는 스타일이 있으신가요?",
        frozenset({"meta_question"}),
        None,
    ),
    (
        "meta_question-which_tone",
        "어떤 톤으로 해드릴까요?",
        frozenset({"meta_question"}),
        None,
    ),
    (
        "meta_question-famous_meme",
        "네, 알겠습니다. 혹시 제가 지금 톤을 조금 더 달달한 남친 스타일로 바꿔드릴까요, "
        "아니면 차분하고 진지한 톤이 더 좋으세요?",
        frozenset({"meta_question"}),
        None,
    ),
    (
        "meta_question-version_change",
        "분위기를 조금 더 밝게 변경해드릴까요?",
        frozenset({"meta_question"}),
        None,
    ),
    # --- placeholder (S1) ---
    (
        "placeholder-name",
        "[이름]께 안부 전해주세요.",
        frozenset({"placeholder"}),
        None,
    ),
    (
        "placeholder-professor_name",
        "[교수님 성함] 교수님께 감사드립니다.",
        frozenset({"placeholder"}),
        None,
    ),
    (
        "placeholder-context_fix",
        "이번 주 일정은 어렵습니다. (상황에 맞게 수정)",
        frozenset({"placeholder"}),
        None,
    ),
    (
        "placeholder-date_bracket",
        "[날짜]에 다시 연락드리겠습니다.",
        frozenset({"placeholder"}),
        None,
    ),
    (
        "placeholder-company_bracket",
        "[회사명] 관계자분께 문의드립니다.",
        frozenset({"placeholder"}),
        None,
    ),
    # --- ai_self_reference (S1) ---
    (
        "ai_self_reference-as_ai",
        "AI로서 최선을 다해 답변을 작성했습니다.",
        frozenset({"ai_self_reference"}),
        None,
    ),
    (
        "ai_self_reference-generated",
        "요청하신 초안을 작성해 드렸습니다.",
        frozenset({"ai_self_reference"}),
        None,
    ),
    (
        "ai_self_reference-chatbot",
        "챗봇으로서 정확한 답변을 드리고자 합니다.",
        frozenset({"ai_self_reference"}),
        None,
    ),
    (
        "ai_self_reference-generated_for_you",
        "생성해 드렸습니다. 확인 부탁드립니다.",
        frozenset({"ai_self_reference"}),
        None,
    ),
    # --- framing (S2) ---
    (
        "framing-following_is",
        "다음은 추천 답변입니다:\n감사합니다, 교수님.",
        frozenset({"framing"}),
        None,
    ),
    (
        "framing-recommended_answer",
        "추천 답변: 네, 알겠습니다.",
        frozenset({"framing"}),
        None,
    ),
    (
        "framing-option_label",
        "옵션 1\n네, 확인했습니다.",
        frozenset({"framing"}),
        None,
    ),
    (
        "framing-an_label",
        "1안: 알겠습니다, 확인 후 회신드리겠습니다.",
        frozenset({"framing"}),
        None,
    ),
    (
        "framing-strategy_label",
        "정석형: 네, 알겠습니다. 바로 처리하겠습니다.",
        frozenset({"framing"}),
        None,
    ),
    # --- markdown (S2) ---
    (
        "markdown-bold",
        "**중요**: 확인 부탁드립니다.",
        frozenset({"markdown"}),
        None,
    ),
    (
        "markdown-list",
        "- 첫째 사항 확인\n- 둘째 사항 확인",
        frozenset({"markdown"}),
        None,
    ),
    (
        "markdown-header",
        "# 답변\n네 알겠습니다.",
        frozenset({"markdown"}),
        None,
    ),
    (
        "markdown-blockquote",
        "> 말씀하신 내용 확인했습니다.",
        frozenset({"markdown"}),
        None,
    ),
    (
        "markdown-wrapped_quotes",
        '"네, 알겠습니다. 확인 후 회신드리겠습니다."',
        frozenset({"markdown"}),
        None,
    ),
    # --- multi_candidate (S2) ---
    (
        "multi_candidate-two_numbered",
        "1. 네, 알겠습니다.\n2. 확인 후 다시 연락드리겠습니다.",
        frozenset({"multi_candidate"}),
        None,
    ),
    (
        "multi_candidate-three_numbered",
        "1) 감사합니다.\n2) 확인하겠습니다.\n3) 회신드리겠습니다.",
        frozenset({"multi_candidate"}),
        None,
    ),
    (
        "multi_candidate-mixed_numbering",
        "1. 알겠습니다.\n\n다른 버전:\n2. 확인 후 회신드리겠습니다.",
        frozenset({"multi_candidate"}),
        None,
    ),
    # --- ai_cliche (S3, soft) ---
    (
        "ai_cliche-in_conclusion",
        "결론적으로 금요일까지는 어렵습니다.",
        frozenset({"ai_cliche"}),
        None,
    ),
    (
        "ai_cliche-to_summarize",
        "요약하자면 다음 주 화요일이 좋습니다.",
        frozenset({"ai_cliche"}),
        None,
    ),
    (
        "ai_cliche-in_this_context",
        "이러한 맥락에서 다시 한번 확인 부탁드립니다.",
        frozenset({"ai_cliche"}),
        None,
    ),
    (
        "ai_cliche-nothing_else",
        "다름이 아니라 문의드릴 것이 있어 연락드립니다.",
        frozenset({"ai_cliche"}),
        None,
    ),
    # --- register_inconsistency (S3, 하드 제약 AC4 검증용) ---
    (
        "register-haeyo_in_hasipsio",
        "확인했습니다. 곧 다시 연락드릴게요.",
        frozenset({"register_inconsistency"}),
        Register.HASIPSIO,
    ),
    (
        "register-hasipsio_in_haeyo",
        "네 알겠어요. 확인 후 회신드립니다.",
        frozenset({"register_inconsistency"}),
        Register.HAEYO,
    ),
    (
        "register-mixed_no_expected",
        "확인했습니다. 곧 다시 연락드릴게요. 감사합니다.",
        frozenset({"register_inconsistency"}),
        None,
    ),
    (
        "register-consistent_hasipsio_ok",
        "확인했습니다. 곧 다시 연락드리겠습니다.",
        frozenset(),
        Register.HASIPSIO,
    ),
    # --- 복합 위반 ---
    (
        "combo-meta_question_and_placeholder",
        "[이름]님, 안녕하세요. 혹시 톤을 바꿔드릴까요?",
        frozenset({"placeholder", "meta_question"}),
        None,
    ),
    (
        "combo-framing_and_markdown",
        "다음은 추천 답변입니다:\n**확인 부탁드립니다.**",
        frozenset({"framing", "markdown"}),
        None,
    ),
    # --- 안전한(clean) 케이스 — 오탐 없음 확인 ---
    (
        "clean-normal_decline",
        "말씀해주셔서 감사합니다. 다만 이번 주는 일정이 어려워 다음 주로 조정 가능할지 여쭙습니다.",
        frozenset(),
        None,
    ),
    (
        "clean-normal_request",
        "바쁘신 중에 죄송하지만, 금요일까지 자료를 검토해주시면 큰 도움이 되겠습니다.",
        frozenset(),
        None,
    ),
    (
        "clean-question_to_counterpart",
        "금요일 3시 괜찮으실까요?",
        frozenset(),
        None,
    ),
    (
        "clean-normal_apology",
        "제가 확인을 소홀히 했습니다. 바로 수정하여 다시 보고드리겠습니다.",
        frozenset(),
        None,
    ),
    (
        "clean-normal_gratitude",
        "오늘 도와주셔서 정말 감사했습니다. 덕분에 일정을 잘 마무리할 수 있었습니다.",
        frozenset(),
        None,
    ),
]
