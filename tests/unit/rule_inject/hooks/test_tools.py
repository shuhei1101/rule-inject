"""hooks/_tools.py の単体テスト。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from tests.json_tree import JsonTree


# プラグインの直下の `hooks/hooks.json`
HOOKS_JSON = Path(__file__).resolve().parents[4] / "hooks" / "hooks.json"


def _matchers() -> dict[str, set[str]]:
    """`hooks.json` のコマンドの引数ごとに、`matcher` を `|` で分けたツール名の集合を返却する。"""
    document = cast("JsonTree", json.loads(HOOKS_JSON.read_text(encoding="utf-8")))
    matchers: dict[str, set[str]] = {}
    for groups in document["hooks"].values():
        for group in groups:
            # `matcher` を持たない登録（SessionStart など）はツールを扱わない
            if "matcher" not in group:
                continue
            for hook in group["hooks"]:
                name = hook["command"].split()[-1]
                matchers.setdefault(name, set()).update(group["matcher"].split("|"))
    return matchers


def test_find_tool() -> None:
    """組み込みのツールの扱いを返却する（正常系）。"""
    from rule_inject.features.record import ReadMethod
    from rule_inject.hooks._tools import find_tool

    # 実行
    spec = find_tool("Read")
    # 検証
    assert spec is not None
    assert spec.operation == "read"
    assert spec.target == "file_path"
    assert spec.read_method == ReadMethod.READ


def test_find_tool_when_mcp() -> None:
    """MCP のツールは同じ扱いを返却する（正常系）。"""
    from rule_inject.hooks._tools import MCP_TOOL, find_tool

    # 実行
    spec = find_tool("mcp__docs__get_doc")
    # 検証
    assert spec == MCP_TOOL


def test_find_tool_when_unknown() -> None:
    """扱わないツール（正常系）。"""
    from rule_inject.hooks._tools import find_tool

    # 実行
    spec = find_tool("Task")
    # 検証
    assert spec is None


def test_find_tool_matches_hooks_json() -> None:
    """`hooks.json` の matcher とツールの表が一致する（正常系）。"""
    from rule_inject.hooks._tools import TOOLS

    # 準備
    matchers = _matchers()
    # 実行
    guided = {spec.name for spec in TOOLS if spec.operation is not None}
    recorded = {spec.name for spec in TOOLS if spec.read_method is not None}
    searched = {spec.name for spec in TOOLS if spec.result is not None}
    # 検証
    assert matchers["rule_guide"] == guided | {"mcp__.*"}
    assert matchers["record_read"] == recorded | {"mcp__.*"}
    assert matchers["search_guide"] == searched
