"""既読の記録（PostToolUse フック）の結合テスト。"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from rule_inject.shared.json_types import JsonObject

if TYPE_CHECKING:
    from tests.json_tree import JsonTree


# 本文が `# 規約\n`（1 行）のルールの本文のハッシュ
HASH_RULE = "sha256:2bd9e5f1266128992c621bc85f433d4ab35c1307ec01c91c7e1efef9068d0fa8"
# 1 行のルールを先頭から最後まで読んだ Read の結果
WHOLE_READ = {"file": {"startLine": 1, "numLines": 1, "totalLines": 1}}


@pytest.fixture
def rule_index(
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
) -> tuple[Path, Path]:
    """ルールのファイル 1 つを記載した索引と、そのルールのパスを返却する。"""
    rule = rule_file("python.md")
    index = make_index(index_text({"rule": str(rule), "paths": ["**/*.py"]}))
    return index, rule


def test_normal_when_read_by_read_tool(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_index: tuple[Path, Path],
    state_dir: Path,
    session_id: str,
    read_lines: Callable[[Path], list[str]],
    read_history: Callable[[], list[JsonTree]],
) -> None:
    """Read で読んだルールの場所を記録する（正常系）。"""
    # 準備
    index, rule = rule_index
    payload = hook_payload(
        "PostToolUse",
        tool_name="Read",
        tool_input={"file_path": str(rule)},
        tool_response=WHOLE_READ,
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert read_lines(state_dir / f"{session_id}.txt") == [f"{rule}\t{HASH_RULE}"]
    history = read_history()
    assert len(history) == 1
    assert history[0]["method"] == "read"
    assert history[0]["tool"] == "Read"
    assert history[0]["location"] == str(rule)
    assert completed.returncode == 0


def test_normal_when_read_by_bash(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_index: tuple[Path, Path],
    state_dir: Path,
    session_id: str,
    read_lines: Callable[[Path], list[str]],
    read_history: Callable[[], list[JsonTree]],
) -> None:
    """Bash の読むコマンドの引数にあるルールの場所を記録する（正常系）。"""
    # 準備
    index, rule = rule_index
    payload = hook_payload(
        "PostToolUse",
        tool_name="Bash",
        tool_input={"command": "cat rules/python.md"},
        cwd=tmp_path,
    )
    # 実行
    run_hook("record_read", payload, index=index)
    # 検証
    assert read_lines(state_dir / f"{session_id}.txt") == [f"{rule}\t{HASH_RULE}"]
    history = read_history()
    assert len(history) == 1
    assert history[0]["method"] == "bash"
    assert history[0]["tool"] == "Bash"


def test_normal_when_not_rule(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_index: tuple[Path, Path],
    state_dir: Path,
    session_id: str,
) -> None:
    """索引に載っていないパスを読んでも記録しない（正常系）。"""
    # 準備
    index, _ = rule_index
    other = tmp_path / "other.md"
    other.write_text("# other\n", encoding="utf-8")
    payload = hook_payload(
        "PostToolUse",
        tool_name="Read",
        tool_input={"file_path": str(other)},
        tool_response=WHOLE_READ,
    )
    # 実行
    run_hook("record_read", payload, index=index)
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert not (state_dir / f"{session_id}.history.jsonl").exists()


def test_error_when_record_unwritable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_index: tuple[Path, Path],
    state_dir: Path,
    log_folder: Path,
    unwritable: Callable[[Path, int], Path],
) -> None:
    """記録のフォルダに書き込めないとき、既読にできなかった理由を記載する（異常系）。"""
    # 準備
    index, rule = rule_index
    state_dir.mkdir()
    unwritable(state_dir, 0o555)
    log_folder.mkdir()
    unwritable(log_folder, 0o555)
    payload = hook_payload(
        "PostToolUse",
        tool_name="Read",
        tool_input={"file_path": str(rule)},
        tool_response=WHOLE_READ,
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    context = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"][
        "additionalContext"
    ]
    assert str(rule) in context
    assert "PermissionError" in context
    assert '"operation": "write_record"' in completed.stderr
    assert completed.returncode == 0


def test_normal_when_read_by_mcp_tool(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    session_id: str,
    read_lines: Callable[[Path], list[str]],
    read_history: Callable[[], list[JsonTree]],
) -> None:
    """`read_by` に該当した MCP のツールの呼び出しのエントリのルールの場所を記録する（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = make_index(
        index_text(
            {
                "rule": str(rule),
                "read_by": [{"tools": ["mcp__docs__get_doc"], "args": {"id": ["python"]}}],
            }
        )
    )
    payload = hook_payload(
        "PostToolUse",
        tool_name="mcp__docs__get_doc",
        tool_input={"id": "python"},
        tool_response=json.dumps({"result": "# 規約\n"}),
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert read_lines(state_dir / f"{session_id}.txt") == [f"{rule}\t{HASH_RULE}"]
    history = read_history()
    assert len(history) == 1
    assert history[0]["method"] == "mcp"
    assert history[0]["tool"] == "mcp__docs__get_doc"
    assert history[0]["location"] == str(rule)
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_normal_when_read_by_not_matched(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    session_id: str,
) -> None:
    """`read_by` の引数に該当しない呼び出しと、案内用の `tools` だけに該当する呼び出しでは記録しない（正常系）。"""
    # 準備
    read_by_rule = rule_file("read_by.md")
    guide_rule = rule_file("guide.md")
    index = make_index(
        index_text(
            {
                "rule": str(read_by_rule),
                "read_by": [{"tools": ["mcp__docs__get_doc"], "args": {"id": ["python"]}}],
            },
            {"rule": str(guide_rule), "tools": ["mcp__docs__get_doc"]},
        )
    )
    payload = hook_payload(
        "PostToolUse", tool_name="mcp__docs__get_doc", tool_input={"id": "typescript"}
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert not (state_dir / f"{session_id}.history.jsonl").exists()
    assert completed.returncode == 0


def test_normal_when_rule_is_url(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    log_folder: Path,
    session_id: str,
) -> None:
    """`read_by` に該当しても、`rule` が URL のエントリは記録しない（正常系）。"""
    # 準備
    index = make_index(
        index_text(
            {
                "rule": "https://example.com/python.md",
                "read_by": [{"tools": ["mcp__docs__get_doc"], "args": {"id": ["python"]}}],
            }
        )
    )
    payload = hook_payload(
        "PostToolUse", tool_name="mcp__docs__get_doc", tool_input={"id": "python"}
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert not (state_dir / f"{session_id}.history.jsonl").exists()
    assert completed.stdout == ""
    assert not log_folder.exists()
    assert completed.returncode == 0


def test_error_when_history_unwritable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_index: tuple[Path, Path],
    state_dir: Path,
    log_folder: Path,
    session_id: str,
    read_lines: Callable[[Path], list[str]],
    unwritable: Callable[[Path, int], Path],
) -> None:
    """既読の履歴に書き込めないとき、既読にはしたうえで書き込めなかった理由を記載する（異常系）。"""
    # 準備
    index, rule = rule_index
    (state_dir / f"{session_id}.history.jsonl").mkdir(parents=True)
    log_folder.mkdir()
    unwritable(log_folder, 0o555)
    payload = hook_payload(
        "PostToolUse",
        tool_name="Read",
        tool_input={"file_path": str(rule)},
        tool_response=WHOLE_READ,
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert read_lines(state_dir / f"{session_id}.txt") == [f"{rule}\t{HASH_RULE}"]
    context = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"][
        "additionalContext"
    ]
    assert str(rule) in context
    assert "IsADirectoryError" in context
    assert '"operation": "write_history"' in completed.stderr
    assert completed.returncode == 0


def test_normal_when_read_partially(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_index: tuple[Path, Path],
    state_dir: Path,
    session_id: str,
) -> None:
    """Read で一部だけを読んだときは記録しない（正常系）。"""
    # 準備
    index, rule = rule_index
    payload = hook_payload(
        "PostToolUse",
        tool_name="Read",
        tool_input={"file_path": str(rule)},
        tool_response={"file": {"startLine": 5, "numLines": 7, "totalLines": 11}},
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert not (state_dir / f"{session_id}.history.jsonl").exists()
    assert completed.returncode == 0


def test_normal_when_read_by_mcp_document(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    session_id: str,
    read_lines: Callable[[Path], list[str]],
    read_history: Callable[[], list[JsonTree]],
) -> None:
    """MCP のツールの結果に載った `scope` が `full` のルールの文書の場所を記録する（正常系）。"""
    # 準備
    full_rule = rule_file("python.md")
    summary_rule = rule_file("markdown.md")
    index = make_index(
        index_text(
            {"rule": str(full_rule), "paths": ["**/*.py"]},
            {"rule": str(summary_rule), "paths": ["**/*.md"]},
        )
    )
    # 属性の `"` が JSON の中で `\"` になった形式で引き渡す
    markdown = (
        f'<document path="{full_rule}" scope="full"># 規約</document>\n'
        f'<document path="{summary_rule}" scope="summary">説明</document>'
    )
    payload = hook_payload(
        "PostToolUse",
        tool_name="mcp__docs__search_docs",
        tool_input={"query": "規約"},
        tool_response=json.dumps({"result": markdown}),
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert read_lines(state_dir / f"{session_id}.txt") == [f"{full_rule}\t{HASH_RULE}"]
    history = read_history()
    assert len(history) == 1
    assert history[0]["method"] == "mcp"
    assert history[0]["tool"] == "mcp__docs__search_docs"
    assert history[0]["location"] == str(full_rule)
    assert completed.returncode == 0


def test_normal_when_read_by_mcp_json_item(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_index: tuple[Path, Path],
    state_dir: Path,
    session_id: str,
    read_lines: Callable[[Path], list[str]],
) -> None:
    """MCP のツールの結果の、`path`・`scope` を持つ項目の場所を記録する（正常系）。"""
    # 準備
    index, rule = rule_index
    response = {"items": [{"path": str(rule), "scope": "full", "body": "# 規約"}]}
    payload = hook_payload(
        "PostToolUse",
        tool_name="mcp__docs__search_docs",
        tool_input={"query": "規約"},
        tool_response=json.dumps(response),
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert read_lines(state_dir / f"{session_id}.txt") == [f"{rule}\t{HASH_RULE}"]
    assert completed.returncode == 0


def test_normal_when_mcp_document_unclosed(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    session_id: str,
) -> None:
    """閉じタグの無い `<document>` は書式に従う文書として数えず、`read_by` で照合する（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = make_index(
        index_text({"rule": str(rule), "read_by": [{"tools": ["mcp__docs__get_doc"]}]})
    )
    # ツール名を `read_by` に照合せず、どちらの照合でも記録されないことを確認する
    payload = hook_payload(
        "PostToolUse",
        tool_name="mcp__docs__search_docs",
        tool_input={"query": "規約"},
        tool_response=f'<document path="{rule}" scope="full"># 規約',
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert not (state_dir / f"{session_id}.history.jsonl").exists()
    assert completed.returncode == 0


def test_error_when_settings_unreadable(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    rule_file: Callable[..., Path],
    default_state_folder: Path,
    session_id: str,
    read_default_log: Callable[[], list[JsonTree]],
) -> None:
    """設定ファイルが読めないとき、何も記録せずに理由を記載する（異常系）。"""
    # 準備
    rule = rule_file("python.md")
    make_index(index_text({"rule": str(rule), "paths": ["**/*.py"]}), "rules.yaml")
    missing = tmp_path / "config" / "missing.yaml"
    payload = hook_payload(
        "PostToolUse",
        tool_name="Read",
        tool_input={"file_path": str(rule)},
        tool_response=WHOLE_READ,
    )
    # 実行
    completed = run_hook(
        "record_read", payload, no_config=True, extra_env={"RULE_INJECT_CONFIG": str(missing)}
    )
    # 検証
    context = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"][
        "additionalContext"
    ]
    assert str(missing) in context
    assert "FileNotFoundError" in context
    assert not (default_state_folder / f"{session_id}.txt").exists()
    logged = read_default_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "read_settings"
    assert completed.returncode == 0


def test_normal_when_entry_disabled(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    session_id: str,
) -> None:
    """`enabled: false` のエントリだけが指すルールを Read で全体読んでも記録しない（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = make_index(index_text({"rule": str(rule), "paths": ["**/*.py"], "enabled": False}))
    payload = hook_payload(
        "PostToolUse",
        tool_name="Read",
        tool_input={"file_path": str(rule)},
        tool_response=WHOLE_READ,
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert not (state_dir / f"{session_id}.history.jsonl").exists()
    assert completed.returncode == 0


def test_normal_when_read_by_entry_disabled(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    session_id: str,
) -> None:
    """`enabled: false` のエントリの `read_by` に該当する MCP のツールの呼び出しでは記録しない（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = make_index(
        index_text(
            {
                "rule": str(rule),
                "read_by": [{"tools": ["mcp__docs__get_doc"], "args": {"id": ["python"]}}],
                "enabled": False,
            }
        )
    )
    payload = hook_payload(
        "PostToolUse",
        tool_name="mcp__docs__get_doc",
        tool_input={"id": "python"},
        tool_response=json.dumps({"result": "# 規約\n"}),
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert not (state_dir / f"{session_id}.history.jsonl").exists()
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_normal_when_bash_entry_disabled(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    session_id: str,
) -> None:
    """`enabled: false` のエントリだけが指すルールを Bash の読むコマンドで読んでも記録しない（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = make_index(index_text({"rule": str(rule), "paths": ["**/*.py"], "enabled": False}))
    payload = hook_payload(
        "PostToolUse",
        tool_name="Bash",
        tool_input={"command": "cat rules/python.md"},
        cwd=tmp_path,
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert not (state_dir / f"{session_id}.history.jsonl").exists()
    assert completed.returncode == 0


SEARCH_FILTER = {"field": "id", "op": "eq", "values": ["python"]}


@pytest.fixture
def read_tool_index(
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
) -> tuple[Path, Path]:
    """`read_tool`（`filter` と `sections`）を持ち `read_by` の無いエントリの索引と、そのルールのパスを返却する。"""
    rule = rule_file("python.md")
    index = make_index(
        index_text(
            {
                "rule": str(rule),
                "read_tool": {
                    "tool": "mcp__docs__search_docs",
                    "args": '{"filter": {"field": "id", "op": "eq", "values": ["python"]}, "sections": ["命名"]}',
                },
            }
        )
    )
    return index, rule


def test_normal_when_read_by_read_tool_call(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    read_tool_index: tuple[Path, Path],
    state_dir: Path,
    session_id: str,
    read_lines: Callable[[Path], list[str]],
    read_history: Callable[[], list[JsonTree]],
) -> None:
    """`read_tool` に一致する呼び出しは、結果の文書の `scope` が `full` でなくてもルールの場所を記録する（正常系）。"""
    # 準備
    index, rule = read_tool_index
    payload = hook_payload(
        "PostToolUse",
        tool_name="mcp__docs__search_docs",
        tool_input={
            "sections": ["命名"],
            "view": "full",
            "filter": {"values": ["python"], "op": "eq", "field": "id"},
        },
        tool_response=f'<document path="{rule}" scope="section"># 規約</document>',
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert read_lines(state_dir / f"{session_id}.txt") == [f"{rule}\t{HASH_RULE}"]
    history = read_history()
    assert len(history) == 1
    assert history[0]["method"] == "mcp"
    assert history[0]["tool"] == "mcp__docs__search_docs"
    assert history[0]["location"] == str(rule)
    assert completed.stdout == ""


@pytest.mark.parametrize(
    "tool_input",
    [
        pytest.param({"filter": SEARCH_FILTER, "sections": ["例外"]}, id="sections_differ"),
        pytest.param({"filter": SEARCH_FILTER}, id="sections_missing"),
    ],
)
def test_normal_when_read_tool_args_unmatched(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    read_tool_index: tuple[Path, Path],
    state_dir: Path,
    session_id: str,
    tool_input: dict[str, object],
) -> None:
    """`read_tool` と同じツールでも、`args` のキーが無いか値が違う呼び出しでは記録しない（正常系）。"""
    # 準備
    index, rule = read_tool_index
    payload = hook_payload(
        "PostToolUse",
        tool_name="mcp__docs__search_docs",
        tool_input=tool_input,
        tool_response=f'<document path="{rule}" scope="section"># 規約</document>',
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert completed.stdout == ""


def test_normal_when_read_tool_array_contained(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    session_id: str,
    read_lines: Callable[[Path], list[str]],
    read_history: Callable[[], list[JsonTree]],
) -> None:
    """`read_tool` の `args` の配列の要素を全て含む配列を指定した呼び出しは、順や余分な要素によらずそのエントリのルールの場所を記録し、要素を含まないエントリは記録しない（正常系）。"""
    # 準備
    python = rule_file("python.md")
    typescript = rule_file("typescript.md")
    go = rule_file("go.md")
    index = make_index(
        index_text(
            {
                "rule": str(python),
                "read_tool": {
                    "tool": "mcp__docs__search_docs",
                    "args": '{"filter": {"field": "id", "op": "eq", "values": ["python"]}}',
                },
            },
            {
                "rule": str(typescript),
                "read_tool": {
                    "tool": "mcp__docs__search_docs",
                    "args": '{"filter": {"field": "id", "op": "eq", "values": ["typescript"]}}',
                },
            },
            {
                "rule": str(go),
                "read_tool": {
                    "tool": "mcp__docs__search_docs",
                    "args": '{"filter": {"field": "id", "op": "eq", "values": ["go"]}}',
                },
            },
        )
    )
    # values の順を索引の並びと変え、索引に無い rust を加え、go を含めない
    payload = hook_payload(
        "PostToolUse",
        tool_name="mcp__docs__search_docs",
        tool_input={
            "filter": {"field": "id", "op": "eq", "values": ["typescript", "rust", "python"]},
            "view": "full",
        },
        tool_response="<document># 規約</document>",
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert sorted(read_lines(state_dir / f"{session_id}.txt")) == sorted(
        [f"{python}\t{HASH_RULE}", f"{typescript}\t{HASH_RULE}"]
    )
    history = read_history()
    assert sorted(row["location"] for row in history) == sorted([str(python), str(typescript)])
    assert {row["method"] for row in history} == {"mcp"}
    assert {row["tool"] for row in history} == {"mcp__docs__search_docs"}
    assert completed.stdout == ""


def test_error_when_prompt_unreadable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_index: tuple[Path, Path],
    state_dir: Path,
    unwritable: Callable[[Path, int], Path],
    plugin_copy: Path,
    remove_hook_prompt: Callable[[str], Path],
    read_log: Callable[[], list[JsonTree]],
) -> None:
    """既読の記録に書き込めず、通知のプロンプトファイルも読めないとき、何も出力せずログへ記録する（異常系）。"""
    # 準備
    index, rule = rule_index
    state_dir.mkdir()
    unwritable(state_dir, 0o555)
    removed = remove_hook_prompt("record-write-failure")
    payload = hook_payload(
        "PostToolUse",
        tool_name="Read",
        tool_input={"file_path": str(rule)},
        tool_response=WHOLE_READ,
    )
    # 実行
    completed = run_hook("record_read", payload, index=index, plugin_root=plugin_copy)
    # 検証
    assert completed.stdout == ""
    logged = read_log()
    assert "write_record" in [entry["operation"] for entry in logged]
    prompt_paths = [entry["path"] for entry in logged if str(entry["operation"]) == "read_prompt"]
    assert prompt_paths == [str(removed)]
    assert completed.returncode == 0


# 同じ会話で本文を返却済みの文書（メタデータの行と返却済みのマーカーだけを持つ）を `result` に持つ結果
RETURNED_RESPONSE = json.dumps(
    {"result": "<document>\n- id: python\n- kind: rule\n\n（この会話で返却済み）\n</document>"}
)


def test_normal_when_read_tool_result_already_returned(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., JsonObject],
    read_tool_index: tuple[Path, Path],
    state_dir: Path,
    session_id: str,
) -> None:
    """`read_tool` に一致しても、結果に返却済みの文書があれば記録せず、既読にしなかったことを記載する（正常系）。"""
    # 準備
    index, rule = read_tool_index
    payload = hook_payload(
        "PostToolUse",
        tool_name="mcp__docs__search_docs",
        tool_input={
            "sections": ["命名"],
            "view": "full",
            "filter": {"values": ["python"], "op": "eq", "field": "id"},
        },
        tool_response=RETURNED_RESPONSE,
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert not (state_dir / f"{session_id}.history.jsonl").exists()
    context = str(
        cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]["additionalContext"]
    )
    assert str(rule) in context
    assert "結果に本文が無いため" in context
    assert "既読にしませんでした" in context
    assert "本文を返却させる指定で呼び直してください" in context
    assert completed.returncode == 0


def test_normal_when_read_by_result_already_returned(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    session_id: str,
) -> None:
    """`read_by` に該当しても、結果に返却済みの文書があれば記録しない（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = make_index(
        index_text(
            {
                "rule": str(rule),
                "read_by": [{"tools": ["mcp__docs__get_doc"], "args": {"id": ["python"]}}],
            }
        )
    )
    payload = hook_payload(
        "PostToolUse",
        tool_name="mcp__docs__get_doc",
        tool_input={"id": "python"},
        tool_response=RETURNED_RESPONSE,
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert not (state_dir / f"{session_id}.history.jsonl").exists()
    context = str(
        cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]["additionalContext"]
    )
    assert str(rule) in context
    assert completed.returncode == 0


def test_normal_when_full_and_returned_documents_mixed(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., JsonObject],
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    session_id: str,
    read_lines: Callable[[Path], list[str]],
) -> None:
    """結果に返却済みの文書があっても、`scope` が `full` の文書の場所は記録する（正常系）。"""
    # 準備
    full_rule = rule_file("markdown.md")
    returned_rule = rule_file("python.md")
    index = make_index(
        index_text(
            {"rule": str(full_rule), "paths": ["**/*.md"]},
            {
                "rule": str(returned_rule),
                "read_tool": {
                    "tool": "mcp__docs__search_docs",
                    "args": '{"filter": {"field": "id", "op": "eq", "values": ["python"]}, "sections": ["命名"]}',
                },
            },
        )
    )
    markdown = (
        f'<document path="{full_rule}" scope="full"># 規約</document>\n'
        "<document>\n- id: python\n- kind: rule\n\n（この会話で返却済み）\n</document>"
    )
    payload = hook_payload(
        "PostToolUse",
        tool_name="mcp__docs__search_docs",
        tool_input={
            "sections": ["命名"],
            "view": "full",
            "filter": {"values": ["python", "markdown"], "op": "eq", "field": "id"},
        },
        tool_response=json.dumps({"result": markdown}),
    )
    # 実行
    completed = run_hook("record_read", payload, index=index)
    # 検証
    assert read_lines(state_dir / f"{session_id}.txt") == [f"{full_rule}\t{HASH_RULE}"]
    context = str(
        cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]["additionalContext"]
    )
    assert str(returned_rule) in context
    assert str(full_rule) not in context
    assert completed.returncode == 0


def test_error_when_hook_timed_out(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    log_folder: Path,
    read_log: Callable[[], list[JsonTree]],
) -> None:
    """処理が上限を過ぎた場合、動かなかったことと上限の設定のキーを記載する（異常系）。"""
    # 実行
    completed = run_hook("record_read", None, global_values={"timeouts": {"hook_seconds": 1}})
    # 検証
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert "既読の記録が動きませんでした" in output["additionalContext"]
    assert "1 秒" in output["additionalContext"]
    assert "global.timeouts.hook_seconds" in output["additionalContext"]
    assert str(log_folder) in output["additionalContext"]
    logged = read_log()
    assert len(logged) == 1
    assert logged[0]["component"] == "record_read"
    assert logged[0]["operation"] == "hook_timeout"
    assert "1 秒" in logged[0]["reason"]
    assert "global.timeouts.hook_seconds" in logged[0]["reason"]
    assert completed.returncode == 0


def test_normal_when_project_excluded(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    session_id: str,
) -> None:
    """起動したプロジェクトを除外するエントリのみが指すルールを、Read で全体を読んでも記録しない（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = make_index(
        index_text({"rule": str(rule), "paths": ["**/*.py"], "projects": {"exclude": ["app"]}})
    )
    payload = hook_payload(
        "PostToolUse",
        tool_name="Read",
        tool_input={"file_path": str(rule)},
        tool_response=WHOLE_READ,
    )
    # 実行
    completed = run_hook("record_read", payload, index=index, project_dir=tmp_path / "app")
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert not (state_dir / f"{session_id}.history.jsonl").exists()
    assert completed.returncode == 0


def test_normal_when_read_by_project_excluded(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    session_id: str,
) -> None:
    """起動したプロジェクトを除外するエントリの `read_by` に該当する MCP のツールの呼び出しでは記録しない（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = make_index(
        index_text(
            {
                "rule": str(rule),
                "projects": {"exclude": ["app"]},
                "read_by": [{"tools": ["mcp__docs__get_doc"], "args": {"id": ["python"]}}],
            }
        )
    )
    payload = hook_payload(
        "PostToolUse",
        tool_name="mcp__docs__get_doc",
        tool_input={"id": "python"},
        tool_response=json.dumps({"result": "# 規約\n"}),
    )
    # 実行
    completed = run_hook("record_read", payload, index=index, project_dir=tmp_path / "app")
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert not (state_dir / f"{session_id}.history.jsonl").exists()
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_normal_when_bash_project_excluded(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    rule_file: Callable[..., Path],
    make_index: Callable[..., Path],
    index_text: Callable[..., str],
    state_dir: Path,
    session_id: str,
) -> None:
    """起動したプロジェクトを除外するエントリのみが指すルールを、Bash の読むコマンドで読んでも記録しない（正常系）。"""
    # 準備
    rule = rule_file("python.md")
    index = make_index(
        index_text({"rule": str(rule), "paths": ["**/*.py"], "projects": {"exclude": ["app"]}})
    )
    payload = hook_payload(
        "PostToolUse",
        tool_name="Bash",
        tool_input={"command": "cat rules/python.md"},
        cwd=tmp_path,
    )
    # 実行
    completed = run_hook("record_read", payload, index=index, project_dir=tmp_path / "app")
    # 検証
    assert not (state_dir / f"{session_id}.txt").exists()
    assert not (state_dir / f"{session_id}.history.jsonl").exists()
    assert completed.returncode == 0
