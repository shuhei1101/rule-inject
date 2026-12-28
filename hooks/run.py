"""フックの起動。src/ を import の探索に追加し、引数で指したフックを動かす。

Usage:
python3 hooks/run.py rule_guide
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import cast

# フックの Python の最低のバージョン（これより古い python3 ではパッケージを import しない）
MIN_PYTHON = (3, 12)
# バージョンが足りないことを通知できる出来事（ほかの出来事は additionalContext を持たない）
NOTICE_EVENTS = ("PreToolUse", "PostToolUse", "SessionStart")
# バージョンが足りなくても通知を返却しないフック（同じ SessionStart の work_rules が通知する）
SILENT_HOOKS = ("sweep_read", "start_server")
LOG_FILE_SUFFIX = "_rule-inject.log"


def _log_dir() -> Path:
    """既定のログのフォルダを決める（設定ファイルは読まない。パッケージを使用しない、古いバージョンでも読める記法）。"""
    state_home = os.environ.get("XDG_STATE_HOME") or "~/.local/state"
    return Path(state_home).expanduser() / "rule-inject" / "logs"


def _report_old_python(hook_name: str) -> int:
    """バージョンが足りないことを通知し、ログへ 1 行書き込んで終える。"""
    major, minor, micro = sys.version_info[:3]
    required = f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]}"
    reason = (
        f"フックには Python {required} 以上が要ります（動いた python3 は {major}.{minor}.{micro}）"
    )
    try:
        payload = cast("object", json.load(sys.stdin))
    except ValueError:
        payload = None
    # オブジェクトでない入力からは何も取り出さない
    fields = cast("dict[str, object]", payload) if isinstance(payload, dict) else {}
    session_id = fields.get("session_id")
    event = fields.get("hook_event_name")
    # ログへ書き込めなければ、同じ 1 行を標準エラー出力へ出す
    # datetime.UTC は 3.11 以降のため、古いバージョンでも読める timezone.utc を使用する
    now = datetime.now(timezone.utc)  # noqa: UP017
    line = json.dumps(
        {
            "time": now.isoformat(),
            "component": hook_name,
            "session_id": session_id,
            "operation": "unexpected",
            "path": sys.executable,
            "reason": reason,
        },
        ensure_ascii=False,
    )
    try:
        folder = _log_dir()
        folder.mkdir(parents=True, exist_ok=True)
        # 今日（UTC）の日付のログのファイルに書き込む
        with (folder / f"{now:%Y%m%d}{LOG_FILE_SUFFIX}").open("a", encoding="utf-8") as log_file:
            log_file.write(line + "\n")
    except OSError:
        print(line, file=sys.stderr)
    # additionalContext を持てる出来事にだけ通知する（それ以外の出来事は黙って終える）
    # sweep_read・start_server は同じ SessionStart の work_rules が通知するため、通知を重ねない
    if event in NOTICE_EVENTS and hook_name not in SILENT_HOOKS:
        output = {
            "hookSpecificOutput": {"hookEventName": event, "additionalContext": reason + "。"}
        }
        print(json.dumps(output))
    return 0


def main(argv: list[str]) -> int:
    """引数で指したフックを動かして終了コードを返却する（常に 0）。"""
    if tuple(sys.version_info[:2]) < MIN_PYTHON:
        return _report_old_python(argv[0])
    # バージョンを確認した後で、同梱のパッケージを import できるようにする
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from rule_inject.hooks import find_hook, run_hook

    spec = find_hook(argv[0])
    if spec is None:
        raise KeyError(argv[0])
    return run_hook(
        spec.component,
        spec.handle,
        spec.on_unexpected,
        pick_limit=spec.pick_limit,
        on_timeout=spec.on_timeout,
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
