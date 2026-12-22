"""切り戻し: 依頼先のリポジトリの、開いている依頼の Issue を not planned で閉じる。"""

from __future__ import annotations

import sys

# __pycache__ を作らない（_common の import より前に指定する）
sys.dont_write_bytecode = True

from _common import TARGET_REPOS, GhError, find_issue, print_failed, run_gh  # noqa: E402

OPEN_STATE = "OPEN"


def main() -> int:
    """閉じた結果の行を出し、failed があれば 1 を返す。"""
    failed = False
    for repo in TARGET_REPOS:
        step = f"{repo} の依頼の Issue のクローズ"
        try:
            issue = find_issue(repo)
            # 無いか、既に閉じていれば何もしない
            if issue is None or issue.state != OPEN_STATE:
                print(f"{step}: skipped")
                continue
            run_gh(["issue", "close", str(issue.number), "--repo", repo, "--reason", "not planned"])
        except GhError as exc:
            print_failed(step, exc)
            failed = True
            continue
        print(f"{step}: changed（#{issue.number}）")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
