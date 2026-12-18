"""索引のエントリの書き込み・削除と、ファイルの置き換え。"""

from __future__ import annotations

import difflib
import os
import shutil
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import cast

from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import YAMLError

from rule_inject.features.index import entry_revs
from rule_inject.features.index.edit._yaml import round_trip_yaml, to_yaml_value
from rule_inject.features.index.edit.types import CheckChange, EditResult, IndexLocks
from rule_inject.features.index.types import ENTRY_KEYS
from rule_inject.shared.errors import IndexEditError, describe
from rule_inject.shared.json_types import JsonValue
from rule_inject.shared.ruamel_yaml import (
    YamlFormat,
    dump_yaml,
    guess_indent,
    insert_key,
    item_line,
    key_line,
    load_yaml,
    set_block_style,
)

RULES_KEY = "rules"
COMMENT_MARK = "#"
# 新規作成するエントリにキーを記載する順（ここに無いキーは引き渡された順で後ろに配置する）
ENTRY_KEY_ORDER = ENTRY_KEYS
# 改行
LF = "\n"
CRLF = "\r\n"
# `YAML.indent()` が受け付ける字下げの下限（マップの字下げと、リストの字下げ - 記号の字下げ）
MIN_MAPPING_INDENT = 1
MIN_SEQUENCE_ITEM_WIDTH = 2
# 差分に添える前後の行数
DIFF_CONTEXT_LINES = 3
# 一覧を再取得してから再度呼び出してもらうための案内
RELIST_HINT = "list_rules を再取得してから再度呼び出してください"


def _read_text(index_path: str) -> tuple[str, str]:
    """索引を UTF-8 で改行を変えずに読み、最初の改行が `\\r\\n` ならそれを記録して全て `\\n` にそろえる。内容と記録した改行を返却する。"""
    try:
        text = Path(index_path).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise IndexEditError(path=index_path, reason=describe(exc)) from exc
    first_break = text.find("\n")
    if first_break > 0 and text[first_break - 1] == "\r":
        return text.replace(CRLF, LF), CRLF
    return text, LF


def _index_yaml(index_path: str, text: str) -> YamlFormat:
    """索引の字下げを推定し、それに合わせた round-trip の書式を作る。推定できなければ既定の字下げにする。"""
    try:
        indent, sequence_indent = guess_indent(text)
    except YAMLError as exc:
        raise IndexEditError(
            path=index_path, reason=f"YAML として読めない: {describe(exc)}"
        ) from exc
    # マップとリストの字下げが推定でき、`indent()` が受け付ける範囲のときだけ使用する
    if (
        indent is None
        or sequence_indent is None
        or indent - sequence_indent < MIN_MAPPING_INDENT
        or indent < sequence_indent + MIN_SEQUENCE_ITEM_WIDTH
    ):
        return round_trip_yaml()
    return round_trip_yaml(
        mapping=indent - sequence_indent, sequence=indent, offset=sequence_indent
    )


def _load(yaml: YamlFormat, index_path: str, text: str) -> CommentedMap:
    """索引を round-trip で読む。YAML として読めない・最上位がマップでないときは IndexEditError を送出する。"""
    try:
        data = load_yaml(text, yaml)
    except YAMLError as exc:
        raise IndexEditError(
            path=index_path, reason=f"YAML として読めない: {describe(exc)}"
        ) from exc
    if not isinstance(data, CommentedMap):
        raise IndexEditError(path=index_path, reason="索引の最上位がマップでない")
    return data


def _dump(yaml: YamlFormat, data: CommentedMap) -> str:
    """round-trip で読んだ内容を文字列へ書き出す。"""
    return dump_yaml(data, yaml)


def _entries(index_path: str, data: CommentedMap) -> CommentedSeq:
    """`rules` のエントリのリストを返却する。無いか値が空（None）なら空のリストを返却する（`data` へは入れない）。"""
    rules = cast("Mapping[str, object]", data).get(RULES_KEY)
    if rules is None:
        return CommentedSeq()
    if not isinstance(rules, CommentedSeq):
        raise IndexEditError(path=index_path, reason="rules がリストでない")
    return rules


