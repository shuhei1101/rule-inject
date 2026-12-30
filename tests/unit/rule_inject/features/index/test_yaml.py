"""features/index/_yaml.py の単体テスト。"""

from __future__ import annotations

import pytest

from rule_inject.features.index._yaml import parse_index

INDEX_WITH_TWO_ENTRIES = """\
# 索引のコメント
default_on: [write]
rules:
  - rule: ./a.md   # 行末のコメント
    paths:
      - "**/*.py"
      - '**/*.pyi'
    on: [read, write]

  - rule: "b#1.md"
    tools: ["mcp__*__create_*"]
"""


def test_parse_index() -> None:
    """フローとブロックのリスト、引用符、コメントを読む（正常系）。"""
    # 実行
    default_on, entries = parse_index(INDEX_WITH_TWO_ENTRIES)
    # 検証
    assert default_on == ("write",)
    assert entries == [
        {"rule": "./a.md", "paths": ["**/*.py", "**/*.pyi"], "on": ["read", "write"]},
        {"rule": "b#1.md", "tools": ["mcp__*__create_*"]},
    ]


def test_parse_index_when_no_default_on() -> None:
    """`default_on` が無ければ None を返却する（正常系）。"""
    # 実行
    default_on, entries = parse_index("rules:\n  - rule: ./a.md\n")
    # 検証
    assert default_on is None
    assert entries == [{"rule": "./a.md"}]


def test_parse_index_when_unknown_key() -> None:
    """許さないキーを拒む（異常系）。"""
    # 準備
    text = "rules:\n  - rule: ./a.md\n    foo: bar\n"
    # 実行・検証
    with pytest.raises(ValueError, match="3行目"):
        parse_index(text)


def test_parse_index_when_rule_missing() -> None:
    """`rule` の無いエントリを拒む（異常系）。"""
    # 準備
    text = "rules:\n  - paths: ['**/*.py']\n"
    # 実行・検証
    with pytest.raises(ValueError, match="行目"):
        parse_index(text)


def test_parse_index_when_invalid_on() -> None:
    """`on` の外の値を拒む（異常系）。"""
    # 準備
    text = "rules:\n  - rule: ./a.md\n    on: [delete]\n"
    # 実行・検証
    with pytest.raises(ValueError, match="行目"):
        parse_index(text)


def test_parse_index_when_args() -> None:
    """`args` のブロックのマップを読む（正常系）。"""
    # 準備
    text = (
        "rules:\n"
        "  - rule: ./a.md\n"
        '    tools: ["mcp__*__search_*"]\n'
        "    args:\n"
        '      tags: ["re:^python$"]\n'
        "      filter.kind:\n"
        "        - rule\n"
    )
    # 実行
    _, entries = parse_index(text)
    # 検証
    assert entries == [
        {
            "rule": "./a.md",
            "tools": ["mcp__*__search_*"],
            "args": {"tags": ["re:^python$"], "filter.kind": ["rule"]},
        },
    ]


def test_parse_index_when_args_flow_map() -> None:
    """`args` のフローのマップを拒む（異常系）。"""
    # 準備
    text = "rules:\n  - rule: ./a.md\n    args: {tags: [a]}\n"
    # 実行・検証
    with pytest.raises(ValueError, match="3行目"):
        parse_index(text)


def test_parse_index_when_exclude_args() -> None:
    """`exclude_args` のブロックのマップを読み込む（正常系）。"""
    # 準備
    text = (
        "rules:\n"
        "  - rule: ./a.md\n"
        "    exclude_args:\n"
        '      source: ["workspace-*"]\n'
        "      filter[tags]:\n"
        "        - draft\n"
    )
    # 実行
    _, entries = parse_index(text)
    # 検証
    assert entries == [
        {
            "rule": "./a.md",
            "exclude_args": {"source": ["workspace-*"], "filter[tags]": ["draft"]},
        },
    ]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        pytest.param(
            "rules:\n  - rule: ./a.md\n    exclude_args: {source: [a]}\n",
            "3行目: exclude_args は続く行に",
            id="flow_map",
        ),
        pytest.param(
            "rules:\n  - rule: ./a.md\n    exclude_args:\n",
            "3行目: exclude_args の値がありません",
            id="empty",
        ),
        pytest.param(
            "rules:\n  - rule: ./a.md\n    exclude_args:\n      source: [a]\n      source: [b]\n",
            "5行目: exclude_args のキーが重複しています",
            id="duplicated_key",
        ),
    ],
)
def test_parse_index_when_exclude_args_invalid(text: str, message: str) -> None:
    """`exclude_args` の書式の誤りを拒む（異常系）。"""
    # 実行・検証
    with pytest.raises(ValueError, match=message):
        parse_index(text)


