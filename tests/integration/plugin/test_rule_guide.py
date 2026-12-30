"""ルール案内（PreToolUse フック）の結合テスト。"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

if TYPE_CHECKING:
    from tests.json_tree import JsonTree


RULE = "/r/python.md"
# 本文が `# 規約\n` のルールの本文のハッシュ
HASH_RULE = "sha256:2bd9e5f1266128992c621bc85f433d4ab35c1307ec01c91c7e1efef9068d0fa8"


@pytest.fixture
def write_index(
    make_index: Callable[..., Path], index_text: Callable[..., str]
) -> Callable[..., Path]:
    """エントリを並べた索引を書き込み、そのパスを返却する factory。"""

    def _write(*entries: dict[str, object]) -> Path:
        """entries を索引の YAML にして書き込む。"""
        return make_index(index_text(*entries))

    return _write


@pytest.fixture
def write_payload(
    tmp_path: Path, hook_payload: Callable[..., dict[str, object]]
) -> Callable[..., dict[str, object]]:
    """まだ無い .py のパスを Write する PreToolUse の入力を作る factory。"""

    def _make(relative: str = "src/app.py") -> dict[str, object]:
        """tmp_path の下の relative を記載する Write の入力を返却する。"""
        return hook_payload(
            "PreToolUse",
            tool_name="Write",
            tool_input={"file_path": str(tmp_path / relative), "content": ""},
        )

    return _make


@pytest.fixture
def command_index(write_index: Callable[..., Path]) -> Path:
    """`gh issue create*` に該当するコマンドを止めるエントリを 1 つ持つ索引。"""
    return write_index({"rule": RULE, "commands": ["gh issue create*"], "on": ["command"]})


@pytest.fixture
def run_command(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
) -> Callable[[str, Path], JsonTree | None]:
    """Bash のコマンドの PreToolUse でルール案内を起動し、`hookSpecificOutput`（出力が無ければ None）を返却する関数。"""

    def _run(command: str, index: Path) -> JsonTree | None:
        """command を実行する前のフックを index で起動する。"""
        payload = hook_payload("PreToolUse", tool_name="Bash", tool_input={"command": command})
        completed = run_hook("rule_guide", payload, index=index)
        assert completed.returncode == 0, completed.stderr
        if completed.stdout == "":
            return None
        return cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]

    return _run


def test_normal_when_blocked(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """書く操作が必須の未読のルールで Write を止める（正常系）。"""
    # 準備
    index = write_index({"rule": RULE, "paths": ["**/*.py"], "on": ["write"]})
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]
    assert "Read で参照してください" in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_normal_when_already_read(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    write_record: Callable[..., Path],
) -> None:
    """該当するルールが既読なら何も出さない（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = write_index({"rule": str(rule), "paths": ["**/*.py"], "on": ["write"]})
    write_record([f"{rule}\t{HASH_RULE}"])
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_normal_when_not_blocked(
    tmp_path: Path,
    state_dir: Path,
    session_id: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
    read_lines: Callable[[Path], list[str]],
) -> None:
    """操作の種別が `on` に該当しない未読のルールは止めずに案内し、案内済みにする（正常系）。"""
    # 準備
    index = write_index({"rule": RULE, "paths": ["**/*.py"], "on": ["write"]})
    payload = hook_payload(
        "PreToolUse",
        tool_name="Read",
        tool_input={"file_path": str(tmp_path / "src" / "app.py")},
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert RULE in output["additionalContext"]
    assert "再試行してください" not in output["additionalContext"]
    assert read_lines(state_dir / f"{session_id}.guided.txt") == [RULE]
    assert completed.returncode == 0


def test_normal_when_read_by_bash(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """読むコマンドの引数から取り出したパスで照合して止める（正常系）。"""
    # 準備
    index = write_index({"rule": RULE, "paths": ["**/*.py"], "on": ["read"]})
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print()\n", encoding="utf-8")
    payload = hook_payload(
        "PreToolUse",
        tool_name="Bash",
        tool_input={"command": "cd src && cat app.py | head -n 5"},
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]


def test_normal_when_mcp_tool(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """`tools` の glob に該当する MCP のツールの呼び出しを止める（正常系）。"""
    # 準備
    index = write_index({"rule": RULE, "tools": ["mcp__*__create_*"]})
    payload = hook_payload("PreToolUse", tool_name="mcp__github__create_issue", tool_input={})
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]


def test_normal_when_duplicate_entries(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    rule_file: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """同じルールのエントリ 2 つを 1 件にまとめ、どちらかが止めるなら止める（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = make_index(
        index_text(
            {"rule": str(rule), "paths": ["**/*.py"], "on": ["read"]},
            {"rule": "./rules/python.md", "paths": ["**/*.py"], "on": ["write"]},
        )
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert output["permissionDecisionReason"].count(str(rule)) == 1


def test_normal_when_excluded(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """`exclude` に該当するパスには案内しない（正常系）。"""
    # 準備
    index = write_index(
        {"rule": RULE, "paths": ["**/*.py"], "exclude": ["**/tests/**"], "on": ["write"]}
    )
    # 実行
    completed = run_hook("rule_guide", write_payload("tests/test_app.py"), index=index)
    # 検証
    assert completed.stdout == ""
    assert completed.returncode == 0


@pytest.fixture
def hundred_entries() -> list[dict[str, object]]:
    """1 件 150 字前後の場所を持つ 100 件のエントリ（半数は書く操作が必須、半数は読む操作が必須）。"""
    return [
        {
            "rule": f"/rules/{'write' if number % 2 == 0 else 'read'}/{number:03d}/" + "x" * 130,
            "paths": ["**/*.py"],
            "on": ["write"] if number % 2 == 0 else ["read"],
        }
        for number in range(100)
    ]


def test_normal_when_guidance_too_long(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    hundred_entries: list[dict[str, object]],
) -> None:
    """案内が 10,000 字を超えるとき、収まる分だけ記載して残りの件数を添える（正常系）。"""
    # 準備
    index = write_index(*hundred_entries)
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    reason = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"][
        "permissionDecisionReason"
    ]
    assert len(reason) <= 10000
    assert reason.index("/rules/write/") < reason.index("/rules/read/")
    assert re.search(r"ほか \d+ 件のルール", str(reason))


def test_error_when_index_unreadable(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    make_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """索引が無いか書式に合わないとき、操作を止めずに理由を記載する（異常系）。"""
    # 準備
    missing = tmp_path / "missing.yaml"
    broken = make_index("rules:\n  - foo: bar\n", "broken.yaml")
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=[missing, broken])
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert str(missing) in output["additionalContext"]
    assert str(broken) in output["additionalContext"]
    assert completed.returncode == 0


def test_error_when_record_unreadable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    write_record: Callable[..., Path],
    unwritable: Callable[[Path, int], Path],
    read_log: Callable[[], list[JsonTree]],
) -> None:
    """記録ファイルが読めないとき、操作を止めずに理由を記載し、ログに書き込む（異常系）。"""
    # 準備
    index = write_index({"rule": RULE, "paths": ["**/*.py"], "on": ["write"]})
    record_file = unwritable(write_record([RULE]), 0o000)
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert str(record_file) in output["additionalContext"]
    logged = read_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "read_record"
    assert completed.returncode == 0


def test_normal_when_read_by_grep(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """組み込みの Grep が指すファイルで照合して止める（正常系）。"""
    # 準備
    index = write_index({"rule": RULE, "paths": ["**/*.py"], "on": ["read"]})
    target = tmp_path / "app.py"
    target.write_text("print()\n", encoding="utf-8")
    payload = hook_payload(
        "PreToolUse", tool_name="Grep", tool_input={"pattern": "print", "path": str(target)}
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]


@pytest.fixture
def read_payload(
    tmp_path: Path, hook_payload: Callable[..., dict[str, object]]
) -> Callable[..., dict[str, object]]:
    """まだ無い .py のパスを Read する PreToolUse の入力を作る factory。"""

    def _make(relative: str = "src/app.py") -> dict[str, object]:
        """tmp_path の下の relative を読む Read の入力を返却する。"""
        return hook_payload(
            "PreToolUse",
            tool_name="Read",
            tool_input={"file_path": str(tmp_path / relative)},
        )

    return _make


def test_normal_when_already_guided(
    state_dir: Path,
    session_id: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    read_payload: Callable[..., dict[str, object]],
    write_guided: Callable[..., Path],
    read_lines: Callable[[Path], list[str]],
) -> None:
    """案内済みのルールは止めない案内を出さない（正常系）。"""
    # 準備
    index = write_index({"rule": RULE, "paths": ["**/*.py"], "on": ["write"]})
    write_guided([RULE])
    # 実行
    completed = run_hook("rule_guide", read_payload(), index=index)
    # 検証
    assert completed.stdout == ""
    assert read_lines(state_dir / f"{session_id}.guided.txt") == [RULE]
    assert completed.returncode == 0


def test_normal_when_blocked_twice(
    state_dir: Path,
    session_id: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """止める案内に並べたルールは案内済みにせず、次も止める（正常系）。"""
    # 準備
    index = write_index({"rule": RULE, "paths": ["**/*.py"], "on": ["write"]})
    # 実行
    first = run_hook("rule_guide", write_payload(), index=index)
    second = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    assert (
        cast("JsonTree", json.loads(first.stdout))["hookSpecificOutput"]["permissionDecision"]
        == "deny"
    )
    assert (
        cast("JsonTree", json.loads(second.stdout))["hookSpecificOutput"]["permissionDecision"]
        == "deny"
    )
    assert not (state_dir / f"{session_id}.guided.txt").exists()


def test_normal_when_default_index(
    default_log_folder: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """設定ファイルが無いとき、既定の配置場所の索引で案内する（正常系）。"""
    # 準備
    make_index(
        index_text({"rule": RULE, "paths": ["**/*.py"], "on": ["write"]}),
        "rules.yaml",
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), no_config=True)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]
    assert "索引を読めませんでした" not in output["permissionDecisionReason"]
    assert not default_log_folder.exists()


def test_normal_when_indexes_empty(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    settings_text: Callable[..., str],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """該当した `projects` の要素の `indexes` が空の並びのとき、プロジェクトの既定の配置場所の索引を読まない（正常系）。"""
    # 準備
    make_index(
        index_text({"rule": RULE, "paths": ["**/*.py"], "on": ["write"]}),
        "rules.yaml",
    )
    config_text = settings_text() + f"projects:\n  - match: {tmp_path.name}\n    indexes: []\n"
    # 実行
    completed = run_hook("rule_guide", write_payload(), config_text=config_text)
    # 検証
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_normal_when_projects_matched(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    settings_text: Callable[..., str],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """`match` が該当した `projects` の要素の索引だけを、並びの順に追加して案内する（正常系）。"""
    # 準備
    entry = {"paths": ["**/*.py"], "on": ["write"]}
    make_index(index_text({"rule": "/r/a.md", **entry}), "rules/a.yaml")
    index_b = make_index(index_text({"rule": "/r/b.md", **entry}), "b.yaml")
    index_c = make_index(index_text({"rule": "/r/c.md", **entry}), "c.yaml")
    config_text = settings_text(indexes=[]) + (
        "projects:\n"
        f"  - match: {tmp_path.name}\n"
        "    indexes: [rules/a.yaml]\n"
        f"  - match: {tmp_path}\n"
        f'    indexes: ["{index_b}"]\n'
        "  - match: other-project\n"
        f'    indexes: ["{index_c}"]\n'
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), config_text=config_text)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert "/r/a.md" in output["permissionDecisionReason"]
    assert "/r/b.md" in output["permissionDecisionReason"]
    assert "/r/c.md" not in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_normal_when_worktree_matched(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    settings_text: Callable[..., str],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """`.claude/worktrees/` の下で起動したとき、本体のフォルダ名で `projects` の要素を照合する（正常系）。"""
    # 準備
    index = write_index({"rule": RULE, "paths": ["**/*.py"], "on": ["write"]})
    worktree = tmp_path / "repo" / ".claude" / "worktrees" / "feature"
    worktree.mkdir(parents=True)
    config_text = settings_text(indexes=[]) + (
        f'projects:\n  - match: repo\n    indexes: ["{index}"]\n'
    )
    # 実行
    completed = run_hook(
        "rule_guide", write_payload(), config_text=config_text, project_dir=worktree
    )
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_error_when_settings_unreadable(
    config_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    write_payload: Callable[..., dict[str, object]],
    read_default_log: Callable[[], list[JsonTree]],
) -> None:
    """設定ファイルが知らないキーを持つとき、既定値で動かさず、操作を止めずに理由を記載する（異常系）。"""
    # 準備
    make_index(
        index_text({"rule": RULE, "paths": ["**/*.py"], "on": ["write"]}),
        "rules.yaml",
    )
    config_text = "projects:\n  - match: repo\n    index:\n      - /a.yaml\n"
    # 実行
    completed = run_hook("rule_guide", write_payload(), config_text=config_text)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert str(config_path) in output["additionalContext"]
    assert "index" in output["additionalContext"]
    assert RULE not in output["additionalContext"]
    logged = read_default_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "read_settings"
    assert completed.returncode == 0


def test_normal_when_rule_has_variable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """`rule` の変数参照を環境変数で展開した場所で案内する（正常系）。"""
    # 準備
    index = write_index({"rule": '"!{RULES_DIR}/python.md"', "paths": ["**/*.py"], "on": ["write"]})
    # 実行
    completed = run_hook(
        "rule_guide", write_payload(), index=index, extra_env={"RULES_DIR": "/rules-dir"}
    )
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert "/rules-dir/python.md" in output["permissionDecisionReason"]
    assert "!{RULES_DIR}" not in output["permissionDecisionReason"]


def test_error_when_rule_variable_unset(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    read_log: Callable[[], list[JsonTree]],
) -> None:
    """未設定の名前が残ったエントリを読み飛ばし、止めずに理由を記載する（異常系）。"""
    # 準備
    index = write_index(
        {"rule": '"!{UNSET_DIR}/python.md"', "paths": ["**/*.py"], "on": ["write"]},
        {"rule": RULE, "paths": ["**/*.py"], "on": ["read"]},
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert str(index) in output["additionalContext"]
    assert "!{UNSET_DIR}/python.md" in output["additionalContext"]
    assert "UNSET_DIR" in output["additionalContext"]
    assert RULE in output["additionalContext"]
    logged = read_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "read_index"
    assert completed.returncode == 0


def test_error_when_guided_record_unwritable(
    state_dir: Path,
    session_id: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    read_payload: Callable[..., dict[str, object]],
    unwritable: Callable[[Path, int], Path],
    read_log: Callable[[], list[JsonTree]],
) -> None:
    """案内済みの記録に書き込めないとき、案内を出したうえで理由を記載し、ログに書き込む（異常系）。"""
    # 準備
    index = write_index({"rule": RULE, "paths": ["**/*.py"], "on": ["write"]})
    state_dir.mkdir()
    unwritable(state_dir, 0o500)
    # 実行
    completed = run_hook("rule_guide", read_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert RULE in output["additionalContext"]
    assert str(state_dir / f"{session_id}.guided.txt") in output["additionalContext"]
    logged = read_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "write_record"
    assert completed.returncode == 0


MCP_SEARCH_ENTRY = {
    "rule": RULE,
    "tools": ["mcp__*__search_*"],
    "args": {"tags": ["re:^python$"], "filter.kind": ["rule"]},
}


def test_normal_when_mcp_args_match(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """`args` のパターンに引数の値が該当する MCP のツールの呼び出しを止める（正常系）。"""
    # 準備
    index = write_index(MCP_SEARCH_ENTRY)
    payload = hook_payload(
        "PreToolUse",
        tool_name="mcp__docs__search_docs",
        tool_input={"query": "x", "tags": ["go", "python"], "filter": {"kind": "rule"}},
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_normal_when_mcp_args_unmatched(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """ツール名に該当しても、`args` のキーが無いか値が該当しなければ案内しない（正常系）。"""
    # 準備
    index = write_index(MCP_SEARCH_ENTRY)
    payload = hook_payload(
        "PreToolUse",
        tool_name="mcp__docs__search_docs",
        tool_input={"query": "x", "tags": ["go"]},
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    assert completed.stdout == ""
    assert completed.returncode == 0


MCP_FILTER_TREE_ENTRY = {
    "rule": RULE,
    "tools": ["mcp__*__search_docs"],
    "args": {"filter[tags]": ["re:^python$"], "filter[kind]": ["rule"]},
}


def test_normal_when_mcp_filter_tree_match(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """`args` の `{道筋}[{field}]` のパターンに、条件の木の入れ子の束の中の値が該当する MCP のツールの呼び出しを止める（正常系）。"""
    # 準備
    index = write_index(MCP_FILTER_TREE_ENTRY)
    payload = hook_payload(
        "PreToolUse",
        tool_name="mcp__dev-docs__search_docs",
        tool_input={
            "filter": {
                "and": [
                    {"field": "kind", "op": "eq", "values": ["rule"]},
                    {
                        "or": [
                            {"field": "tags", "op": "eq", "values": ["go"]},
                            {"field": "tags", "op": "eq", "values": ["python"]},
                        ]
                    },
                ]
            }
        },
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_normal_when_mcp_filter_tree_negated(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """パターンに該当する値が `not` の中か否定の `op` の条件にしか無い呼び出しは案内しない（正常系）。"""
    # 準備
    index = write_index(MCP_FILTER_TREE_ENTRY)
    payload = hook_payload(
        "PreToolUse",
        tool_name="mcp__dev-docs__search_docs",
        tool_input={
            "filter": {
                "and": [
                    {"field": "kind", "op": "eq", "values": ["rule"]},
                    {"not": {"field": "tags", "op": "eq", "values": ["python"]}},
                    {"field": "tags", "op": "ne", "values": ["python"]},
                ]
            }
        },
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    assert completed.stdout == ""
    assert completed.returncode == 0


MCP_EXCLUDE_ENTRY = {
    "rule": RULE,
    "tools": ["mcp__*__write_docs"],
    "exclude_args": {"source": ["workspace-*"]},
}


def test_normal_when_mcp_args_excluded(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """`tools` に該当しても、`exclude_args` のパターンに引数の値が該当する MCP のツールの呼び出しでは案内しない（正常系）。"""
    # 準備
    index = write_index(MCP_EXCLUDE_ENTRY)
    payload = hook_payload(
        "PreToolUse", tool_name="mcp__docs__write_docs", tool_input={"source": "workspace-1"}
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_normal_when_mcp_args_partly_excluded(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """`exclude_args` のキーの値が配列で、除外のパターンに該当しない要素を 1 つでも含む呼び出しは止める（正常系）。"""
    # 準備
    index = write_index(MCP_EXCLUDE_ENTRY)
    payload = hook_payload(
        "PreToolUse",
        tool_name="mcp__docs__write_docs",
        tool_input={"source": ["knowledge", "workspace-1"]},
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_normal_when_exclude_args_key_absent(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """`exclude_args` のキーを引数に持たない呼び出しは除外せずに止める（正常系）。"""
    # 準備
    index = write_index(MCP_EXCLUDE_ENTRY)
    payload = hook_payload(
        "PreToolUse", tool_name="mcp__docs__write_docs", tool_input={"id": "doc-1"}
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]
    assert completed.returncode == 0


@pytest.mark.parametrize(
    "tool_input",
    [
        pytest.param({"docs": [{"source": "workspace-1"}, {"id": "x"}]}, id="element_without_key"),
        pytest.param({"docs": [{"source": {"name": "workspace-1"}}]}, id="object_value"),
        pytest.param({"docs": []}, id="no_values"),
    ],
)
def test_normal_when_exclude_args_untraceable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
    tool_input: dict[str, object],
) -> None:
    """`exclude_args` のキーの道筋をたどれない値を含む呼び出しは除外せずに止める（正常系）。"""
    # 準備
    index = write_index(
        {
            "rule": RULE,
            "tools": ["mcp__*__write_docs"],
            "exclude_args": {"docs.source": ["workspace-*"]},
        }
    )
    payload = hook_payload("PreToolUse", tool_name="mcp__docs__write_docs", tool_input=tool_input)
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_normal_when_exclude_args_tree_or_other_field(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """`exclude_args` の `{道筋}[{field}]` のキーで、条件の木の `or` に `field` の違う枝を持つ呼び出しは除外せずに止める（正常系）。"""
    # 準備
    index = write_index(
        {
            "rule": RULE,
            "tools": ["mcp__*__search_docs"],
            "exclude_args": {"filter[tags]": ["workspace"]},
        }
    )
    payload = hook_payload(
        "PreToolUse",
        tool_name="mcp__docs__search_docs",
        tool_input={
            "filter": {
                "or": [
                    {"field": "tags", "op": "eq", "values": ["workspace"]},
                    {"field": "kind", "op": "eq", "values": ["rule"]},
                ]
            }
        },
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_normal_when_exclude_args_regex(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """`re:` で始まる `exclude_args` のパターンを正規表現の部分一致で照合し、該当する呼び出しでは案内せず、該当しない呼び出しは止める（正常系）。"""
    # 準備
    index = write_index(
        {
            "rule": RULE,
            "tools": ["mcp__*__write_docs"],
            "exclude_args": {"source": ["re:^workspace-"]},
        }
    )
    excluded = hook_payload(
        "PreToolUse", tool_name="mcp__docs__write_docs", tool_input={"source": "workspace-1"}
    )
    unmatched = hook_payload(
        "PreToolUse", tool_name="mcp__docs__write_docs", tool_input={"source": "my-workspace-1"}
    )
    # 実行
    excluded_completed = run_hook("rule_guide", excluded, index=index)
    unmatched_completed = run_hook("rule_guide", unmatched, index=index)
    # 検証
    assert excluded_completed.stdout == ""
    output = cast("JsonTree", json.loads(unmatched_completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]
    assert excluded_completed.returncode == 0
    assert unmatched_completed.returncode == 0


def test_normal_when_regex_path(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """`re:` で始まる `paths` のパターンに部分一致するパスの Write を止める（正常系）。"""
    # 準備
    index = write_index({"rule": RULE, "paths": [r"re:/src/[a-z_]+\\.py$"], "on": ["write"]})
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_error_when_regex_unreadable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    read_log: Callable[[], list[JsonTree]],
) -> None:
    """コンパイルできない正規表現を持つエントリを読み飛ばし、止めずに理由を記載する（異常系）。"""
    # 準備
    broken_rule = "/r/broken.md"
    index = write_index(
        {"rule": broken_rule, "paths": ["re:["], "on": ["write"]},
        {"rule": RULE, "paths": ["**/*.py"], "on": ["read"]},
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert str(index) in output["additionalContext"]
    assert "re:[" in output["additionalContext"]
    assert "unterminated character set" in output["additionalContext"]
    assert RULE in output["additionalContext"]
    assert broken_rule not in output["additionalContext"]
    logged = read_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "read_index"
    assert completed.returncode == 0


def test_error_when_rule_is_url(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    read_log: Callable[[], list[JsonTree]],
) -> None:
    """`rule` が URL のエントリを読み飛ばし、止めずに理由を記載する（異常系）。"""
    # 準備
    url_rule = "https://example.com/python.md"
    index = write_index(
        {"rule": url_rule, "paths": ["**/*.py"], "on": ["write"]},
        {"rule": RULE, "paths": ["**/*.py"], "on": ["read"]},
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert str(index) in output["additionalContext"]
    assert url_rule in output["additionalContext"]
    assert "Read で読めない" in output["additionalContext"]
    assert RULE in output["additionalContext"]
    logged = read_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "read_index"
    assert completed.returncode == 0


def test_normal_when_rule_changed_after_read(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    write_record: Callable[..., Path],
) -> None:
    """読んだ後に変わったルールを未読として止めて案内する（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = write_index({"rule": str(rule), "paths": ["**/*.py"], "on": ["write"]})
    write_record([f"{rule}\t{HASH_RULE}"])
    # 記録を作った後に、ルールのファイルへ 1 行を追記する
    rule.write_text("# 規約\n追記\n", encoding="utf-8")
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert str(rule) in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_normal_when_entry_disabled(
    state_dir: Path,
    session_id: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """`enabled: false` のエントリにだけ該当する MCP のツールの呼び出しでは、止めずに何も出さない（正常系）。"""
    # 準備
    index = write_index({"rule": RULE, "tools": ["mcp__*__create_*"], "enabled": False})
    payload = hook_payload("PreToolUse", tool_name="mcp__github__create_issue", tool_input={})
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    assert completed.stdout == ""
    assert not (state_dir / f"{session_id}.guided.txt").exists()
    assert completed.returncode == 0


def test_normal_when_disabled_and_enabled_entries(
    state_dir: Path,
    session_id: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    read_lines: Callable[[Path], list[str]],
) -> None:
    """同じルールを指す無効のエントリと有効のエントリがあるとき、有効のエントリだけで案内する（正常系）。"""
    # 準備
    index = write_index(
        {"rule": RULE, "paths": ["**/*.py"], "on": ["write"], "enabled": False},
        {"rule": RULE, "paths": ["**/*.py"], "on": ["read"]},
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert output["additionalContext"].count(RULE) == 1
    assert "再試行してください" not in output["additionalContext"]
    assert read_lines(state_dir / f"{session_id}.guided.txt") == [RULE]
    assert completed.returncode == 0


def test_error_when_enabled_not_boolean(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """`enabled` が `true` / `false` 以外の索引は、操作を止めずに場所と理由を記載する（異常系）。"""
    # 準備
    index = write_index(
        {"rule": RULE, "paths": ["**/*.py"], "on": ["write"], "enabled": '"no"'},
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert str(index) in output["additionalContext"]
    assert "enabled" in output["additionalContext"]
    assert completed.returncode == 0


READ_TOOL = {
    "tool": "mcp__docs__search_docs",
    "args": '{"filter": {"field": "id", "op": "eq", "values": ["python"]}}',
    "optional_args": '{"sections": ["命名"]}',
}


def _lines(text: str) -> list[str]:
    """案内文を行に分ける。"""
    return text.splitlines()


def test_normal_when_blocked_with_read_tool(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """`read_tool` を持つエントリの未読のルールで Write を止め、パスの下にツールの名前と引数を記載する（正常系）。"""
    # 準備
    index = write_index(
        {"rule": RULE, "paths": ["**/*.py"], "on": ["write"], "read_tool": READ_TOOL}
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    lines = _lines(str(output["permissionDecisionReason"]))
    assert lines[lines.index(f"- {RULE}") + 1] == (
        '  ツール: mcp__docs__search_docs {"filter": {"field": "id", "op": "eq", "values": ["python"]}}'
        '（省略可: {"sections": ["命名"]}）'
    )
    assert "そのツールで参照してください" in lines[1]
    assert "パスを Read で参照してください" in lines[1]
    assert completed.returncode == 0


def test_normal_when_not_blocked_with_read_tool(
    tmp_path: Path,
    state_dir: Path,
    session_id: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
    read_lines: Callable[[Path], list[str]],
) -> None:
    """`read_tool` を持つエントリの未読のルールを、止めずにツールの名前と引数を添えて案内する（正常系）。"""
    # 準備
    index = write_index(
        {
            "rule": RULE,
            "paths": ["**/*.py"],
            "on": ["write"],
            "read_tool": {"tool": "mcp__docs__search_docs"},
        }
    )
    payload = hook_payload(
        "PreToolUse",
        tool_name="Read",
        tool_input={"file_path": str(tmp_path / "src" / "app.py")},
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    lines = _lines(str(output["additionalContext"]))
    assert lines[lines.index(f"- {RULE}") + 1] == "  ツール: mcp__docs__search_docs {}"
    assert read_lines(state_dir / f"{session_id}.guided.txt") == [RULE]
    assert completed.returncode == 0


def test_normal_when_read_tool_mixed(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """`read_tool` を持つルールにだけツールの行を配置し、持たないルールはパスの行だけにする（正常系）。"""
    # 準備
    other = "/r/other.md"
    index = write_index(
        {"rule": RULE, "paths": ["**/*.py"], "on": ["write"], "read_tool": READ_TOOL},
        {"rule": other, "paths": ["**/*.py"], "on": ["write"]},
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    lines = _lines(
        str(
            cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"][
                "permissionDecisionReason"
            ]
        )
    )
    assert lines[lines.index(f"- {RULE}") + 1].startswith("  ツール: ")
    following = lines[lines.index(f"- {other}") + 1 :]
    assert not any(line.startswith("  ツール: ") for line in following)


def test_normal_when_read_tools_merged(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """同じルールのエントリ 3 つの `read_tool` を、同じ値は 1 つにして該当した順に並べる（正常系）。"""
    # 準備
    other_tool = {"tool": "mcp__docs__search_docs", "args": '{"filter": {"field": "id"}}'}
    index = write_index(
        {"rule": RULE, "paths": ["**/*.py"], "on": ["write"], "read_tool": READ_TOOL},
        {"rule": RULE, "paths": ["**/*.py"], "on": ["write"], "read_tool": READ_TOOL},
        {"rule": RULE, "paths": ["**/*.py"], "on": ["write"], "read_tool": other_tool},
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    lines = _lines(
        str(
            cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"][
                "permissionDecisionReason"
            ]
        )
    )
    assert lines.count(f"- {RULE}") == 1
    start = lines.index(f"- {RULE}")
    assert lines[start + 1 : start + 3] == [
        '  ツール: mcp__docs__search_docs {"filter": {"field": "id", "op": "eq", "values": ["python"]}}'
        '（省略可: {"sections": ["命名"]}）',
        '  ツール: mcp__docs__search_docs {"filter": {"field": "id"}}',
    ]


def test_error_when_read_tool_invalid(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    read_log: Callable[[], list[JsonTree]],
) -> None:
    """`read_tool` が `tool` を持たない索引は読めない索引として扱い、操作を止めずに場所と理由を記載する（異常系）。"""
    # 準備
    index = write_index(
        {
            "rule": RULE,
            "paths": ["**/*.py"],
            "on": ["write"],
            "read_tool": {"args": '{"filter": {"field": "id"}}'},
        }
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert str(index) in output["additionalContext"]
    assert "read_tool に tool がありません" in output["additionalContext"]
    logged = read_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "read_index"
    assert completed.returncode == 0


def test_normal_when_reading_rule_itself(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
) -> None:
    """読む対象がルールのファイル自身なら、そのルールが未読でも止めない（正常系）。"""
    # 準備
    rule = rule_file("a.md")
    index = write_index({"rule": str(rule), "paths": ["**/rules/*.md"], "on": ["read"]})
    payload = hook_payload("PreToolUse", tool_name="Read", tool_input={"file_path": str(rule)})
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_normal_when_reading_rules_matching_each_other(
    state_dir: Path,
    session_id: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    read_lines: Callable[[Path], list[str]],
) -> None:
    """読む対象がルールの場所なら、ほかに該当した未読のルールは止めない案内にする（正常系）。"""
    # 準備
    rule_a = rule_file("a.md")
    rule_b = rule_file("b.md")
    index = write_index(
        {"rule": str(rule_a), "paths": ["**/rules/*.md"], "on": ["read"]},
        {"rule": str(rule_b), "paths": ["**/rules/*.md"], "on": ["read"]},
    )
    payload = hook_payload("PreToolUse", tool_name="Read", tool_input={"file_path": str(rule_a)})
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert f"- {rule_b}" in output["additionalContext"]
    assert f"- {rule_a}" not in output["additionalContext"]
    assert read_lines(state_dir / f"{session_id}.guided.txt") == [str(rule_b)]


def test_normal_when_reading_rule_itself_by_bash(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
) -> None:
    """読むコマンドの引数が全てルールの場所なら止めない（正常系）。"""
    # 準備
    rule = rule_file("a.md")
    index = write_index({"rule": str(rule), "paths": ["**/rules/*.md"], "on": ["read"]})
    payload = hook_payload("PreToolUse", tool_name="Bash", tool_input={"command": f"cat {rule}"})
    # 実行
    completed = run_hook("rule_guide", payload, index=index)
    # 検証
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_error_when_prompt_unreadable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    plugin_copy: Path,
    remove_hook_prompt: Callable[[str], Path],
    read_log: Callable[[], list[JsonTree]],
) -> None:
    """案内文のプロンプトファイルが読めないとき、操作を止めずに何も出力せず、ログへ記録する（異常系）。"""
    # 準備
    index = write_index({"rule": RULE, "paths": ["**/*.py"], "on": ["write"]})
    removed = remove_hook_prompt("guide-blocking-header")
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index, plugin_root=plugin_copy)
    # 検証
    assert completed.stdout == ""
    logged = [entry for entry in read_log() if str(entry["operation"]) == "read_prompt"]
    assert [entry["path"] for entry in logged] == [str(removed)]
    assert completed.returncode == 0


def test_error_when_prompt_unreadable_non_blocking(
    tmp_path: Path,
    state_dir: Path,
    session_id: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
    plugin_copy: Path,
    remove_hook_prompt: Callable[[str], Path],
    read_log: Callable[[], list[JsonTree]],
) -> None:
    """止めない案内のプロンプトファイルが読めないとき、何も出力せず案内済みの記録にも追記しない（異常系）。"""
    # 準備
    index = write_index({"rule": RULE, "paths": ["**/*.py"], "on": ["write"]})
    removed = remove_hook_prompt("guide-non-blocking-header")
    payload = hook_payload(
        "PreToolUse",
        tool_name="Read",
        tool_input={"file_path": str(tmp_path / "src" / "app.py")},
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index, plugin_root=plugin_copy)
    # 検証
    assert completed.stdout == ""
    assert not (state_dir / f"{session_id}.guided.txt").exists()
    logged = [entry for entry in read_log() if str(entry["operation"]) == "read_prompt"]
    assert [entry["path"] for entry in logged] == [str(removed)]
    assert completed.returncode == 0


def test_normal_when_discarded_once(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    write_discarded: Callable[..., Path],
) -> None:
    """破棄の記録に今の本文の組が 1 行だけある未読のルールは、今までどおり止める（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = write_index({"rule": str(rule), "paths": ["**/*.py"], "on": ["write"]})
    write_discarded([f"{rule}\t{HASH_RULE}"])
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert str(rule) in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_normal_when_discarded_twice(
    state_dir: Path,
    session_id: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    write_discarded: Callable[..., Path],
    read_lines: Callable[[Path], list[str]],
) -> None:
    """破棄の記録に今の本文の組が 2 行ある未読のルールは、止める操作でも止めずに案内する（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = write_index({"rule": str(rule), "paths": ["**/*.py"], "on": ["write"]})
    discarded = write_discarded([f"{rule}\t{HASH_RULE}", f"{rule}\t{HASH_RULE}"])
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert str(rule) in output["additionalContext"]
    assert "再試行してください" not in output["additionalContext"]
    assert read_lines(state_dir / f"{session_id}.guided.txt") == [str(rule)]
    assert read_lines(discarded) == [f"{rule}\t{HASH_RULE}", f"{rule}\t{HASH_RULE}"]
    assert completed.returncode == 0


def test_normal_when_rule_changed_after_discarded_twice(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    write_discarded: Callable[..., Path],
) -> None:
    """破棄の記録の 2 行のハッシュが今の本文と違うルールは止める（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = write_index({"rule": str(rule), "paths": ["**/*.py"], "on": ["write"]})
    write_discarded([f"{rule}\t{HASH_RULE}", f"{rule}\t{HASH_RULE}"])
    # 記録を作った後に、ルールのファイルへ 1 行を追記する
    rule.write_text("# 規約\n追記\n", encoding="utf-8")
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert str(rule) in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_normal_when_discarded_twice_with_blocking_rule(
    state_dir: Path,
    session_id: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    write_discarded: Callable[..., Path],
) -> None:
    """2 回捨てられたルールのほかに止める未読のルールがあれば、両方を記載して止める（正常系）。"""
    # 準備
    discarded = rule_file("python.md")
    blocking = rule_file("blocking.md")
    # 並べ替えを確認するため、2 回捨てられたルールを索引の先に配置する
    index = write_index(
        {"rule": str(discarded), "paths": ["**/*.py"], "on": ["write"]},
        {"rule": str(blocking), "paths": ["**/*.py"], "on": ["write"]},
    )
    write_discarded([f"{discarded}\t{HASH_RULE}", f"{discarded}\t{HASH_RULE}"])
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    reason = str(output["permissionDecisionReason"])
    assert reason.index(str(blocking)) < reason.index(str(discarded))
    assert not (state_dir / f"{session_id}.guided.txt").exists()
    assert completed.returncode == 0


def test_error_when_discard_record_unreadable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    write_discarded: Callable[..., Path],
    unwritable: Callable[[Path, int], Path],
    read_log: Callable[[], list[JsonTree]],
) -> None:
    """破棄の記録ファイルが読めないとき、操作を止めずに案内と理由を記載し、ログに書き込む（異常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = write_index({"rule": str(rule), "paths": ["**/*.py"], "on": ["write"]})
    discarded = unwritable(write_discarded([f"{rule}\t{HASH_RULE}"]), 0o000)
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert str(rule) in output["additionalContext"]
    assert str(discarded) in output["additionalContext"]
    assert "PermissionError" in output["additionalContext"]
    assert [entry["operation"] for entry in read_log()] == ["read_record"]
    assert completed.returncode == 0


@pytest.fixture
def other_discarded_lines() -> list[str]:
    """場所が全て違う、別のルールの破棄の記録の 9,999 行。"""
    return [f"/r/other-{number}.md\t{HASH_RULE}" for number in range(9_999)]


def test_normal_when_discard_record_large(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    write_discarded: Callable[..., Path],
    other_discarded_lines: list[str],
) -> None:
    """破棄の記録が 10,000 行あっても、処理時間の上限以内に止めて案内する（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = write_index({"rule": str(rule), "paths": ["**/*.py"], "on": ["write"]})
    write_discarded([*other_discarded_lines, f"{rule}\t{HASH_RULE}"])
    # 実行（フックの処理時間の上限の既定値の 5 秒以内に終わらなければ例外になる）
    completed = run_hook("rule_guide", write_payload(), index=index, timeout=5)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert str(rule) in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_normal_when_command_matched(
    command_index: Path, run_command: Callable[[str, Path], JsonTree | None]
) -> None:
    """つないだコマンドの 1 つが `commands` の glob に該当すれば止める（正常系）。"""
    # 実行
    output = run_command("cd sub && gh issue create --body-file /tmp/a.md", command_index)
    # 検証
    assert output is not None
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]


def test_normal_when_command_not_blocked(
    state_dir: Path,
    session_id: str,
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    run_command: Callable[[str, Path], JsonTree | None],
    read_lines: Callable[[Path], list[str]],
) -> None:
    """`on` に `command` が無いエントリは、コマンドを止めずに案内する（正常系）。"""
    # 準備
    index = make_index(
        index_text({"rule": RULE, "commands": ["gh issue create*"]}, default_on=["write"])
    )
    # 実行
    output = run_command("gh issue create --title a", index)
    # 検証
    assert output is not None
    assert "permissionDecision" not in output
    assert RULE in output["additionalContext"]
    assert read_lines(state_dir / f"{session_id}.guided.txt") == [RULE]


def test_normal_when_command_already_read(
    write_index: Callable[..., Path],
    run_command: Callable[[str, Path], JsonTree | None],
    rule_file: Callable[..., Path],
    write_record: Callable[..., Path],
) -> None:
    """該当するルールが既読なら、止めるエントリに該当するコマンドでも何も出さない（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = write_index({"rule": str(rule), "commands": ["gh issue create*"], "on": ["command"]})
    write_record([f"{rule}\t{HASH_RULE}"])
    # 実行・検証
    assert run_command("cd sub && gh issue create --body-file /tmp/a.md", index) is None


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("GH_TOKEN=x gh issue create", id="assignment"),
        pytest.param("if true; then gh issue create; fi", id="reserved_word"),
    ],
)
def test_normal_when_command_prefixed(
    command_index: Path, run_command: Callable[[str, Path], JsonTree | None], command: str
) -> None:
    """環境変数の代入とシェルの予約語を除いてから照合する（正常系）。"""
    # 実行
    output = run_command(command, command_index)
    # 検証
    assert output is not None
    assert output["permissionDecision"] == "deny"


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("gh issue list", id="other_command"),
        pytest.param('git commit -m "gh issue create を止める"', id="quoted"),
        pytest.param("cat <<'EOF' > a.md\ngh issue create\nEOF", id="heredoc"),
        pytest.param(
            "git commit -m \"$(cat <<'EOF'\ngh issue create\nEOF\n)\"", id="heredoc_in_quotes"
        ),
        pytest.param("env A=1 gh issue create", id="kept_prefix"),
    ],
)
def test_normal_when_command_unmatched(
    command_index: Path, run_command: Callable[[str, Path], JsonTree | None], command: str
) -> None:
    """引用符やヒアドキュメントの中の文字列と、除かない前置きの後ろのコマンドにはヒットしない（正常系）。"""
    # 実行・検証
    assert run_command(command, command_index) is None


def test_normal_when_command_regex(
    write_index: Callable[..., Path], run_command: Callable[[str, Path], JsonTree | None]
) -> None:
    """`re:` で始まるパターンを、区切ったコマンドに部分一致で照合する（正常系）。"""
    # 準備
    index = write_index({"rule": RULE, "commands": ["re:^gh (issue|pr) create"], "on": ["command"]})
    # 実行
    output = run_command("git push && gh pr create --fill", index)
    # 検証
    assert output is not None
    assert output["permissionDecision"] == "deny"


def test_normal_when_command_unsplittable(
    command_index: Path, run_command: Callable[[str, Path], JsonTree | None]
) -> None:
    """引用符が閉じていないコマンドは、入力の全体に照合する（正常系）。"""
    # 実行
    output = run_command('gh issue create --title "a', command_index)
    # 検証
    assert output is not None
    assert output["permissionDecision"] == "deny"


def test_normal_when_command_and_path_matched(
    tmp_path: Path,
    write_index: Callable[..., Path],
    run_command: Callable[[str, Path], JsonTree | None],
) -> None:
    """読むパスとコマンドで該当したエントリを、ルールごとに 1 件へまとめる（正常系）。"""
    # 準備
    (tmp_path / "app.py").write_text("print()\n", encoding="utf-8")
    index = write_index(
        {"rule": RULE, "paths": ["**/*.py"], "on": ["write"]},
        {"rule": RULE, "commands": ["gh issue create*"], "on": ["command"]},
    )
    # 実行
    output = run_command("cat app.py && gh issue create", index)
    # 検証
    assert output is not None
    assert output["permissionDecision"] == "deny"
    assert output["permissionDecisionReason"].splitlines().count(f"- {RULE}") == 1


def test_normal_when_command_reads_rule(
    write_index: Callable[..., Path],
    run_command: Callable[[str, Path], JsonTree | None],
    rule_file: Callable[..., Path],
) -> None:
    """ルールのファイルだけを読むコマンドは止めず、ほかのコマンドを含むときは止める（正常系）。"""
    # 準備
    rule_a, rule_b = rule_file("a.md"), rule_file("b.md")
    index = write_index(
        {"rule": str(rule_a), "paths": ["**/*.py"], "on": ["read"]},
        {"rule": str(rule_b), "commands": ["cat *", "gh issue create*"], "on": ["command"]},
    )
    # 実行
    reading = run_command(f"cat {rule_a}", index)
    creating = run_command(f"cat {rule_a} && gh issue create", index)
    # 検証
    assert reading is not None
    assert "permissionDecision" not in reading
    assert f"- {rule_b}" in reading["additionalContext"]
    assert creating is not None
    assert creating["permissionDecision"] == "deny"
    assert f"- {rule_b}" in creating["permissionDecisionReason"]


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("gh pr merge 2>&1", id="redirect"),
        pytest.param('gh issue create --title "a* b?"', id="quoted_symbol"),
    ],
)
def test_normal_when_command_has_redirect_or_quoted_symbol(
    make_index: Callable[..., Path],
    run_command: Callable[[str, Path], JsonTree | None],
    command: str,
) -> None:
    """リダイレクトの番号を除き、引用符の中の `*`・`?` は入力の文字のまま照合する（正常系）。"""
    # 準備
    index = make_index(
        f"rules:\n  - rule: {RULE}\n"
        "    commands: ['gh pr merge', 're:--title a\\* b\\?$']\n"
        "    on: [command]\n"
    )
    # 実行
    output = run_command(command, index)
    # 検証
    assert output is not None
    assert output["permissionDecision"] == "deny"


def test_error_when_hook_timed_out(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    log_folder: Path,
    read_log: Callable[[], list[JsonTree]],
) -> None:
    """処理が上限を過ぎたとき、操作を止めずに、動かなかったことと上限の設定のキーを記載する（異常系）。"""
    # 実行
    completed = run_hook("rule_guide", None, global_values={"timeouts": {"hook_seconds": 1}})
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert "ルールの案内が動きませんでした" in output["additionalContext"]
    assert "1 秒" in output["additionalContext"]
    assert "global.timeouts.hook_seconds" in output["additionalContext"]
    assert str(log_folder) in output["additionalContext"]
    logged = read_log()
    assert len(logged) == 1
    assert logged[0]["component"] == "rule_guide"
    assert logged[0]["operation"] == "hook_timeout"
    assert "1 秒" in logged[0]["reason"]
    assert "global.timeouts.hook_seconds" in logged[0]["reason"]
    assert completed.returncode == 0


def test_normal_when_project_excluded(
    tmp_path: Path,
    state_dir: Path,
    session_id: str,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """起動したプロジェクトを除外するエントリにのみ該当する MCP のツールの呼び出しでは、止めずに何も出さない（正常系）。"""
    # 準備
    index = write_index(
        {
            "rule": RULE,
            "tools": ["mcp__*__write_docs"],
            "projects": {"exclude": ["other", "app"]},
            "on": ["mcp"],
        }
    )
    payload = hook_payload("PreToolUse", tool_name="mcp__docs__write_docs", tool_input={})
    # 実行
    completed = run_hook("rule_guide", payload, index=index, project_dir=tmp_path / "app")
    # 検証
    assert completed.stdout == ""
    assert not (state_dir / f"{session_id}.guided.txt").exists()
    assert completed.returncode == 0


def test_normal_when_excluded_project_worktree(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """`.claude/worktrees/` の下で起動した場合も、本体のフォルダ名で除外する（正常系）。"""
    # 準備
    index = write_index(
        {
            "rule": RULE,
            "paths": ["**/*.py"],
            "projects": {"exclude": ["app"]},
            "on": ["write"],
        }
    )
    project_dir = tmp_path / "app" / ".claude" / "worktrees" / "feature"
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index, project_dir=project_dir)
    # 検証
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_normal_when_excluded_project_subfolder(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    hook_payload: Callable[..., dict[str, object]],
) -> None:
    """`projects.exclude` の絶対パスの配下で起動した場合は、コマンドに該当するエントリも除外する（正常系）。"""
    # 準備
    index = write_index(
        {
            "rule": RULE,
            "commands": ["gh issue create*"],
            "projects": {"exclude": [str(tmp_path / "repos")]},
            "on": ["command"],
        }
    )
    payload = hook_payload(
        "PreToolUse", tool_name="Bash", tool_input={"command": "gh issue create --title a"}
    )
    # 実行
    completed = run_hook("rule_guide", payload, index=index, project_dir=tmp_path / "repos" / "app")
    # 検証
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_normal_when_project_not_excluded(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """起動したプロジェクトが `projects.exclude` のどれにも該当しない場合は、エントリを適用する（正常系）。"""
    # 準備
    index = write_index(
        {
            "rule": RULE,
            "paths": ["**/*.py"],
            "projects": {"exclude": [str(tmp_path / "app"), "other"]},
            "on": ["write"],
        }
    )
    # 実行
    completed = run_hook(
        "rule_guide", write_payload(), index=index, project_dir=tmp_path / "app-next"
    )
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_normal_when_excluded_and_other_entries(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """同じルールの場所を指すほかのエントリの、条件と参照するツールのみで案内する（正常系）。"""
    # 準備
    index = write_index(
        {
            "rule": RULE,
            "paths": ["**/*.py"],
            "projects": {"exclude": ["app"]},
            "on": ["write"],
            "read_tool": {"tool": "mcp__docs__search_docs", "args": '{"id": "excluded"}'},
        },
        {
            "rule": RULE,
            "paths": ["**/*.py"],
            "on": ["write"],
            "read_tool": {"tool": "mcp__docs__search_docs", "args": '{"id": "used"}'},
        },
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index, project_dir=tmp_path / "app")
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert RULE in output["permissionDecisionReason"]
    assert '{"id": "used"}' in output["permissionDecisionReason"]
    assert '{"id": "excluded"}' not in output["permissionDecisionReason"]
    assert completed.returncode == 0


def test_error_when_projects_invalid(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    write_index: Callable[..., Path],
    write_payload: Callable[..., dict[str, object]],
) -> None:
    """`projects` の書式が誤っている索引は、操作を止めずに場所と理由を記載する（異常系）。"""
    # 準備
    index = write_index(
        {
            "rule": RULE,
            "paths": ["**/*.py"],
            "projects": {"include": ["app"]},
            "on": ["write"],
        }
    )
    # 実行
    completed = run_hook("rule_guide", write_payload(), index=index)
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert str(index) in output["additionalContext"]
    assert re.search(r"\d+行目", str(output["additionalContext"])) is not None
    assert "include" in output["additionalContext"]
    assert completed.returncode == 0