def _check_target(index_path: str, text: str, rules: CommentedSeq, position: int, rev: str) -> None:
    """位置のエントリがあり、バージョンが合うことを確認する。合わなければ IndexEditError を送出する。"""
    if position >= len(rules):
        raise IndexEditError(
            path=index_path,
            reason=f"位置 {position} のエントリが無い（索引のエントリは {len(rules)} 件）",
        )
    # バージョンは一覧・チェックと同じく、フックの読み取りで読んだエントリから求める
    try:
        current = entry_revs(text)[position]
    except ValueError as exc:
        raise IndexEditError(
            path=index_path,
            reason=(
                f"フックの読み取りが索引を読めず、バージョンを確認できない: {exc}。"
                "索引を手で修正してください"
            ),
        ) from exc
    if rev != current:
        raise IndexEditError(
            path=index_path,
            reason=f"expected_rev {rev} が今のバージョン {current} と違う。{RELIST_HINT}",
        )


def _unified_diff(index_path: str, before: str, after: str) -> str:
    """書き込む前と書き込んだ後の unified diff（前後 3 行、ファイル名は索引のファイル名）を作る。"""
    name = Path(index_path).name
    return "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=name,
            tofile=name,
            n=DIFF_CONTEXT_LINES,
        )
    )


def _replace_file(index_path: str, text: str) -> None:
    """同じフォルダの一時ファイルに書き込み、索引と置き換える。失敗したら一時ファイルを削除して IndexEditError を送出する。"""
    temp_path = ""
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", newline="", dir=Path(index_path).parent, delete=False
        ) as temp:
            temp_path = temp.name
            temp.write(text)
            temp.flush()
            os.fsync(temp.fileno())
        # 索引のパーミッションを一時ファイルへコピーしてから置き換える
        shutil.copymode(index_path, temp_path)
        os.replace(temp_path, index_path)
    except OSError as exc:
        if temp_path:
            Path(temp_path).unlink(missing_ok=True)
        raise IndexEditError(path=index_path, reason=describe(exc)) from exc


def _insert_position(target: CommentedMap, key: str) -> int:
    """既にあるエントリへ無いキーを記載する位置を返却する（`ENTRY_KEY_ORDER` でそのキーより前のキーのうち最後のものの後ろ。並びに無いキーは末尾）。"""
    if key not in ENTRY_KEY_ORDER:
        return len(target)
    earlier = ENTRY_KEY_ORDER[: ENTRY_KEY_ORDER.index(key)]
    keys = list(cast("Mapping[str, object]", target))
    positions = [index for index, existing in enumerate(keys) if existing in earlier]
    # 前に来るキーが 1 つも無ければ、`ENTRY_KEY_ORDER` の後ろのキーより前（先頭）に書き込む
    return positions[-1] + 1 if positions else 0


def _new_entry(entry: Mapping[str, JsonValue]) -> CommentedMap:
    """新規作成するエントリを、キーの並びと値の書式を決めて作る。"""
    mapping = CommentedMap()
    ordered = [key for key in ENTRY_KEY_ORDER if key in entry]
    ordered.extend(key for key in entry if key not in ENTRY_KEY_ORDER)
    for key in ordered:
        mapping[key] = to_yaml_value(key, entry[key])
    return mapping


def _outside_lines(lines: Sequence[str], line_range: tuple[int, int] | None) -> list[str]:
    """対象の範囲（始まりと終わり。終わりを含む）の行を除いた行の並びを返却する。範囲が無ければ全ての行を返却する。"""
    if line_range is None:
        return list(lines)
    begin, end = line_range
    return [*lines[:begin], *lines[end + 1 :]]


def _check_layout(
    index_path: str,
    before_lines: Sequence[str],
    before_range: tuple[int, int] | None,
    after_lines: Sequence[str],
    after_range: tuple[int, int],
) -> None:
    """書き込む前と書き込んだ後で、対象のエントリの外の行が変わらないことを確認する。変われば IndexEditError を送出する。"""
    before_outside = _outside_lines(before_lines, before_range)
    after_outside = _outside_lines(after_lines, after_range)
    if before_outside == after_outside:
        return
    # 最初に違った行を、書き込む前の内容での行の番号（`parse_index` と同じ 1 始まり）にして通知する
    first_diff = next(
        (
            number
            for number, (before, after) in enumerate(
                zip(before_outside, after_outside, strict=False)
            )
            if before != after
        ),
        min(len(before_outside), len(after_outside)),
    )
    skipped = (
        before_range[1] - before_range[0] + 1
        if before_range is not None and first_diff >= before_range[0]
        else 0
    )
    raise IndexEditError(
        path=index_path,
        reason=(
            "索引の書式を保って書き込めない"
            f"（対象のエントリの外の {first_diff + skipped + 1}行目が変わる）。索引を手で修正してください"
        ),
    )


