"""この作業が連絡先の Issue へ投稿したコメントを削除する。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import TARGET_REPO, StepFailedError, gh, posted_comment  # noqa: E402


def main() -> int:
    """投稿したコメントがあれば削除し、結果を 1 行出す。"""
    step = "コメントの削除"
    try:
        comment = posted_comment()
        if comment is None:
            print(f"{step}: skipped")
            return 0
        _ = gh("-X", "DELETE", f"repos/{TARGET_REPO}/issues/comments/{comment['id']}")
        print(f"{step}: changed")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
