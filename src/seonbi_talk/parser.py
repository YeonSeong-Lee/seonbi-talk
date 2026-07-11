"""카카오톡 내보내기/복붙 원문 텍스트 → 구조화 메시지 배열 파서 (AC1).

표준 라이브러리(re, unicodedata)만 사용. 형태소 분석기 사용 금지.
지원 포맷:
  A. PC 내보내기 인라인: "2024년 1월 15일 오후 3:22, 홍길동 : 메시지"
  E. 점 구분 날짜 변형: "2024. 1. 15. 15:22, 홍길동 : 메시지"
  B. 대괄호 포맷: "[홍길동] [오후 3:22] 메시지"
  C. 2줄 모바일 공유 포맷: "홍길동 오후 3:22" 헤더 줄 + 다음 줄이 메시지 본문
  D. 단순 수동 입력: "홍길동: 메시지" / "나: 메시지"
알 수 없는 줄은 직전 메시지의 연속(멀티라인 본문)으로 취급한다.
"""

from __future__ import annotations

import re
import unicodedata

from seonbi_talk.schemas import CONVERSATION_TEXT_MAX_CHARS, Message

# 날짜 구분선 / 내보내기 헤더 줄 — 메시지가 아니므로 건너뛴다.
_DATE_SEPARATOR_RE = re.compile(r"^-{3,}\s*\d{4}년\s*\d{1,2}월\s*\d{1,2}일.*-{3,}$")
_EXPORT_TITLE_RE = re.compile(r"^.+님과\s*카카오톡\s*대화$")
_SAVED_NOTICE_RE = re.compile(
    r"^\d{4}년\s*\d{1,2}월\s*\d{1,2}일\s*(?:오전|오후)\s*\d{1,2}:\d{2}(?::\d{2})?\s*저장한?\s*메시지$"
)

_FORMAT_A_RE = re.compile(
    r"^\d{4}년\s*\d{1,2}월\s*\d{1,2}일\s*(?:오전|오후)\s*\d{1,2}:\d{2},\s*"
    r"(?P<speaker>[^:]+?)\s*:\s*(?P<text>.*)$"
)
_FORMAT_E_RE = re.compile(
    r"^\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.\s*(?:오전|오후\s*)?\d{1,2}:\d{2},\s*"
    r"(?P<speaker>[^:]+?)\s*:\s*(?P<text>.*)$"
)
_FORMAT_B_RE = re.compile(
    r"^\[(?P<speaker>[^\]]+)\]\s*\[(?P<time>(?:오전|오후)\s*\d{1,2}:\d{2})\]\s*(?P<text>.*)$"
)
_FORMAT_C_HEADER_RE = re.compile(
    r"^(?P<speaker>[^\s:][^:]{0,30}?)\s+(?P<time>(?:오전|오후)\s*\d{1,2}:\d{2})$"
)
_FORMAT_D_RE = re.compile(r"^(?P<speaker>[^\s:][^:]{0,30}?)\s*:\s*(?P<text>.+)$")

_NON_MESSAGE_LINE_MATCHERS = (_DATE_SEPARATOR_RE, _EXPORT_TITLE_RE, _SAVED_NOTICE_RE)


class ConversationTooLargeError(ValueError):
    """카톡 원문 입력이 크기 상한을 초과했을 때 발생."""


def parse_kakao_text(raw: str) -> list[Message]:
    """카톡 원문 문자열을 list[Message] 로 정규화한다."""
    normalized = unicodedata.normalize("NFC", raw)
    if len(normalized) > CONVERSATION_TEXT_MAX_CHARS:
        raise ConversationTooLargeError(
            f"카톡 원문이 상한({CONVERSATION_TEXT_MAX_CHARS}자)을 초과했습니다."
        )

    messages: list[Message] = []
    pending_header: tuple[str, str] | None = None

    for line in normalized.splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        if any(pattern.match(stripped) for pattern in _NON_MESSAGE_LINE_MATCHERS):
            pending_header = None
            continue

        m = _FORMAT_A_RE.match(stripped)
        if m:
            pending_header = None
            messages.append(Message(speaker=m["speaker"].strip(), text=m["text"].strip()))
            continue

        m = _FORMAT_E_RE.match(stripped)
        if m:
            pending_header = None
            messages.append(Message(speaker=m["speaker"].strip(), text=m["text"].strip()))
            continue

        m = _FORMAT_B_RE.match(stripped)
        if m:
            pending_header = None
            messages.append(
                Message(
                    speaker=m["speaker"].strip(),
                    text=m["text"].strip(),
                    timestamp=m["time"].strip(),
                )
            )
            continue

        m = _FORMAT_C_HEADER_RE.match(stripped)
        if m:
            pending_header = (m["speaker"].strip(), m["time"].strip())
            continue

        if pending_header is not None:
            speaker, time = pending_header
            messages.append(Message(speaker=speaker, text=stripped, timestamp=time))
            pending_header = None
            continue

        m = _FORMAT_D_RE.match(stripped)
        if m:
            messages.append(Message(speaker=m["speaker"].strip(), text=m["text"].strip()))
            continue

        # 알려진 포맷에 걸리지 않는 줄 = 직전 메시지의 멀티라인 연속으로 취급.
        if messages:
            messages[-1] = messages[-1].model_copy(
                update={"text": f"{messages[-1].text}\n{stripped}"}
            )

    return messages