def write_entry(
    index_path: str,
    entry: Mapping[str, JsonValue],
    *,
    position: int | None,
    expected_rev: str | None,
    remove_keys: Sequence[str],
    dry_run: bool,
    locks: IndexLocks,
    check_change: CheckChange,
) -> EditResult:
    """エントリを末尾へ新規作成するか、位置で指したエントリのキーを書き換える。新しい問題が出るときは書き込まない。"""
    # 同じ索引への書き込み・削除は 1 つずつ行う
    with locks.lock_for(index_path):
        before, newline = _read_text(index_path)
        yaml = _index_yaml(index_path, before)
        data = _load(yaml, index_path, before)
        # 書式を保てたかの確認に使用する、書き込む前の内容の行の範囲は、書き換える前に求める
        before_data = _load(round_trip_yaml(), index_path, before)
        before_lines = before.splitlines()
        rules = _entries(index_path, data)
        # `rules` が無いか、値が空（None）か空のフロー形式のリストのときは、ブロックのリストを作る
        rules_created = position is None and (
            cast("Mapping[str, object]", data).get(RULES_KEY) is None or not rules
        )
        if position is None:
            written_position, before_range = _append_entry(
                data, rules, entry, before_data=before_data, rules_created=rules_created
            )
        else:
            _check_target(index_path, before, rules, position, expected_rev or "")
            written_position = position
            _update_entry(cast("CommentedMap", rules[position]), entry, remove_keys)
            before_range = _entry_line_range(before_lines, before_data, position)
        after = _dump(yaml, data)
        # 書式を保てたかを確認する。書き込んだエントリの外の行が変わるときは書き込まない
        after_lines = after.splitlines()
        after_data = _load(round_trip_yaml(), index_path, after)
        after_range = _written_range(
            after_lines,
            after_data,
            written_position,
            appended=position is None,
            rules_created=rules_created,
        )
        _check_layout(index_path, before_lines, before_range, after_lines, after_range)
        # 書き込んだ後の索引がフックの読み取りで読めないときは、バージョンを持たせない（チェックが理由を返却する）
        rev = _entry_rev(after, written_position)
        problems = check_change(index_path, before, after, rev)
        if problems:
            lines = "\n".join(problems)
            raise IndexEditError(
                path=index_path, reason=f"書き込んだ後の索引がチェックに通らない:\n{lines}"
            )
        diff = _unified_diff(index_path, before, after)
        if not dry_run:
            _replace_file(index_path, after.replace(LF, newline))
        return EditResult(
            index=index_path,
            position=written_position,
            rev=rev,
            rule=None,
            written=not dry_run,
            diff=diff,
        )


def _append_entry(
    data: CommentedMap,
    rules: CommentedSeq,
    entry: Mapping[str, JsonValue],
    *,
    before_data: CommentedMap,
    rules_created: bool,
) -> tuple[int, tuple[int, int] | None]:
    """`rules` の末尾に新しいエントリを追加し、書き込んだ位置と書き込む前の内容の対象の範囲を返却する。"""
    before_range: tuple[int, int] | None = None
    if rules_created:
        data[RULES_KEY] = rules
        # 書き込む前の内容に `rules` のキーの行があれば、その行も対象の範囲に含める
        if RULES_KEY in before_data:
            rules_line = key_line(before_data, RULES_KEY)
            before_range = (rules_line, rules_line)
    set_block_style(rules)
    written_position = len(rules)
    cast("list[object]", rules).append(_new_entry(entry))
    return written_position, before_range


