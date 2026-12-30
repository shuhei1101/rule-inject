"""フックの処理時間の制限。"""

from __future__ import annotations

import signal
import time
from collections.abc import Generator
from contextlib import contextmanager
from types import FrameType

from rule_inject.shared.errors import HookTimeoutError
from rule_inject.shared.timeouts import TimeLimit

# 直ちに発生させるタイマーの秒数（`setitimer` の最小の単位。0 はタイマーの停止になる）
MIN_TIMER_SECONDS = 0.000001


@contextmanager
def time_limit(limit: TimeLimit) -> Generator[None]:
    """囲んだ処理が上限を過ぎたら `HookTimeoutError` で中断する。`SIGALRM` を使用するため、メインスレッドでのみ呼び出す。"""

    def _interrupt(number: int, frame: FrameType | None) -> None:
        """処理時間の上限を過ぎたことを送出する。"""
        raise HookTimeoutError(limit.key, f"処理時間の上限の {limit.label} を過ぎた")

    previous_handler = signal.signal(signal.SIGALRM, _interrupt)
    started = time.monotonic()
    previous_remaining, previous_interval = signal.setitimer(signal.ITIMER_REAL, limit.seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)
        # 囲む前のタイマーが動いていたか（単体テストの pytest-timeout も SIGALRM を使用しており、
        # 停止したままにするとテストのハングを検知できない）
        if previous_remaining > 0:
            # 動いていた: 経過時間を引いた残り時間で再開する。既に過ぎていれば直ちに発生させる
            remaining = previous_remaining - (time.monotonic() - started)
            signal.setitimer(
                signal.ITIMER_REAL, max(remaining, MIN_TIMER_SECONDS), previous_interval
            )
