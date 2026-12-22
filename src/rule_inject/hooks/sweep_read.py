"""既読の記録の掃除（SessionStart）。保持期間を過ぎた記録ファイルと古いログを削除する。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import cast

from rule_inject.features.record import is_valid_session_id, sweep_records
from rule_inject.hooks._runner import SessionStartPayload, log_failure, log_settings_failure
from rule_inject.shared.errors import SettingsReadError
from rule_inject.shared.json_types import JsonObject
from rule_inject.shared.logger import (
    Component,
    LogOperation,
    delete_legacy_log,
    sweep_logs,
)
from rule_inject.shared.settings import load_settings


def sweep_read(payload: JsonObject, env: Mapping[str, str]) -> None:
    """保持期間を過ぎた記録ファイル・変更前のログ・保持日数を過ぎたログを削除し、失敗をログへ書き込む。"""
    session_id = cast("SessionStartPayload", payload).get("session_id")
    # 形式に合わない session_id では、始まったセッションを見分けられないため何も削除しない
    if not is_valid_session_id(session_id):
        return
    # 設定ファイルが読めなければ、既定値でも動かさず、ログに書き込んで何も削除しない
    try:
        settings = load_settings(env)
    except SettingsReadError as exc:
        log_settings_failure(Component.SWEEP_READ, exc, env, session_id)
        return
    state_folder = settings.state_dir
    log_folder = settings.log_dir
    # 保持期間を過ぎた別のセッションの記録ファイルを削除する
    for record_failure in sweep_records(
        state_folder, session_id, retention_days=settings.record_retention_days
    ):
        log_failure(
            Component.SWEEP_READ, LogOperation.DELETE_RECORD, record_failure, log_folder, session_id
        )
    # 記録フォルダに残った変更前のログを削除する
    legacy_failure = delete_legacy_log(state_folder)
    if legacy_failure is not None:
        log_failure(
            Component.SWEEP_READ, LogOperation.DELETE_LOG, legacy_failure, log_folder, session_id
        )
    # 日付が保持日数以上前のログのファイルを削除する
    for sweep_failure in sweep_logs(log_folder, settings.log_retention_days):
        log_failure(
            Component.SWEEP_READ, LogOperation.DELETE_LOG, sweep_failure, log_folder, session_id
        )
