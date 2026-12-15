"""圧縮の後の通知（SessionStart）。圧縮の後にそのセッションの既読の記録と案内済みの記録を削除し、削除できなかった記録と設定ファイルが読めない理由を通知する。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import cast

from rule_inject.features.record import delete_guided, delete_record, is_valid_session_id
from rule_inject.hooks._runner import HookOutput, SessionStartPayload, settings_failure_notice
from rule_inject.shared.errors import RecordDeleteError, SettingsReadError
from rule_inject.shared.json_types import JsonObject
from rule_inject.shared.logger import Component, LogOperation, log_file_path, write_log
from rule_inject.shared.prompts import load_hook_prompt
from rule_inject.shared.settings import load_settings

COMPACT_SOURCE = "compact"
# 削除できなかった既読の記録を通知する文面のプロンプトの名前（変数 `record`・`log`）
LEFTOVER_NOTICE = "compact-leftover"


def work_rules(payload: JsonObject, env: Mapping[str, str]) -> HookOutput | None:
    """圧縮の後に記録を削除し、削除できなかった記録か設定ファイルが読めない理由を通知する。通知が無ければ None を返却する。"""
    hook_input = cast("SessionStartPayload", payload)
    session_id = hook_input.get("session_id")
    # 圧縮の後に始まったときだけ削除する。それ以外は設定ファイルも読まずに何も返却しない
    if hook_input.get("source") != COMPACT_SOURCE or not is_valid_session_id(session_id):
        return None
    try:
        settings = load_settings(env)
    except SettingsReadError as exc:
        # 設定ファイルが読めなければ、既定値でも動かさず、何も削除せずに理由を通知する
        notice = settings_failure_notice(Component.WORK_RULES, exc, env, session_id)
        return _context(notice)
    leftovers: list[str] = []
    # 片方が削除できなくても、もう片方を削除する（既読の履歴は残す）
    for delete in (delete_record, delete_guided):
        try:
            delete(settings.state_dir, session_id)
        except RecordDeleteError as exc:
            write_log(
                settings.log_dir,
                component=Component.WORK_RULES,
                operation=LogOperation.DELETE_RECORD,
                reason=exc.reason,
                session_id=session_id,
                path=exc.path,
            )
            leftovers.append(exc.path)
    # 削除できなかった記録があるか
    if not leftovers:
        # 無い: 通知することが無い
        return None
    # ある: 記録ファイルとログの場所を通知する
    log_path = log_file_path(settings.log_dir, datetime.now(UTC).date())
    return _context(
        load_hook_prompt(LEFTOVER_NOTICE, {"record": ", ".join(leftovers), "log": log_path})
    )


def _context(text: str) -> HookOutput:
    """SessionStart の additionalContext の出力にする。"""
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
