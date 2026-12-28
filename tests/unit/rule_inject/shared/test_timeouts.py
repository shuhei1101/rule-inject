"""shared/timeouts.py の単体テスト。"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from rule_inject.shared.timeouts import TimeLimit


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        pytest.param(5, "5 秒（global.timeouts.hook_seconds）", id="integer"),
        pytest.param(0.2, "0.2 秒（global.timeouts.hook_seconds）", id="decimal"),
    ],
)
def test_label(make_limit: Callable[..., TimeLimit], seconds: float, expected: str) -> None:
    """秒数と設定キーを記載する（正常系）。"""
    # 準備
    limit = make_limit(seconds, "hook_seconds")
    # 実行
    label = limit.label
    # 検証
    assert label == expected
