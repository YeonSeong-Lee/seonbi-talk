"""카네기 전략 매핑 테이블 테스트."""

from __future__ import annotations

from seonbi_talk.carnegie import INVARIANT_PRINCIPLES, get_carnegie_strategy
from seonbi_talk.schemas import SituationType


def test_all_defined_situations_have_strategy():
    for situation in SituationType:
        strategy = get_carnegie_strategy(situation)
        assert strategy.principles
        assert strategy.approach


def test_free_text_falls_back_to_invariant_principles():
    strategy = get_carnegie_strategy(SituationType.FREE_TEXT)
    assert strategy.principles == INVARIANT_PRINCIPLES


def test_decline_strategy_mentions_gratitude_and_alternative():
    strategy = get_carnegie_strategy(SituationType.DECLINE)
    joined = " ".join(strategy.principles) + strategy.approach
    assert "감사" in joined
    assert "대안" in joined


def test_apology_strategy_mentions_immediate_acknowledgement():
    strategy = get_carnegie_strategy(SituationType.APOLOGY)
    joined = " ".join(strategy.principles) + strategy.approach
    assert "인정" in joined
