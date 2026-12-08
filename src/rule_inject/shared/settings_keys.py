"""設定ファイルの `global` と `projects` の要素に許可するキーと値の種類・既定値。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypedDict


@dataclass(frozen=True, slots=True, kw_only=True)
class SettingKeySpec:
    """設定ファイルのキー 1 つの名前・値の種類・必須か・既定値・設定の再読込の応答に含めるか。"""

    # `global` のキーは `Settings` の同じ名前のフィールドに入る
    name: str
    # 値が文字列のリストなら True、文字列なら False
    is_list: bool
    # 記載しないと設定ファイルを誤りにするか
    required: bool = False
    # 記載しないときの値。None は環境変数とファイルの有無から `load_settings` が決める
    default: int | str | None = None
    # 設定の再読込の応答に含めるか
    reported: bool = False


# `global` に許可するキー
GLOBAL_KEY_SPECS: tuple[SettingKeySpec, ...] = (
    SettingKeySpec(name="indexes", is_list=True, reported=True),
    SettingKeySpec(name="state_dir", is_list=False, reported=True),
    SettingKeySpec(name="log_dir", is_list=False),
    SettingKeySpec(name="record_retention_days", is_list=False, default=30, reported=True),
    SettingKeySpec(name="log_retention_days", is_list=False, default=3, reported=True),
    SettingKeySpec(
        name="dev_docs_url", is_list=False, default="http://127.0.0.1:8786/mcp", reported=True
    ),
    SettingKeySpec(name="server_service", is_list=False, default="rule-inject"),
)
# `projects` の要素に許可するキー
PROJECT_KEY_SPECS: tuple[SettingKeySpec, ...] = (
    SettingKeySpec(name="match", is_list=False, required=True),
    SettingKeySpec(name="indexes", is_list=True),
)
# 廃止したキーと、読み取りの誤りに記載する移し替えの方法
REMOVED_GLOBAL_KEYS = {
    "server_port": "global.server_port は廃止した。/rule-inject:global-setup で RULE_INJECT_PORT へ移す",
}


class GlobalTable(TypedDict, total=False):
    """`parse_settings` が読み込んだ `global` のキーと値（記載されたまま）。"""

    indexes: list[str]
    state_dir: str
    log_dir: str
    # 整数も文字列のまま
    record_retention_days: str
    log_retention_days: str
    dev_docs_url: str
    server_service: str


class ProjectTable(TypedDict, total=False):
    """`parse_settings` が読み込んだ `projects` の要素のキーと値（記載されたまま）。"""

    # 無いときは `load_settings` が誤りにする
    match: str
    indexes: list[str]


# キー `global` が予約語のため関数の構文で定める
ParsedSettings = TypedDict(
    "ParsedSettings",
    {"version": str, "global": GlobalTable, "projects": list[ProjectTable]},
    total=False,
)
