"""除外するプロジェクトの追加と、タグの固定の解除の Issue を、knowledge へ起票する。"""

from __future__ import annotations

import json
import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import (  # noqa: E402
    DRAFTS,
    GH_ATTEMPTS,
    LABEL,
    REPOSITORY,
    Draft,
    StepFailedError,
    TransientError,
    check_label,
    check_premise,
    find_issue,
    run_gh,
    wait_before_retry,
)


def create(draft: Draft) -> str:
    """Issue をラベルと同時に起票して URL を返却する。再試行の前に、起票済みかを再判定する。"""
    payload = json.dumps({"title": draft.title, "body": draft.body, "labels": [LABEL]})
    attempt = 1
    while True:
        try:
            return run_gh(
                *("api", f"repos/{REPOSITORY}/issues", "--method", "POST", "--input", "-"),
                *("--jq", ".html_url"),
                stdin=payload,
            ).strip()
        except TransientError:
            if attempt == GH_ATTEMPTS:
                raise
            wait_before_retry(attempt)
            attempt += 1
            created = find_issue(draft)
            if created is not None:
                return str(created["url"])


def main() -> int:
    """前提確認 → 計画 → 適用の順に、結果を 1 行ずつ出す。"""
    arguments = sys.argv[1:]
    if arguments not in ([], ["--dry-run"]):
        print(f"前提確認: failed\n受け付けない引数です: {arguments}")
        return 1
    step = "前提確認"
    try:
        # マージの前の dry-run では、作業 PR の状態を除く前提だけを確認する
        if arguments:
            check_label()
        else:
            check_premise()
        print(f"{step}: ok")
        for draft in DRAFTS:
            step = f"起票（{draft.title}）"
            existing = find_issue(draft)
            if existing is not None:
                print(f"{existing['url']}\n{step}: skipped")
                continue
            if arguments:
                print(f"--- /dev/null\n+++ {REPOSITORY} の Issue（{LABEL}）\n{draft.body}")
            else:
                print(create(draft))
            print(f"{step}: changed")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
