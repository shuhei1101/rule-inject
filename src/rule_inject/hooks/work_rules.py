"""圧縮の後の通知（SessionStart）。圧縮の後にそのセッションの既読の記録と案内済みの記録を削除して、捨てた既読の行を破棄の記録に残し、削除できなかった記録と設定ファイルが読めない理由を通知する。"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from rule_inject.features.record import (
    append_discarded,
    delete_guided,
    delete_record,
    is_valid_session_id,
    list_read_entries,
    list_remaining_records,
)
from rule_inject.hooks._runner import (
    HookOutput,
    SessionStartPayload,
    log_failure,
    settings_failure_notice,
)
from rule_inject.shared.errors import (
    RecordDeleteError,
    RecordReadError,
    RecordWriteError,
    SettingsReadError,
)
from rule_inject.shared.json_types import JsonObject
from rule_inject.shared.logger import Component, LogOperation, log_file_path
from rule_inject.shared.prompts import load_hook_prompt
from rule_inject.shared.settings import Settings, load_settings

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
    # 片方が削除できなくても、もう片方を削除する（既読の履歴は残す）
    results = (
        _discard_read_record(settings, session_id),
        _delete_or_log(delete_guided, settings, session_id),
    )
    leftovers = [path for path in results if path is not None]
    # 削除できなかった記録があるか
    if not leftovers:
        # 無い: 通知することが無い
        return None
    # ある: 記録ファイルとログの場所を通知する
    return _leftover_output(settings, leftovers)


def notify_leftover(payload: JsonObject, env: Mapping[str, str]) -> HookOutput | None:
    """圧縮の後の通知の処理が時間切れになったときに、残っている記録を通知する。残っていなければ None を返却する。"""
    hook_input = cast("SessionStartPayload", payload)
    session_id = hook_input.get("session_id")
    # 圧縮の後でなければ、残っている記録は破棄の対象でない
    if hook_input.get("source") != COMPACT_SOURCE or not is_valid_session_id(session_id):
        return None
    try:
        settings = load_settings(env)
    except SettingsReadError:
        # 記録フォルダの場所が分からないため、残っているかを確認できない
        return None
    locations = list_remaining_records(settings.state_dir, session_id)
    return _leftover_output(settings, locations) if locations else None


def _leftover_output(settings: Settings, locations: Sequence[str]) -> HookOutput:
    """残った記録の場所とログの場所を記載した通知を作る。"""
    log_path = log_file_path(settings.log_dir, datetime.now(UTC).date())
    return _context(
        load_hook_prompt(LEFTOVER_NOTICE, {"record": ", ".join(locations), "log": log_path})
    )


def _discard_read_record(settings: Settings, session_id: str) -> str | None:
    """既読の記録を削除して、捨てた既読の行を破棄の記録に残す。削除できなければその場所を返却する。"""
    log_folder = settings.log_dir
    try:
        entries = list_read_entries(settings.state_dir, session_id)
    except RecordReadError as exc:
        # 捨てた行が分からなくても、削除は続ける
        log_failure(Component.WORK_RULES, LogOperation.READ_RECORD, exc, log_folder, session_id)
        entries = ()
    leftover = _delete_or_log(delete_record, settings, session_id)
    # 残った記録は次の圧縮でもう 1 回数えるため、削除できたときだけ追記する
    if leftover is not None:
        return leftover
    try:
        append_discarded(settings.state_dir, session_id, entries)
    except RecordWriteError as exc:
        # 削除した記録は戻さない（止める案内が 1 回増えるだけになる）
        log_failure(Component.WORK_RULES, LogOperation.WRITE_RECORD, exc, log_folder, session_id)
    return None


def _delete_or_log(
    delete: Callable[[Path, str], None], settings: Settings, session_id: str
) -> str | None:
    """記録を削除する。削除できなければログへ書き込み、その場所を返却する。"""
    try:
        delete(settings.state_dir, session_id)
    except RecordDeleteError as exc:
        log_failure(
            Component.WORK_RULES, LogOperation.DELETE_RECORD, exc, settings.log_dir, session_id
        )
        return exc.path
    return None


def _context(text: str) -> HookOutput:
    """SessionStart の additionalContext の出力にする。"""
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
