"""索引の読み込みと、パス・ツール名・Bash のコマンドの照合。"""

from __future__ import annotations

import dataclasses
import fnmatch
import hashlib
import json
import os
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from pathlib import Path
from typing import cast

from rule_inject.features.index._yaml import ENABLED_KEY, parse_index
from rule_inject.features.index.types import (
    DEFAULT_ON,
    OPERATIONS,
    ArgCondition,
    EntryOutcome,
    IndexContent,
    IndexEntry,
    IndexLoadResult,
    MatchedRule,
    MatchPattern,
    Operation,
    RawEntry,
    RawReadTool,
    ReadByCondition,
    ReadTool,
)
from rule_inject.shared.errors import IndexReadError, describe
from rule_inject.shared.json_types import JsonValue
from rule_inject.shared.paths import resolve_location
from rule_inject.shared.settings import PROJECT_DIR_ENV, matches_project
from rule_inject.shared.variables import expand_variables

NAME_SEPARATOR = "、"
# 先頭がこの文字列のパターンは、残りを正規表現として読む
REGEX_PREFIX = "re:"
# 引数のキーをオブジェクトの子へたどる区切り
ARG_KEY_SEPARATOR = "."
# 条件の木で中へたどる束のキー。`not` はたどらない
TREE_GROUP_KEYS = ("and", "or")
# 条件の木の条件のうち、`values` を照合する値にしない `op`（その値の文書を読まない検索のため）
NEGATED_OPS = frozenset({"ne", "not_contains", "not_exists"})
# Read で読めないため読み飛ばす `rule` の頭
URL_SCHEMES = ("http://", "https://")
# エントリを照合に使用しない `enabled` の値
DISABLED_VALUE = "false"
# エントリのバージョンに使用する SHA-256 の 16 進の先頭の字数
REV_LENGTH = 12


def _compile_pattern(source: str) -> MatchPattern:
    """索引に書き込まれたパターンを `MatchPattern` にする。`re:` で始まれば残りを正規表現にコンパイルする。"""
    if source.startswith(REGEX_PREFIX):
        return MatchPattern(source=source, regex=re.compile(source[len(REGEX_PREFIX) :]))
    return MatchPattern(source=source, regex=None)


def _compile_patterns(sources: Sequence[str]) -> tuple[MatchPattern, ...]:
    """パターンの並びを `MatchPattern` の並びにする。読めない正規表現は、記載されたパターンと理由を持つ IndexReadError にする。"""
    patterns: list[MatchPattern] = []
    for source in sources:
        try:
            patterns.append(_compile_pattern(source))
        except re.error as exc:
            raise IndexReadError(
                path="", reason=f"パターン {source} の正規表現を読めない: {exc}"
            ) from exc
    return tuple(patterns)


def _compile_arg_conditions(raw_args: Mapping[str, Sequence[str]]) -> tuple[ArgCondition, ...]:
    """キーごとのパターンのリストを `ArgCondition` の並びにする。"""
    return tuple(
        ArgCondition(key=key, patterns=_compile_patterns(sources))
        for key, sources in raw_args.items()
    )


def _build_read_tool(raw: RawReadTool | None) -> ReadTool | None:
    """読み取った `read_tool`（JSON の文字列のまま）を、引数を読んだ ReadTool にする。"""
    if raw is None:
        return None
    # `parse_index` が JSON のオブジェクトとして読めることを確認済み
    return ReadTool(
        tool=raw["tool"],
        args=cast("dict[str, JsonValue]", json.loads(raw.get("args", "{}"))),
        optional_args=cast("dict[str, JsonValue]", json.loads(raw.get("optional_args", "{}"))),
    )


