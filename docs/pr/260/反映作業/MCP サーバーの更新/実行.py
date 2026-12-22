"""rule-inject の MCP サーバーへ、develop の commit を取り込んで起動し直す。"""

from __future__ import annotations

import json
import os
import sys

# __pycache__ を作らない指定を、共通の処理の import より先に行う
sys.dont_write_bytecode = True

from _common import (  # noqa: E402
    BRANCH,
    REFLECTION_REF,
    SERVER_CONFIG,
    SERVICE,
    UV,
    Deadline,
    StepFailedError,
    call_tool,
    check_clone,
    fetch_change,
    is_stopped,
    run,
    wait_until,
    wait_updated,
)


def check_premise(deadline: Deadline) -> tuple[str, str]:
    """クローンの状態と、作業 PR が develop へ入ったことを確認し、クローンと上流の commit を返却する。"""
    check_clone(deadline)
    change = fetch_change(deadline)
    # 切り戻しで起動する commit
    print(f"切り戻し先: {run(['git', 'rev-parse', f'{change}^1'], deadline)}")
    head = run(["git", "rev-parse", "HEAD"], deadline)
    remote = run(["git", "rev-parse", REFLECTION_REF], deadline)
    # 早送りで取り込めるか
    _ = run(["git", "merge-base", "--is-ancestor", head, remote], deadline)
    return head, remote


def prepare(deadline: Deadline) -> None:
    """依存を同期し、サーバーの設定ファイルの移し替えが要らないことを確認する。"""
    _ = run([UV, "sync", "--extra", "server"], deadline, limit=None)
    plan = run(
        [".venv/bin/python", "-m", "rule_inject.migrate", "--plan"],
        deadline,
        env={**os.environ, "RULE_INJECT_CONFIG": SERVER_CONFIG},
    )
    if json.loads(plan)["migrations"]:
        msg = f"設定の移し替えが要るため、起動し直していません: {plan}"
        raise StepFailedError(msg)


def start(head: str, remote: str, deadline: Deadline) -> None:
    """停止しているサーバーを、クローンへ上流の commit を取り込んでから起動する。"""
    if head != remote:
        _ = run(["git", "merge", "--ff-only", REFLECTION_REF], deadline)
    prepare(deadline)
    _ = run(["systemctl", "--user", "start", SERVICE], deadline, limit=None)


def restart(head: str, remote: str, deadline: Deadline) -> None:
    """クローンが遅れていれば更新のツール、最新なら依存の同期と再起動のツールで再起動する。"""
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
        prepare(deadline)
        print(f"{call_tool('restart_server', deadline.remaining())['output']}")


def main() -> int:
    """稼働中のプロセスの判定 → 前提確認 → 計画 → 適用の順に、結果を 1 行ずつ出す。"""
    arguments = sys.argv[1:]
    if arguments not in ([], ["--dry-run"]):
        print(f"前提確認: failed\n受け付けない引数です: {arguments}")
        return 1
    deadline = Deadline()
    step = "稼働中のプロセス"
    try:
        stopped = is_stopped(deadline)
        # 稼働中のユニットは、起動の途中でも応答するまで待ってから判定する
        updated = not stopped and wait_updated(deadline)
        if updated:
            print(f"{step}: ok\nサーバーの更新: skipped")
            return 0
        print(f"{step}: missing（{'停止中' if stopped else '更新前'}）")
        step = "前提確認"
        head, remote = check_premise(deadline)
        print(f"{step}: ok")
        print(f"クローン: {head}\norigin/{BRANCH}: {remote}")
        step = "サーバーの起動" if stopped else "サーバーの更新"
        if not arguments:
            (start if stopped else restart)(head, remote, deadline)
            wait_until(updated=True, deadline=deadline)
        print(f"{step}: changed")
    except StepFailedError as exc:
        print(f"{step}: failed\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
