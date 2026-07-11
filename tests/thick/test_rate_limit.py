"""일일 요청 상한 테스트 (AC10)."""

from __future__ import annotations

import pytest

from seonbi_talk.thick.rate_limit import (
    DailyRequestCapExceededError,
    DailyRequestCounter,
    check_and_consume_daily_cap,
)


def test_try_consume_within_cap():
    counter = DailyRequestCounter()
    assert counter.try_consume(cap=2) is True
    assert counter.try_consume(cap=2) is True
    assert counter.current_count() == 2


def test_try_consume_rejects_when_cap_reached():
    counter = DailyRequestCounter()
    assert counter.try_consume(cap=1) is True
    assert counter.try_consume(cap=1) is False
    assert counter.current_count() == 1


def test_check_and_consume_raises_on_cap_exceeded():
    counter = DailyRequestCounter()
    check_and_consume_daily_cap(1, counter=counter)  # 1건째는 통과
    with pytest.raises(DailyRequestCapExceededError):
        check_and_consume_daily_cap(1, counter=counter)


def test_reset_clears_count():
    counter = DailyRequestCounter()
    counter.try_consume(cap=1)
    counter.reset()
    assert counter.current_count() == 0
    assert counter.try_consume(cap=1) is True