def _build_entry(raw: RawEntry, location: str, fallback_on: frozenset[Operation]) -> IndexEntry:
    """読み取ったエントリのキーと値から、パターンをコンパイルした IndexEntry を作る。"""
    return IndexEntry(
        location=location,
        paths=_compile_patterns(raw.get("paths", ())),
        exclude=_compile_patterns(raw.get("exclude", ())),
        tools=_compile_patterns(raw.get("tools", ())),
        args=_compile_arg_conditions(raw.get("args", {})),
        exclude_args=_compile_arg_conditions(raw.get("exclude_args", {})),
        on=(
            frozenset(operation for operation in OPERATIONS if operation in raw["on"])
            if "on" in raw
            else fallback_on
        ),
        read_by=tuple(
            ReadByCondition(
                tools=_compile_patterns(item["tools"]),
                args=_compile_arg_conditions(item.get("args", {})),
            )
            for item in raw.get("read_by", ())
        ),
        read_tool=_build_read_tool(raw.get("read_tool")),
        commands=_compile_patterns(raw.get("commands", ())),
    )


def entry_rev(raw: Mapping[str, object]) -> str:
    """エントリのキーと値から、書式によらないバージョンを求める。"""
    # キーの順に並べた JSON の SHA-256 の先頭を使用する（コメント・引用符・字下げは入らない）
    canonical = json.dumps(raw, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:REV_LENGTH]


def entry_revs(text: str) -> tuple[str, ...]:
    """索引の内容から、エントリごとのバージョンを位置の順に返却する。読めなければ ValueError を送出する。"""
    return tuple(entry_rev(raw) for raw in parse_index(text)[1])


def _outcome(
    position: int,
    raw: RawEntry,
    *,
    index_dir: Path,
    env: Mapping[str, str],
    fallback_on: frozenset[Operation],
) -> EntryOutcome:
    """エントリ 1 つを、無効・読み飛ばし・有効のどれかにして返却する。"""
    rev = entry_rev(raw)
    # 無効のエントリは照合に使用しないため、展開・解決・コンパイルの前に除外して理由も残さない
    if raw.get(ENABLED_KEY) == DISABLED_VALUE:
        return EntryOutcome(
            position=position, raw=raw, rev=rev, status="disabled", entry=None, reason=None
        )

    def skipped(reason: str) -> EntryOutcome:
        """読み飛ばしたエントリの結果を、理由つきで作る。"""
        return EntryOutcome(
            position=position, raw=raw, rev=rev, status="skipped", entry=None, reason=reason
        )

    # `rule` の変数参照を展開する。展開できない名前が残ったエントリは読み飛ばして理由を残す
    written_rule = str(raw["rule"])
    expansion = expand_variables(written_rule, env)
    if expansion.unresolved:
        names = NAME_SEPARATOR.join(expansion.unresolved)
        return skipped(f"rule {written_rule} の変数参照を展開できない: {names}")
    # URL の `rule` は Read で読めないため、読み飛ばして理由を残す
    if expansion.text.startswith(URL_SCHEMES):
        return skipped(f"rule {expansion.text} は URL のため Read で読めない")
    # 展開した `rule` を索引のフォルダから解き、`on` が無ければ索引の既定で埋める。
    # 読めない正規表現を持つエントリは読み飛ばして理由を残す
    try:
        entry = _build_entry(raw, resolve_location(expansion.text, index_dir), fallback_on)
    except IndexReadError as exc:
        return skipped(exc.reason)
    return EntryOutcome(
        position=position, raw=raw, rev=rev, status="effective", entry=entry, reason=None
    )


def read_index_text(index_path: str, text: str, env: Mapping[str, str]) -> IndexContent:
    """索引の内容を読み、エントリごとの位置・バージョン・照合に使用するかを返却する。読めなければ IndexReadError を送出する。"""
    try:
        default_on, raw_entries = parse_index(text)
    except ValueError as exc:
        raise IndexReadError(path=index_path, reason=describe(exc)) from exc
    fallback_on = frozenset(default_on or DEFAULT_ON)
    index_dir = Path(index_path).parent
    outcomes = tuple(
        _outcome(position, raw, index_dir=index_dir, env=env, fallback_on=fallback_on)
        for position, raw in enumerate(raw_entries)
    )
    return IndexContent(path=index_path, outcomes=outcomes)


