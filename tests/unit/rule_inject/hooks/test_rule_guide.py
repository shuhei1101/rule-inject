"""hooks/rule_guide.py の単体テスト。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from rule_inject.hooks._runner import SETTINGS_FAILURE_SUMMARY, HookOutput, PreToolUseOutput
from rule_inject.hooks.rule_guide import guide_rules
from rule_inject.shared.prompts import load_hook_prompt

if TYPE_CHECKING:
    from tests.json_tree import JsonTree

    from rule_inject.shared.json_types import JsonObject


RULE = "/r/python.md"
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


def _pre_tool_use(result: HookOutput | None) -> PreToolUseOutput:
    """PreToolUse の出力の `hookSpecificOutput` を取り出す。"""
    assert result is not None
    return cast("PreToolUseOutput", result["hookSpecificOutput"])


def test_handle_when_blocked(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """止める（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, paths=["**/*.py"], on=["write"]))
    payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "src" / "app.py"), "content": ""},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert output.get("permissionDecision", "") == "deny"
    assert RULE in output.get("permissionDecisionReason", "")
    assert "Read で参照してください" in output.get("permissionDecisionReason", "")


def test_handle_when_already_read(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
    write_record: Callable[[Sequence[str]], Path],
) -> None:
    """既読なら何も出さない（正常系）。"""
    # 準備
    rule = rule_file("python.md", "test")
    env = guide_env(index_text(str(rule), paths=["**/*.py"], on=["write"]))
    write_record([f"{rule}\t{HASH_TEST}"])
    payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "src" / "app.py"), "content": ""},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is None


def test_handle_when_not_blocking(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """止めずに案内する（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, paths=["**/*.py"], on=["write"]))
    payload = hook_payload(
        "PreToolUse",
        tool_name="Read",
        tool_input={"file_path": str(tmp_path / "src" / "app.py")},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert "permissionDecision" not in output
    assert RULE in output.get("additionalContext", "")


def test_handle_when_bash(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """Bash の読むコマンドで止める（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, paths=["**/*.py"], on=["read"]))
    target = tmp_path / "app.py"
    target.write_text("print()\n", encoding="utf-8")
    payload = hook_payload("PreToolUse", tool_name="Bash", tool_input={"command": f"cat {target}"})
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert output.get("permissionDecision", "") == "deny"
    assert RULE in output.get("permissionDecisionReason", "")


def test_handle_when_grep_folder(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """Grep がフォルダを指すときは照合しない（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, paths=["**/*"], on=["read"]))
    payload = hook_payload(
        "PreToolUse",
        tool_name="Grep",
        tool_input={"pattern": "foo", "path": str(tmp_path)},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is None


def test_handle_when_index_unreadable(
    tmp_path: Path,
    settings_env: Callable[..., dict[str, str]],
    make_index: Callable[..., Path],
    hook_payload: Callable[..., JsonObject],
    read_daily_log: Callable[[], list[JsonTree]],
) -> None:
    """索引が読めないとき止めずに理由を記載する（正常系）。"""
    # 準備
    missing = tmp_path / "missing.yaml"
    broken = make_index("rules:\n  - foo: bar\n", "broken.yaml")
    env = settings_env(indexes=[str(missing), str(broken)])
    payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "app.py"), "content": ""},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert "permissionDecision" not in output
    assert str(missing) in output.get("additionalContext", "")
    assert str(broken) in output.get("additionalContext", "")
    assert read_daily_log()[0]["operation"] == "read_index"


def test_handle_when_record_unreadable(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    write_record: Callable[[Sequence[str]], Path],
    unwritable: Callable[[Path, int], Path],
    read_daily_log: Callable[[], list[JsonTree]],
) -> None:
    """記録が読めないとき止めずに理由を記載する（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, paths=["**/*.py"], on=["write"]))
    record_file = unwritable(write_record([f"{RULE}\t{HASH_TEST}"]), 0o000)
    payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "src" / "app.py"), "content": ""},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert "permissionDecision" not in output
    assert str(record_file) in output.get("additionalContext", "")
    assert read_daily_log()[0]["operation"] == "read_record"


