"""クローン・リモート・systemd のユニット・稼働中の MCP サーバーへ、参照だけでつながるかを確認する。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import (  # noqa: E402
    BRANCH,
    SERVICE,
    UV,
    Deadline,
    StepFailedError,
    check_clone,
    is_stopped,
    read,
    run,
    run_network,
)


def main() -> int:
    """対象ごとに結果を 1 行出す。"""
    deadline = Deadline()
    step = "クローン"
    try:
        check_clone(deadline)
        print(f"{step}: ok")
        step = "リモート"
        remote = run_network(["git", "ls-remote", "origin", f"refs/heads/{BRANCH}"], deadline)
        print(f"{remote}\n{step}: ok")
        step = "uv"
        print(f"{run([UV, '--version'], deadline)}\n{step}: ok")
        step = "ユニット"
        stopped = is_stopped(deadline)
        print(f"{SERVICE}: {'停止中' if stopped else '稼働中'}\n{step}: ok")
        step = "MCP サーバー"
        # 停止中のサーバーは、実行のスクリプトが起動する
        if stopped:
            print(f"{step}: skipped")
            return 0
        status = read("tools/call", {"name": "get_server_status", "arguments": {}}, deadline)
        print(f"{status['structuredContent']}\n{step}: ok")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
