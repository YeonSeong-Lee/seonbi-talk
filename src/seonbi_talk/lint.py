"""paste-safety lint 엔진 + check_paste_safety 순수 로직.

draft(text) -> {safe, violations[{id, severity, span, reason, suggestion}], cleaned_text}

과교정 방지(계획서 im-not-ai 교훈 #3): cleaned_text 가 원문 대비 변경률
30% 초과 시 경고(soft violation 추가), 50% 초과 시 클리닝을 포기하고
cleaned_text=원문, safe=False.
"""

from __future__ import annotations

import re
import unicodedata

from pydantic import BaseModel

from seonbi_talk.patterns import (
    HAEYO_ENDING_RE,
    HASIPSIO_ENDING_RE,
    NUMBERED_LINE_RE,
    PASTE_SAFETY_PATTERNS,
    SENTENCE_SPLIT_RE,
    Severity,
)
from seonbi_talk.schemas import Register

# 자동 클리닝(스팬 제거) 대상 — multi_candidate/ai_cliche/register 는 자동 삭제하지 않는다.
_AUTO_CLEANABLE_IDS = {"meta_question", "placeholder", "ai_self_reference", "framing", "markdown"}

_OVER_CORRECTION_WARN_RATIO = 0.3
_OVER_CORRECTION_ABANDON_RATIO = 0.5


class Violation(BaseModel):
    id: str
    severity: Severity
    span: str
    start: int
    end: int
    reason: str
    suggestion: str | None = None


class LintResult(BaseModel):
    safe: bool
    violations: list[Violation]
    cleaned_text: str


def _collect_regex_violations(text: str) -> list[Violation]:
    violations: list[Violation] = []
    for spec in PASTE_SAFETY_PATTERNS:
        suggestion = "해당 구간을 삭제하세요." if spec.id in _AUTO_CLEANABLE_IDS else None
        for match in spec.regex.finditer(text):
            violations.append(
                Violation(
                    id=spec.id,
                    severity=spec.severity,
                    span=match.group(0),
                    start=match.start(),
                    end=match.end(),
                    reason=spec.reason,
                    suggestion=suggestion,
                )
            )
    return violations


def _collect_multi_candidate_violations(text: str) -> list[Violation]:
    matches = list(NUMBERED_LINE_RE.finditer(text))
    if len(matches) < 2:
        return []
    first, last = matches[0], matches[-1]
    return [
        Violation(
            id="multi_candidate",
            severity="S2",
            span=text[first.start() : last.end()],
            start=first.start(),
            end=last.end(),
            reason="번호 매긴 복수 버전이 한 text 안에 섞여 있다.",
            suggestion="후보 하나만 남기고 나머지는 별도 후보 필드로 분리하세요.",
        )
    ]


def _iter_sentences(text: str) -> list[tuple[int, int, str]]:
    """(start, end, sentence) 튜플 목록. 오프셋은 최초 등장 위치 기준 근사치."""
    sentences = [s for s in SENTENCE_SPLIT_RE.split(text) if s.strip()]
    spans: list[tuple[int, int, str]] = []
    cursor = 0
    for sentence in sentences:
        idx = text.find(sentence, cursor)
        if idx == -1:
            idx = cursor
        spans.append((idx, idx + len(sentence), sentence))
        cursor = idx + len(sentence)
    return spans


def _collect_register_violations(text: str, expected: Register | None) -> list[Violation]:
    """경어법(하십시오체/해요체) 일관성 검사 — 정규식 기반 근사, 형태소 분석 미사용."""
    sentences = _iter_sentences(text)
    classified: list[tuple[int, int, str, str | None]] = []
    for start, end, sentence in sentences:
        if HASIPSIO_ENDING_RE.search(sentence):
            style = "하십시오체"
        elif HAEYO_ENDING_RE.search(sentence):
            style = "해요체"
        else:
            style = None
        classified.append((start, end, sentence, style))

    violations: list[Violation] = []
    if expected is not None:
        opposite = "해요체" if expected == Register.HASIPSIO else "하십시오체"
        for start, end, sentence, style in classified:
            if style == opposite:
                violations.append(
                    Violation(
                        id="register_inconsistency",
                        severity="S3",
                        span=sentence,
                        start=start,
                        end=end,
                        reason=f"요청된 register({expected.value})와 다른 {style} 종결어미 사용.",
                        suggestion=f"{expected.value} 종결어미로 통일하세요.",
                    )
                )
    else:
        styles_used = {style for *_rest, style in classified if style is not None}
        if len(styles_used) > 1:
            counts = {
                style: sum(1 for *_r, s in classified if s == style) for style in styles_used
            }
            majority = max(counts, key=lambda s: counts[s])
            for start, end, sentence, style in classified:
                if style is not None and style != majority:
                    violations.append(
                        Violation(
                            id="register_inconsistency",
                            severity="S3",
                            span=sentence,
                            start=start,
                            end=end,
                            reason=f"문장 내 다수 스타일({majority})과 다른 {style} 종결어미 혼용.",
                            suggestion=f"{majority} 종결어미로 통일하세요.",
                        )
                    )
    return violations


def _remove_spans(text: str, spans: list[tuple[int, int]]) -> str:
    if not spans:
        return text
    merged: list[list[int]] = []
    for s, e in sorted(spans):
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    pieces: list[str] = []
    prev = 0
    for s, e in merged:
        pieces.append(text[prev:s])
        prev = e
    pieces.append(text[prev:])
    cleaned = "".join(pieces)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def check_paste_safety(draft: str, register: Register | None = None) -> LintResult:
    """초안 텍스트를 검사해 위반 목록·클리닝본을 반환한다 (순수 함수, 모드 무관)."""
    text = unicodedata.normalize("NFC", draft)

    violations = _collect_regex_violations(text)
    violations.extend(_collect_multi_candidate_violations(text))
    violations.extend(_collect_register_violations(text, register))

    safe = not any(v.severity in ("S1", "S2") for v in violations)

    cleanable_spans = [(v.start, v.end) for v in violations if v.id in _AUTO_CLEANABLE_IDS]
    attempted_clean = _remove_spans(text, cleanable_spans)

    if len(text) == 0:
        change_ratio = 0.0
    else:
        change_ratio = abs(len(text) - len(attempted_clean)) / len(text)

    if cleanable_spans and change_ratio > _OVER_CORRECTION_ABANDON_RATIO:
        cleaned_text = text
        safe = False
    elif cleanable_spans and change_ratio > _OVER_CORRECTION_WARN_RATIO:
        cleaned_text = attempted_clean
        violations.append(
            Violation(
                id="over_correction_warning",
                severity="S3",
                span=text,
                start=0,
                end=len(text),
                reason=f"자동 클리닝 변경률이 {change_ratio:.0%}로 높아 과교정 위험이 있다.",
                suggestion="수동으로 원문을 검토하세요.",
            )
        )
    else:
        cleaned_text = attempted_clean if cleanable_spans else text

    return LintResult(safe=safe, violations=violations, cleaned_text=cleaned_text)