def test_parse_index_when_read_by() -> None:
    """`read_by` のマップのリストを読む（正常系）。"""
    # 準備
    text = (
        "rules:\n"
        "  - rule: ./a.md\n"
        "    read_by:\n"
        "      - tools: [mcp__docs__get_doc]\n"
        "        args:\n"
        '          path: ["re:\\\\.md$"]\n'
        "      - tools:\n"
        "          - mcp__docs__search\n"
    )
    # 実行
    _, entries = parse_index(text)
    # 検証
    assert entries == [
        {
            "rule": "./a.md",
            "read_by": [
                {"tools": ["mcp__docs__get_doc"], "args": {"path": ["re:\\.md$"]}},
                {"tools": ["mcp__docs__search"]},
            ],
        },
    ]


def test_parse_index_when_read_by_without_tools() -> None:
    """`tools` の無い `read_by` の要素を拒む（異常系）。"""
    # 準備
    text = "rules:\n  - rule: ./a.md\n    read_by:\n      - args:\n          path: [a]\n"
    # 実行・検証
    with pytest.raises(ValueError, match="行目"):
        parse_index(text)


def test_parse_index_when_enabled() -> None:
    """`enabled` を読む（正常系）。"""
    # 準備
    text = (
        "rules:\n"
        "  - rule: ./a.md\n"
        "    enabled: false\n"
        "  - rule: ./b.md\n"
        "    enabled: true\n"
        "  - rule: ./c.md\n"
    )
    # 実行
    _, entries = parse_index(text)
    # 検証
    assert entries == [
        {"rule": "./a.md", "enabled": "false"},
        {"rule": "./b.md", "enabled": "true"},
        {"rule": "./c.md"},
    ]


@pytest.mark.parametrize(
    "value",
    [
        pytest.param("no", id="not_boolean"),
        pytest.param("[false]", id="list"),
    ],
)
def test_parse_index_when_invalid_enabled(value: str) -> None:
    """`enabled` の `true` / `false` 以外の値を拒む（異常系）。"""
    # 準備
    text = f"rules:\n  - rule: ./a.md\n    enabled: {value}\n"
    # 実行・検証
    with pytest.raises(ValueError, match="3行目"):
        parse_index(text)


READ_TOOL_INDEX = """\
rules:
  - rule: ./a.md
    read_tool:
      tool: mcp__docs__search_docs
      args: '{"filter": {"field": "id", "op": "eq", "values": ["python"]}, "sections": ["命名"]}'
  - rule: ./b.md
    read_tool:
      tool: mcp__docs__search_docs
  - rule: ./c.md
    read_tool:
      tool: mcp__docs__search_docs
      args: '{"filter": {"field": "id"}}'
      optional_args: '{"sections": ["命名"]}'
"""


def test_parse_index_when_read_tool() -> None:
    """`read_tool` のブロックのマップを読む（正常系）。"""
    # 実行
    _, entries = parse_index(READ_TOOL_INDEX)
    # 検証
    assert entries == [
        {
            "rule": "./a.md",
            "read_tool": {
                "tool": "mcp__docs__search_docs",
                "args": '{"filter": {"field": "id", "op": "eq", "values": ["python"]}, "sections": ["命名"]}',
            },
        },
        {"rule": "./b.md", "read_tool": {"tool": "mcp__docs__search_docs"}},
        {
            "rule": "./c.md",
            "read_tool": {
                "tool": "mcp__docs__search_docs",
                "args": '{"filter": {"field": "id"}}',
                "optional_args": '{"sections": ["命名"]}',
            },
        },
    ]


@pytest.mark.parametrize(
    "read_tool",
    [
        pytest.param('    read_tool:\n      args: \'{"id": "a"}\'\n', id="tool_missing"),
        pytest.param("    read_tool:\n      tool: docs_search\n", id="tool_not_mcp"),
        pytest.param("    read_tool: {tool: mcp__a}\n", id="same_line_value"),
        pytest.param("    read_tool:\n      tool: mcp__a\n      foo: bar\n", id="unknown_key"),
        pytest.param(
            "    read_tool:\n      tool: mcp__a\n      args: '{broken'\n", id="args_not_json"
        ),
        pytest.param(
            "    read_tool:\n      tool: mcp__a\n      args: '[1]'\n", id="args_not_object"
        ),
        pytest.param(
            "    read_tool:\n      tool: mcp__a\n      optional_args: '[1]'\n",
            id="optional_args_not_object",
        ),
    ],
)
def test_parse_index_when_read_tool_invalid(read_tool: str) -> None:
    """`read_tool` の書式の誤りを拒む（異常系）。"""
    # 準備
    text = "rules:\n  - rule: ./a.md\n" + read_tool
    # 実行・検証
    with pytest.raises(ValueError, match="行目"):
        parse_index(text)


def test_parse_index_when_name() -> None:
    """`name` を読み込む（正常系）。"""
    # 準備
    text = "rules:\n  - rule: ./a.md\n    name: python-core-naming\n  - rule: ./b.md\n"
    # 実行
    _, entries = parse_index(text)
    # 検証
    assert entries == [
        {"rule": "./a.md", "name": "python-core-naming"},
        {"rule": "./b.md"},
    ]


