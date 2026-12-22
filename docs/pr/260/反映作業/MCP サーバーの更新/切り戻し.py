"""クローンを更新の前の commit へ戻し、その commit でサーバーを起動し直す。"""

from __future__ import annotations

import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import (  # noqa: E402
    BEFORE_FILE,
    SERVICE,
    UV,
    Deadline,
    StepFailedError,
    check_clone,
    run,
    wait_until,
)


def main() -> int:
    """退避した commit の確認 → クローンの切り戻し → 依存の同期 → 再起動の順に、結果を 1 行ずつ出す。"""
    deadline = Deadline()
    step = "退避した commit"
    try:
        if not BEFORE_FILE.is_file():
            msg = f"{BEFORE_FILE} がありません"
            raise StepFailedError(msg)
        before = BEFORE_FILE.read_text(encoding="utf-8").strip()
        check_clone(deadline)
        # 戻す commit が今の HEAD の祖先か（push していない commit を失わない）
        _ = run(["git", "merge-base", "--is-ancestor", before, "HEAD"], deadline)
        _ = run(["git", "merge-base", "--is-ancestor", "HEAD", "origin/develop"], deadline)
        print(f"{step}: ok")
        step = "クローンの切り戻し"
        _ = run(["git", "reset", "--hard", before], deadline)
        print(f"{step}: changed")
        step = "依存の同期"
        _ = run([UV, "sync", "--extra", "server"], deadline, limit=None)
        print(f"{step}: changed")
        step = "再起動"
        _ = run(["systemctl", "--user", "restart", SERVICE], deadline, limit=None)
        wait_until(updated=False, deadline=deadline)
        print(f"{step}: changed")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
