"""일일 요청 상한 (DAILY_REQUEST_CAP, AC10) — 무저장 원칙에 맞춰 인메모리 카운터만 사용.

카운터는 대화 내용을 담지 않는 순수 메타데이터(횟수)이므로 무저장 원칙과 상충하지
않는다. 프로세스 재시작 시 초기화되는 것은 알려진 한계이며 문서화한다.
"""

from __future__ import annotations

import threading
from datetime import date


class DailyRequestCounter:
    """스레드 안전한 일일 요청 카운터. 날짜가 바뀌면 자동으로 리셋된다."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._day: date | None = None
        self._count = 0

    def try_consume(self, cap: int) -> bool:
        """상한 이내면 카운트를 1 증가시키고 True, 상한 도달 시 False."""
        with self._lock:
            today = date.today()
            if today != self._day:
                self._day = today
                self._count = 0
            if self._count >= cap:
                return False
            self._count += 1
            return True

    def current_count(self) -> int:
        with self._lock:
            return self._count

    def reset(self) -> None:
        with self._lock:
            self._day = None
            self._count = 0


class DailyRequestCapExceededError(RuntimeError):
    """일일 요청 상한 도달 시 생성 거부와 함께 발생 (AC10)."""


_GLOBAL_COUNTER = DailyRequestCounter()


def get_global_counter() -> DailyRequestCounter:
    return _GLOBAL_COUNTER


def check_and_consume_daily_cap(
    cap: int, *, counter: DailyRequestCounter | None = None
) -> None:
    """상한 초과 시 DailyRequestCapExceededError 를 발생시킨다."""
    target = counter if counter is not None else _GLOBAL_COUNTER
    if not target.try_consume(cap):
        raise DailyRequestCapExceededError(
            f"일일 요청 상한({cap}건)에 도달했습니다. 내일 다시 시도해주세요."
        )