def test_handle_when_already_guided(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    write_guided: Callable[[Sequence[str]], Path],
) -> None:
    """案内済みなら止めない案内を出さない（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, paths=["**/*.py"], on=["write"]))
    write_guided([RULE])
    payload = hook_payload(
        "PreToolUse",
        tool_name="Read",
        tool_input={"file_path": str(tmp_path / "src" / "app.py")},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is None


def test_handle_when_guided_recorded(
    tmp_path: Path,
    state_dir: Path,
    session_id: str,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    read_lines: Callable[[Path], list[str]],
) -> None:
    """止めない案内に記載した場所だけを案内済みにする（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, paths=["**/*.py"], on=["write"]))
    guided_file = state_dir / f"{session_id}.guided.txt"
    write_payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "src" / "app.py"), "content": ""},
    )
    read_payload = hook_payload(
        "PreToolUse",
        tool_name="Read",
        tool_input={"file_path": str(tmp_path / "src" / "app.py")},
    )
    # 実行
    blocked = guide_rules(write_payload, env)
    guided_after_write = guided_file.exists()
    guide_rules(read_payload, env)
    # 検証
    assert blocked is not None
    assert _pre_tool_use(blocked).get("permissionDecision", "") == "deny"
    assert not guided_after_write
    assert read_lines(guided_file) == [RULE]


