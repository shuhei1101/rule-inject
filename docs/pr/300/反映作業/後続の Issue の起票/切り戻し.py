"""実行スクリプトが起票した Issue を、対応しない扱いで閉じる。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import DRAFTS, REPOSITORY, StepFailedError, find_issue, run_gh  # noqa: E402


def main() -> int:
    """Issue ごとに、開いているものだけを閉じ、結果を 1 行ずつ出す。"""
    step = "起票の取り消し"
    try:
        for draft in DRAFTS:
            step = f"起票の取り消し（{draft.title}）"
            issue = find_issue(draft)
            if issue is None or issue["state"] != "OPEN":
                print(f"{step}: skipped")
                continue
            number = str(issue["number"])
            _ = run_gh("issue", "close", number, "--repo", REPOSITORY, "--reason", "not planned")
            print(f"{issue['url']}\n{step}: changed")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
