"""疎通確認: gh の認証と、依頼先の全てのリポジトリの Issue を読めるかを確かめる（状態は変えない）。"""

from __future__ import annotations

import sys

# __pycache__ を作らない（_common の import より前に指定する）
sys.dont_write_bytecode = True

from _common import (  # noqa: E402
    TARGET_REPOS,
    GhError,
    find_issue,
    has_index,
    print_failed,
    run_gh,
)


def main() -> int:
    """結果の行を出し、failed があれば 1 を返す。"""
    failed = False
    # gh がログイン済みか
    try:
        run_gh(["auth", "status"])
    except GhError as exc:
        print_failed("gh の認証", exc)
        return 1
    print("gh の認証: ok")
    # 依頼先ごとに、Issue の一覧を読めるか
    for repo in TARGET_REPOS:
        try:
            has_index(repo)
            find_issue(repo)
        except GhError as exc:
            print_failed(f"{repo} の索引と Issue の読み取り", exc)
            failed = True
            continue
        print(f"{repo} の索引と Issue の読み取り: ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
