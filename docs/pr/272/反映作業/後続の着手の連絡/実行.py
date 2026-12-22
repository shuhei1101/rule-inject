"""作業 PR を含むバージョンのリリースの後に、後続へ着手できる旨を連絡先の Issue へコメントする。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import (  # noqa: E402
    TARGET_ISSUE,
    TARGET_REPO,
    StepFailedError,
    comment_body,
    find_version,
    gh,
    merge_commit,
    posted_comment,
)


def main() -> int:
    """前提確認 → 計画 → 適用の順に、結果を 1 行ずつ出す。"""
    arguments = sys.argv[1:]
    if arguments not in ([], ["--dry-run"]):
        print(f"前提確認: failed\n受け付けない引数です: {arguments}")
        return 1
    step = "前提確認"
    try:
        version = find_version(merge_commit())
        print(f"{version}\n{step}: ok")
        step = "コメントの投稿"
        # 投稿済みなら何もしない
        if posted_comment() is not None:
            print(f"{step}: skipped")
            return 0
        body = comment_body(version)
        print(body)
        if not arguments:
            _ = gh(f"repos/{TARGET_REPO}/issues/{TARGET_ISSUE}/comments", body={"body": body})
        print(f"{step}: changed")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
