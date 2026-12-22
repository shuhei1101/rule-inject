"""稼働中の MCP サーバーが、作業 PR #274 を取り込んだ後に起動したプロセスかを、参照だけで確認する。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import Deadline, StepFailedError, call_tool, wait_until  # noqa: E402


def main() -> int:
    """応答を待って判定し、観測した値を出す。"""
    deadline = Deadline()
    try:
        wait_until(updated=True, deadline=deadline)
        status = call_tool("get_server_status", deadline.remaining())
    except StepFailedError as exc:
        print(f"稼働中のプロセス: failed\n{exc}")
        return 1
    print(f"commit={status['commit']} started_at={status['started_at']}")
    print("稼働中のプロセス: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
