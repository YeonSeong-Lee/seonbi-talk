"""카톡 원문 파서 단위 테스트 (AC1)."""

from __future__ import annotations

import pytest

from seonbi_talk.parser import ConversationTooLargeError, parse_kakao_text
from seonbi_talk.schemas import CONVERSATION_TEXT_MAX_CHARS


def test_format_a_pc_export_inline():
    raw = (
        "2024년 1월 15일 오후 3:22, 교수님 : 다음 주 미팅 가능하신가요?\n"
        "2024년 1월 15일 오후 3:23, 나 : 네 가능합니다 교수님"
    )
    messages = parse_kakao_text(raw)
    assert [m.speaker for m in messages] == ["교수님", "나"]
    assert messages[0].text == "다음 주 미팅 가능하신가요?"
    assert messages[1].is_self is True
    assert messages[0].is_self is False


def test_format_e_dot_date_variant():
    raw = "2024. 1. 15. 15:22, 팀장님 : 보고서 확인 부탁드립니다."
    messages = parse_kakao_text(raw)
    assert len(messages) == 1
    assert messages[0].speaker == "팀장님"
    assert messages[0].text == "보고서 확인 부탁드립니다."


def test_format_b_bracket_style():
    raw = "[교수님] [오후 3:22] 네, 확인했습니다."
    messages = parse_kakao_text(raw)
    assert messages[0].speaker == "교수님"
    assert messages[0].timestamp == "오후 3:22"
    assert messages[0].text == "네, 확인했습니다."


def test_format_c_two_line_mobile():
    raw = "교수님 오후 3:22\n다음 주 미팅 가능하신가요?"
    messages = parse_kakao_text(raw)
    assert messages[0].speaker == "교수님"
    assert messages[0].timestamp == "오후 3:22"
    assert messages[0].text == "다음 주 미팅 가능하신가요?"


def test_format_c_multiline_message_continuation():
    raw = "교수님 오후 3:22\n다음 주 미팅\n가능하신가요?"
    messages = parse_kakao_text(raw)
    assert len(messages) == 1
    assert messages[0].text == "다음 주 미팅\n가능하신가요?"


def test_format_d_simple_manual_paste():
    raw = "교수님: 다음 주 미팅 가능하신가요?\n나: 네 가능합니다"
    messages = parse_kakao_text(raw)
    assert [m.speaker for m in messages] == ["교수님", "나"]
    assert messages[1].text == "네 가능합니다"


def test_me_alias_recognized_as_self():
    raw = "교수님: 안녕하세요\nme: 안녕하세요 교수님"
    messages = parse_kakao_text(raw)
    assert messages[1].is_self is True


def test_date_separator_and_export_title_lines_skipped():
    raw = (
        "교수님님과 카카오톡 대화\n"
        "--------------- 2024년 1월 15일 ---------------\n"
        "교수님: 안녕하세요\n"
    )
    messages = parse_kakao_text(raw)
    assert len(messages) == 1
    assert messages[0].speaker == "교수님"


def test_nfc_normalization_applied():
    # 자모 분리형(NFD) 입력도 NFC 로 정규화되어 파싱된다.
    import unicodedata

    nfd_text = unicodedata.normalize("NFD", "교수님: 안녕하세요")
    messages = parse_kakao_text(nfd_text)
    assert messages[0].speaker == unicodedata.normalize("NFC", "교수님")


def test_empty_input_returns_empty_list():
    assert parse_kakao_text("") == []


def test_size_cap_raises():
    too_long = "가" * (CONVERSATION_TEXT_MAX_CHARS + 1)
    with pytest.raises(ConversationTooLargeError):
        parse_kakao_text(too_long)


def test_size_cap_boundary_ok():
    exactly_at_cap = "나: " + "가" * (CONVERSATION_TEXT_MAX_CHARS - 3)
    # 상한과 같으면 통과해야 한다.
    messages = parse_kakao_text(exactly_at_cap)
    assert len(messages) == 1
