"""インターフェース定義『ルールの検索』の結合テスト。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, cast

from mcp.types import CallToolResult

if TYPE_CHECKING:
    from tests.integration.server.conftest import RunningServer
    from tests.json_tree import JsonTree


SEARCH_PATH = "/p/src/a.py"


def _path_index(tmp_path: Path, make_index: Callable[..., Path]) -> Path:
    """`.py` に該当する、`on: [write]` と `on: [read]` のエントリ（ルールの場所は別々）を持つ索引を配置する。"""
    return make_index(
        f"rules:\n"
        f"  - rule: {tmp_path}/rules/write.md\n"
        f'    paths: ["**/*.py"]\n'
        f"    on: [write]\n"
        f"  - rule: {tmp_path}/rules/read.md\n"
        f'    paths: ["**/*.py"]\n'
        f"    on: [read]\n"
    )


def test_normal_when_searched_by_path(
    tmp_path: Path,
    project_dir: Path,
    make_index: Callable[..., Path],
    running_server: Callable[..., RunningServer],
) -> None:
    """パスに該当する 2 つのルールを、止めるかとともに返却する（正常系）。"""
    # 準備
    server = running_server(_path_index(tmp_path, make_index))
    # 実行
    result = server.call(
        "search_rules",
        project_dir=str(project_dir),
        path=SEARCH_PATH,
        operation="write",
        format="json",
    )
    # 検証
    content = cast("JsonTree", result.structured_content)
    blocking = {match["rule"]: match["blocking"] for match in content["matched"]}
    assert blocking == {f"{tmp_path}/rules/write.md": True, f"{tmp_path}/rules/read.md": False}
    assert content["operation"] == "write"


def test_normal_when_searched_by_tool(
    tmp_path: Path,
    project_dir: Path,
    make_index: Callable[..., Path],
    running_server: Callable[..., RunningServer],
) -> None:
    """ツール名と引数に該当するルールを返却する（正常系）。"""
    # 準備
    index = make_index(
        f"rules:\n"
        f"  - rule: {tmp_path}/rules/docs.md\n"
        f'    tools: ["mcp__*__write_*"]\n'
        f"    args:\n"
        f'      doc_path: ["dev/**"]\n'
        f"    on: [mcp]\n"
    )
    server = running_server(index)
    # 実行
    result = server.call(
        "search_rules",
        project_dir=str(project_dir),
        tool_name="mcp__plugin_docs__write_doc",
        arguments={"doc_path": "dev/設計書/設定/プラグイン"},
        format="json",
    )
    # 検証
    content = cast("JsonTree", result.structured_content)
    assert [match["rule"] for match in content["matched"]] == [f"{tmp_path}/rules/docs.md"]
    assert content["matched"][0]["blocking"] is True
    assert content["operation"] == "mcp"


def test_normal_when_tool_args_excluded(
    tmp_path: Path,
    project_dir: Path,
    make_index: Callable[..., Path],
    running_server: Callable[..., RunningServer],
) -> None:
    """ツール名に該当しても、引数が `exclude_args` に該当するエントリは返却しない（正常系）。"""
    # 準備
    index = make_index(
        f"rules:\n"
        f"  - rule: {tmp_path}/rules/docs.md\n"
        f'    tools: ["mcp__*__write_docs"]\n'
        f"    exclude_args:\n"
        f'      source: ["workspace-*"]\n'
        f"    on: [mcp]\n"
    )
    server = running_server(index)
    # 実行
    excluded = server.call(
        "search_rules",
        project_dir=str(project_dir),
        tool_name="mcp__docs__write_docs",
        arguments={"source": "workspace-1"},
        format="json",
    )
    matched = server.call(
        "search_rules",
        project_dir=str(project_dir),
        tool_name="mcp__docs__write_docs",
        arguments={"source": "docs"},
        format="json",
    )
    # 検証
    assert cast("JsonTree", excluded.structured_content)["matched"] == []
    content = cast("JsonTree", matched.structured_content)
    assert [match["rule"] for match in content["matched"]] == [f"{tmp_path}/rules/docs.md"]
    assert content["matched"][0]["blocking"] is True


def test_normal_when_no_rule_matched(
    tmp_path: Path,
    project_dir: Path,
    make_index: Callable[..., Path],
    running_server: Callable[..., RunningServer],
) -> None:
    """無効のエントリだけが該当するときは空で返却する（正常系）。"""
    # 準備
    index = make_index(
        f'rules:\n  - rule: {tmp_path}/rules/off.md\n    paths: ["**/*.py"]\n    enabled: false\n'
    )
    server = running_server(index)
    # 実行
    result = server.call(
        "search_rules",
        project_dir=str(project_dir),
        path=SEARCH_PATH,
        operation="write",
        format="json",
    )
    # 検証
    assert cast("JsonTree", result.structured_content)["success"] is True
    assert cast("JsonTree", result.structured_content)["matched"] == []


def test_error_when_both_path_and_tool(
    tmp_path: Path,
    project_dir: Path,
    make_index: Callable[..., Path],
    running_server: Callable[..., RunningServer],
    text_of: Callable[[CallToolResult], str],
) -> None:
    """引数の組み合わせの誤りをエラーにする（異常系）。"""
    # 準備
    server = running_server(_path_index(tmp_path, make_index))
    # 実行
    result = server.call(
        "search_rules",
        project_dir=str(project_dir),
        path=SEARCH_PATH,
        operation="write",
        tool_name="mcp__plugin_docs__write_doc",
        format="json",
    )
    # 検証
    assert result.is_error is True
    assert "path" in text_of(result)
    assert "tool_name" in text_of(result)


def test_error_when_settings_unreadable(
    tmp_path: Path,
    project_dir: Path,
    make_index: Callable[..., Path],
    running_server: Callable[..., RunningServer],
    invalid_config: Callable[[], str],
    text_of: Callable[[CallToolResult], str],
) -> None:
    """呼び出しの時点で読めない設定ファイルをエラーにする（異常系）。"""
    # 準備
    server = running_server(_path_index(tmp_path, make_index))
    config = invalid_config()
    # 実行
    result = server.call(
        "search_rules",
        project_dir=str(project_dir),
        path=SEARCH_PATH,
        operation="write",
        format="json",
    )
    # 検証
    assert result.is_error is True
    assert config in text_of(result)
    assert "foo" in text_of(result)


def test_normal_when_session_config_specified(
    tmp_path: Path,
    project_dir: Path,
    make_index: Callable[..., Path],
    config_text: Callable[..., str],
    running_server: Callable[..., RunningServer],
) -> None:
    """`session_env` の `RULE_INJECT_CONFIG` が指す設定ファイルで照合し、止めるルールを返却する（正常系）。"""
    # 準備
    index = make_index(
        f'rules:\n  - rule: {tmp_path}/rules/session.md\n    paths: ["**/*.py"]\n    on: [write]\n',
        name="session-index.yaml",
    )
    session_config = tmp_path / "session-settings.yaml"
    session_config.write_text(
        config_text(match=project_dir, project_indexes=[index]), encoding="utf-8"
    )
    server = running_server()
    # 実行
    result = server.call(
        "search_rules",
        project_dir=str(project_dir),
        path=SEARCH_PATH,
        operation="write",
        format="json",
        session_env={"RULE_INJECT_CONFIG": str(session_config)},
    )
    # 検証
    content = cast("JsonTree", result.structured_content)
    assert content["config_path"] == str(session_config)
    assert [(match["rule"], match["blocking"]) for match in content["matched"]] == [
        (f"{tmp_path}/rules/session.md", True)
    ]
