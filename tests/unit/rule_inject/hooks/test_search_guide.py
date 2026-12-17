"""hooks/search_guide.py の単体テスト。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from rule_inject.features.guidance.service import READ_TOOL_NOTE, SEARCH_HEADER
from rule_inject.hooks._runner import SETTINGS_FAILURE_SUMMARY
from rule_inject.hooks.search_guide import search_guide
from rule_inject.shared.prompts import load_hook_prompt

if TYPE_CHECKING:
    from tests.json_tree import JsonTree

    from rule_inject.shared.json_types import JsonObject


RULE = "/r/python.md"
OTHER_RULE = "/r/other.md"
# 本文が `test` のルールの本文のハッシュ
HASH_TEST = "sha256:9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"


@pytest.fixture
def guide_env(
    settings_env: Callable[..., dict[str, str]],
    make_index: Callable[..., Path],
) -> Callable[[str], dict[str, str]]:
    """索引の文字列を書き込み、設定ファイルの `global.indexes` で指す環境変数を返却する factory。"""

    def _env(text: str) -> dict[str, str]:
        """text を索引として配置し、その索引を指す設定ファイルを `RULE_INJECT_CONFIG` で指す。"""
        return settings_env(indexes=[str(make_index(text))])

    return _env


@pytest.fixture
def python_file(tmp_path: Path) -> Path:
    """検索の結果に出る実在する Python のファイル。"""
    path = tmp_path / "app.py"
    path.write_text("print()\n", encoding="utf-8")
    return path


def test_search_guide(
    state_dir: Path,
    session_id: str,
    python_file: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    read_lines: Callable[[Path], list[str]],
) -> None:
    """Grep の結果に該当するルールを案内する（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, paths=["**/*.py"]))
    payload = hook_payload(
        "PostToolUse",
        tool_name="Grep",
        tool_input={"pattern": "print", "path": str(python_file.parent)},
        tool_response={"mode": "files_with_matches", "filenames": [python_file.name]},
    )
    # 実行
    result = search_guide(payload, env)
    # 検証
    assert result is not None
    output = result["hookSpecificOutput"]
    assert output["hookEventName"] == "PostToolUse"
    assert output.get("additionalContext", "").startswith(load_hook_prompt(SEARCH_HEADER))
    assert RULE in output.get("additionalContext", "")
    assert read_lines(state_dir / f"{session_id}.guided.txt") == [RULE]


def test_search_guide_when_not_search(
    python_file: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """検索でない Bash は確認しない（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, paths=["**/*.py"]))
    payload = hook_payload(
        "PostToolUse",
        tool_name="Bash",
        tool_input={"command": "git merge main"},
        tool_response={"stdout": f"{python_file}\n", "stderr": ""},
    )
    # 実行
    result = search_guide(payload, env)
    # 検証
    assert result is None


def test_search_guide_when_read_or_guided(
    python_file: Path,
    guide_env: Callable[[str], dict[str, str]],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
    write_record: Callable[[Sequence[str]], Path],
    write_guided: Callable[[Sequence[str]], Path],
) -> None:
    """既読と案内済みを除く（正常系）。"""
    # 準備
    read_rule = rule_file("python.md", "test")
    env = guide_env(
        "rules:\n"
        f"  - rule: {read_rule}\n"
        '    paths:\n      - "**/*.py"\n'
        f"  - rule: {OTHER_RULE}\n"
        '    paths:\n      - "**/*.py"\n'
    )
    write_record([f"{read_rule}\t{HASH_TEST}"])
    write_guided([OTHER_RULE])
    payload = hook_payload(
        "PostToolUse",
        tool_name="Grep",
        tool_input={"pattern": "print", "path": str(python_file.parent)},
        tool_response={"mode": "files_with_matches", "filenames": [python_file.name]},
    )
    # 実行
    result = search_guide(payload, env)
    # 検証
    assert result is None


def test_search_guide_when_invalid_session_id(
    python_file: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """session_id の形式に合わなければ案内しない（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, paths=["**/*.py"]))
    payload = hook_payload(
        "PostToolUse",
        tool_name="Grep",
        tool_input={"pattern": "print", "path": str(python_file.parent)},
        tool_response={"mode": "files_with_matches", "filenames": [python_file.name]},
        session_id="../x",
    )
    # 実行
    result = search_guide(payload, env)
    # 検証
    assert result is None


