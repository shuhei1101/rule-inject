"""実行スクリプトが起票した Issue を、対応しない扱いで閉じる。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import DRAFTS, REPOSITORY, Deadline, StepFailedError, find_issue, request  # noqa: E402


def main() -> int:
    """Issue ごとに、開いているものだけを閉じ、結果を 1 行ずつ出す。"""
    deadline = Deadline()
    step = "起票の取り消し"
    try:
        for draft in DRAFTS:
            step = f"起票の取り消し（{draft.title}）"
            issue = find_issue(draft, deadline)
            if issue is None or issue["state"] != "open":
                print(f"{step}: skipped")
                continue
            # 閉じる更新は冪等のため、再試行の前の再判定は行わない
            _ = request(
                f"repos/{REPOSITORY}/issues/{issue['number']}",
                deadline,
                method="PATCH",
                payload={"state": "closed", "state_reason": "not_planned"},
            )
            print(f"{issue['html_url']}\n{step}: changed")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
