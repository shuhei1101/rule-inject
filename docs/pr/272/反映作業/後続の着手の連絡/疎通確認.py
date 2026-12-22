"""配布元の作業 PR と、連絡先の Issue へ、参照だけで届くかを確認する。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import (  # noqa: E402
    SOURCE_PR,
    SOURCE_REPO,
    TARGET_ISSUE,
    TARGET_REPO,
    StepFailedError,
    read,
)


def main() -> int:
    """対象ごとに結果を 1 行出す。"""
    for step, path in (
        ("作業 PR", f"repos/{SOURCE_REPO}/pulls/{SOURCE_PR}"),
        ("連絡先の Issue", f"repos/{TARGET_REPO}/issues/{TARGET_ISSUE}"),
    ):
        try:
            _ = read(path)
        except StepFailedError as exc:
            print(f"{step}: failed\n{exc}")
            return 1
        print(f"{step}: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
