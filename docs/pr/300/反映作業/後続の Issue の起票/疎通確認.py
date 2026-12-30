"""knowledge の Issue と rule-inject の作業 PR を、参照だけで取得できるかを確認する。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import DRAFTS, StepFailedError, check_label, find_issues, read_gh  # noqa: E402


def main() -> int:
    """対象ごとに結果を 1 行出す。"""
    step = "gh の認証"
    try:
        _ = read_gh("auth", "status")
        print(f"{step}: ok")
        step = "knowledge の Issue"
        check_label()
        _ = find_issues(DRAFTS[0])
        print(f"{step}: ok")
        step = "作業 PR"
        _ = read_gh("pr", "view", "300", "--repo", "shuhei1101/rule-inject", "--json", "state")
        print(f"{step}: ok")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
