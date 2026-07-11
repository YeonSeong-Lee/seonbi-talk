"""paste-safety lint 엔진 테스트 (AC2/AC4/AC6-스타일 회귀)."""

from __future__ import annotations

import pytest

from seonbi_talk.lint import check_paste_safety
from seonbi_talk.schemas import Register

from .fixtures.violations import VIOLATION_CASES


@pytest.mark.parametrize(
    "name,draft,expected_ids,register",
    VIOLATION_CASES,
    ids=[case[0] for case in VIOLATION_CASES],
)
def test_violation_corpus_regression(name, draft, expected_ids, register):
    result = check_paste_safety(draft, register=register)
    found_ids = {v.id for v in result.violations}
    assert expected_ids <= found_ids, (
        f"[{name}] 기대한 위반 {expected_ids} 중 일부가 검출되지 않음. 실제: {found_ids}"
    )
    if expected_ids:
        assert result.safe is False or all(
            v.severity == "S3" for v in result.violations if v.id in expected_ids
        )
    else:
        assert result.safe is True
        assert result.violations == []


def test_corpus_has_at_least_30_cases():
    assert len(VIOLATION_CASES) >= 30


def test_meta_question_does_not_false_positive_on_question_to_counterpart():
    result = check_paste_safety("금요일 3시 괜찮으실까요?")
    assert "meta_question" not in {v.id for v in result.violations}
    assert result.safe is True


def test_register_hard_constraint_ac4():
    """AC4: 하십시오체 지정 시 해요체 종결어미가 후보에 있으면 린트가 검출한다."""
    result = check_paste_safety("확인했습니다. 곧 다시 연락드릴게요.", register=Register.HASIPSIO)
    ids = {v.id for v in result.violations}
    assert "register_inconsistency" in ids

    clean = check_paste_safety(
        "확인했습니다. 곧 다시 연락드리겠습니다.", register=Register.HASIPSIO
    )
    assert "register_inconsistency" not in {v.id for v in clean.violations}


def test_cleaned_text_removes_placeholder_and_meta_question():
    draft = "[이름]님, 확인 부탁드립니다. 다시 써드릴까요?"
    result = check_paste_safety(draft)
    assert "[이름]" not in result.cleaned_text
    assert "다시 써드릴까요" not in result.cleaned_text


def test_over_correction_abandon_when_change_ratio_too_high():
    # 원문 전체가 위반 패턴에 가까운 극단적 사례 -> 클리닝 포기, safe=False 유지.
    draft = "[이름] [날짜] [장소]"
    result = check_paste_safety(draft)
    assert result.safe is False
    # 포기 시 cleaned_text 는 원문과 동일해야 한다.
    assert result.cleaned_text == draft


def test_safe_true_when_no_violations():
    result = check_paste_safety("바쁘신 중에 죄송하지만 금요일까지 검토 부탁드립니다.")
    assert result.safe is True
    assert result.violations == []
    assert result.cleaned_text == "바쁘신 중에 죄송하지만 금요일까지 검토 부탁드립니다."
