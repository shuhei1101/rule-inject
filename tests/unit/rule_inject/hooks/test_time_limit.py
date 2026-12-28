"""hooks/_time_limit.py の単体テスト。"""

from __future__ import annotations

import os
import signal
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import FrameType
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from rule_inject.shared.timeouts import TimeLimit


@pytest.fixture
def restore_alarm() -> Iterator[None]:
    """テストが変更する `SIGALRM` の処理とタイマーを、テストの後に元へ戻す。"""
    handler = signal.getsignal(signal.SIGALRM)
    remaining, _ = signal.getitimer(signal.ITIMER_REAL)
    yield
    signal.signal(signal.SIGALRM, handler)
    signal.setitimer(signal.ITIMER_REAL, remaining)


def _read_fifo(folder: Path) -> None:
    """書き込む側の無い名前付きパイプを読み取る（書き込む側が開くまで待つ）。"""
    path = folder / "pipe"
    os.mkfifo(path)
    path.read_text(encoding="utf-8")


def _sleep(folder: Path) -> None:
    """5 秒待つ。"""
    time.sleep(5)


def test_time_limit(make_limit: Callable[..., TimeLimit]) -> None:
    """上限以内に終われば例外を送出しない（正常系）。"""
    from rule_inject.hooks._time_limit import time_limit

    # 準備
    before = signal.getsignal(signal.SIGALRM)
    # 実行
    with time_limit(make_limit(0.2)):
        pass
    time.sleep(0.3)
    # 検証
    assert signal.getsignal(signal.SIGALRM) == before


@pytest.mark.parametrize(
    "wait", [pytest.param(_read_fifo, id="fifo"), pytest.param(_sleep, id="sleep")]
)
def test_time_limit_when_exceeded(
    make_limit: Callable[..., TimeLimit], tmp_path: Path, wait: Callable[[Path], None]
) -> None:
    """上限を過ぎたら待ちを中断する（異常系）。"""
    from rule_inject.hooks._time_limit import time_limit
    from rule_inject.shared.errors import HookTimeoutError

    # 準備
    started = time.monotonic()
    # 実行・検証
    with pytest.raises(HookTimeoutError) as raised, time_limit(make_limit(0.2)):
        wait(tmp_path)
    assert time.monotonic() - started < 1
    assert raised.value.path == "global.timeouts.hook_seconds"
    assert "0.2 秒" in raised.value.reason
    assert "global.timeouts.hook_seconds" in raised.value.reason


@pytest.mark.usefixtures("restore_alarm")
def test_time_limit_when_outer_timer(make_limit: Callable[..., TimeLimit]) -> None:
    """前のタイマーを残り時間で再開する（正常系）。"""
    from rule_inject.hooks._time_limit import time_limit

    # 準備
    received: list[int] = []

    def record(number: int, frame: FrameType | None) -> None:
        """受けたシグナルを記録する。"""
        received.append(number)

    signal.signal(signal.SIGALRM, record)
    signal.setitimer(signal.ITIMER_REAL, 5)
    # 実行
    with time_limit(make_limit(1)):
        pass
    # 検証
    remaining, _ = signal.getitimer(signal.ITIMER_REAL)
    assert 0 < remaining <= 5
    assert signal.getsignal(signal.SIGALRM) is record
    assert received == []
