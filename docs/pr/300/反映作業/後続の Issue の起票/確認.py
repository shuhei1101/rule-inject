"""knowledge に、除外するプロジェクトの追加と、タグの固定の解除の Issue があるかを、参照だけで確認する。"""

from __future__ import annotations

import sys
from typing import cast

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import DRAFTS, Deadline, StepFailedError, find_issue  # noqa: E402


def main() -> int:
    """Issue ごとに、状態・依存・ラベルを出して判定する。"""
    deadline = Deadline()
    step = "起票した Issue"
    try:
        for draft in DRAFTS:
            step = f"起票（{draft.title}）"
            issue = find_issue(draft, deadline)
            if issue is None:
                msg = "Issue がありません"
                raise StepFailedError(msg)
            missing = [name for name in draft.dependencies if name not in str(issue["body"])]
            if missing:
                msg = f"{issue['html_url']} の依存に無い Issue: {missing}"
                raise StepFailedError(msg)
            # ラベルは task-planner の処理で付け替わるため、観測した値だけを出す
            labels = [label["name"] for label in cast("list[dict[str, str]]", issue["labels"])]
            print(f"{issue['html_url']} {issue['state']} {labels}\n{step}: ok")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
