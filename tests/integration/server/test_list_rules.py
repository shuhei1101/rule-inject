"""インターフェース定義『ルールの一覧』の結合テスト。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from mcp.types import CallToolResult

if TYPE_CHECKING:
    from tests.integration.server.conftest import RunningServer
    from tests.json_tree import JsonTree


@pytest.fixture
def two_indexes(tmp_path: Path, make_index: Callable[..., Path]) -> tuple[Path, Path]:
    """ユーザーの索引とプロジェクトの索引（どちらも `on` を記載しないエントリと `on: [write]` のエントリを 1 つずつ）。"""
    user = make_index(
        f"rules:\n  - rule: {tmp_path}/rules/u1.md\n  - rule: {tmp_path}/rules/u2.md\n    on: [write]\n",
        "user/rules.yaml",
    )
    project = make_index(
        f"rules:\n  - rule: {tmp_path}/rules/p1.md\n  - rule: {tmp_path}/rules/p2.md\n    on: [write]\n",
        "project/rules.yaml",
    )
    return user, project


def test_normal(
    tmp_path: Path,
    project_dir: Path,
    two_indexes: tuple[Path, Path],
    running_server: Callable[..., RunningServer],
) -> None:
    """ユーザーの索引とプロジェクトの索引のエントリを、フックが読む順に返却する（正常系）。"""
    # 準備
    user, project = two_indexes
    server = running_server(project, global_indexes=[user])
    # 実行
    result = server.call("list_rules", project_dir=str(project_dir), format="json")
    # 検証
    content = cast("JsonTree", result.structured_content)
    assert content["config_path"] == str(server.config_path)
    assert content["indexes"] == [str(user), str(project)]
    assert [entry["rule"] for entry in content["entries"]] == [
        f"{tmp_path}/rules/u1.md",
        f"{tmp_path}/rules/u2.md",
        f"{tmp_path}/rules/p1.md",
        f"{tmp_path}/rules/p2.md",
    ]
    assert content["entries"][0]["on"] == ["read", "write", "mcp", "command"]
    assert content["entries"][1]["on"] == ["write"]
    assert content["total"] == 4
    assert content["next_cursor"] is None


def test_normal_when_some_entries_excluded(
    tmp_path: Path,
    project_dir: Path,
    make_index: Callable[..., Path],
    two_indexes: tuple[Path, Path],
    running_server: Callable[..., RunningServer],
) -> None:
    """読めない索引・読み飛ばしたエントリ・無効のエントリを分けて返却する（正常系）。"""
    # 準備
    user, _ = two_indexes
    project = make_index(
        f"rules:\n  - rule: {tmp_path}/rules/p1.md\n"
        '  - rule: "!{RULE_INJECT_TEST_UNSET_NAME}/a.md"\n'
        f"  - rule: {tmp_path}/rules/off.md\n    enabled: false\n",
        "project/rules.yaml",
    )
    missing = tmp_path / "project" / "missing.yaml"
    server = running_server(project, missing, global_indexes=[user])
    # 実行
    result = server.call("list_rules", project_dir=str(project_dir), format="json")
    # 検証
    content = cast("JsonTree", result.structured_content)
    assert content["unreadable_indexes"][0]["index"] == str(missing)
    assert content["unreadable_indexes"][0]["reason"]
    assert content["skipped_entries"][0]["position"] == 1
    assert "RULE_INJECT_TEST_UNSET_NAME" in content["skipped_entries"][0]["reason"]
    assert content["disabled_entries"][0]["position"] == 2
    assert content["disabled_entries"][0]["rule"] == f"{tmp_path}/rules/off.md"
    assert f"{tmp_path}/rules/off.md" not in [entry["rule"] for entry in content["entries"]]


def test_normal_when_paged(
    project_dir: Path,
    two_indexes: tuple[Path, Path],
    running_server: Callable[..., RunningServer],
) -> None:
    """`limit` を超えた分を `next_cursor` で続けて取る（正常系）。"""
    # 準備
    user, project = two_indexes
    server = running_server(project, global_indexes=[user])
    # 実行
    first = server.call("list_rules", project_dir=str(project_dir), limit=3, format="json")
    second = server.call(
        "list_rules",
        project_dir=str(project_dir),
        limit=3,
        cursor=cast("JsonTree", first.structured_content)["next_cursor"],
        format="json",
    )
    # 検証
    assert len(cast("JsonTree", first.structured_content)["entries"]) == 3
    assert cast("JsonTree", first.structured_content)["next_cursor"] is not None
    assert len(cast("JsonTree", second.structured_content)["entries"]) == 1
    assert cast("JsonTree", second.structured_content)["next_cursor"] is None
    assert cast("JsonTree", first.structured_content)["total"] == 4
    assert cast("JsonTree", second.structured_content)["total"] == 4


def test_error_when_project_dir_not_absolute(
    two_indexes: tuple[Path, Path],
    running_server: Callable[..., RunningServer],
    text_of: Callable[[CallToolResult], str],
) -> None:
    """相対パスの `project_dir` をエラーにする（異常系）。"""
    # 準備
    user, project = two_indexes
    server = running_server(project, global_indexes=[user])
    # 実行
    result = server.call("list_rules", project_dir="project", format="json")
    # 検証
    assert result.is_error is True
    assert "絶対パス" in text_of(result)


def test_error_when_settings_unreadable(
    project_dir: Path,
    two_indexes: tuple[Path, Path],
    running_server: Callable[..., RunningServer],
    invalid_config: Callable[[], str],
    text_of: Callable[[CallToolResult], str],
) -> None:
    """呼び出しの時点で読めない設定ファイルをエラーにする（異常系）。"""
    # 準備
    user, project = two_indexes
    server = running_server(project, global_indexes=[user])
    config = invalid_config()
    # 実行
    result = server.call("list_rules", project_dir=str(project_dir), format="json")
    # 検証
    assert result.is_error is True
    assert config in text_of(result)
    assert "foo" in text_of(result)


def test_normal_when_entry_has_read_tool(
    tmp_path: Path,
    project_dir: Path,
    make_index: Callable[..., Path],
    running_server: Callable[..., RunningServer],
) -> None:
    """`read_tool` を記載したエントリは索引に書き込んだままの値を、記載しないエントリは None を返却する（正常系）。"""
    # 準備
    arguments = (
        '{"filter": {"field": "id", "op": "eq", "values": ["python"]}, "sections": ["命名"]}'
    )
    index = make_index(
        "rules:\n"
        f"  - rule: {tmp_path}/rules/a.md\n"
        "    read_tool:\n"
        "      tool: mcp__docs__search_docs\n"
        f"      args: '{arguments}'\n"
        f"  - rule: {tmp_path}/rules/b.md\n",
        "project/rules.yaml",
    )
    server = running_server(index)
    # 実行
    result = server.call("list_rules", project_dir=str(project_dir), format="json")
    # 検証
    entries = cast("JsonTree", result.structured_content)["entries"]
    assert entries[0]["read_tool"] == {"tool": "mcp__docs__search_docs", "args": arguments}
    assert entries[1]["read_tool"] is None


def test_normal_when_entry_has_name(
    tmp_path: Path,
    project_dir: Path,
    make_index: Callable[..., Path],
    running_server: Callable[..., RunningServer],
) -> None:
    """`name` を記載したエントリは索引に記載したままの値を、記載しないエントリは None を返却する（正常系）。"""
    # 準備
    index = make_index(
        "rules:\n"
        f"  - rule: {tmp_path}/rules/a.md\n"
        "    name: python-core-naming\n"
        f"  - rule: {tmp_path}/rules/b.md\n",
        "project/rules.yaml",
    )
    server = running_server(index)
    # 実行
    result = server.call("list_rules", project_dir=str(project_dir), format="json")
    # 検証
    entries = cast("JsonTree", result.structured_content)["entries"]
    assert entries[0]["name"] == "python-core-naming"
    assert entries[1]["name"] is None


def test_normal_when_entry_has_exclude_args(
    tmp_path: Path,
    project_dir: Path,
    make_index: Callable[..., Path],
    running_server: Callable[..., RunningServer],
) -> None:
    """`exclude_args` を記載したエントリは索引に記載したままの値を、記載しないエントリは空のマップを返却する（正常系）。"""
    # 準備
    index = make_index(
        "rules:\n"
        f"  - rule: {tmp_path}/rules/a.md\n"
        "    exclude_args:\n"
        '      source: ["workspace-*"]\n'
        f"  - rule: {tmp_path}/rules/b.md\n",
        "project/rules.yaml",
    )
    server = running_server(index)
    # 実行
    result = server.call("list_rules", project_dir=str(project_dir), format="json")
    # 検証
    entries = cast("JsonTree", result.structured_content)["entries"]
    assert entries[0]["exclude_args"] == {"source": ["workspace-*"]}
    assert entries[1]["exclude_args"] == {}


def test_normal_when_entry_has_commands(
    tmp_path: Path,
    project_dir: Path,
    make_index: Callable[..., Path],
    running_server: Callable[..., RunningServer],
) -> None:
    """`commands` は索引に記載したままの値を、記載しないエントリは空のリストを返却する（正常系）。"""
    # 準備
    index = make_index(
        f"default_on: [write]\n"
        f"rules:\n"
        f"  - rule: {tmp_path}/rules/command.md\n"
        f'    commands: ["gh issue create*"]\n'
        f"    on: [command]\n"
        f"  - rule: {tmp_path}/rules/plain.md\n"
    )
    server = running_server(index)
    # 実行
    result = server.call("list_rules", project_dir=str(project_dir), format="json")
    # 検証
    entries = cast("JsonTree", result.structured_content)["entries"]
    assert [(entry["commands"], entry["on"]) for entry in entries] == [
        (["gh issue create*"], ["command"]),
        ([], ["write"]),
    ]


def test_normal_when_entry_has_excluded_projects(
    tmp_path: Path,
    make_index: Callable[..., Path],
    running_server: Callable[..., RunningServer],
) -> None:
    """`project_dir` を除外するエントリを `excluded_entries` に分け、ほかのプロジェクトでは `entries` に返却する（正常系）。"""
    # 準備
    index = make_index(
        "rules:\n"
        f"  - rule: {tmp_path}/rules/a.md\n"
        "    projects:\n"
        '      exclude: ["app"]\n'
        f"  - rule: {tmp_path}/rules/b.md\n"
    )
    server = running_server(global_indexes=[index])
    # 実行
    first = server.call("list_rules", project_dir=str(tmp_path / "app"), format="json")
    second = server.call("list_rules", project_dir=str(tmp_path / "other"), format="json")
    # 検証
    excluded = cast("JsonTree", first.structured_content)
    used = cast("JsonTree", second.structured_content)
    assert [(entry["rule"], entry["projects"]) for entry in excluded["entries"]] == [
        (f"{tmp_path}/rules/b.md", {})
    ]
    assert excluded["total"] == 1
    assert excluded["excluded_entries"] == [
        {
            "index": str(index),
            "position": 0,
            "rev": used["entries"][0]["rev"],
            "rule": f"{tmp_path}/rules/a.md",
        }
    ]
    assert "除外したエントリ 1 件" in excluded["output"]
    assert [(entry["rule"], entry["projects"]) for entry in used["entries"]] == [
        (f"{tmp_path}/rules/a.md", {"exclude": ["app"]}),
        (f"{tmp_path}/rules/b.md", {}),
    ]
    assert used["excluded_entries"] == []
