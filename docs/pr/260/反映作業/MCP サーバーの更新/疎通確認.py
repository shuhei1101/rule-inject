"""クローン・リモート・systemd のユニット・稼働中の MCP サーバーへ、参照だけでつながるかを確認する。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import BRANCH, SERVICE, UV, Deadline, StepFailedError, check_clone, read, run  # noqa: E402


def main() -> int:
    """対象ごとに結果を 1 行出す。"""
    deadline = Deadline()
    step = "クローン"
    try:
        check_clone(deadline)
        print(f"{step}: ok")
        step = "リモート"
        remote = run(["git", "ls-remote", "origin", f"refs/heads/{BRANCH}"], deadline)
        print(f"{remote}\n{step}: ok")
        step = "uv"
        print(f"{run([UV, '--version'], deadline)}\n{step}: ok")
        step = "ユニット"
        print(f"{run(['systemctl', '--user', 'is-active', SERVICE], deadline)}\n{step}: ok")
        step = "MCP サーバー"
        status = read("tools/call", {"name": "get_server_status", "arguments": {}}, deadline)
        print(f"{status['structuredContent']}\n{step}: ok")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
