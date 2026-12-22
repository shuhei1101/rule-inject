"""確認: 依頼先の全てのリポジトリに、依頼の Issue があるかを読むだけで確かめる。"""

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
)


def main() -> int:
    """観測した Issue の番号・状態・ラベルを出し、Issue かラベルが無ければ 1 を返す。"""
    failed = False
    for repo in TARGET_REPOS:
        try:
            index = has_index(repo)
            issue = find_issue(repo) if index is not None else None
        except GhError as exc:
            print_failed(f"{repo} の依頼の Issue", exc)
            failed = True
            continue
        # 索引が無いリポジトリは依頼の対象外
        if index is None:
            print(f"{repo} の依頼の Issue: skipped（索引が無い）")
            continue
        # 依頼の Issue が無ければ、まだ効いていない
        if issue is None:
            print(f"{repo} の依頼の Issue: failed（無い）")
            failed = True
            continue
        # ラベルが無い Issue は、依頼先の計画に入らない
        if not issue.labels:
            print(f"{repo} の依頼の Issue: failed（#{issue.number} にラベルが無い）")
            failed = True
            continue
        labels = "・".join(issue.labels)
        print(f"{repo} の依頼の Issue: ok（#{issue.number} {issue.state} ラベル {labels}）")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
