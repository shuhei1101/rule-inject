"""hooks/__init__.py の単体テスト。"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

if TYPE_CHECKING:
    from tests.json_tree import JsonTree

    from rule_inject.shared.timeouts import TimeLimit


# プラグインの直下の `hooks/hooks.json`
HOOKS_JSON = Path(__file__).resolve().parents[4] / "hooks" / "hooks.json"


def _command_names() -> set[str]:
    """`hooks.json` の全ての `command` の末尾の引数を集める。"""
    document = cast("JsonTree", json.loads(HOOKS_JSON.read_text(encoding="utf-8")))
    return {
        hook["command"].split()[-1]
        for groups in document["hooks"].values()
        for group in groups
        for hook in group["hooks"]
    }


def test_find_hook() -> None:
    """名前からフックの登録を返却する（正常系）。"""
    from rule_inject.hooks import find_hook
    from rule_inject.hooks.rule_guide import guide_rules
    from rule_inject.shared.logger import Component

    # 実行
    spec = find_hook("rule_guide")
    # 検証
    assert spec is not None
    assert spec.component == Component.RULE_GUIDE
    assert spec.handle is guide_rules


def test_find_hook_when_unknown() -> None:
    """登録の無い名前（正常系）。"""
    from rule_inject.hooks import find_hook

    # 実行
    spec = find_hook("unknown")
    # 検証
    assert spec is None


def test_find_hook_matches_hooks_json() -> None:
    """`hooks.json` のコマンドとフックの登録が一致する（正常系）。"""
    from rule_inject.hooks import HOOKS
    from rule_inject.shared.logger import Component

    # 準備
    names = _command_names()
    # 実行
    registered = set(HOOKS)
    # 検証
    assert names == registered
    assert {component.value for component in Component} <= registered


@pytest.mark.parametrize(
    ("name", "limit_name", "has_on_timeout"),
    [
        pytest.param("rule_guide", "hook_seconds", False, id="rule_guide"),
        pytest.param("record_read", "hook_seconds", False, id="record_read"),
        pytest.param("search_guide", "hook_seconds", False, id="search_guide"),
        pytest.param("work_rules", "hook_seconds", True, id="work_rules"),
        pytest.param("sweep_read", "hook_seconds", False, id="sweep_read"),
        pytest.param("start_server", "server_start_hook_seconds", False, id="start_server"),
        pytest.param("fill_config", "hook_seconds", False, id="fill_config"),
    ],
)
def test_find_hook_when_time_limit(
    make_limit: Callable[..., TimeLimit],
    name: str,
    limit_name: str,
    has_on_timeout: bool,  # noqa: FBT001 -- パラメータ展開の期待値として受ける
) -> None:
    """フックごとの処理時間の上限を選ぶ（正常系）。"""
    from rule_inject.hooks import find_hook
    from rule_inject.shared.timeouts import Timeouts

    # 準備
    timeouts = Timeouts(
        hook_seconds=make_limit(1, "hook_seconds"),
        server_start_hook_seconds=make_limit(2, "server_start_hook_seconds"),
        server_probe_seconds=make_limit(3, "server_probe_seconds"),
        systemctl_seconds=make_limit(4, "systemctl_seconds"),
        project_index_query_seconds=make_limit(5, "project_index_query_seconds"),
        file_scan_seconds=make_limit(6, "file_scan_seconds"),
        restart_drain_seconds=make_limit(7, "restart_drain_seconds"),
        connection_close_seconds=make_limit(8, "connection_close_seconds"),
        git_seconds=make_limit(9, "git_seconds"),
        dependency_sync_seconds=make_limit(10, "dependency_sync_seconds"),
        migration_plan_seconds=make_limit(11, "migration_plan_seconds"),
    )
    # 実行
    spec = find_hook(name)
    # 検証
    assert spec is not None
    assert spec.pick_limit(timeouts).key == f"global.timeouts.{limit_name}"
    assert (spec.on_timeout is not None) is has_on_timeout
