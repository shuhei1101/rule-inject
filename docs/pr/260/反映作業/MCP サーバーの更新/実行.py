"""稼働中の rule-inject の MCP サーバーへ、develop の commit を取り込んで再起動する。"""

from __future__ import annotations

import json
import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import (  # noqa: E402
    BEFORE_FILE,
    BRANCH,
    MARKER,
    MARKER_FILE,
    REFLECTION_REF,
    UV,
    Deadline,
    StepFailedError,
    call_tool,
    check_clone,
    is_updated,
    run,
    wait_until,
)


def check_premise(deadline: Deadline) -> tuple[str, str]:
    """クローンの状態と、作業 PR が develop へ入ったことを確認し、クローンと上流の commit を返却する。"""
    check_clone(deadline)
    _ = run(["git", "fetch", "origin", f"+refs/heads/{BRANCH}:{REFLECTION_REF}"], deadline)
    if MARKER not in run(["git", "show", f"{REFLECTION_REF}:{MARKER_FILE}"], deadline):
        msg = f"origin/{BRANCH} の {MARKER_FILE} に作業 PR #260 の変更がありません"
        raise StepFailedError(msg)
    head = run(["git", "rev-parse", "HEAD"], deadline)
    remote = run(["git", "rev-parse", REFLECTION_REF], deadline)
    # 早送りで取り込めるか
    _ = run(["git", "merge-base", "--is-ancestor", head, remote], deadline)
    return head, remote


def check_migrations(deadline: Deadline) -> None:
    """設定の移し替えが要らないことを確認する（取り込みだけ済んだ後のやり直しで、移し替えの前に再起動しない）。"""
    plan = run([".venv/bin/python", "-m", "rule_inject.migrate", "--plan"], deadline)
    if json.loads(plan)["migrations"]:
        msg = f"設定の移し替えが要るため、再起動していません: {plan}"
        raise StepFailedError(msg)


def apply(head: str, remote: str, deadline: Deadline) -> None:
    """クローンが遅れていれば更新のツール、最新なら依存の同期と再起動のツールで再起動する。"""
    # 切り戻しで戻す commit は、初回の値を残す（やり直しで上書きしない）
    if not BEFORE_FILE.exists():
        BEFORE_FILE.parent.mkdir(parents=True, exist_ok=True)
        _ = BEFORE_FILE.write_text(f"{head}\n", encoding="utf-8")
    state = "up_to_date"
    if head != remote:
        result = call_tool("update_server", deadline.remaining())
        state = str(result["state"])
        print(f"{result['output']}")
    if state == "migration_required":
        msg = "設定の移し替えが要るため、再起動していません"
        raise StepFailedError(msg)
    # 取り込む commit が無い: プロセスだけが更新前のため、依存を合わせて再起動する
    if state == "up_to_date":
        _ = run([UV, "sync", "--extra", "server"], deadline, limit=None)
        check_migrations(deadline)
        print(f"{call_tool('restart_server', deadline.remaining())['output']}")
    wait_until(updated=True, deadline=deadline)


def main() -> int:
    """稼働中のプロセスの判定 → 前提確認 → 計画 → 適用の順に、結果を 1 行ずつ出す。"""
    arguments = sys.argv[1:]
    if arguments not in ([], ["--dry-run"]):
        print(f"前提確認: failed\n受け付けない引数です: {arguments}")
        return 1
    deadline = Deadline()
    step = "稼働中のプロセス"
    try:
        updated = is_updated(deadline)
        # 更新前のプロセスは missing で出す
        print(f"{step}: {'ok' if updated else 'missing'}")
        if updated:
            print("サーバーの更新: skipped")
            return 0
        step = "前提確認"
        head, remote = check_premise(deadline)
        print(f"{step}: ok")
        print(f"クローン: {head}\norigin/{BRANCH}: {remote}")
        step = "サーバーの更新"
        if not arguments:
            apply(head, remote, deadline)
        print(f"{step}: changed")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
