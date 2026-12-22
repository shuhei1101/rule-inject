"""クローンを作業 PR #274 の直前の commit へ戻し、その commit でサーバーを起動し直す。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import (  # noqa: E402
    REFLECTION_REF,
    SERVICE,
    UV,
    Deadline,
    StepFailedError,
    check_clone,
    fetch_change,
    run,
    wait_until,
)


def main() -> int:
    """戻す commit の検索 → クローンの切り戻し → 依存の同期 → 起動の順に、結果を 1 行ずつ出す。"""
    deadline = Deadline()
    step = "戻す commit"
    try:
        check_clone(deadline)
        # クローンが実行の前に最新になっていても、作業 PR を含まない commit へ戻す
        before = run(["git", "rev-parse", f"{fetch_change(deadline)}^1"], deadline)
        # push していない commit を失わないか
        _ = run(["git", "merge-base", "--is-ancestor", "HEAD", REFLECTION_REF], deadline)
        print(f"{before}\n{step}: ok")
        step = "クローンの切り戻し"
        _ = run(["git", "reset", "--hard", before], deadline)
        print(f"{step}: changed")
        step = "依存の同期"
        _ = run([UV, "sync", "--extra", "server"], deadline, limit=None)
        print(f"{step}: changed")
        step = "サーバーの起動"
        _ = run(["systemctl", "--user", "restart", SERVICE], deadline, limit=None)
        wait_until(updated=False, deadline=deadline)
        print(f"{step}: changed")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
