"""除外するプロジェクトの追加と、タグの固定の解除の Issue を、knowledge へ起票する。"""

from __future__ import annotations

import sys
from typing import cast

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import (  # noqa: E402
    DRAFTS,
    LABEL,
    REPOSITORY,
    Deadline,
    Draft,
    JsonObject,
    StepFailedError,
    check_label,
    find_issue,
    is_merged,
    request,
)


def create(draft: Draft, deadline: Deadline) -> str:
    """Issue をラベルと同時に起票して URL を返却する。"""
    issue = request(
        f"repos/{REPOSITORY}/issues",
        deadline,
        method="POST",
        payload={"title": draft.title, "body": draft.body, "labels": [LABEL]},
        applied=lambda: find_issue(draft, deadline),
    )
    return str(cast("JsonObject", issue)["html_url"])


def main() -> int:
    """前提確認 → 計画 → 適用の順に、結果を 1 行ずつ出す。"""
    arguments = sys.argv[1:]
    if arguments not in ([], ["--dry-run"]):
        print(f"前提確認: failed\n受け付けない引数です: {arguments}")
        return 1
    deadline = Deadline()
    step = "前提確認"
    try:
        check_label(deadline)
        # 展開が承認された場合だけ作業 PR がマージされる。マージの前の dry-run では確認しない
        if not arguments and not is_merged(deadline):
            msg = "作業 PR #300 がマージされていません"
            raise StepFailedError(msg)
        print(f"{step}: ok")
        for draft in DRAFTS:
            step = f"起票（{draft.title}）"
            existing = find_issue(draft, deadline)
            if existing is not None:
                print(f"{existing['html_url']}\n{step}: skipped")
                continue
            if arguments:
                print(f"--- /dev/null\n+++ {REPOSITORY} の Issue（{LABEL}）\n{draft.body}")
            else:
                print(create(draft, deadline))
            print(f"{step}: changed")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
