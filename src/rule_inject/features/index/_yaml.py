"""索引の YAML のうち、設定の設計書に挙げたキーと形式だけを標準ライブラリで読む。"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import cast

from rule_inject.features.index.types import (
    ARG_CONDITION_KEYS,
    ENTRY_KEYS,
    LIST_ENTRY_KEYS,
    MCP_TOOL_PREFIX,
    OPERATIONS,
    PROJECTS_KEYS,
    READ_BY_KEYS,
    READ_TOOL_JSON_KEYS,
    READ_TOOL_KEYS,
    Operation,
    RawEntry,
    RawProjects,
    RawReadBy,
    RawReadTool,
)
from rule_inject.shared.yaml_lines import (
    LIST_ITEM_MARK,
    Line,
    parse_scalar,
    read_value,
    split_key,
    tokenize,
    yaml_error,
)

TOP_KEYS = ("default_on", "rules")
ENABLED_KEY = "enabled"
NAME_KEY = "name"
# `enabled` に書き込める値
ENABLED_VALUES = ("true", "false")
ARGS_KEY = "args"
READ_BY_KEY = "read_by"
READ_BY_TOOLS_KEY = "tools"
READ_TOOL_KEY = "read_tool"
READ_TOOL_TOOL_KEY = "tool"
PROJECTS_KEY = "projects"


def _parse_operations(values: list[str], number: int) -> tuple[Operation, ...]:
    """`on` と `default_on` の値を、許す操作の種別だけにして返却する。"""
    for value in values:
        if value not in OPERATIONS:
            raise yaml_error(number, f"操作の種別は {', '.join(OPERATIONS)} のどれかです: {value}")
    return tuple(operation for operation in OPERATIONS if operation in values)


def _read_args(
    lines: list[Line], line: Line, next_position: int, key: str, rest: str, key_indent: int
) -> tuple[dict[str, list[str]], int]:
    """`args`・`exclude_args` の続く行に並ぶ `キー: リスト` のブロックのマップを読み、次に読む行の位置を返却する。"""
    # 同じ行に値がある（フローのマップなど）形式は読まない
    if rest.strip():
        raise yaml_error(
            line.number, f"{key} は続く行に `キー:` とパターンのリストを並べてください"
        )
    if next_position >= len(lines) or lines[next_position].indent <= key_indent:
        raise yaml_error(line.number, f"{key} の値がありません")
    # 続く行の最初のキーの桁に、残りのキーがそろう
    arg_indent = lines[next_position].indent
    args: dict[str, list[str]] = {}
    position = next_position
    while position < len(lines) and lines[position].indent > key_indent:
        arg_line = lines[position]
        if arg_line.indent != arg_indent:
            raise yaml_error(arg_line.number, f"{key} のキーは同じ桁に統一してください")
        arg_key, arg_rest = split_key(arg_line)
        if arg_key in args:
            raise yaml_error(arg_line.number, f"{key} のキーが重複しています: {arg_key}")
        value, position = read_value(lines, arg_line, position + 1, arg_key, arg_rest, arg_indent)
        if not isinstance(value, list):
            raise yaml_error(arg_line.number, f"{key} の {arg_key} はリストで記載してください")
        args[arg_key] = value
    return args, position


def _read_read_by_item(lines: list[Line], position: int) -> tuple[RawReadBy, int]:
    """`read_by` の `- ` で始まる要素 1 つ（`tools` と任意の `args`）を読み、次に読む行の位置を返却する。"""
    first = lines[position]
    after_mark = first.text[len(LIST_ITEM_MARK) :]
    content = after_mark.lstrip(" ")
    # `- ` の後ろのキーの桁に、続くキーがそろう
    key_indent = first.indent + len(LIST_ITEM_MARK) + len(after_mark) - len(content)
    current = Line(number=first.number, indent=key_indent, text=content)
    item: dict[str, object] = {}
    while True:
        key, rest = split_key(current)
        if key not in READ_BY_KEYS:
            raise yaml_error(current.number, f"read_by の要素に許さないキーです: {key}")
        if key in item:
            raise yaml_error(current.number, f"read_by の要素のキーが重複しています: {key}")
        # args はエントリの args と同じブロックのマップ、tools はリスト
        if key == ARGS_KEY:
            item[key], position = _read_args(lines, current, position + 1, key, rest, key_indent)
        else:
            value, position = read_value(lines, current, position + 1, key, rest, key_indent)
            if not isinstance(value, list):
                raise yaml_error(current.number, f"read_by の {key} はリストで記載してください")
            item[key] = value
        # 次の行が同じ桁のキーなら、同じ要素の続き
        if position >= len(lines) or lines[position].indent != key_indent:
            break
        current = lines[position]
    if READ_BY_TOOLS_KEY not in item:
        raise yaml_error(first.number, "read_by の要素に tools がありません")
    return cast("RawReadBy", item), position


def _read_read_by(
    lines: list[Line], line: Line, next_position: int, rest: str, key_indent: int
) -> tuple[list[RawReadBy], int]:
    """`read_by` の続く行に並ぶ `- ` で始まる要素のブロックのリストを読み、次に読む行の位置を返却する。"""
    # 同じ行に値がある（フローのリストなど）形式は読まない
    if rest.strip():
        raise yaml_error(line.number, "read_by は続く行に `- ` で始まるマップを並べてください")
    items: list[RawReadBy] = []
    position = next_position
    while (
        position < len(lines)
        and lines[position].indent >= key_indent
        and lines[position].text.startswith(LIST_ITEM_MARK)
    ):
        item, position = _read_read_by_item(lines, position)
        items.append(item)
    if not items:
        raise yaml_error(line.number, "read_by の値がありません")
    return items, position


def _check_json_object(text: str, key: str, number: int) -> None:
    """`read_tool` の `args`・`optional_args` の文字列が JSON のオブジェクトとして読めるかを確認する。"""
    try:
        value = cast("object", json.loads(text))
    except json.JSONDecodeError as exc:
        raise yaml_error(number, f"read_tool の {key} を JSON として読めません: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise yaml_error(number, f"read_tool の {key} は JSON のオブジェクトで記載してください")


def _read_read_tool(
    lines: list[Line], line: Line, next_position: int, rest: str, key_indent: int
) -> tuple[RawReadTool, int]:
    """`read_tool` の続く行に並ぶ `tool`・`args`・`optional_args` のブロックのマップを読み、次に読む行の位置を返却する。"""
    # 同じ行に値がある（フローのマップなど）形式は読まない
    if rest.strip():
        raise yaml_error(line.number, "read_tool は続く行に `tool:` などのキーを並べてください")
    if next_position >= len(lines) or lines[next_position].indent <= key_indent:
        raise yaml_error(line.number, "read_tool の値がありません")
    # 続く行の最初のキーの桁に、残りのキーがそろう
    item_indent = lines[next_position].indent
    item: dict[str, str] = {}
    position = next_position
    while position < len(lines) and lines[position].indent > key_indent:
        item_line = lines[position]
        if item_line.indent != item_indent:
            raise yaml_error(item_line.number, "read_tool のキーは同じ桁に統一してください")
        item_key, item_rest = split_key(item_line)
        if item_key not in READ_TOOL_KEYS:
            raise yaml_error(item_line.number, f"read_tool に許さないキーです: {item_key}")
        if item_key in item:
            raise yaml_error(item_line.number, f"read_tool のキーが重複しています: {item_key}")
        # 値はどのキーも同じ行の文字列 1 つ
        value = parse_scalar(item_rest, item_line.number)
        # tool は MCP のツールの完全名、args・optional_args は JSON のオブジェクトの文字列
        if item_key == READ_TOOL_TOOL_KEY and not value.startswith(MCP_TOOL_PREFIX):
            raise yaml_error(
                item_line.number, f"read_tool の tool は {MCP_TOOL_PREFIX} で始めてください"
            )
        if item_key in READ_TOOL_JSON_KEYS:
            _check_json_object(value, item_key, item_line.number)
        item[item_key] = value
        position += 1
    if READ_TOOL_TOOL_KEY not in item:
        raise yaml_error(line.number, "read_tool に tool がありません")
    return cast("RawReadTool", item), position


def _read_projects(
    lines: list[Line], line: Line, next_position: int, rest: str, key_indent: int
) -> tuple[RawProjects, int]:
    """`projects` の続く行に並ぶ `exclude` のブロックのマップを読み、次に読む行の位置を返却する。"""
    # 書式は `args` と同じ（キーごとのリストを並べたブロックのマップ）
    projects, position = _read_args(lines, line, next_position, PROJECTS_KEY, rest, key_indent)
    # 許すキーは `exclude` だけのため、知らないキーが無ければ `exclude` を必ず持つ
    unknown = [key for key in projects if key not in PROJECTS_KEYS]
    if unknown:
        raise yaml_error(line.number, f"{PROJECTS_KEY} に許さないキーです: {', '.join(unknown)}")
    return cast("RawProjects", projects), position


# キーごとに決まった形のブロックを持つキーと、その読み取り
BLOCK_READERS: Mapping[str, Callable[[list[Line], Line, int, str, int], tuple[object, int]]] = {
    READ_BY_KEY: _read_read_by,
    READ_TOOL_KEY: _read_read_tool,
    PROJECTS_KEY: _read_projects,
}


def _read_entry(lines: list[Line], position: int) -> tuple[dict[str, object], int]:
    """`- ` で始まるエントリ 1 つを読み、次に読む行の位置を返却する。"""
    first = lines[position]
    after_mark = first.text[len(LIST_ITEM_MARK) :]
    content = after_mark.lstrip(" ")
    # `- ` の後ろのキーの桁に、続くキーがそろう
    key_indent = first.indent + len(LIST_ITEM_MARK) + len(after_mark) - len(content)
    current = Line(number=first.number, indent=key_indent, text=content)
    entry: dict[str, object] = {}
    while True:
        key, rest = split_key(current)
        if key not in ENTRY_KEYS:
            raise yaml_error(current.number, f"許さないキーです: {key}")
        if key in entry:
            raise yaml_error(current.number, f"キーが重複しています: {key}")
        # args・exclude_args はキーごとのパターンのリストを並べたマップ、read_by は要素のリスト、read_tool は文字列のマップ、projects は `exclude` のリストを持つマップ、それ以外は文字列かリスト
        if key in ARG_CONDITION_KEYS:
            entry[key], position = _read_args(lines, current, position + 1, key, rest, key_indent)
        elif key in BLOCK_READERS:
            read_block = BLOCK_READERS[key]
            entry[key], position = read_block(lines, current, position + 1, rest, key_indent)
        else:
            entry[key], position = read_value(lines, current, position + 1, key, rest, key_indent)
        # `enabled` は文字列 `true` / `false` だけを許す（リストや他の値は、キーの行番号で拒む）
        if key == ENABLED_KEY and entry[key] not in ENABLED_VALUES:
            raise yaml_error(
                current.number, f"{key} は {' か '.join(ENABLED_VALUES)} で記載してください"
            )
        # `name` は空でない文字列だけを許す
        if key == NAME_KEY and (not isinstance(entry[key], str) or not entry[key]):
            raise yaml_error(current.number, f"{key} は空でない文字列で記載してください")
        # 次の行が同じ桁のキーなら、同じエントリの続き
        if position >= len(lines) or lines[position].indent != key_indent:
            return entry, position
        current = lines[position]


def _validate_entry(entry: dict[str, object], number: int) -> RawEntry:
    """エントリの `rule` の有無と各キーの値の形式を確認する。"""
    if "rule" not in entry:
        raise yaml_error(number, "エントリに rule がありません")
    if not isinstance(entry["rule"], str):
        raise yaml_error(number, "rule は文字列で記載してください")
    for key in LIST_ENTRY_KEYS:
        if key in entry and not isinstance(entry[key], list):
            raise yaml_error(number, f"{key} はリストで記載してください")
    operations = entry.get("on")
    if isinstance(operations, list):
        _parse_operations([str(item) for item in cast("list[object]", operations)], number)
    return cast("RawEntry", entry)


def parse_index(text: str) -> tuple[tuple[Operation, ...] | None, list[RawEntry]]:
    """索引の YAML から `default_on`（無ければ None）と `rules` の各エントリのキーと値を返却する。"""
    lines = tokenize(text)
    default_on: tuple[Operation, ...] | None = None
    entries: list[RawEntry] = []
    position = 0
    while position < len(lines):
        line = lines[position]
        if line.indent != 0:
            raise yaml_error(line.number, "最上位のキーはインデントなしで記載してください")
        key, rest = split_key(line)
        if key not in TOP_KEYS:
            raise yaml_error(line.number, f"許さないキーです: {key}")
        # default_on: 操作の種別のリスト
        if key == "default_on":
            value, position = read_value(lines, line, position + 1, key, rest, 0)
            if not isinstance(value, list):
                raise yaml_error(line.number, "default_on はリストで記載してください")
            default_on = _parse_operations(value, line.number)
            continue
        # rules: 空のリストか、`- ` で始まるエントリの並び
        if rest.strip() and rest.strip() != "[]":
            raise yaml_error(line.number, "rules はエントリを `- ` で並べてください")
        position += 1
        while position < len(lines) and lines[position].text.startswith(LIST_ITEM_MARK):
            entry_number = lines[position].number
            entry, position = _read_entry(lines, position)
            entries.append(_validate_entry(entry, entry_number))
    return default_on, entries
