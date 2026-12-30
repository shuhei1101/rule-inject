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


# `global` に許可するキー
GLOBAL_KEY_SPECS: tuple[SettingKeySpec, ...] = (
    SettingKeySpec(name="indexes", kind="list", reported=True),
    SettingKeySpec(name="state_dir", kind="text", reported=True),
    SettingKeySpec(name="log_dir", kind="text"),
    # 会話の既定の保持期間と同じ長さにし、再開できる間は記録を保持する
    SettingKeySpec(name="record_retention_days", kind="text", default=30, reported=True),
    # 原因の調査に必要な直近の失敗のみを保持する
    SettingKeySpec(name="log_retention_days", kind="text", default=3, reported=True),
    # project-index の既定の待ち受けに合わせる
    SettingKeySpec(
        name="dev_docs_url", kind="text", default="http://127.0.0.1:8786/mcp", reported=True
    ),
    SettingKeySpec(name="server_service", kind="text", default="rule-inject"),
    # マップのキーと既定値は `TIMEOUT_KEY_SPECS` が持つ
    SettingKeySpec(name="timeouts", kind="map", reported=True),
)
# `global.timeouts` に許可するキーと既定値
TIMEOUT_KEY_SPECS: tuple[TimeoutKeySpec, ...] = (
    # 実測の p99.9（409 ms）に、実環境との差を見込んだ余裕を加える
    TimeoutKeySpec(name="hook_seconds", default=5, maximum=20),
    # `systemctl` の遅延を見込み、ほかのフックの 2 倍にする
    TimeoutKeySpec(
        name="server_start_hook_seconds",
        default=10,
        maximum=20,
        inner=("server_probe_seconds", "systemctl_seconds"),
    ),
    # セッションの開始を待たせるため、実測の最大（187 ms）に余裕を加えた短い値にする
    TimeoutKeySpec(name="server_probe_seconds", default=2),
    # セッションの開始を待たせるため、実測の p99.9（369 ms）に余裕を加えた短い値にする
    TimeoutKeySpec(name="systemctl_seconds", default=5),
    # 実測の最大（18.0 秒）に余裕を加える
    TimeoutKeySpec(name="project_index_query_seconds", default=30),
    # 約 2 万ファイルのリポジトリ（実測 14.2 秒）を辿り終えられる長さにする
    TimeoutKeySpec(name="file_scan_seconds", default=30),
    # 最も長い `check_indexes` の上限（35 秒）の約 1.7 倍にする
    TimeoutKeySpec(
        name="restart_drain_seconds",
        default=60,
        inner=("file_scan_seconds", "project_index_query_seconds"),
    ),
    # 通知の購読があると必ず上限まで待つため、短い値にする
    TimeoutKeySpec(name="connection_close_seconds", default=3, reported=False),
    # 実測が 3 回のみのため、規約の下限値にする
    TimeoutKeySpec(name="git_seconds", default=60),
    # 取得元の遅延を見込み、実測（86 秒）の約 3.5 倍にする
    TimeoutKeySpec(name="dependency_sync_seconds", default=300),
    # 実測が 3 回のみのため、最大（5.66 秒）の約 10 倍にする
    TimeoutKeySpec(name="migration_plan_seconds", default=60),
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
