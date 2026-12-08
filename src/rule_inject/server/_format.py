"""応答の形式（JSON / Markdown）と長さの切り詰め。"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from typing import cast

from mcp.types import CallToolResult, TextContent
from pydantic import BaseModel

from rule_inject.server.types import ResponseFormat
from rule_inject.shared.json_types import JsonObject, JsonValue

# 応答の text の字数の上限
MAX_RESPONSE_CHARS = 40_000
OUTPUT_KEY = "output"
DIFF_KEY = "diff"
EMPTY_LIST_TEXT = "なし"
# 入れ子の表にする、行の中のリストのキー
NESTED_TABLE_KEYS = (
    "violations",
    "missing_rules",
    "skipped_entries",
    "unmatched_paths",
    "unused_tag_patterns",
    "reads",
)


def _cell(value: JsonValue) -> str:
    """表のセルの文字列にする。リスト・マップは JSON の 1 行にし、表を崩す文字は置き換える。"""
    if value is None:
        return ""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text.replace("|", "\\|").replace("\n", "<br>")


def _table(rows: Sequence[Mapping[str, JsonValue]], skip: Sequence[str] = ()) -> list[str]:
    """マップのリストを、キーを列にした Markdown の表の行にする。"""
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns and key not in skip:
                columns.append(key)
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    lines.extend("| " + " | ".join(_cell(row.get(key)) for key in columns) + " |" for row in rows)
    return lines


def _row_list(items: list[JsonValue]) -> list[JsonObject] | None:
    """マップのリスト（表にする値）なら、そのマップの並びを返却する。そうでなければ None。"""
    rows = [item for item in items if isinstance(item, dict)]
    return rows if items and len(rows) == len(items) else None


def _list_section(name: str, items: list[JsonValue]) -> list[str]:
    """リストの項目を、見出しと表（文字列のリストは箇条書き、空のリストは「なし」）にする。"""
    lines = ["", f"## {name}", ""]
    if not items:
        return [*lines, EMPTY_LIST_TEXT]
    rows = _row_list(items)
    if rows is None:
        return [*lines, *(f"- {_cell(item)}" for item in items)]
    # 行の中のマップのリストは、親の行ごとに別の表にする
    nested = [key for key in NESTED_TABLE_KEYS if any(key in row for row in rows)]
    lines.extend(_table(rows, skip=nested))
    for number, row in enumerate(rows):
        for key in nested:
            if key in row:
                lines.extend(["", f"### {name}[{number}].{key}", ""])
                value = row[key]
                nested_rows = _row_list(value) if isinstance(value, list) else None
                lines.extend(_table(nested_rows) if nested_rows else [EMPTY_LIST_TEXT])
    return lines


def render_markdown(result: BaseModel) -> str:
    """応答のモデルの各項目を Markdown にする。"""
    # mode="json" の直列化は JSON の値だけを返却する
    data = cast("JsonObject", result.model_dump(mode="json"))
    lines = [str(data[OUTPUT_KEY])]
    sections: list[str] = []
    for key, value in data.items():
        if key == OUTPUT_KEY:
            continue
        if isinstance(value, list):
            sections.extend(_list_section(key, value))
        elif key == DIFF_KEY:
            sections.extend(["", "```diff", str(value).rstrip("\n"), "```"])
        else:
            lines.append(f"- {key}: {_cell(value)}")
    return "\n".join([*lines, *sections]) + "\n"


def respond(result: BaseModel, format: ResponseFormat) -> CallToolResult:
    """応答のモデルを、形式に合わせた `CallToolResult` にする。"""
    # json は structuredContent と text に同じ JSON を入れ、markdown は text だけに入れる
    if format == "json":
        data = result.model_dump(mode="json", exclude_none=False)
        text = json.dumps(data, ensure_ascii=False)
        return CallToolResult(
            content=[TextContent(type="text", text=text)], structured_content=data
        )
    return CallToolResult(content=[TextContent(type="text", text=render_markdown(result))])


def _text_length(result: BaseModel, format: ResponseFormat) -> int:
    """応答の text の字数を返却する。"""
    content = respond(result, format).content[0]
    return len(content.text) if isinstance(content, TextContent) else 0


def fit_page(
    build: Callable[[int], BaseModel], count: int, format: ResponseFormat
) -> tuple[BaseModel, int]:
    """応答の text が上限に収まるまで、一覧の末尾から要素を切る。収まる最大の件数の応答と、その件数を返却する。"""
    # 件数を二分探索で減らす（0 件でも超えるときは 0 件の応答を返却する）
    low, high = 0, count
    while low < high:
        middle = (low + high + 1) // 2
        if _text_length(build(middle), format) <= MAX_RESPONSE_CHARS:
            low = middle
        else:
            high = middle - 1
    return build(low), low
