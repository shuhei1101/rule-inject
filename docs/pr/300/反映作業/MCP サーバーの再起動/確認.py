"""稼働中の MCP サーバーが、作業 PR #300 を取り込んだ後に起動したプロセスで、除外したエントリを応答に含むかを、参照だけで確認する。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import CHECK_TIMEOUT, CLONE, Deadline, StepFailedError, call_tool, wait_until  # noqa: E402


def main() -> int:
    """応答を待って判定し、観測した値を出す。"""
    deadline = Deadline(CHECK_TIMEOUT)
    step = "稼働中のプロセス"
    try:
        wait_until(updated=True, deadline=deadline)
        status = call_tool("get_server_status", {}, deadline.remaining())
        print(f"commit={status['commit']} started_at={status['started_at']}\n{step}: ok")
        step = "除外したエントリの応答"
        arguments: dict[str, object] = {"project_dir": str(CLONE), "limit": 1, "format": "json"}
        rules = call_tool("list_rules", arguments, deadline.remaining())
        if not isinstance(rules.get("excluded_entries"), list):
            msg = f"list_rules の応答に excluded_entries がありません: {rules.get('output')}"
            raise StepFailedError(msg)
        print(f"{rules['output']}\n{step}: ok")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
