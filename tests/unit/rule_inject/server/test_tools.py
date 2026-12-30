"""server/tools.py の単体テスト。"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from rule_inject.shared.settings import load_settings

if TYPE_CHECKING:
    from tests.json_tree import JsonTree


@pytest.fixture
def project_dir(tmp_path: Path) -> Path:
    """ツールに引き渡すプロジェクトの直下。"""
    path = tmp_path / "project"
    path.mkdir()
    return path


def test_list_rules_when_paged(
    tmp_path: Path,
    project_dir: Path,
    make_index: Callable[..., Path],
    indexes_env: Callable[..., dict[str, str]],
) -> None:
    """`limit` と `cursor` で続きを返却し、理由の一覧は先頭のページだけに記載する（正常系）。"""
    from rule_inject.server.tools import list_rules

    # 準備
    index = make_index(
        "rules:\n"
        "  - rule: /r/a.md\n"
        "  - rule: /r/b.md\n"
        "  - rule: /r/off.md\n"
        "    enabled: false\n"
        "  - rule: /r/c.md\n"
    )
    env = indexes_env(index)
    # 実行
    first = list_rules(project_dir=str(project_dir), limit=2, cursor=None, format="json", env=env)
    second = list_rules(project_dir=str(project_dir), limit=2, cursor="2", format="json", env=env)
    # 検証
    assert len(cast("JsonTree", first.structured_content)["entries"]) == 2
    assert cast("JsonTree", first.structured_content)["next_cursor"] == "2"
    assert len(cast("JsonTree", first.structured_content)["disabled_entries"]) == 1
    assert cast("JsonTree", first.structured_content)["total"] == 3
    assert len(cast("JsonTree", second.structured_content)["entries"]) == 1
    assert cast("JsonTree", second.structured_content)["next_cursor"] is None
    assert cast("JsonTree", second.structured_content)["disabled_entries"] == []
    assert cast("JsonTree", second.structured_content)["total"] == 3


def test_list_rules_when_entry_has_name(
    project_dir: Path,
    make_index: Callable[..., Path],
    indexes_env: Callable[..., dict[str, str]],
) -> None:
    """索引の `name` を `RuleEntry` の `name` に入れる（正常系）。"""
    from rule_inject.server.tools import list_rules

    # 準備
    index = make_index(
        "rules:\n  - rule: /r/a.md\n    name: python-core-naming\n  - rule: /r/b.md\n"
    )
    env = indexes_env(index)
    # 実行
    result = list_rules(
        project_dir=str(project_dir), limit=100, cursor=None, format="json", env=env
    )
    # 検証
    entries = cast("JsonTree", result.structured_content)["entries"]
    assert entries[0]["name"] == "python-core-naming"
    assert entries[1]["name"] is None


def test_search_rules_when_same_rule(
    project_dir: Path,
    make_index: Callable[..., Path],
    indexes_env: Callable[..., dict[str, str]],
) -> None:
    """同じルールに該当したエントリを 1 件にまとめ、どれかが止めれば止める（正常系）。"""
    from rule_inject.server.tools import search_rules

    # 準備
    index = make_index(
        "rules:\n"
        "  - rule: /r/python.md\n"
        '    paths: ["**/*.py"]\n'
        "    on: [read]\n"
        "  - rule: /r/python.md\n"
        '    paths: ["**/*.py"]\n'
        "    on: [write]\n"
    )
    env = indexes_env(index)
    # 実行
    result = search_rules(
        project_dir=str(project_dir),
        path="/p/src/a.py",
        operation="write",
        format="json",
        env=env,
    )
    # 検証
    matched = cast("JsonTree", result.structured_content)["matched"]
    assert len(matched) == 1
    assert matched[0]["rule"] == "/r/python.md"
    assert matched[0]["blocking"] is True
    assert len(matched[0]["entries"]) == 2


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param(
            {"path": "/p/a.py", "operation": "write", "tool_name": "mcp__a__b"}, id="both"
        ),
        pytest.param({}, id="neither"),
        pytest.param({"path": "/p/a.py"}, id="no_operation"),
        pytest.param({"path": "p/a.py", "operation": "write"}, id="relative_path"),
        pytest.param({"tool_name": "Bash"}, id="bash_without_command"),
        pytest.param({"tool_name": "Bash", "arguments": {"command": 1}}, id="bash_number_command"),
    ],
)
def test_search_rules_when_invalid_arguments(
    project_dir: Path,
    arguments: dict[str, object],
) -> None:
    """引数の組み合わせの誤りを拒む（異常系）。"""
    from rule_inject.server.tools import search_rules

    # 引数の型の誤りも確認するため、型を問わずに引き渡す
    call = cast("Callable[..., object]", search_rules)
    # 実行・検証
    with pytest.raises(ToolError):
        call(project_dir=str(project_dir), format="json", env={}, **arguments)


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param({"position": 0}, id="position_without_rev"),
        pytest.param({"remove_keys": ["on"]}, id="remove_keys_without_position"),
        pytest.param(
            {
                "entry": {"rule": "a.md", "on": ["read"]},
                "position": 0,
                "expected_rev": "x",
                "remove_keys": ["on"],
            },
            id="same_key",
        ),
    ],
)
def test_write_index_entry_when_invalid_arguments(
    project_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    arguments: dict[str, object],
) -> None:
    """引数の組み合わせの誤りを拒む（異常系）。"""
    from rule_inject.features.index.edit import IndexLocks
    from rule_inject.server.tools import write_index_entry

    # 準備
    calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    def _write_entry(*args: object, **kwargs: object) -> None:
        """呼ばれたことを記録する（呼ばれてはならない）。"""
        calls.append((args, kwargs))

    monkeypatch.setattr("rule_inject.server.tools.write_entry", _write_entry)
    kwargs: dict[str, object] = {"entry": {"rule": "a.md"}}
    kwargs.update(arguments)

    # 実行・検証
    def _no_problems(*args: object) -> tuple[str, ...]:
        """書き込みのチェックの問題を返却しない。"""
        return ()

    # 引数の型の誤りも確認するため、型を問わずに引き渡す
    call = cast("Callable[..., object]", write_index_entry)
    with pytest.raises(ToolError):
        call(
            project_dir=str(project_dir),
            index=str(project_dir / "rules.yaml"),
            env={},
            locks=IndexLocks(),
            check_change=_no_problems,
            **kwargs,
        )
    assert calls == []


def test_project_settings_when_project_matched(
    server_env: Callable[..., dict[str, str]],
) -> None:
    """`project_dir` で `projects[].match` を照合する（正常系）。"""
    from rule_inject.server.tools import project_settings

    # 準備
    env = server_env("projects:\n  - match: /home/user/project\n    indexes:\n      - rules.yaml\n")
    # 実行
    settings = project_settings("/home/user/project", env)
    # 検証
    assert settings.indexes[-1] == "/home/user/project/rules.yaml"


def test_project_settings_when_relative() -> None:
    """相対パスを拒む（異常系）。"""
    from rule_inject.server.tools import project_settings

    # 実行・検証
    with pytest.raises(ToolError):
        project_settings("project", {})


def test_editable_index_when_symlink(
    tmp_path: Path,
    make_index: Callable[..., Path],
    indexes_env: Callable[..., dict[str, str]],
) -> None:
    """シンボリックリンクを解いて比べる（正常系）。"""
    from rule_inject.server.tools import _editable_index  # pyright: ignore[reportPrivateUsage] 非公開の処理を直接確認する単体テストのため

    # 準備
    index = make_index("rules: []\n")
    link = tmp_path / "link.yaml"
    link.symlink_to(index)
    settings = load_settings(indexes_env(index))
    # 実行
    result = _editable_index(str(link), settings)
    # 検証
    assert result == os.path.realpath(index)


def test_editable_index_when_not_read(
    make_index: Callable[..., Path],
    indexes_env: Callable[..., dict[str, str]],
) -> None:
    """読む索引でないファイルを拒む（異常系）。"""
    from rule_inject.server.tools import _editable_index  # pyright: ignore[reportPrivateUsage] 非公開の処理を直接確認する単体テストのため

    # 準備
    index = make_index("rules: []\n", "index.yaml")
    other = make_index("rules: []\n", "other.yaml")
    settings = load_settings(indexes_env(index))
    # 実行・検証
    with pytest.raises(ToolError) as raised:
        _editable_index(str(other), settings)
    assert str(index) in str(raised.value)


def test_list_rules_when_every_entry_key(
    project_dir: Path,
    make_index: Callable[..., Path],
    indexes_env: Callable[..., dict[str, str]],
) -> None:
    """キーの定義の全てのキーを応答に記載する（正常系）。"""
    from rule_inject.features.index.types import ENTRY_KEYS
    from rule_inject.server.tools import list_rules
    from rule_inject.server.types import RuleEntry

    # 準備
    index = make_index(
        "rules:\n"
        "  - rule: /r/a.md\n"
        '    paths: ["**/*.py"]\n'
        '    exclude: ["**/tests/**"]\n'
        '    tools: ["mcp__docs__*"]\n'
        "    args:\n"
        "      kind: [rule]\n"
        "    exclude_args:\n"
        '      source: ["workspace-*"]\n'
        "    projects:\n"
        "      exclude: [sandbox]\n"
        "    on: [read, write]\n"
        "    read_by:\n"
        "      - tools: [mcp__docs__get_doc]\n"
        "        args:\n"
        '          path: ["*.md"]\n'
        "    read_tool:\n"
        "      tool: mcp__docs__search_docs\n"
        '      args: \'{"q": "a"}\'\n'
        "    enabled: true\n"
        "    name: a\n"
    )
    env = indexes_env(index)
    # 実行
    result = list_rules(
        project_dir=str(project_dir), limit=100, cursor=None, format="json", env=env
    )
    # 検証
    entry = cast("JsonTree", result.structured_content)["entries"][0]
    assert set(RuleEntry.model_fields) - {"index", "position", "rev"} == set(ENTRY_KEYS) - {
        "enabled"
    }
    assert entry["exclude_args"] == {"source": ["workspace-*"]}
    assert entry["projects"] == {"exclude": ["sandbox"]}
    assert entry["read_by"] == [{"tools": ["mcp__docs__get_doc"], "args": {"path": ["*.md"]}}]
    assert entry["read_tool"] == {"tool": "mcp__docs__search_docs", "args": '{"q": "a"}'}


def test_search_rules_when_bash(
    project_dir: Path,
    make_index: Callable[..., Path],
    indexes_env: Callable[..., dict[str, str]],
) -> None:
    """Bash のコマンドをパスとコマンドの両方で照合し、エントリの場所を全て返却する（正常系）。"""
    from rule_inject.server.tools import search_rules

    # 準備
    (project_dir / "app.py").write_text("print()\n", encoding="utf-8")
    index = make_index(
        "rules:\n"
        "  - rule: /r/a.md\n"
        '    paths: ["**/*.py"]\n'
        "    on: [write]\n"
        "  - rule: /r/a.md\n"
        '    commands: ["gh *"]\n'
        "    on: [command]\n"
    )
    # 実行
    result = search_rules(
        project_dir=str(project_dir),
        tool_name="Bash",
        arguments={"command": "cat app.py && gh issue create"},
        format="json",
        env=indexes_env(index),
    )
    # 検証
    content = cast("JsonTree", result.structured_content)
    assert content["operation"] == "command"
    assert len(content["matched"]) == 1
    assert content["matched"][0]["blocking"] is True
    assert [ref["position"] for ref in content["matched"][0]["entries"]] == [0, 1]


def test_search_rules_when_bash_reads_rule(
    project_dir: Path,
    make_index: Callable[..., Path],
    indexes_env: Callable[..., dict[str, str]],
    rule_file: Callable[..., Path],
) -> None:
    """ほかの索引のルールを読み込むコマンドも、ルールのファイルを読み込む操作として扱う（正常系）。"""
    from rule_inject.server.tools import search_rules

    # 準備
    rule_a, rule_b = rule_file("a.md"), rule_file("b.md")
    first = make_index(f"rules:\n  - rule: {rule_a}\n    paths: ['**/a.md']\n", "first.yaml")
    second = make_index(
        f"rules:\n  - rule: {rule_b}\n    commands: ['cat *']\n    on: [command]\n", "second.yaml"
    )
    # 実行
    result = search_rules(
        project_dir=str(project_dir),
        tool_name="Bash",
        arguments={"command": f"cat {rule_a}"},
        format="json",
        env=indexes_env(first, second),
    )
    # 検証
    matched = cast("JsonTree", result.structured_content)["matched"]
    assert [(match["rule"], match["blocking"]) for match in matched] == [(str(rule_b), False)]


def test_list_rules_when_project_excluded(
    project_dir: Path,
    make_index: Callable[..., Path],
    indexes_env: Callable[..., dict[str, str]],
) -> None:
    """`project_dir` を除外するエントリを有効なエントリから分け、先頭のページだけに記載する（正常系）。"""
    from rule_inject.server.tools import list_rules

    # 準備
    index = make_index(
        "rules:\n"
        "  - rule: /r/a.md\n"
        "    projects:\n"
        "      exclude: [project]\n"
        "  - rule: /r/b.md\n"
        "  - rule: /r/c.md\n"
    )
    env = indexes_env(index)
    # 実行
    first = list_rules(project_dir=str(project_dir), limit=1, cursor=None, format="json", env=env)
    second = list_rules(project_dir=str(project_dir), limit=1, cursor="1", format="json", env=env)
    # 検証
    content = cast("JsonTree", first.structured_content)
    assert [entry["rule"] for entry in content["entries"]] == ["/r/b.md"]
    assert content["entries"][0]["projects"] == {}
    assert content["total"] == 2
    excluded = content["excluded_entries"]
    assert [(entry["index"], entry["position"], entry["rule"]) for entry in excluded] == [
        (str(index), 0, "/r/a.md")
    ]
    assert "reason" not in excluded[0]
    assert content["output"].endswith("無効のエントリ 0 件・除外したエントリ 1 件")
    assert cast("JsonTree", second.structured_content)["excluded_entries"] == []


def test_search_rules_when_project_excluded(
    project_dir: Path,
    make_index: Callable[..., Path],
    indexes_env: Callable[..., dict[str, str]],
) -> None:
    """`project_dir` を除外するエントリを、照合にも読み飛ばしたエントリにも含めない（正常系）。"""
    from rule_inject.server.tools import search_rules

    # 準備
    index = make_index(
        "rules:\n"
        "  - rule: /r/a.md\n"
        '    paths: ["**/*.py"]\n'
        "    projects:\n"
        "      exclude: [project]\n"
        '  - rule: "!{UNSET}/b.md"\n'
        "    projects:\n"
        "      exclude: [project]\n"
        "  - rule: /r/c.md\n"
        '    paths: ["**/*.py"]\n'
    )
    # 実行
    result = search_rules(
        project_dir=str(project_dir),
        path="/p/a.py",
        operation="write",
        format="json",
        env=indexes_env(index),
    )
    # 検証
    content = cast("JsonTree", result.structured_content)
    assert [match["rule"] for match in content["matched"]] == ["/r/c.md"]
    assert content["unreadable_indexes"] == []
    assert content["skipped_entries"] == []