def test_search_guide_when_guided_unwritable(
    state_dir: Path,
    session_id: str,
    python_file: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    unwritable: Callable[[Path, int], Path],
    read_daily_log: Callable[[], list[JsonTree]],
) -> None:
    """案内済みに書き込めなくても案内を出す（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, paths=["**/*.py"]))
    state_dir.mkdir()
    unwritable(state_dir, 0o555)
    payload = hook_payload(
        "PostToolUse",
        tool_name="Grep",
        tool_input={"pattern": "print", "path": str(python_file.parent)},
        tool_response={"mode": "files_with_matches", "filenames": [python_file.name]},
    )
    # 実行
    result = search_guide(payload, env)
    # 検証
    assert result is not None
    context = result["hookSpecificOutput"].get("additionalContext", "")
    assert RULE in context
    assert str(state_dir / f"{session_id}.guided.txt") in context
    log_entry = read_daily_log()[0]
    assert log_entry["component"] == "search_guide"
    assert log_entry["operation"] == "write_record"


def test_search_guide_when_rule_changed(
    python_file: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
    write_record: Callable[[Sequence[str]], Path],
) -> None:
    """読んだ後に変わったルールを案内する（正常系）。"""
    # 準備
    rule = rule_file("python.md", "test")
    env = guide_env(index_text(str(rule), paths=["**/*.py"]))
    write_record([f"{rule}\t{HASH_TEST}"])
    rule.write_text("changed", encoding="utf-8")
    payload = hook_payload(
        "PostToolUse",
        tool_name="Grep",
        tool_input={"pattern": "print", "path": str(python_file.parent)},
        tool_response={"mode": "files_with_matches", "filenames": [python_file.name]},
    )
    # 実行
    result = search_guide(payload, env)
    # 検証
    assert result is not None
    assert str(rule) in result["hookSpecificOutput"].get("additionalContext", "")


def test_search_guide_when_settings_unreadable(
    xdg_state_home: Path,
    session_id: str,
    python_file: Path,
    unreadable_env: Callable[[str], dict[str, str]],
    hook_payload: Callable[..., JsonObject],
    default_log_folder: Path,
    read_default_log: Callable[[], list[JsonTree]],
) -> None:
    """設定ファイルが読めないときは照合せずに通知する（正常系）。"""
    # 準備
    env = unreadable_env("broken")
    payload = hook_payload(
        "PostToolUse",
        tool_name="Grep",
        tool_input={"pattern": "print", "path": str(python_file.parent)},
        tool_response={"mode": "files_with_matches", "filenames": [python_file.name]},
    )
    # 実行
    result = search_guide(payload, env)
    # 検証
    assert result is not None
    context = result["hookSpecificOutput"].get("additionalContext", "")
    assert load_hook_prompt(SETTINGS_FAILURE_SUMMARY) in context
    assert env["RULE_INJECT_CONFIG"] in context
    assert str(default_log_folder / f"{datetime.now(UTC):%Y%m%d}_rule-inject.log") in context
    assert not (xdg_state_home / "rule-inject" / f"{session_id}.guided.txt").exists()
    logged = read_default_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "read_settings"


def test_search_guide_when_read_tool(
    python_file: Path,
    guide_env: Callable[[str], dict[str, str]],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """参照するツールを添えて案内する（正常系）。"""
    # 準備
    env = guide_env(
        "rules:\n"
        f"  - rule: {RULE}\n"
        "    paths: ['**/*.py']\n"
        "    read_tool:\n"
        "      tool: mcp__docs__search_docs\n"
    )
    payload = hook_payload(
        "PostToolUse",
        tool_name="Grep",
        tool_input={"pattern": "print", "path": str(python_file.parent)},
        tool_response={"mode": "files_with_matches", "filenames": [python_file.name]},
    )
    # 実行
    result = search_guide(payload, env)
    # 検証
    assert result is not None
    lines = result["hookSpecificOutput"].get("additionalContext", "").splitlines()
    assert lines[:2] == [load_hook_prompt(SEARCH_HEADER), load_hook_prompt(READ_TOOL_NOTE)]
    assert lines[lines.index(f"- {RULE}") + 1] == "  ツール: mcp__docs__search_docs {}"
