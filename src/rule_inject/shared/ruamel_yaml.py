"""ruamel.yaml の読み込み・書き込みと、行番号・書式の操作を型の付いた関数にしたもの。

ruamel.yaml は `load`・`dump`・`indent`・`fa`・`lc` に型を持たないため、ここでだけ `cast` で型を付ける。
フックは標準ライブラリだけで動くため、このモジュールを import しない（`ruamel.yaml` は `server` の任意の依存）。
"""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol, cast

import ruamel.yaml.util as yaml_util
from ruamel.yaml import YAML

if TYPE_CHECKING:
    from ruamel.yaml.comments import CommentedMap, CommentedSeq


class _FlowStyle(Protocol):
    """`CommentedSeq.fa`（書式の属性）のうち、使用するメソッドだけを持つ型。"""

    def set_flow_style(self) -> None:
        """フロー形式で書き込むようにする。"""
        ...

    def set_block_style(self) -> None:
        """ブロック形式で書き込むようにする。"""
        ...


class _LineCol(Protocol):
    """`CommentedMap.lc`・`CommentedSeq.lc`（行と列の属性）のうち、使用するメソッドだけを持つ型。"""

    def key(self, key: str) -> tuple[int, int]:
        """キーの行と列を返却する。"""
        ...

    def item(self, index: int) -> tuple[int, int]:
        """要素の行と列を返却する。"""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class YamlIndent:
    """`YAML.indent` に引き渡す字下げ。"""

    mapping: int
    sequence: int
    # リストの記号（`-`）の字下げ
    offset: int


@dataclass(frozen=True, slots=True, kw_only=True)
class YamlFormat:
    """`load_yaml`・`dump_yaml` が作る `YAML` の設定。"""

    # round-trip（コメントと書式を持つ値）か safe（dict・list）
    typ: Literal["rt", "safe"] = "rt"
    # 折り返さない行の長さ。None は ruamel.yaml の既定
    width: int | None = None
    # 字下げ。None は ruamel.yaml の既定
    indent: YamlIndent | None = None
    # 読み込んだ引用符を書き込みで保つか
    preserve_quotes: bool = False
    # マップ・リストをブロック形式で書き込むか
    block_style: bool = False


def _build(yaml_format: YamlFormat) -> YAML:
    """書式の設定の `YAML` を作る。`YAML` はスレッドをまたいで共有しないため、呼ぶたびに作る。"""
    yaml = YAML(typ=yaml_format.typ)
    if yaml_format.width is not None:
        yaml.width = yaml_format.width
    if yaml_format.indent is not None:
        set_indent = cast("Callable[..., None]", yaml.indent)
        set_indent(
            mapping=yaml_format.indent.mapping,
            sequence=yaml_format.indent.sequence,
            offset=yaml_format.indent.offset,
        )
    yaml.preserve_quotes = yaml_format.preserve_quotes
    # ブロック形式のときだけ、既定のフロー形式の判定を止める
    if yaml_format.block_style:
        yaml.default_flow_style = False
    return yaml


def load_yaml(text: str, yaml_format: YamlFormat) -> object:
    """YAML の文字列を、書式の設定の `YAML` で読み込む。"""
    load = cast("Callable[[str], object]", _build(yaml_format).load)
    return load(text)


def dump_yaml(data: object, yaml_format: YamlFormat) -> str:
    """値を、書式の設定の `YAML` で YAML の文字列にする。"""
    stream = io.StringIO()
    dump = cast("Callable[[object, io.StringIO], None]", _build(yaml_format).dump)
    dump(data, stream)
    return stream.getvalue()


def guess_indent(text: str) -> tuple[int | None, int | None]:
    """YAML の文字列の字下げとリストの記号の字下げを推定する。"""
    guess = cast(
        "Callable[[str], tuple[object, int | None, int | None]]",
        yaml_util.load_yaml_guess_indent,
    )
    _, indent, sequence_indent = guess(text)
    return indent, sequence_indent


def set_flow_style(node: CommentedSeq) -> None:
    """リストを 1 行のフロー形式（`[a, b]`）で書き込むようにする。"""
    cast("_FlowStyle", node.fa).set_flow_style()


def set_block_style(node: CommentedSeq) -> None:
    """リストをブロック形式（`- a` の行）で書き込むようにする。"""
    cast("_FlowStyle", node.fa).set_block_style()


def key_line(mapping: CommentedMap, key: str) -> int:
    """round-trip で読み込んだマップのキーの行番号（0 始まり）を返却する。"""
    line, _ = cast("_LineCol", mapping.lc).key(key)
    return line


def item_line(sequence: CommentedSeq, index: int) -> int:
    """round-trip で読み込んだリストの要素の行番号（0 始まり）を返却する。"""
    line, _ = cast("_LineCol", sequence.lc).item(index)
    return line


def insert_key(mapping: CommentedMap, position: int, key: str, value: object) -> None:
    """round-trip で読み込んだマップの指定した位置へキーと値を挿入する。"""
    cast("Callable[[int, str, object], None]", mapping.insert)(position, key, value)
