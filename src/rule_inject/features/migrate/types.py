"""設定の移し替えの結果と誤りの型。"""

from __future__ import annotations

from collections.abc import MutableMapping
from dataclasses import dataclass
from typing import Protocol

from rule_inject.shared.errors import RuleInjectError


class MigrationStep(Protocol):
    """`migrations/` の手順のモジュールが持つ属性だけを持つ型。モジュールをこの型として並べる。"""

    # `steps` に並べる手順の説明
    DESCRIPTION: str

    def applies(self, data: MutableMapping[str, object], /) -> bool:
        """設定ファイルの値にこの手順を適用するかを返却する。

        手順を出すリリースのバージョンを記載時に決めなくてよいように、`version` と比べず、設定の中身から判定する。
        """
        ...

    def apply(self, data: MutableMapping[str, object], /) -> dict[str, str]:
        """設定ファイルの値を書き換え、`env` へ移す環境変数の名前と値を返却する。"""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class MigrationResult:
    """移し替えの手順の算出・適用の結果。"""

    # 設定ファイルの `version`。ファイルかキーが無いときは None
    source_version: str | None
    # ツールのバージョン。移し替え後の `version`
    target_version: str
    steps: tuple[str, ...]
    # `steps` のうち、`version` の更新を除いた移し替えの手順。`version` だけが古いときは空
    migrations: tuple[str, ...] = ()
    # 書き換えなかったときは None
    backup: str | None
    # `settings.json` の `env` へ移す環境変数の名前と値
    env: dict[str, str]


class SettingsNewerError(RuleInjectError):
    """設定ファイルの `version` がツールのバージョンより新しい。`path` は設定ファイルの場所。"""

    def __init__(self, *, path: str, settings_version: str, tool_version: str) -> None:
        """設定ファイルの場所と比べた 2 つのバージョンから文面を作る。"""
        super().__init__(path, f"設定 {settings_version} はツール {tool_version} より新しい")
        self.settings_version = settings_version
        self.tool_version = tool_version