def test_handle_when_guided_unwritable(
    tmp_path: Path,
    state_dir: Path,
    session_id: str,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    unwritable: Callable[[Path, int], Path],
    read_daily_log: Callable[[], list[JsonTree]],
) -> None:
    """案内済みに書き込めなくても案内を出す（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, paths=["**/*.py"], on=["write"]))
    state_dir.mkdir()
    unwritable(state_dir, 0o555)
    payload = hook_payload(
        "PreToolUse",
        tool_name="Read",
        tool_input={"file_path": str(tmp_path / "src" / "app.py")},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert "permissionDecision" not in output
    assert RULE in output.get("additionalContext", "")
    assert str(state_dir / f"{session_id}.guided.txt") in output.get("additionalContext", "")
    assert read_daily_log()[0]["operation"] == "write_record"


def test_handle_when_mcp_args(
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """MCP のツールの引数で照合する（正常系）。"""
    # 準備
    env = guide_env(
        index_text(RULE, tools=["mcp__*__search_*"], args={"kind": ["rule"]}, on=["mcp"]),
    )
    matched = hook_payload(
        "PreToolUse",
        tool_name="mcp__docs__search_docs",
        tool_input={"kind": "rule"},
    )
    unmatched = hook_payload(
        "PreToolUse",
        tool_name="mcp__docs__search_docs",
        tool_input={"kind": "note"},
    )
    # 実行
    blocked = guide_rules(matched, env)
    passed = guide_rules(unmatched, env)
    # 検証
    assert blocked is not None
    assert _pre_tool_use(blocked).get("permissionDecision", "") == "deny"
    assert passed is None


def test_handle_when_rule_changed(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
    write_record: Callable[[Sequence[str]], Path],
) -> None:
    """読んだ後に変わったルールを案内する（正常系）。"""
    # 準備
    rule = rule_file("python.md", "test")
    env = guide_env(index_text(str(rule), paths=["**/*.py"], on=["write"]))
    write_record([f"{rule}\t{HASH_TEST}"])
    rule.write_text("changed", encoding="utf-8")
    payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "src" / "app.py"), "content": ""},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert output.get("permissionDecision", "") == "deny"
    assert str(rule) in output.get("permissionDecisionReason", "")


def test_handle_when_settings_unreadable(
    tmp_path: Path,
    unreadable_env: Callable[[str], dict[str, str]],
    hook_payload: Callable[..., JsonObject],
    default_log_folder: Path,
    read_default_log: Callable[[], list[JsonTree]],
) -> None:
    """設定ファイルが読めないときは照合せずに通知する（正常系）。"""
    # 準備
    env = unreadable_env("unknown_key")
    payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "src" / "app.py"), "content": ""},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert "permissionDecision" not in output
    context = output.get("additionalContext", "")
    assert load_hook_prompt(SETTINGS_FAILURE_SUMMARY) in context
    assert env["RULE_INJECT_CONFIG"] in context
    assert str(default_log_folder / f"{datetime.now(UTC):%Y%m%d}_rule-inject.log") in context
    logged = read_default_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "read_settings"


def test_handle_when_read_tool(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """参照するツールを添えて止める（正常系）。"""
    # 準備
    env = guide_env(
        "rules:\n"
        f"  - rule: {RULE}\n"
        "    paths: ['**/*.py']\n"
        "    on: [write]\n"
        "    read_tool:\n"
        "      tool: mcp__docs__search_docs\n"
        """      args: '{"filter": {"field": "id", "op": "eq", "values": ["python"]}}'\n"""
    )
    payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "src" / "app.py"), "content": ""},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert output.get("permissionDecision", "") == "deny"
    lines = output.get("permissionDecisionReason", "").splitlines()
    assert lines[lines.index(f"- {RULE}") + 1] == (
        '  ツール: mcp__docs__search_docs {"filter": {"field": "id", "op": "eq", "values": ["python"]}}'
    )


def test_handle_when_read_tools_merged(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """複数のパスに該当した同じルールの参照するツールをまとめる（正常系）。"""
    # 準備
    env = guide_env(
        "rules:\n"
        f"  - rule: {RULE}\n"
        "    paths: ['**/a.py']\n"
        "    on: [read]\n"
        "    read_tool:\n"
        "      tool: mcp__a__get\n"
        f"  - rule: {RULE}\n"
        "    paths: ['**/b.py']\n"
        "    on: [read]\n"
        "    read_tool:\n"
        "      tool: mcp__b__get\n"
    )
    first = tmp_path / "a.py"
    second = tmp_path / "b.py"
    first.write_text("print()\n", encoding="utf-8")
    second.write_text("print()\n", encoding="utf-8")
    payload = hook_payload(
        "PreToolUse", tool_name="Bash", tool_input={"command": f"cat {first} {second}"}
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    reason = _pre_tool_use(result).get("permissionDecisionReason", "")
    lines = reason.splitlines()
    assert lines.count(f"- {RULE}") == 1
    start = lines.index(f"- {RULE}")
    assert lines[start + 1 : start + 3] == ["  ツール: mcp__a__get {}", "  ツール: mcp__b__get {}"]


def test_handle_when_read_tool_invalid(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    hook_payload: Callable[..., JsonObject],
    read_daily_log: Callable[[], list[JsonTree]],
) -> None:
    """書式の誤った `read_tool` の索引は読めない索引として通知する（正常系）。"""
    # 準備
    env = guide_env(
        "rules:\n"
        f"  - rule: {RULE}\n"
        "    paths: ['**/*.py']\n"
        "    on: [write]\n"
        "    read_tool:\n"
        """      args: '{"id": "python"}'\n"""
    )
    payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "app.py"), "content": ""},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert "permissionDecision" not in output
    assert "索引を読めませんでした" in output.get("additionalContext", "")
    assert read_daily_log()[0]["operation"] == "read_index"


def test_handle_when_reading_rule_itself(
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
) -> None:
    """ルールのファイル自身を読み込む操作を止めない（正常系）。"""
    # 準備
    rule = rule_file("a.md")
    env = guide_env(index_text(str(rule), paths=["**/*.md"], on=["read"]))
    payload = hook_payload("PreToolUse", tool_name="Read", tool_input={"file_path": str(rule)})
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is None


def test_handle_when_reading_rules_matching_each_other(
    guide_env: Callable[[str], dict[str, str]],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
) -> None:
    """互いのファイルにヒットするルールを止めずに案内する（正常系）。"""
    # 準備
    rule_a = rule_file("a.md")
    rule_b = rule_file("b.md")
    env = guide_env(
        "rules:\n"
        f"  - rule: {rule_a}\n"
        "    paths: ['**/b.md']\n"
        "    on: [read]\n"
        f"  - rule: {rule_b}\n"
        "    paths: ['**/a.md']\n"
        "    on: [read]\n"
    )
    payload = hook_payload("PreToolUse", tool_name="Read", tool_input={"file_path": str(rule_a)})
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert "permissionDecision" not in output
    assert f"- {rule_b}" in output.get("additionalContext", "")
    assert f"- {rule_a}" not in output.get("additionalContext", "")


def test_handle_when_reading_rule_and_other_file(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
) -> None:
    """ルールでないファイルも読み込むときは自身だけを除いて止める（正常系）。"""
    # 準備
    rule_a = rule_file("a.md")
    rule_r = rule_file("r.md")
    target = tmp_path / "c.py"
    target.write_text("print()\n", encoding="utf-8")
    env = guide_env(
        "rules:\n"
        f"  - rule: {rule_a}\n"
        "    paths: ['**/a.md']\n"
        "    on: [read]\n"
        f"  - rule: {rule_r}\n"
        "    paths: ['**/c.py']\n"
        "    on: [read]\n"
    )
    payload = hook_payload(
        "PreToolUse", tool_name="Bash", tool_input={"command": f"cat {rule_a} {target}"}
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert output.get("permissionDecision", "") == "deny"
    assert f"- {rule_r}" in output.get("permissionDecisionReason", "")
    assert f"- {rule_a}" not in output.get("permissionDecisionReason", "")


def test_handle_when_reading_rule_by_symlink(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
) -> None:
    """シンボリックリンクを解いてルールの場所と比べる（正常系）。"""
    # 準備
    rule = rule_file("a.md")
    link = tmp_path / "link.md"
    link.symlink_to(rule)
    env = guide_env(index_text(str(rule), paths=["**/*.md"], on=["read"]))
    payload = hook_payload("PreToolUse", tool_name="Read", tool_input={"file_path": str(link)})
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is None


def test_handle_when_writing_rule_itself(
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
) -> None:
    """ルールのファイル自身への書き込みは今までどおり止める（正常系）。"""
    # 準備
    rule = rule_file("a.md")
    env = guide_env(index_text(str(rule), paths=["**/*.md"], on=["write"]))
    payload = hook_payload(
        "PreToolUse", tool_name="Write", tool_input={"file_path": str(rule), "content": ""}
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert output.get("permissionDecision", "") == "deny"
    assert str(rule) in output.get("permissionDecisionReason", "")


def test_handle_when_discarded_once(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
    write_discarded: Callable[[Sequence[str]], Path],
) -> None:
    """1 回捨てられたルールは止める（正常系）。"""
    # 準備
    rule = rule_file("python.md", "test")
    env = guide_env(index_text(str(rule), paths=["**/*.py"], on=["write"]))
    write_discarded([f"{rule}\t{HASH_TEST}"])
    payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "src" / "app.py"), "content": ""},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    output = _pre_tool_use(result)
    assert output.get("permissionDecision", "") == "deny"
    assert str(rule) in output.get("permissionDecisionReason", "")


def test_handle_when_discarded_twice(
    state_dir: Path,
    session_id: str,
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
    write_discarded: Callable[[Sequence[str]], Path],
    read_lines: Callable[[Path], list[str]],
) -> None:
    """今と同じ本文で 2 回捨てられたルールは、止めずに 1 回のみ案内する（正常系）。"""
    # 準備
    rule = rule_file("python.md", "test")
    env = guide_env(index_text(str(rule), paths=["**/*.py"], on=["write"]))
    write_discarded([f"{rule}\t{HASH_TEST}", f"{rule}\t{HASH_TEST}"])
    payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "src" / "app.py"), "content": ""},
    )
    # 実行
    first = guide_rules(payload, env)
    second = guide_rules(payload, env)
    # 検証
    output = _pre_tool_use(first)
    assert "permissionDecision" not in output
    assert str(rule) in output.get("additionalContext", "")
    assert read_lines(state_dir / f"{session_id}.guided.txt") == [str(rule)]
    assert second is None


def test_handle_when_rule_changed_after_discarded(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
    write_discarded: Callable[[Sequence[str]], Path],
) -> None:
    """2 回捨てられた後に本文が変わったルールは止める（正常系）。"""
    # 準備
    rule = rule_file("python.md", "changed")
    env = guide_env(index_text(str(rule), paths=["**/*.py"], on=["write"]))
    write_discarded([f"{rule}\t{HASH_TEST}", f"{rule}\t{HASH_TEST}"])
    payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "src" / "app.py"), "content": ""},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    output = _pre_tool_use(result)
    assert output.get("permissionDecision", "") == "deny"
    assert str(rule) in output.get("permissionDecisionReason", "")


def test_handle_when_discarded_twice_with_blocking(
    state_dir: Path,
    session_id: str,
    settings_env: Callable[..., dict[str, str]],
    make_index: Callable[..., Path],
    tmp_path: Path,
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
    write_discarded: Callable[[Sequence[str]], Path],
) -> None:
    """ほかに止めるルールがあれば両方を記載して止める（正常系）。"""
    # 準備
    discarded = rule_file("discarded.md", "test")
    blocking = rule_file("blocking.md", "test")
    first = make_index(index_text(str(discarded), paths=["**/*.py"], on=["write"]), "first.yaml")
    second = make_index(index_text(str(blocking), paths=["**/*.py"], on=["write"]), "second.yaml")
    env = settings_env(indexes=[str(first), str(second)])
    write_discarded([f"{discarded}\t{HASH_TEST}", f"{discarded}\t{HASH_TEST}"])
    payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "src" / "app.py"), "content": ""},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    output = _pre_tool_use(result)
    assert output.get("permissionDecision", "") == "deny"
    reason = output.get("permissionDecisionReason", "")
    assert [line for line in reason.splitlines() if line.startswith("- ")] == [
        f"- {blocking}",
        f"- {discarded}",
    ]
    assert not (state_dir / f"{session_id}.guided.txt").exists()


def test_handle_when_discarded_unreadable(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
    write_discarded: Callable[[Sequence[str]], Path],
    unwritable: Callable[[Path, int], Path],
    read_daily_log: Callable[[], list[JsonTree]],
) -> None:
    """破棄の記録が読み込めなければ止めずに案内する（正常系）。"""
    # 準備
    rule = rule_file("python.md", "test")
    env = guide_env(index_text(str(rule), paths=["**/*.py"], on=["write"]))
    discarded_file = unwritable(write_discarded([f"{rule}\t{HASH_TEST}"]), 0o000)
    payload = hook_payload(
        "PreToolUse",
        tool_name="Write",
        tool_input={"file_path": str(tmp_path / "src" / "app.py"), "content": ""},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    output = _pre_tool_use(result)
    assert "permissionDecision" not in output
    context = output.get("additionalContext", "")
    assert str(rule) in context
    assert "破棄の記録を読めませんでした。" in context
    assert str(discarded_file) in context
    assert [line["operation"] for line in read_daily_log()] == ["read_record"]


def test_handle_when_not_blocking_with_discarded_unreadable(
    tmp_path: Path,
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
    write_discarded: Callable[[Sequence[str]], Path],
    unwritable: Callable[[Path, int], Path],
    log_folder: Path,
) -> None:
    """止めるルールが無ければ破棄の記録を読み込まない（正常系）。"""
    # 準備
    rule = rule_file("python.md", "test")
    env = guide_env(index_text(str(rule), paths=["**/*.py"], on=["write"]))
    discarded_file = unwritable(write_discarded([f"{rule}\t{HASH_TEST}"]), 0o000)
    payload = hook_payload(
        "PreToolUse",
        tool_name="Read",
        tool_input={"file_path": str(tmp_path / "src" / "app.py")},
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    context = _pre_tool_use(result).get("additionalContext", "")
    assert str(rule) in context
    assert str(discarded_file) not in context
    assert not log_folder.exists()


def test_handle_when_bash_command(
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """コマンドにヒットするルールで止める（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, commands=["gh issue create*"], on=["command"]))
    payload = hook_payload(
        "PreToolUse", tool_name="Bash", tool_input={"command": "cd x && gh issue create"}
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    output = _pre_tool_use(result)
    assert output.get("permissionDecision", "") == "deny"
    assert RULE in output.get("permissionDecisionReason", "")


def test_handle_when_bash_command_not_blocking(
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """`on` に `command` が無ければ止めずに案内する（正常系）。"""
    # 準備
    env = guide_env(index_text(RULE, commands=["gh issue create*"], on=["write"]))
    payload = hook_payload(
        "PreToolUse", tool_name="Bash", tool_input={"command": "gh issue create"}
    )
    # 実行
    result = guide_rules(payload, env)
    # 検証
    output = _pre_tool_use(result)
    assert "permissionDecision" not in output
    assert RULE in output.get("additionalContext", "")


def test_handle_when_bash_command_reads_rule(
    guide_env: Callable[[str], dict[str, str]],
    index_text: Callable[..., str],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
) -> None:
    """ルールのファイルだけを読み込むコマンドは、コマンドでヒットした自身のルールで止めない（正常系）。"""
    # 準備
    rule = rule_file("a.md")
    env = guide_env(index_text(str(rule), commands=["cat *"], on=["command"]))
    payload = hook_payload(
        "PreToolUse", tool_name="Bash", tool_input={"command": "cat a.md"}, cwd=rule.parent
    )
    # 実行・検証
    assert guide_rules(payload, env) is None
