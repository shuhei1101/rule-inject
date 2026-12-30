"""features/index/check/service.py の単体テスト。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from rule_inject.features.index import load_indexes

if TYPE_CHECKING:
    from jsonschema.protocols import Validator
    from tests.json_tree import JsonTree

    from rule_inject.shared.json_types import JsonObject


@pytest.fixture(scope="module")
def validator() -> Validator:
    """同梱の索引の JSON Schema から作った検証器（読み込みは 1 回だけ）。"""
    from rule_inject.features.index.check import load_validator

    return load_validator()


def test_load_validator() -> None:
    """同梱の Schema が Schema として正しく、書式どおりの索引を受け付ける（正常系）。"""
    from rule_inject.features.index.check import load_validator

    # 準備
    document: JsonObject = {
        "default_on": ["write"],
        "rules": [
            {
                "rule": "a.md",
                "paths": ["**/*.py"],
                "exclude": ["**/tests/**"],
                "tools": ["mcp__*__create_*"],
                "args": {"kind": ["rule"]},
                "exclude_args": {"source": ["workspace-*"]},
                "commands": ["gh issue create*"],
                "projects": {"exclude": ["sandbox", "~/repo/app", "/srv/app"]},
                "on": ["read", "write", "command"],
                "read_by": [{"tools": ["mcp__docs__get_doc"], "args": {"path": ["*.md"]}}],
                "read_tool": {
                    "tool": "mcp__docs__search_docs",
                    "args": '{"filter": {"field": "id", "op": "eq", "values": ["a"]}}',
                    "optional_args": '{"sections": ["命名"]}',
                },
                "enabled": True,
                "name": "a",
            }
        ],
    }
    # 実行
    validator = load_validator()
    # 検証
    assert list(validator.iter_errors(document)) == []


def test_check_index_when_missing(tmp_path: Path, validator: Validator) -> None:
    """無い索引を hook_error で返却する（正常系）。"""
    from rule_inject.features.index.check import check_index

    # 準備
    index = tmp_path / "missing.yaml"
    # 実行
    result = check_index(str(index), {}, validator=validator)
    # 検証
    expected_reason = load_indexes([str(index)], {}).failures[0].reason
    assert result.index == str(index)
    assert [problem.kind for problem in result.problems] == ["hook_error"]
    assert result.problems[0].reason == expected_reason


def test_check_index_text(
    tmp_path: Path,
    rule_file: Callable[..., Path],
    validator: Validator,
) -> None:
    """問題の無い索引では問題を返却しない（正常系）。"""
    from rule_inject.features.index.check import check_index_text

    # 準備
    rule = rule_file()
    text = f"rules:\n  - rule: {rule}\n"
    # 実行
    result = check_index_text(str(tmp_path / "index.yaml"), text, {}, validator=validator)
    # 検証
    assert result.problems == ()


def test_check_index_text_when_unparsable(tmp_path: Path, validator: Validator) -> None:
    """フックが読めない索引はその理由だけを返却する（正常系）。"""
    from rule_inject.features.index.check import check_index_text

    # 準備
    text = "rules:\n  - rule: /r/a.md\n    paths: []\n   foo: x\n"
    # 実行
    result = check_index_text(str(tmp_path / "index.yaml"), text, {}, validator=validator)
    # 検証
    assert [problem.kind for problem in result.problems] == ["hook_error"]
    assert result.problems[0].location == "$"
    assert "4行目" in result.problems[0].reason


def test_check_index_text_when_violation(
    tmp_path: Path,
    rule_file: Callable[..., Path],
    validator: Validator,
) -> None:
    """JSON Schema への違反を全て並べる（正常系）。"""
    from rule_inject.features.index import entry_revs
    from rule_inject.features.index.check import check_index_text

    # 準備
    rule = rule_file()
    index_path = str(tmp_path / "index.yaml")
    text = f"rules:\n  - rule: {rule}\n    paths: []\n  - rule: {rule}\n    on: []\n"
    # 実行
    result = check_index_text(index_path, text, {}, validator=validator)
    # 検証
    revs = entry_revs(text)
    assert [problem.kind for problem in result.problems] == ["violation", "violation"]
    assert [problem.location for problem in result.problems] == ["rules[0].paths", "rules[1].on"]
    assert [problem.position for problem in result.problems] == [0, 1]
    assert [problem.rev for problem in result.problems] == list(revs)


def test_check_index_text_when_missing_rule(tmp_path: Path, validator: Validator) -> None:
    """ルールの場所にファイルが無いエントリを返却し、無効のエントリは確認しない（正常系）。"""
    from rule_inject.features.index.check import check_index_text

    # 準備
    text = "rules:\n  - rule: /nonexistent/a.md\n  - rule: /nonexistent/b.md\n    enabled: false\n"
    # 実行
    result = check_index_text(str(tmp_path / "index.yaml"), text, {}, validator=validator)
    # 検証
    assert [problem.kind for problem in result.problems] == ["missing_rule"]
    assert result.problems[0].location == "rules[0].rule"
    assert result.problems[0].reason == "/nonexistent/a.md"


def test_check_index_text_when_skipped(tmp_path: Path, validator: Validator) -> None:
    """フックが読み飛ばすエントリを返却し、場所は確認しない（正常系）。"""
    from rule_inject.features.index import read_index_text
    from rule_inject.features.index.check import check_index_text

    # 準備
    index_path = str(tmp_path / "index.yaml")
    text = 'rules:\n  - rule: "!{UNSET}/a.md"\n'
    # 実行
    result = check_index_text(index_path, text, {}, validator=validator)
    # 検証
    expected_reason = read_index_text(index_path, text, {}).outcomes[0].reason
    assert [problem.kind for problem in result.problems] == ["skipped_entry"]
    assert result.problems[0].location == "rules[0]"
    assert result.problems[0].reason == expected_reason


def test_new_problems_when_existing() -> None:
    """もとからある問題は位置がずれても返却しない（正常系）。"""
    from rule_inject.features.index.check.service import new_problems
    from rule_inject.features.index.check.types import IndexCheck, IndexProblem

    # 準備
    before = IndexCheck(
        index="/p/index.yaml",
        problems=(
            IndexProblem(
                kind="violation",
                location="rules[1].paths",
                reason="[] should be non-empty",
                position=1,
                rev="aaaaaaaaaaaa",
            ),
        ),
    )
    after = IndexCheck(
        index="/p/index.yaml",
        problems=(
            IndexProblem(
                kind="violation",
                location="rules[0].paths",
                reason="[] should be non-empty",
                position=0,
                rev="aaaaaaaaaaaa",
            ),
        ),
    )
    # 実行
    result = new_problems(before, after, "bbbbbbbbbbbb")
    # 検証
    assert result == ()


def test_new_problems_when_changed_entry() -> None:
    """書き込んだエントリの問題は書き込む前に同じ理由があっても返却する（正常系）。"""
    from rule_inject.features.index.check.service import new_problems
    from rule_inject.features.index.check.types import IndexCheck, IndexProblem

    # 準備
    problem = IndexProblem(
        kind="violation",
        location="rules[0].paths",
        reason="[] should be non-empty",
        position=0,
        rev="bbbbbbbbbbbb",
    )
    before = IndexCheck(index="/p/index.yaml", problems=(problem,))
    after = IndexCheck(index="/p/index.yaml", problems=(problem,))
    # 実行
    result = new_problems(before, after, "bbbbbbbbbbbb")
    # 検証
    assert result == (problem,)


def test_new_problems_when_hook_error() -> None:
    """書き込んだ後にフックが読めなければそれを返却する（正常系）。"""
    from rule_inject.features.index.check.service import new_problems
    from rule_inject.features.index.check.types import IndexCheck, IndexProblem

    # 準備
    problem = IndexProblem(
        kind="hook_error",
        location="$",
        reason="3行目: 最上位のキーはインデントなしで記載してください",
        position=None,
        rev=None,
    )
    before = IndexCheck(index="/p/index.yaml", problems=(problem,))
    after = IndexCheck(index="/p/index.yaml", problems=(problem,))
    # 実行
    result = new_problems(before, after, None)
    # 検証
    assert result == (problem,)


def test_check_change(
    tmp_path: Path,
    rule_file: Callable[..., Path],
    validator: Validator,
) -> None:
    """新しく出た問題を行で返却する（正常系）。"""
    from rule_inject.features.index import entry_revs
    from rule_inject.features.index.check import check_change

    # 準備
    rule = rule_file()
    before_text = f"rules:\n  - rule: {rule}\n"
    after_text = f"rules:\n  - rule: {rule}\n    paths: []\n"
    changed_rev = entry_revs(after_text)[0]
    # 実行
    lines = check_change(
        str(tmp_path / "index.yaml"),
        before_text,
        after_text,
        changed_rev,
        env={},
        validator=validator,
    )
    # 検証
    assert len(lines) == 1
    assert lines[0].startswith("rules[0].paths: ")


def test_check_entry(
    tmp_path: Path,
    rule_file: Callable[..., Path],
    validator: Validator,
) -> None:
    """問題の無いエントリでは問題を返却しない（正常系）。"""
    from rule_inject.features.index.check import check_entry

    # 準備
    rule = rule_file()
    entry = {"rule": str(rule)}
    # 実行
    problems = check_entry(str(tmp_path / "index.yaml"), entry, {}, validator=validator)
    # 検証
    assert problems == ()


def test_check_entry_when_violation(tmp_path: Path, validator: Validator) -> None:
    """スキーマの違反をエントリの中の場所で返却する（正常系）。"""
    from rule_inject.features.index.check import check_entry, check_index_text

    # 準備
    index_path = str(tmp_path / "index.yaml")
    entry: JsonObject = {"rule": "/nonexistent/a.md", "paths": []}
    # 実行
    problems = check_entry(index_path, entry, {}, validator=validator)
    # 検証
    expected = next(
        problem
        for problem in check_index_text(
            index_path,
            "rules:\n  - rule: /nonexistent/a.md\n    paths: []\n",
            {},
            validator=validator,
        ).problems
        if problem.kind == "violation"
    )
    violations = [problem for problem in problems if problem.kind == "violation"]
    assert [problem.location for problem in violations] == ["paths"]
    assert violations[0].reason == expected.reason


def test_check_entry_when_missing_rule(tmp_path: Path, validator: Validator) -> None:
    """ルールの場所にファイルが無いエントリを返却する（正常系）。"""
    from rule_inject.features.index.check import check_entry

    # 準備
    entry = {"rule": "rules/missing.md"}
    # 実行
    problems = check_entry(str(tmp_path / "index.yaml"), entry, {}, validator=validator)
    # 検証
    assert [problem.kind for problem in problems] == ["missing_rule"]
    assert problems[0].location == "rule"
    assert problems[0].reason == str(tmp_path / "rules" / "missing.md")


@pytest.mark.parametrize(
    ("entry", "text"),
    [
        (
            {"rule": "/r/a.md", "paths": ["re:["]},
            "rules:\n  - rule: /r/a.md\n    paths:\n      - 're:['\n",
        ),
        ({"rule": "https://example.com/a.md"}, "rules:\n  - rule: https://example.com/a.md\n"),
    ],
)
def test_check_entry_when_skipped(
    tmp_path: Path, validator: Validator, entry: dict[str, object], text: str
) -> None:
    """フックが読み飛ばすエントリを返却する（正常系）。"""
    from rule_inject.features.index import read_index_text
    from rule_inject.features.index.check import check_entry

    # 準備
    index_path = str(tmp_path / "index.yaml")
    # 実行
    problems = check_entry(index_path, entry, {}, validator=validator)
    # 検証
    expected_reason = read_index_text(index_path, text, {}).outcomes[0].reason
    assert [problem.kind for problem in problems] == ["skipped_entry"]
    assert problems[0].location == "$"
    assert problems[0].reason == expected_reason


def test_check_entry_when_variable_unresolved(tmp_path: Path, validator: Validator) -> None:
    """展開できない変数参照のエントリでは問題を返却しない（正常系）。"""
    from rule_inject.features.index.check import check_entry

    # 準備
    entry = {"rule": "!{RULE_INJECT_TEST_UNSET}/python.md"}
    # 実行
    problems = check_entry(str(tmp_path / "index.yaml"), entry, {}, validator=validator)
    # 検証
    assert problems == ()


def test_check_entry_when_hook_error(tmp_path: Path, validator: Validator) -> None:
    """フックが読み込めないエントリはその理由だけを返却する（正常系）。"""
    from rule_inject.features.index.check import check_entry

    # 準備
    entry = {"paths": ["**/*.py"]}
    # 実行
    problems = check_entry(str(tmp_path / "index.yaml"), entry, {}, validator=validator)
    # 検証
    assert [problem.kind for problem in problems] == ["hook_error"]
    assert problems[0].location == "$"


def test_load_validator_when_entry_keys(validator: Validator) -> None:
    """同梱の Schema のエントリのキーがキーの定義と一致する（正常系）。"""
    from rule_inject.features.index.types import (
        ENTRY_KEYS,
        PROJECTS_KEYS,
        READ_BY_KEYS,
        READ_TOOL_KEYS,
    )

    # 準備
    entry = cast("JsonTree", validator.schema)["$defs"]["entry"]
    # 検証
    assert set(entry["properties"]) == set(ENTRY_KEYS)
    assert entry["required"] == ["rule"]
    assert set(entry["properties"]["read_by"]["items"]["properties"]) == set(READ_BY_KEYS)
    assert set(entry["properties"]["read_tool"]["properties"]) == set(READ_TOOL_KEYS)
    assert set(entry["properties"]["projects"]["properties"]) == set(PROJECTS_KEYS)


def test_check_index_text_when_tool_pattern_unmatchable(
    tmp_path: Path,
    rule_file: Callable[..., Path],
    validator: Validator,
) -> None:
    """MCP のツールにヒットしえないパターンを、場所と理由つきの違反にする（正常系）。"""
    from rule_inject.features.index import entry_revs
    from rule_inject.features.index.check import check_index_text

    # 準備
    rule = rule_file()
    text = (
        "rules:\n"
        f"  - rule: {rule}\n"
        '    tools: ["mcp__a__*", "Bash"]\n'
        f"  - rule: {rule}\n"
        "    read_by:\n"
        '      - tools: ["Read"]\n'
        "    enabled: false\n"
    )
    # 実行
    result = check_index_text(str(tmp_path / "index.yaml"), text, {}, validator=validator)
    # 検証
    assert [(problem.kind, problem.location, problem.position) for problem in result.problems] == [
        ("violation", "rules[0].tools[1]", 0),
        ("violation", "rules[1].read_by[0].tools[0]", 1),
    ]
    assert [problem.rev for problem in result.problems] == list(entry_revs(text))
    for problem, pattern in zip(result.problems, ("Bash", "Read"), strict=True):
        assert problem.reason.startswith(f"{pattern} ")
        assert "commands" in problem.reason


def test_check_entry_when_tool_pattern_unmatchable(
    tmp_path: Path,
    rule_file: Callable[..., Path],
    validator: Validator,
) -> None:
    """ツール名のパターンの違反をエントリの中の場所で返却する（正常系）。"""
    from rule_inject.features.index.check import check_entry

    # 準備
    entry = {"rule": str(rule_file()), "tools": ["Bash"]}
    # 実行
    problems = check_entry(str(tmp_path / "index.yaml"), entry, {}, validator=validator)
    # 検証
    assert [(problem.kind, problem.location) for problem in problems] == [("violation", "tools[0]")]


@pytest.mark.parametrize(
    "source",
    ["Bash", "Ba*", "mcp_", "re:^Bash$", r"re:\ARead", "re:^mcpx"],
)
def test_matches_no_mcp_tool(source: str) -> None:
    """ヒットしえないパターンは True（正常系）。"""
    from rule_inject.features.index.check import service

    # 実行・検証
    assert service._matches_no_mcp_tool(source) is True  # pyright: ignore[reportPrivateUsage] 非公開の処理を直接確認する単体テストのため


@pytest.mark.parametrize(
    "source",
    [
        "mcp__a__b",
        "mcp__*",
        "m*",
        "*__write_docs",
        "[mB]*",
        "re:__create_",
        "re:^mcp",
        "re:^B?mcp__",
        "re:^(Bash|mcp__x)",
        "re:^Bash|mcp__",
        "re:^.*",
    ],
)
def test_matches_no_mcp_tool_when_matchable(source: str) -> None:
    """ヒットしうるか決められないパターンは False（正常系）。"""
    from rule_inject.features.index.check import service

    # 実行・検証
    assert service._matches_no_mcp_tool(source) is False  # pyright: ignore[reportPrivateUsage] 非公開の処理を直接確認する単体テストのため


@pytest.mark.parametrize(
    ("values", "location"),
    [
        pytest.param("[app, repo/app]", "rules[0].projects.exclude[1]", id="relative_path"),
        pytest.param("[]", "rules[0].projects.exclude", id="empty_list"),
        pytest.param('[""]', "rules[0].projects.exclude[0]", id="empty_text"),
    ],
)
def test_check_index_text_when_projects_violation(
    tmp_path: Path,
    rule_file: Callable[..., Path],
    validator: Validator,
    values: str,
    location: str,
) -> None:
    """どのプロジェクトにも該当しない `projects.exclude` の値を違反にする（正常系）。"""
    from rule_inject.features.index.check import check_index_text

    # 準備
    text = f"rules:\n  - rule: {rule_file()}\n    projects:\n      exclude: {values}\n"
    # 実行
    result = check_index_text(str(tmp_path / "index.yaml"), text, {}, validator=validator)
    # 検証
    assert [(problem.kind, problem.location) for problem in result.problems] == [
        ("violation", location)
    ]