def test_parse_index_when_name_empty() -> None:
    """空の `name` を拒む（異常系）。"""
    # 準備
    text = 'rules:\n  - rule: ./a.md\n    name: ""\n'
    # 実行・検証
    with pytest.raises(ValueError, match=r"^3行目: name は空でない文字列で記載してください$"):
        parse_index(text)


EVERY_ENTRY_KEY_INDEX = """\
rules:
  - rule: /r/a.md
    paths: ["**/*.py"]
    exclude: ["**/tests/**"]
    tools: ["mcp__docs__*"]
    args:
      kind: [rule]
    exclude_args:
      source: ["workspace-*"]
    commands: ["gh issue create*"]
    projects:
      exclude: [sandbox]
    on: [read, write, command]
    read_by:
      - tools: [mcp__docs__get_doc]
        args:
          path: ["*.md"]
    read_tool:
      tool: mcp__docs__search_docs
      args: '{"q": "a"}'
      optional_args: '{"view": "full"}'
    enabled: true
    name: a
"""


def test_parse_index_when_every_entry_key() -> None:
    """キーの定義の全てのキーを読み込み、型と一致する（正常系）。"""
    from rule_inject.features.index.types import (
        ENTRY_KEYS,
        PROJECTS_KEYS,
        READ_BY_KEYS,
        READ_TOOL_KEYS,
        RawEntry,
        RawProjects,
        RawReadBy,
        RawReadTool,
    )

    # 実行
    _, entries = parse_index(EVERY_ENTRY_KEY_INDEX)
    # 検証
    entry = entries[0]
    assert tuple(entry) == ENTRY_KEYS
    assert set(RawEntry.__annotations__) == set(ENTRY_KEYS)
    assert RawEntry.__required_keys__ == frozenset({"rule"})
    assert tuple(entry.get("read_by", [])[0]) == READ_BY_KEYS
    assert set(RawReadBy.__annotations__) == set(READ_BY_KEYS)
    assert tuple(entry.get("read_tool", {})) == READ_TOOL_KEYS
    assert set(RawReadTool.__annotations__) == set(READ_TOOL_KEYS)
    assert tuple(entry.get("projects", {})) == PROJECTS_KEYS
    assert set(RawProjects.__annotations__) == set(PROJECTS_KEYS)


def test_parse_index_when_commands() -> None:
    """`commands` のリストと、`on` の `command` を読み込む（正常系）。"""
    # 準備
    text = (
        "rules:\n"
        "  - rule: ./a.md\n"
        '    commands: ["gh issue create*", "re:^gh pr"]\n'
        "    on: [command]\n"
        "  - rule: ./b.md\n"
        "    commands:\n"
        '      - "gh issue create*"\n'
        '      - "re:^gh pr"\n'
        "    on:\n"
        "      - command\n"
    )
    # 実行
    _, entries = parse_index(text)
    # 検証
    commands = ["gh issue create*", "re:^gh pr"]
    assert entries == [
        {"rule": "./a.md", "commands": commands, "on": ["command"]},
        {"rule": "./b.md", "commands": commands, "on": ["command"]},
    ]


def test_parse_index_when_projects() -> None:
    """`projects` のブロックのマップを読み込み、続くキーも読み込む（正常系）。"""
    # 準備
    text = (
        "rules:\n"
        "  - rule: ./a.md\n"
        "    projects:\n"
        "      exclude: [sandbox, ~/repo/app]\n"
        "    on: [write]\n"
        "  - rule: ./b.md\n"
        "    projects:\n"
        "      exclude:\n"
        "        - /srv/app\n"
    )
    # 実行
    _, entries = parse_index(text)
    # 検証
    assert entries == [
        {"rule": "./a.md", "projects": {"exclude": ["sandbox", "~/repo/app"]}, "on": ["write"]},
        {"rule": "./b.md", "projects": {"exclude": ["/srv/app"]}},
    ]


@pytest.mark.parametrize(
    ("projects", "message"),
    [
        pytest.param("    projects: {exclude: [a]}\n", "3行目: projects は続く行に", id="flow_map"),
        pytest.param("    projects:\n", "3行目: projects の値がありません", id="empty"),
        pytest.param(
            "    projects:\n      exclude: [a]\n      include: [b]\n",
            "projects に許さないキーです: include",
            id="unknown_key",
        ),
        pytest.param(
            "    projects:\n      exclude: [a]\n      exclude: [b]\n",
            "5行目: projects のキーが重複しています",
            id="duplicated_key",
        ),
        pytest.param(
            "    projects:\n      exclude: a\n",
            "4行目: projects の exclude はリストで",
            id="not_list",
        ),
    ],
)
def test_parse_index_when_projects_invalid(projects: str, message: str) -> None:
    """`projects` の書式の誤りを拒む（異常系）。"""
    # 準備
    text = "rules:\n  - rule: ./a.md\n" + projects
    # 実行・検証
    with pytest.raises(ValueError, match=message):
        parse_index(text)