def _update_entry(
    target: CommentedMap, entry: Mapping[str, JsonValue], remove_keys: Sequence[str]
) -> None:
    """引き渡されたキーを、あればその場で、無ければ `ENTRY_KEY_ORDER` の並びの位置に書き込み、`remove_keys` のキーを削除する。"""
    for key, value in entry.items():
        if key in target:
            target[key] = to_yaml_value(key, value)
        else:
            insert_key(target, _insert_position(target, key), key, to_yaml_value(key, value))
    for key in remove_keys:
        cast("dict[str, object]", target).pop(key, None)


def _written_range(
    lines: Sequence[str],
    data: CommentedMap,
    position: int,
    *,
    appended: bool,
    rules_created: bool,
) -> tuple[int, int]:
    """書き込んだ後の内容で、書式を保てたかの確認から除く対象の行の範囲を返却する。"""
    start, end = _entry_line_range(lines, data, position)
    if rules_created:
        return key_line(data, RULES_KEY), end
    if appended:
        # 新規作成したエントリは、直前のコメントを含めない（前のエントリの後ろのコメントは、書き込む前から外の行）
        return item_line(cast("CommentedSeq", data[RULES_KEY]), position), end
    return start, end


def _entry_rev(after: str, position: int) -> str | None:
    """書き込んだ後の内容のフックの読み取りでの、書き込んだ位置のエントリのバージョンを返却する（読めなければ None）。"""
    try:
        return entry_revs(after)[position]
    except ValueError:
        return None


def _is_content_line(line: str) -> bool:
    """空行とコメントだけの行でない（内容のある）行か。"""
    stripped = line.strip()
    return bool(stripped) and not stripped.startswith(COMMENT_MARK)


def _last_content_line(lines: Sequence[str], start: int, boundary: int) -> int:
    """`start` から `boundary` の手前までで、空行とコメントだけの行を除いた最後の行の番号を返却する。"""
    for number in range(boundary - 1, start - 1, -1):
        if _is_content_line(lines[number]):
            return number
    return start


def _entry_line_range(lines: Sequence[str], data: CommentedMap, position: int) -> tuple[int, int]:
    """削除するエントリの行の範囲（始まりと終わり。終わりを含む。行の番号は 0 始まり）を返却する。"""
    rules = cast("CommentedSeq", data[RULES_KEY])
    starts = [item_line(rules, number) for number in range(len(rules))]
    keys = list(cast("Mapping[str, object]", data))
    following = keys[keys.index(RULES_KEY) + 1 :]
    # 最後のエントリの終わりの境界は、`rules` の次の最上位のキーの行かファイルの終わり
    after_rules = key_line(data, following[0]) if following else len(lines)

    def last_line(number: int) -> int:
        """エントリ `number` の最後の内容の行を返却する。"""
        boundary = starts[number + 1] if number + 1 < len(starts) else after_rules
        return _last_content_line(lines, starts[number], boundary)

    # 始まりは、1 つ前のエントリの最後の内容の次の行（先頭なら `rules` のキーの次の行）
    begin = key_line(data, RULES_KEY) + 1 if position == 0 else last_line(position - 1) + 1
    return begin, last_line(position)


def delete_entry(
    index_path: str,
    *,
    position: int,
    expected_rev: str,
    dry_run: bool,
    locks: IndexLocks,
) -> EditResult:
    """位置で指したエントリを、そのエントリに付いたコメントとともに削除する。"""
    with locks.lock_for(index_path):
        before, newline = _read_text(index_path)
        data = _load(round_trip_yaml(), index_path, before)
        rules = _entries(index_path, data)
        _check_target(index_path, before, rules, position, expected_rev)
        rule = str(cast("Mapping[str, object]", rules[position])["rule"])
        # 対象のエントリの行だけを除く（前のエントリの行末のコメントと、次のエントリの直前のコメントは残す）
        lines = before.splitlines(keepends=True)
        begin, end = _entry_line_range(lines, data, position)
        after = "".join(lines[:begin] + lines[end + 1 :])
        diff = _unified_diff(index_path, before, after)
        if not dry_run:
            _replace_file(index_path, after.replace(LF, newline))
        return EditResult(
            index=index_path,
            position=position,
            rev=None,
            rule=rule,
            written=not dry_run,
            diff=diff,
        )
