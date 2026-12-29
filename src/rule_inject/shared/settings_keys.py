"""設定ファイルの `global` と `projects` の要素に許可するキーと値の種類・既定値。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypedDict


@dataclass(frozen=True, slots=True, kw_only=True)
class SettingKeySpec:
    """設定ファイルのキー 1 つの名前・値の種類・必須か・既定値・設定の再読込の応答に含めるか。"""

    # `global` のキーは `Settings` の同じ名前のフィールドに入る
    name: str
    # 値の種類。text は文字列、list は文字列のリスト、map はキーと文字列の 1 段のマップ
    kind: Literal["text", "list", "map"]
    # 記載しないと設定ファイルを誤りにするか
    required: bool = False
    # 記載しないときの値。None は環境変数とファイルの有無から `load_settings` が決める
    default: int | str | None = None
    # 設定の再読込の応答に含めるか
    reported: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class TimeoutKeySpec:
    """`global.timeouts` のキー 1 つの名前・既定値・許可する最大・内側のキー・設定の再読込の応答に含めるか。"""

    # `Timeouts` の同じ名前のフィールドに入る
    name: str
    # 記載しないときの秒数
    default: int
    # 許可する最大の秒数。None は最大を定めない
    maximum: int | None = None
    # 内側のタイムアウトのキーの名前。空でないキーは、省いたときに内側の値から延長する
    inner: tuple[str, ...] = ()
    # 設定の再読込の応答に含めるか
    reported: bool = True


# `global` に許可するキー。保持日数の理由は、非機能要件の「既読の記録の保持期間」「ログの保持日数」が持つ
GLOBAL_KEY_SPECS: tuple[SettingKeySpec, ...] = (
    SettingKeySpec(name="indexes", kind="list", reported=True),
    SettingKeySpec(name="state_dir", kind="text", reported=True),
    SettingKeySpec(name="log_dir", kind="text"),
    SettingKeySpec(name="record_retention_days", kind="text", default=30, reported=True),
    SettingKeySpec(name="log_retention_days", kind="text", default=3, reported=True),
    # project-index の既定の待ち受けに合わせる
    SettingKeySpec(
        name="dev_docs_url", kind="text", default="http://127.0.0.1:8786/mcp", reported=True
    ),
    SettingKeySpec(name="server_service", kind="text", default="rule-inject"),
    # マップのキーと既定値は `TIMEOUT_KEY_SPECS` が持つ
    SettingKeySpec(name="timeouts", kind="map", reported=True),
)
# `global.timeouts` に許可するキーと既定値。値の理由は、非機能要件の、行の横に記載した要件が持つ
TIMEOUT_KEY_SPECS: tuple[TimeoutKeySpec, ...] = (
    TimeoutKeySpec(name="hook_seconds", default=5, maximum=20),  # フックの実行時間
    TimeoutKeySpec(
        name="server_start_hook_seconds",
        default=10,  # フックの実行時間
        maximum=20,
        inner=("server_probe_seconds", "systemctl_seconds"),
    ),
    TimeoutKeySpec(name="server_probe_seconds", default=2),  # サーバーの応答の確認の待ち
    TimeoutKeySpec(name="systemctl_seconds", default=5),  # ユニットの確認と起動の依頼の待ち
    # project-index への問い合わせの待ち時間
    TimeoutKeySpec(name="project_index_query_seconds", default=30),
    TimeoutKeySpec(name="file_scan_seconds", default=30),  # プロジェクトのファイルを辿る時間
    TimeoutKeySpec(
        name="restart_drain_seconds",
        default=60,  # 再起動の停止の待ち
        inner=("file_scan_seconds", "project_index_query_seconds"),
    ),
    # 待ち受けを閉じた後の接続の待ち
    TimeoutKeySpec(name="connection_close_seconds", default=3, reported=False),
    TimeoutKeySpec(name="git_seconds", default=60),  # 更新のコマンドの打ち切り
    TimeoutKeySpec(name="dependency_sync_seconds", default=300),  # 更新のコマンドの打ち切り
    TimeoutKeySpec(name="migration_plan_seconds", default=60),  # 更新のコマンドの打ち切り
)
# `projects` の要素に許可するキー
PROJECT_KEY_SPECS: tuple[SettingKeySpec, ...] = (
    SettingKeySpec(name="match", kind="text", required=True),
    SettingKeySpec(name="indexes", kind="list"),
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
    # キーは `TIMEOUT_KEY_SPECS` の `name`。整数も文字列のまま
    timeouts: dict[str, str]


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
