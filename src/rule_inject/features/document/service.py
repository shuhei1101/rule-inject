"""MCP のツールの結果から、文書の場所と範囲を取り出す。"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import cast

from rule_inject.features.document.types import ResultDocument
from rule_inject.shared.json_types import JsonValue

# `<document>` の開きタグ（属性の部分を取る）か閉じタグ
TAG_PATTERN = re.compile(r"<document\b([^>]*)>|</document>")
# 開きタグの属性の名前と、二重引用符で囲んだ値
ATTRIBUTE_PATTERN = re.compile(r'([A-Za-z_][A-Za-z0-9_-]*)="([^"]*)"')
# 同じ会話で本文を返却済みの文書が、本文の代わりに持つ 1 行
RETURNED_MARK = "（この会話で返却済み）"
# 文書の中身のうち、メタデータの行の頭
METADATA_PREFIX = "- "


@dataclass(frozen=True, slots=True)
class _TagPair:
    """組になった `<document>` の開きタグと閉じタグ。"""

    start: int
    end: int
    attributes: dict[str, str]
    content: str


def _outer_pairs(text: str) -> list[_TagPair]:
    """文字列の閉じた `<document>` のうち、別の組の内側に無いものを開きタグの順に返却する。"""
    # 開きタグを追加し、閉じタグで直近の開きタグと組にする
    opened: list[re.Match[str]] = []
    pairs: list[_TagPair] = []
    for tag in TAG_PATTERN.finditer(text):
        if tag.group(0).startswith("</"):
            # 組む開きタグが無い閉じタグは読み飛ばす
            if opened:
                opening = opened.pop()
                pairs.append(
                    _TagPair(
                        start=opening.start(),
                        end=tag.end(),
                        attributes=dict(ATTRIBUTE_PATTERN.findall(opening.group(1))),
                        content=text[opening.end() : tag.start()],
                    )
                )
        else:
            opened.append(tag)
    outer: list[_TagPair] = []
    outer_end = 0
    # 開きタグの順に並べ、前の組の内側に入るもの（入れ子の内側）を除く
    for pair in sorted(pairs, key=lambda item: item.start):
        if pair.start < outer_end:
            continue
        outer_end = pair.end
        outer.append(pair)
    return outer


def _is_returned(content: str) -> bool:
    """文書の中身が、メタデータの行と空白の行を除くと返却済みのマーカーの 1 行だけかを返却する。"""
    lines = [
        line.strip()
        for line in content.splitlines()
        if line.strip() and not line.startswith(METADATA_PREFIX)
    ]
    return lines == [RETURNED_MARK]


def _documents_in_text(text: str) -> list[ResultDocument]:
    """文字列から、`path` と `scope` を両方持ち、返却済みでない閉じた `<document>` を見つけた順に返却する（入れ子の内側は数えない）。"""
    return [
        ResultDocument(path=pair.attributes["path"], scope=pair.attributes["scope"])
        for pair in _outer_pairs(text)
        if "path" in pair.attributes
        and "scope" in pair.attributes
        and not _is_returned(pair.content)
    ]


def _walk(value: object) -> Iterator[Mapping[object, object] | str]:
    """値を深さ優先でたどり、オブジェクトと、JSON として中をたどれないテキストを順に返却する。"""
    if isinstance(value, Mapping):
        mapping = cast("Mapping[object, object]", value)
        yield mapping
        for child in mapping.values():
            yield from _walk(child)
    elif isinstance(value, list | tuple):
        for child in cast("Sequence[object]", value):
            yield from _walk(child)
    elif isinstance(value, str):
        try:
            parsed = cast("JsonValue", json.loads(value))
        except ValueError:
            # JSON として読めない文字列は、テキストとして探す
            yield value
            return
        # オブジェクトか配列になれば中をたどり、それ以外の値はテキストとして探す
        if isinstance(parsed, dict | list):
            yield from _walk(parsed)
        else:
            yield value


def extract_documents(response: object) -> tuple[ResultDocument, ...]:
    """MCP のツールの結果から、書式に従う文書を見つけた順に返却する。"""
    found: list[ResultDocument] = []
    for node in _walk(response):
        if isinstance(node, str):
            found.extend(_documents_in_text(node))
            continue
        # 文字列の path と scope を両方持つオブジェクトは文書にする
        path = node.get("path")
        scope = node.get("scope")
        if isinstance(path, str) and isinstance(scope, str):
            found.append(ResultDocument(path=path, scope=scope))
    return tuple(found)


def has_returned_document(response: object) -> bool:
    """MCP のツールの結果に、本文の代わりに返却済みのマーカーだけを持つ文書があるかを返却する。"""
    return any(
        _is_returned(pair.content)
        for node in _walk(response)
        if isinstance(node, str)
        for pair in _outer_pairs(node)
    )
