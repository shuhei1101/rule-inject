"""実行: 依頼先のリポジトリごとに、索引の参照するツールの記載を依頼する Issue を起票する（`--dry-run` は計画まで）。"""

from __future__ import annotations

import sys

# __pycache__ を作らない（_common の import より前に指定する）
sys.dont_write_bytecode = True

from _common import (  # noqa: E402
    ISSUE_BODY,
    ISSUE_LABEL,
    ISSUE_TITLE,
    TARGET_REPOS,
    find_issue,
    has_index,
    run_gh,
)

DRY_RUN_FLAG = "--dry-run"


def _plan() -> list[str] | None:
    """索引があり、依頼の Issue がまだ無いリポジトリを選ぶ。確認に失敗したら None を返す。"""
    planned: list[str] = []
    for repo in TARGET_REPOS:
        try:
            index = has_index(repo)
            existing = find_issue(repo) if index is not None else None
        except RuntimeError as exc:
            print(f"{repo} の Issue の起票: failed（{exc}）")
            return None
        # 索引が無いリポジトリは、記載する対象が無いため依頼しない
        if index is None:
            print(f"{repo} の Issue の起票: skipped（索引が無い）")
            continue
        # 起票済みのリポジトリには、重ねて依頼しない
        if existing is not None:
            print(f"{repo} の Issue の起票: skipped（#{existing.number} {existing.state}）")
            continue
        planned.append(repo)
        print(f"起票する: {repo}「{ISSUE_TITLE}」（索引 {index}・ラベル {ISSUE_LABEL}）")
    return planned


def _create_issue(repo: str) -> bool:
    """依頼の Issue をラベルつきで 1 件起票して結果の行を出し、起票できたら True を返す。"""
    options = ["--title", ISSUE_TITLE, "--label", ISSUE_LABEL, "--body-file", "-"]
    result = run_gh(["issue", "create", "--repo", repo, *options], stdin=ISSUE_BODY)
    if result.returncode != 0:
        print(f"{repo} の Issue の起票: failed（{result.stderr.strip()}）")
        return False
    print(f"{repo} の Issue の起票: changed（{result.stdout.strip()}）")
    return True


def main(argv: list[str]) -> int:
    """前提確認 → 計画 → 適用の順に進め、failed があれば 1 を返す。"""
    # 前提確認: 引数は、無し（本番）か --dry-run のみを受け付ける
    if argv not in ([], [DRY_RUN_FLAG]):
        print(f"前提確認: failed（引数は {DRY_RUN_FLAG} のみを指定できる）")
        return 1
    # 前提確認: gh がログイン済みで、依頼先が 1 件以上ある
    if run_gh(["auth", "status"]).returncode != 0 or not TARGET_REPOS:
        print("前提確認: failed")
        return 1
    print("前提確認: ok")

    # 計画（--dry-run もここを通る）
    planned = _plan()
    if planned is None:
        return 1
    if argv == [DRY_RUN_FLAG]:
        for repo in planned:
            print(f"{repo} の Issue の起票: changed")
        return 0

    # 適用: 冪等でないため再試行せず、失敗したら止める
    return 0 if all(_create_issue(repo) for repo in planned) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
