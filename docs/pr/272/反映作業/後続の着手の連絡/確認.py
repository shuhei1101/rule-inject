"""連絡先の Issue に、後続へ着手できる旨のコメントがあるかを、参照だけで確認する。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import StepFailedError, posted_comment  # noqa: E402


def main() -> int:
    """コメントの URL を出して判定する。"""
    try:
        comment = posted_comment()
    except StepFailedError as exc:
        print(f"コメント: failed\n{exc}")
        return 1
    if comment is None:
        print("コメント: failed\nこの作業のコメントがありません")
        return 1
    print(f"{comment['html_url']}\nコメント: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
