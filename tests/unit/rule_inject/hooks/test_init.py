"""hooks/__init__.py の単体テスト。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from tests.json_tree import JsonTree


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
