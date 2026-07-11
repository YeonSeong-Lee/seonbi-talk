"""메모리 기반 슬라이딩 윈도우 rate limiter — 로그인 시도 제한용.

프로세스 내 메모리에만 상태를 두며(무저장 원칙과 별개로, 이건 영속 데이터가
아니라 단기 방어 목적의 휘발성 카운터), 재시작 시 초기화되어도 무방하다.
"""

from __future__ import annotations

import time
from collections import defaultdict
from threading import Lock


class RateLimiter:
    def __init__(self, max_attempts: int, window_seconds: float) -> None:
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds
        self._attempts: dict[str, list[float]] = defaultdict(list)
        self._lock = Lock()

    def check(self, key: str) -> bool:
        """호출 시각을 기록하고, 윈도우 내 허용 한도를 넘지 않았으면 True."""
        now = time.monotonic()
        cutoff = now - self._window_seconds
        with self._lock:
            attempts = [t for t in self._attempts[key] if t > cutoff]
            if len(attempts) >= self._max_attempts:
                self._attempts[key] = attempts
                return False
            attempts.append(now)
            self._attempts[key] = attempts
            return True
