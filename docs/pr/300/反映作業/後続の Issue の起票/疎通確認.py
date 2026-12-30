"""knowledge の Issue と rule-inject の作業 PR を、参照だけで取得できるかを確認する。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import DRAFTS, Deadline, StepFailedError, check_label, find_issue, is_merged  # noqa: E402


def main() -> int:
    """対象ごとに結果を 1 行出す。"""
    deadline = Deadline()
    step = "knowledge のラベル"
    try:
        check_label(deadline)
        print(f"{step}: ok")
        step = "knowledge の Issue"
        _ = find_issue(DRAFTS[0], deadline)
        print(f"{step}: ok")
        step = "作業 PR"
        print(f"{'マージ済み' if is_merged(deadline) else 'マージ前'}\n{step}: ok")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
