"""稼働中の MCP サーバーが、作業 PR #295 を取り込んだ後に起動したプロセスで、タイムアウトの設定を読み込めるかを、参照だけで確認する。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import Deadline, StepFailedError, call_tool, wait_until  # noqa: E402


def main() -> int:
    """応答を待って判定し、観測した値を出す。"""
    deadline = Deadline()
    step = "稼働中のプロセス"
    try:
        wait_until(updated=True, deadline=deadline)
        status = call_tool("get_server_status", deadline.remaining())
        print(f"commit={status['commit']} started_at={status['started_at']}\n{step}: ok")
        step = "タイムアウトの設定"
        timeouts = call_tool("reload_settings", deadline.remaining()).get("timeouts")
        if not isinstance(timeouts, dict) or not timeouts:
            msg = f"reload_settings の応答に timeouts がありません: {timeouts}"
            raise StepFailedError(msg)
        print(f"{timeouts}\n{step}: ok")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
