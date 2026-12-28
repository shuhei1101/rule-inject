"""設定ファイルで上書きできるタイムアウトの秒数と設定キーを組で持つ型。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class TimeLimit:
    """待ちの上限の秒数と、その値を決める設定キー。"""

    # 設定キーの完全な名前（例: global.timeouts.hook_seconds）
    key: str
    seconds: float

    @property
    def label(self) -> str:
        """時間切れのエラーに記載する、秒数と設定キーの表記を返却する。"""
        return f"{self.seconds:g} 秒（{self.key}）"


@dataclass(frozen=True, slots=True, kw_only=True)
class Timeouts:
    """上書きした値・算出した値・既定値から決めた、使用するタイムアウト。"""

    # フックの処理時間（サーバーの起動の補助を除く）
    hook_seconds: TimeLimit
    # サーバーの起動の補助の処理時間
    server_start_hook_seconds: TimeLimit
    # サーバーの応答の確認の待ち
    server_probe_seconds: TimeLimit
    # `systemctl --user` の 1 回の打ち切り
    systemctl_seconds: TimeLimit
    # project-index への問い合わせの待ち
    project_index_query_seconds: TimeLimit
    # プロジェクトのファイルを辿る時間
    file_scan_seconds: TimeLimit
    # 再起動の停止の待ち
    restart_drain_seconds: TimeLimit
    # 待ち受けを閉じた後の接続の待ち
    connection_close_seconds: TimeLimit
    # git の 1 回のコマンドの打ち切り
    git_seconds: TimeLimit
    # `uv sync` の打ち切り
    dependency_sync_seconds: TimeLimit
    # `migrate --plan` の打ち切り
    migration_plan_seconds: TimeLimit
