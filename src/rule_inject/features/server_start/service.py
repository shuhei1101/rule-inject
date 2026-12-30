"""常駐の MCP サーバーの応答の確認と、systemd --user のユニットへの起動の依頼。

単体テストで関数ごと差し替えられるように、起動の補助のソケットと `systemctl` の呼び出しは、このモジュールにのみ記載する。
"""

from __future__ import annotations

import socket
import subprocess

from rule_inject.features.server_start.types import UnitStart
from rule_inject.shared.errors import UnitCheckError, UnitStartError
from rule_inject.shared.timeouts import TimeLimit

# サーバーの待ち受けのアドレス（非機能要件「MCPサーバーの待ち受けのアドレス」）
LOOPBACK = "127.0.0.1"


def server_responds(port: int, *, timeout: TimeLimit) -> bool:
    """`LOOPBACK` のポートへ TCP で接続できるかを返却する。"""
    try:
        with socket.create_connection((LOOPBACK, port), timeout=timeout.seconds):
            return True
    except OSError:
        # 拒まれた・待ちを過ぎた（TimeoutError は OSError の派生）: 応答しないものとして扱う
        return False


def _systemctl(args: list[str], timeout: TimeLimit) -> int:
    """`systemctl --user` を入出力を捨てて実行し、終了コードを返却する。"""
    completed = subprocess.run(
        ["systemctl", "--user", *args],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=timeout.seconds,
        check=False,
    )
    return completed.returncode


def request_unit_start(service: str, *, timeout: TimeLimit) -> UnitStart:
    """ユニットが有効なときだけ `systemctl --user start --no-block` で起動を依頼し、結果を返却する。"""
    # 1. ユニットが有効かを確認する
    try:
        enabled = _systemctl(["is-enabled", "--quiet", "--", service], timeout)
    except FileNotFoundError:
        # systemctl が無い端末: 補助の対象外として何もしない
        return UnitStart.SYSTEMCTL_MISSING
    except subprocess.TimeoutExpired as exc:
        msg = f"systemctl --user is-enabled {service}"
        raise UnitCheckError(msg, f"{timeout.label} で打ち切った") from exc
    # 有効でない・ユニットが無い・ユーザーの systemd に接続できない: 起動しない
    if enabled != 0:
        return UnitStart.NOT_ENABLED
    # 2. 待ち受けの開始を待たずに起動を依頼する
    try:
        started = _systemctl(["start", "--no-block", "--", service], timeout)
    except subprocess.TimeoutExpired as exc:
        msg = f"systemctl --user start {service}"
        raise UnitStartError(msg, f"{timeout.label} で打ち切った") from exc
    if started != 0:
        msg = f"systemctl --user start {service}"
        raise UnitStartError(msg, f"終了コード {started}")
    return UnitStart.REQUESTED
