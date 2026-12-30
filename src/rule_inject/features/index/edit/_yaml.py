"""round-trip の設定と、書き込む値の書式。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import SingleQuotedScalarString

from rule_inject.features.index.types import (
    ARG_CONDITION_KEYS,
    LIST_ENTRY_KEYS,
    READ_TOOL_JSON_KEYS,
    READ_TOOL_KEYS,
)
from rule_inject.shared.json_types import JsonValue
from rule_inject.shared.ruamel_yaml import YamlFormat, YamlIndent, set_flow_style

# 1 行のフロー形式のリストを折り返さない行の長さ
YAML_WIDTH = 4096
MAPPING_INDENT = 2
SEQUENCE_INDENT = 4
# `  - rule:` の字下げ
SEQUENCE_OFFSET = 2
ARGS_KEY = "args"
READ_BY_KEY = "read_by"
READ_BY_TOOLS_KEY = "tools"
READ_TOOL_KEY = "read_tool"
PROJECTS_KEY = "projects"


def round_trip_yaml(
    *,
    mapping: int = MAPPING_INDENT,
    sequence: int = SEQUENCE_INDENT,
    offset: int = SEQUENCE_OFFSET,
) -> YamlFormat:
    """フックの読み取りが受け付ける書式で書き込む YAML の書式を作る。"""
    return YamlFormat(
        width=YAML_WIDTH,
        indent=YamlIndent(mapping=mapping, sequence=sequence, offset=offset),
        preserve_quotes=True,
    )


def _flow_list(values: Sequence[JsonValue]) -> CommentedSeq:
    """1 行のフロー形式のリストにする。"""
    seq = CommentedSeq(values)
    set_flow_style(seq)
    return seq


def _arguments(value: Mapping[str, JsonValue]) -> CommentedMap:
    """引数の条件とプロジェクトの条件を、キーごとのリストを 1 行のフロー形式にしたブロックのマップにする。"""
    mapping = CommentedMap()
    for key, patterns in value.items():
        mapping[key] = _flow_list(patterns) if isinstance(patterns, list) else patterns
    return mapping


def _read_by_item(value: JsonValue) -> object:
    """`read_by` の要素のマップに、`tools` と `args` の書式を照合する。"""
    if not isinstance(value, dict):
        return value
    item = CommentedMap()
    for key, inner in value.items():
        if key == READ_BY_TOOLS_KEY and isinstance(inner, list):
            item[key] = _flow_list(inner)
        elif key == ARGS_KEY and isinstance(inner, dict):
            item[key] = _arguments(inner)
        else:
            item[key] = inner
    return item


def _read_tool(value: Mapping[str, JsonValue]) -> CommentedMap:
    """`read_tool` のマップを `tool`・`args`・`optional_args` の順にし、JSON の文字列を単一引用符で記載する。"""
    mapping = CommentedMap()
    ordered = [key for key in READ_TOOL_KEYS if key in value]
    ordered.extend(key for key in value if key not in READ_TOOL_KEYS)
    for key in ordered:
        inner = value[key]
        # JSON は二重引用符を含むため、単一引用符で囲んだ 1 行の文字列にする
        is_json_text = key in READ_TOOL_JSON_KEYS and isinstance(inner, str)
        mapping[key] = SingleQuotedScalarString(inner) if is_json_text else inner
    return mapping


def to_yaml_value(key: str, value: JsonValue) -> object:
    """ツールの引数の `entry` の値を、キーごとの書式を指定した round-trip の値にする。型の合わない値はそのまま返却する。"""
    # 文字列のリストは 1 行のフロー形式、`args`・`exclude_args`・`projects` はブロックのマップ、`read_by` はブロックのリスト、`read_tool` はブロックのマップ
    if key in LIST_ENTRY_KEYS and isinstance(value, list):
        return _flow_list(value)
    if key in (*ARG_CONDITION_KEYS, PROJECTS_KEY) and isinstance(value, dict):
        return _arguments(value)
    if key == READ_BY_KEY and isinstance(value, list):
        return CommentedSeq(_read_by_item(item) for item in value)
    if key == READ_TOOL_KEY and isinstance(value, dict):
        return _read_tool(value)
    return value
