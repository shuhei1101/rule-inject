"""テストが JSON から読み込んだ値をたどって確認するときの型。

ツールの応答・フックの出力・ログの JSON は、テストの中で `value["key"][0]` のように中をたどって期待値と比べる。
読み込んだ値を `cast("JsonTree", 値)` で受け、たどった先も同じ型として扱う。
型の検査のためだけに使用し、テストの実行時には import しない（`TYPE_CHECKING` の中で import する）。
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Protocol


class JsonTree(Protocol):
    """JSON の値（オブジェクト・配列・文字列・数・真偽値・null）を、中をたどれる値として扱う型。"""

    def __getitem__(self, key: str | int, /) -> JsonTree:
        """オブジェクトのキーか配列の位置の値を返却する。"""
        ...

    def __iter__(self) -> Iterator[JsonTree]:
        """オブジェクトのキーか配列の要素を順に返却する。"""
        ...

    def __len__(self) -> int:
        """オブジェクトのキーか配列の要素か文字列の文字の数を返却する。"""
        ...

    def __contains__(self, item: object, /) -> bool:
        """オブジェクトのキーか配列の要素か文字列の部分を持つかを返却する。"""
        ...

    def __lt__(self, other: JsonTree, /) -> bool:
        """文字列・数を並べ替えるときの比較。"""
        ...

    def get(self, key: str, default: object = None, /) -> JsonTree | None:
        """オブジェクトのキーの値を返却する。無ければ default を返却する。"""
        ...

    def keys(self) -> Iterator[str]:
        """オブジェクトのキーを返却する。"""
        ...

    def items(self) -> Iterator[tuple[str, JsonTree]]:
        """オブジェクトのキーと値の組を返却する。"""
        ...

    def values(self) -> Iterator[JsonTree]:
        """オブジェクトの値を返却する。"""
        ...

    def startswith(self, prefix: str, /) -> bool:
        """文字列が prefix で始まるかを返却する。"""
        ...

    def endswith(self, suffix: str, /) -> bool:
        """文字列が suffix で終わるかを返却する。"""
        ...

    def count(self, sub: str, /) -> int:
        """文字列の中の sub の出現の数を返却する。"""
        ...

    def index(self, sub: str, /) -> int:
        """文字列の中の sub の最初の位置を返却する。"""
        ...

    def split(self, sep: str | None = None, /) -> list[str]:
        """文字列を sep で分ける。"""
        ...

    def splitlines(self) -> list[str]:
        """文字列を行に分ける。"""
        ...