def read_index(index_path: str, env: Mapping[str, str]) -> IndexContent:
    """索引 1 つを読み、エントリごとの位置・バージョン・照合に使用するかを返却する。読めなければ IndexReadError を送出する。"""
    try:
        text = Path(index_path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise IndexReadError(path=index_path, reason=describe(exc)) from exc
    return read_index_text(index_path, text, env)


def _exclude_outcome(outcome: EntryOutcome, project_dir: str) -> EntryOutcome:
    """エントリ 1 つを、`projects.exclude` のどれかが起動したプロジェクトに該当すれば `excluded` にする。"""
    projects = outcome.raw.get("projects")
    # 無効のエントリは無効のまま、該当する値の無いエントリは読み取った結果のままにする
    if (
        outcome.status == "disabled"
        or projects is None
        or not any(matches_project(value, project_dir) for value in projects["exclude"])
    ):
        return outcome
    # 読み飛ばしたエントリも除外し、理由を残さない
    return dataclasses.replace(outcome, status="excluded", entry=None, reason=None)


def exclude_project(content: IndexContent, project_dir: str | None) -> IndexContent:
    """起動したプロジェクトが `projects.exclude` に該当するエントリを、無効のエントリを除いて `excluded` にした読み取り結果を返却する。

    索引の読み取りの引数にすると、除外の適用前と適用後の両方を使用する索引のチェックが、同じ索引を 2 回読み取る必要があるため、読み取りと分ける。
    """
    # 起動したプロジェクトの直下が分からなければ除外しない
    if project_dir is None:
        return content
    return dataclasses.replace(
        content,
        outcomes=tuple(_exclude_outcome(outcome, project_dir) for outcome in content.outcomes),
    )


def load_indexes(index_paths: Sequence[str], env: Mapping[str, str]) -> IndexLoadResult:
    """設定が決めた索引を引き渡された順に読み、読めたエントリと読めなかった索引・読み飛ばしたエントリを返却する。"""
    entries: list[IndexEntry] = []
    failures: list[IndexReadError] = []
    # 空の値は、起動したプロジェクトの直下が分からないものとして扱う
    project_dir = env.get(PROJECT_DIR_ENV) or None
    for index_path in index_paths:
        # 読めない索引は集めて、次の索引へ進む
        try:
            content = exclude_project(read_index(index_path, env), project_dir)
        except IndexReadError as exc:
            failures.append(exc)
            continue
        # 有効なエントリは照合に使用し、読み飛ばしたエントリは理由を残す（無効のエントリと除外したエントリはどちらにも入れない）
        for outcome in content.outcomes:
            if outcome.status == "effective" and outcome.entry is not None:
                entries.append(outcome.entry)
            elif outcome.status == "skipped":
                failures.append(IndexReadError(path=content.path, reason=outcome.reason or ""))
    return IndexLoadResult(entries=tuple(entries), failures=tuple(failures))


def _translate_alternatives(pattern: str, start: int) -> tuple[str, int] | None:
    """`{a,b}` の候補を正規表現の選択に読み替え、`}` の次の位置とともに返却する。閉じていなければ None。"""
    end = pattern.find("}", start)
    if end == -1:
        return None
    alternatives = [_translate(item) for item in pattern[start + 1 : end].split(",")]
    return "(?:" + "|".join(alternatives) + ")", end + 1


def _translate(pattern: str) -> str:
    """glob を正規表現に読み替える（`**/` は 0 個以上のフォルダ、`*` は `/` を含まない文字列）。"""
    result: list[str] = []
    position = 0
    while position < len(pattern):
        # `**/` は 0 個以上のフォルダ、それ以外の `**` は `/` も含む任意の文字列
        if pattern.startswith("**/", position):
            result.append("(?:.*/)?")
            position += 3
        elif pattern.startswith("**", position):
            result.append(".*")
            position += 2
        elif pattern[position] == "*":
            result.append("[^/]*")
            position += 1
        elif pattern[position] == "?":
            result.append("[^/]")
            position += 1
        elif pattern[position] == "{" and (
            alternatives := _translate_alternatives(pattern, position)
        ):
            regex, position = alternatives
            result.append(regex)
        else:
            result.append(re.escape(pattern[position]))
            position += 1
    return "".join(result)


def _glob_match(pattern: str, path: str) -> bool:
    """`**` をフォルダをまたぐ一致として扱い、絶対パスに glob を照合する。"""
    return re.fullmatch(_translate(pattern), path) is not None


def merge_matched(rules: Sequence[MatchedRule]) -> list[MatchedRule]:
    """照合の結果をルールの場所ごとに 1 件へまとめる（どれかが止めるなら止め、参照するツールは重なりを落としてつなぐ）。"""
    merged: dict[str, MatchedRule] = {}
    for rule in rules:
        current = merged.get(rule.location)
        # 初めて出た場所はそのまま配置する
        if current is None:
            merged[rule.location] = MatchedRule(
                location=rule.location,
                blocking=rule.blocking,
                read_tools=_unique_read_tools(rule.read_tools),
            )
            continue
        # 既に出た場所は、止めるかを OR で合わせ、参照するツールを後ろにつなぐ
        merged[rule.location] = MatchedRule(
            location=rule.location,
            blocking=current.blocking or rule.blocking,
            read_tools=_unique_read_tools((*current.read_tools, *rule.read_tools)),
        )
    return list(merged.values())


def _unique_read_tools(read_tools: Sequence[ReadTool]) -> tuple[ReadTool, ...]:
    """参照するツールを、同じ値（`tool`・`args`・`optional_args` が等しい）の 2 つ目以降を落として返却する。"""
    unique: list[ReadTool] = []
    for read_tool in read_tools:
        if read_tool not in unique:
            unique.append(read_tool)
    return tuple(unique)


def _merge(entries: Sequence[IndexEntry], operation: Operation) -> list[MatchedRule]:
    """エントリを照合の結果にし、同じルールの場所を 1 件にまとめる。"""
    return merge_matched(
        [
            MatchedRule(
                location=entry.location,
                blocking=operation in entry.on,
                read_tools=(entry.read_tool,) if entry.read_tool is not None else (),
            )
            for entry in entries
        ]
    )


def _fnmatch_glob(pattern: str, value: str) -> bool:
    """ツール名と引数の値に glob を照合する（`fnmatch` の引数の順をパターン・値にそろえる）。"""
    return fnmatch.fnmatchcase(value, pattern)


def _match_pattern(
    pattern: MatchPattern, value: str, *, glob_match: Callable[[str, str], bool]
) -> bool:
    """値にパターンを照合する。正規表現は部分一致、glob は引き渡された照合で照合する。"""
    if pattern.regex is not None:
        return pattern.regex.search(value) is not None
    return glob_match(pattern.source, value)


def _expand_arrays(nodes: Sequence[JsonValue]) -> list[JsonValue]:
    """配列は要素に開き、それ以外の値はそのまま並べる（配列の中の配列は開かない）。"""
    expanded: list[JsonValue] = []
    for node in nodes:
        if isinstance(node, list):
            expanded.extend(node)
        else:
            expanded.append(node)
    return expanded


def _tree_values(node: JsonValue, field: str) -> list[JsonValue]:
    """条件の木を `and`・`or` の入れ子までたどり、`field` が一致する条件の `values` をつないで返却する。木として読めなければ空。"""
    if not isinstance(node, dict):
        return []
    values: list[JsonValue] = []
    # 束は、中の条件を深さを問わずたどる（`not` の中はたどらない）
    for group_key in TREE_GROUP_KEYS:
        children = node.get(group_key)
        if isinstance(children, list):
            for child in children:
                values.extend(_tree_values(child, field))
    # 条件は、`field` が一致し、否定の `op` でないときだけ `values` を取る
    if node.get("field") == field and node.get("op") not in NEGATED_OPS and "values" in node:
        condition_values = node["values"]
        if isinstance(condition_values, list):
            values.extend(condition_values)
        else:
            values.append(condition_values)
    return values


def _argument_values(
    tool_input: Mapping[str, JsonValue], path: str, field: str | None = None
) -> list[str]:
    """ドット区切りの道筋が指す引数の値を、`field` があれば条件の木として読んだ値を、照合する文字列の並びにする。道筋が無ければ空。"""
    nodes: list[JsonValue] = [dict(tool_input)]
    # 先頭から順にたどる。途中の配列は要素ごとにたどり、オブジェクトでない値と無いキーは捨てる
    for part in path.split(ARG_KEY_SEPARATOR):
        nodes = [
            node[part] for node in _expand_arrays(nodes) if isinstance(node, dict) and part in node
        ]
    # `field` があれば、たどり着いた値（配列は要素ごと）を条件の木の値に置き換える
    if field is not None:
        nodes = [value for node in _expand_arrays(nodes) for value in _tree_values(node, field)]
    values: list[str] = []
    for node in _expand_arrays(nodes):
        # 文字列はそのまま、文字列以外のスカラーは JSON の表記にし、オブジェクトと配列は捨てる
        if isinstance(node, str):
            values.append(node)
        elif not isinstance(node, dict | list):
            values.append(json.dumps(node))
    return values


def _group_exclusion_values(
    group_key: str, children: JsonValue, field: str
) -> list[JsonValue] | None:
    """条件の木の束 1 つ（`and`・`or`）が検索する文書の `field` の値を返却する。`field` で絞らない束は None。"""
    # 配列でない束は木として読めない
    if not isinstance(children, list):
        return None
    child_values = [_tree_exclusion_values(child, field) for child in children]
    constrained = [values for values in child_values if values is not None]
    # `or` は絞らない枝が 1 つでもあれば、その枝の文書も検索するため絞らない。`and` は絞る子が 1 つも無ければ絞らない
    if (group_key == "or" and len(constrained) < len(child_values)) or (
        group_key == "and" and not constrained
    ):
        return None
    return [value for values in constrained for value in values]


def _tree_exclusion_values(node: JsonValue, field: str) -> list[JsonValue] | None:
    """条件の木が検索する文書の `field` の値を返却する。`field` で絞らない木は None。"""
    if not isinstance(node, dict):
        return None
    # ノードのキーごとの結果（None はそのキーが `field` で絞らない）
    parts: list[list[JsonValue] | None] = []
    # 条件は、`field` が一致し、否定の `op` でなく、`values` を持つときだけ値を取る
    if "field" in node:
        if node["field"] == field and node.get("op") not in NEGATED_OPS and "values" in node:
            condition_values = node["values"]
            parts.append(
                condition_values if isinstance(condition_values, list) else [condition_values]
            )
        else:
            parts.append(None)
    parts.extend(
        _group_exclusion_values(group_key, node[group_key], field)
        for group_key in TREE_GROUP_KEYS
        if group_key in node
    )
    # `not` の中の値は検索しない文書の値のため取らない
    if "not" in node:
        parts.append(None)
    # キーごとの結果は `and` と同じく、絞るものの値をつなぐ
    constrained_parts = [values for values in parts if values is not None]
    if not constrained_parts:
        return None
    return [value for values in constrained_parts for value in values]


def _exclusion_values(
    tool_input: Mapping[str, JsonValue], path: str, field: str | None
) -> list[str] | None:
    """引数から除外の照合に使用する値を取り出す。たどれない値が 1 つでもあれば None。"""
    nodes: list[JsonValue] = [dict(tool_input)]
    # 先頭から順にたどる。途中の配列は要素ごとにたどり、キーの無い値・オブジェクトでない値があれば判定しない
    for part in path.split(ARG_KEY_SEPARATOR):
        traced: list[JsonValue] = []
        for node in _expand_arrays(nodes):
            if not isinstance(node, dict) or part not in node:
                return None
            traced.append(node[part])
        nodes = traced
    # `field` があれば、たどり着いた値（配列は要素ごと）を条件の木の値に置き換える。絞らない木があれば判定しない
    if field is not None:
        tree_values: list[JsonValue] = []
        for node in _expand_arrays(nodes):
            found = _tree_exclusion_values(node, field)
            if found is None:
                return None
            tree_values.extend(found)
        nodes = tree_values
    values: list[str] = []
    for node in _expand_arrays(nodes):
        # オブジェクトと配列の中の配列は照合できないため判定しない
        if isinstance(node, dict | list):
            return None
        # 文字列はそのまま、文字列以外のスカラーは JSON の表記にする
        values.append(node if isinstance(node, str) else json.dumps(node))
    return values


def _excluded_by_args(
    conditions: Sequence[ArgCondition], tool_input: Mapping[str, JsonValue]
) -> bool:
    """引数が除外の条件のどれか 1 つに該当するか。該当は、値が 1 つ以上あり、全ての値がパターンのどれかに該当すること。"""
    for condition in conditions:
        values = _exclusion_values(tool_input, condition.path, condition.field)
        # たどれない値があるか値が無いキーでは除外しない
        if not values:
            continue
        if all(
            any(match_arg_pattern(pattern, value) for pattern in condition.patterns)
            for value in values
        ):
            return True
    return False


def match_arg_pattern(pattern: MatchPattern, value: str) -> bool:
    """引数の値 1 つにパターンを照合する（正規表現は部分一致、glob は `fnmatch.fnmatchcase`）。"""
    return _match_pattern(pattern, value, glob_match=_fnmatch_glob)


def _match_args(conditions: Sequence[ArgCondition], tool_input: Mapping[str, JsonValue]) -> bool:
    """全てのキーについて、値のどれかがパターンのどれかに該当するか。値が 1 つも無いキーは該当しない。"""
    return all(
        any(
            match_arg_pattern(pattern, value)
            for value in _argument_values(tool_input, condition.path, condition.field)
            for pattern in condition.patterns
        )
        for condition in conditions
    )


def entry_matches_path(entry: IndexEntry, path: str) -> bool:
    """エントリ 1 件が対象の絶対パスに該当するかを返却する。`paths` のどれかに該当し、`exclude` のどれにも該当しなければ該当する。"""
    return any(
        _match_pattern(pattern, path, glob_match=_glob_match) for pattern in entry.paths
    ) and not any(
        _match_pattern(pattern, path, glob_match=_glob_match) for pattern in entry.exclude
    )


def match_path(entries: Sequence[IndexEntry], path: str, operation: Operation) -> list[MatchedRule]:
    """対象のパスに該当するエントリをルールごとに 1 件へまとめる。"""
    matched = [entry for entry in entries if entry_matches_path(entry, path)]
    return _merge(matched, operation)


def match_tool(
    entries: Sequence[IndexEntry], tool_name: str, tool_input: Mapping[str, JsonValue]
) -> list[MatchedRule]:
    """MCP のツール名と引数に該当するエントリをルールごとに 1 件へまとめる。"""
    matched = [
        entry
        for entry in entries
        if any(
            _match_pattern(pattern, tool_name, glob_match=_fnmatch_glob) for pattern in entry.tools
        )
        and _match_args(entry.args, tool_input)
        and not _excluded_by_args(entry.exclude_args, tool_input)
    ]
    return _merge(matched, "mcp")


def match_command(entries: Sequence[IndexEntry], texts: Sequence[str]) -> list[MatchedRule]:
    """コマンドの文字列のどれかが `commands` に該当するエントリをルールごとに 1 件へまとめる。"""
    matched = [
        entry
        for entry in entries
        if any(match_arg_pattern(pattern, text) for pattern in entry.commands for text in texts)
    ]
    return _merge(matched, "command")


def exempt_rule_reads(
    matched: Sequence[MatchedRule], targets: Sequence[str], rules: Collection[str]
) -> list[MatchedRule]:
    """読む対象と同じ場所のルールを除き、対象が全てルールのファイルなら残りを止めない案内にする。"""
    # シンボリックリンクを解いた場所で比べる
    real_targets = {os.path.realpath(target) for target in targets}
    real_locations = {os.path.realpath(location) for location in rules}
    # 読む対象と同じ場所のルールは案内しない（読んだ後に既読の記録が既読にする）
    remaining = [rule for rule in matched if os.path.realpath(rule.location) not in real_targets]
    # 対象が全てルールのファイルのとき: ほかにヒットしたルールは止めずに案内する（互いのファイルにヒットするルールも読める）
    if real_targets <= real_locations:
        return [dataclasses.replace(rule, blocking=False) for rule in remaining]
    # ルールでないファイルも読むとき: 自身を除いた残りを照合した結果のまま返却する
    return remaining


def match_bash(
    entries: Sequence[IndexEntry],
    *,
    read_paths: Sequence[str],
    texts: Sequence[str],
    reads_only: bool,
    rules: Collection[str],
) -> list[MatchedRule]:
    """Bash の呼び出しを、読むパスとコマンドの両方で照合し、ルールごとに 1 件へまとめる。"""
    path_matches = [rule for path in read_paths for rule in match_path(entries, path, "read")]
    command_matches = match_command(entries, texts)
    if read_paths:
        # 読む操作は、ルールのファイル自身を読むことをそのルールの未読で止めない
        path_matches = exempt_rule_reads(path_matches, read_paths, rules)
        # 読むだけのコマンドは、コマンドで該当したルールも同じ扱いにする
        if reads_only:
            command_matches = exempt_rule_reads(command_matches, read_paths, rules)
    return merge_matched([*path_matches, *command_matches])


def match_read_by(
    entries: Sequence[IndexEntry], tool_name: str, tool_input: Mapping[str, JsonValue]
) -> list[str]:
    """MCP のツールの呼び出しが `read_by` に該当するエントリのルールの場所を、索引の順に重なりを落として返却する。"""
    # 案内用の tools・args は確認せず、read_by の要素のどれか 1 つに該当するエントリだけを選ぶ
    locations = [
        entry.location
        for entry in entries
        if any(
            any(
                _match_pattern(pattern, tool_name, glob_match=_fnmatch_glob)
                for pattern in condition.tools
            )
            and _match_args(condition.args, tool_input)
            for condition in entry.read_by
        )
    ]
    return list(dict.fromkeys(locations))


def _json_matches(written: JsonValue, actual: JsonValue) -> bool:
    """呼び出しの JSON の値が `read_tool.args` の値に該当するかを返却する（真偽値と数値を区別し、オブジェクトはキーの順を問わず、配列は要素を全て含むかで比べる）。"""
    # 真偽値は真偽値とだけ比べる（Python では True == 1 のため型で分ける）
    if isinstance(written, bool) or isinstance(actual, bool):
        return type(written) is type(actual) and written == actual
    # オブジェクトは同じキーの集合を持ち、キーごとに該当するとき
    if isinstance(written, dict):
        return (
            isinstance(actual, dict)
            and written.keys() == actual.keys()
            and all(_json_matches(value, actual[key]) for key, value in written.items())
        )
    # 配列は written の要素が全て actual のどれかの要素に該当するとき（順と余分な要素は問わない）
    if isinstance(written, list):
        return isinstance(actual, list) and all(
            any(_json_matches(element, candidate) for candidate in actual) for element in written
        )
    # 数値は数値と、文字列・null は同じ型とだけ比べる
    if isinstance(written, int | float):
        return isinstance(actual, int | float) and written == actual
    return type(written) is type(actual) and written == actual


def _read_tool_matches(
    read_tool: ReadTool, tool_name: str, tool_input: Mapping[str, JsonValue]
) -> bool:
    """呼び出しが `read_tool` に一致するか（`args` の全てのキーが最上位にあり値が該当する。`optional_args` は確認しない）。"""
    return read_tool.tool == tool_name and all(
        key in tool_input and _json_matches(value, tool_input[key])
        for key, value in read_tool.args.items()
    )


def match_read_tool(
    entries: Sequence[IndexEntry], tool_name: str, tool_input: Mapping[str, JsonValue]
) -> list[str]:
    """MCP のツールの呼び出しが `read_tool` に一致するエントリのルールの場所を、索引の順に重なりを落として返却する。"""
    # 案内用の tools・args と read_by は確認せず、read_tool に一致するエントリだけを選ぶ
    locations = [
        entry.location
        for entry in entries
        if entry.read_tool is not None
        and _read_tool_matches(entry.read_tool, tool_name, tool_input)
    ]
    return list(dict.fromkeys(locations))


def rule_locations(entries: Sequence[IndexEntry]) -> frozenset[str]:
    """索引に載ったルールの場所の集合を返却する。"""
    return frozenset(entry.location for entry in entries)
