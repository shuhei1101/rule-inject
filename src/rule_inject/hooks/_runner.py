"""フックの標準入出力・想定外の例外・ログの共通処理。"""

# Required を TypedDict が判別できるよう、注釈を文字列にしない
import json
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Literal, Required, TextIO, TypedDict, cast

from rule_inject.features.guidance import INDEX_FAILURE, build_failure_notice
from rule_inject.features.record.service import is_valid_session_id
from rule_inject.hooks._time_limit import time_limit
from rule_inject.shared.errors import (
    HookTimeoutError,
    IndexReadError,
    PromptLoadError,
    RuleInjectError,
    SettingsReadError,
    describe,
)
from rule_inject.shared.json_types import JsonObject
from rule_inject.shared.logger import Component, LogOperation, log_file_path, write_log
from rule_inject.shared.paths import default_log_dir
from rule_inject.shared.settings import load_settings, load_timeouts
from rule_inject.shared.timeouts import TimeLimit, Timeouts

# 設定ファイルを読めなかったときに `build_failure_notice` へ引き渡す 1 文のプロンプトの名前
SETTINGS_FAILURE_SUMMARY = "settings-unreadable"


class HookPayloadBase(TypedDict):
    """全ての出来事の入力に共通のキー。`hook_event_name` は出来事ごとの型が持つ。"""

    session_id: str
    cwd: str


class SessionStartPayload(HookPayloadBase):
    """SessionStart のフックが標準入力で受ける JSON。"""

    hook_event_name: Literal["SessionStart"]
    # セッションを始めたきっかけ
    source: Literal["startup", "resume", "clear", "compact"]


class PreToolUseOutput(TypedDict, total=False):
    """PreToolUse の `hookSpecificOutput`。"""

    hookEventName: Required[Literal["PreToolUse"]]
    additionalContext: str
    # ツールの呼び出しを許可するか止めるか
    permissionDecision: Literal["allow", "deny"]
    permissionDecisionReason: str
    # 書き換えたツールの入力
    updatedInput: JsonObject


class PostToolUseOutput(TypedDict):
    """PostToolUse の `hookSpecificOutput`。"""

    hookEventName: Literal["PostToolUse"]
    additionalContext: str


class SessionStartOutput(TypedDict):
    """SessionStart の `hookSpecificOutput`。"""

    hookEventName: Literal["SessionStart"]
    additionalContext: str


class HookOutput(TypedDict):
    """フックが標準出力へ出す JSON。"""

    hookSpecificOutput: PreToolUseOutput | PostToolUseOutput | SessionStartOutput


# 入力の JSON と環境変数を受け、標準出力へ返却する JSON（無ければ None）を返却する
type HookHandler = Callable[[JsonObject, Mapping[str, str]], HookOutput | None]
# 想定外の例外の文面とログの場所から、通知の JSON（無ければ None）を作る
type UnexpectedNotifier = Callable[[str, Path], HookOutput | None]
# 使用するタイムアウトから、フックの処理時間の上限を選ぶ
type LimitPicker = Callable[[Timeouts], TimeLimit]


def log_failure(
    component: Component,
    operation: LogOperation,
    failure: RuleInjectError,
    log_folder: Path,
    session_id: str | None,
) -> None:
    """プラグインの例外が持つ場所と理由を、ログへ 1 行書き込む。"""
    write_log(
        log_folder,
        component=component,
        operation=operation,
        reason=failure.reason,
        session_id=session_id,
        path=failure.path,
    )


def log_settings_failure(
    component: Component,
    error: SettingsReadError,
    env: Mapping[str, str],
    session_id: str | None,
) -> Path:
    """設定ファイルを読めなかったことを既定のログのフォルダへ書き込み、そのログのファイルの場所を返却する。"""
    # 設定ファイルの `global.log_dir` は読めないため、既定のログのフォルダへ書き込む
    log_folder = default_log_dir(env)
    log_failure(component, LogOperation.READ_SETTINGS, error, log_folder, session_id)
    return log_file_path(log_folder, datetime.now(UTC).date())


def settings_failure_notice(
    component: Component,
    error: SettingsReadError,
    env: Mapping[str, str],
    session_id: str | None,
) -> str:
    """設定ファイルを読めなかったことをログへ書き込み、場所と理由とログの場所を記載した通知の文を返却する。"""
    log_path = log_settings_failure(component, error, env, session_id)
    return build_failure_notice(SETTINGS_FAILURE_SUMMARY, [error], log_path)


def index_failure_notice(
    component: Component,
    failures: Sequence[IndexReadError],
    log_folder: Path,
    log_path: Path,
    session_id: str | None,
) -> str | None:
    """読み込めない索引とスキップしたエントリをログへ書き込み、通知の文を返却する（失敗が無ければ None）。"""
    if not failures:
        return None
    for failure in failures:
        log_failure(component, LogOperation.READ_INDEX, failure, log_folder, session_id)
    return build_failure_notice(INDEX_FAILURE, failures, log_path)


def _log_folder(env: Mapping[str, str]) -> Path:
    """ログのフォルダを返却する。設定ファイルが読めなければ既定のログのフォルダにする。"""
    try:
        return load_settings(env).log_dir
    except SettingsReadError:
        return default_log_dir(env)


def _log_prompt_failure(
    component: Component, error: PromptLoadError, env: Mapping[str, str], session_id: str | None
) -> None:
    """プロンプトファイルを読めなかったことをログへ書き込む。"""
    log_failure(component, LogOperation.READ_PROMPT, error, _log_folder(env), session_id)


def _log_unexpected(
    component: Component, error: Exception, env: Mapping[str, str], session_id: str | None
) -> tuple[str, Path]:
    """想定外の例外をログへ書き込み、文面とログのファイルの場所を返却する。"""
    log_folder = _log_folder(env)
    reason = describe(error)
    write_log(
        log_folder,
        component=component,
        operation=LogOperation.UNEXPECTED,
        reason=reason,
        session_id=session_id,
    )
    return reason, log_file_path(log_folder, datetime.now(UTC).date())


def _create_notice(
    component: Component,
    create: Callable[[], HookOutput | None],
    env: Mapping[str, str],
    session_id: str | None,
) -> HookOutput | None:
    """失敗の通知を作る。作れなければログにだけ書き込んで None を返却する。"""
    try:
        return create()
    except PromptLoadError as exc:
        _log_prompt_failure(component, exc, env, session_id)
    except Exception as exc:  # noqa: BLE001 -- フックの最上位。操作を止めないため全ての例外を捕まえる
        _log_unexpected(component, exc, env, session_id)
    return None


def run_hook(
    component: Component,
    handle: HookHandler,
    on_unexpected: UnexpectedNotifier,
    *,
    pick_limit: LimitPicker,
    on_timeout: HookHandler | None = None,
    stdin: TextIO = sys.stdin,
    stdout: TextIO = sys.stdout,
    env: Mapping[str, str] = os.environ,
) -> int:
    """標準入力を読んで上限の時間内で処理を呼び、結果を標準出力へ出す。時間切れと想定外の例外も捕まえて 0 を返却する。"""
    session_id: str | None = None
    payload: JsonObject | None = None
    try:
        # 設定ファイルを読めなければ既定値の上限にする（理由の通知とログは handle が受け持つ）
        timeouts, _ = load_timeouts(env)
        with time_limit(pick_limit(timeouts)):
            # Claude Code はオブジェクトを指定する
            payload = cast("JsonObject", json.load(stdin))
            raw_session_id = payload.get("session_id")
            session_id = raw_session_id if is_valid_session_id(raw_session_id) else None
            output = handle(payload, env)
    except HookTimeoutError as exc:
        # 時間切れ: ログに書き込み、時間切れの後の処理か、想定外の例外と同じ通知の結果を出す
        log_folder = _log_folder(env)
        log_failure(component, LogOperation.HOOK_TIMEOUT, exc, log_folder, session_id)
        # 入力を読み込む前に時間切れになったときは、時間切れの後の処理へ引き渡す入力が無い
        if on_timeout is not None and payload is not None:
            create = partial(on_timeout, payload, env)
        else:
            log_path = log_file_path(log_folder, datetime.now(UTC).date())
            create = partial(on_unexpected, exc.reason, log_path)
        output = _create_notice(component, create, env, session_id)
    except PromptLoadError as exc:
        # 文面のプロンプトファイルが読めない: 通知の文面も作れないため、ログにだけ書き込んで何も出さない
        _log_prompt_failure(component, exc, env, session_id)
        output = None
    except Exception as exc:  # noqa: BLE001 -- フックの最上位。操作を止めないため全ての例外を捕まえる
        # 想定外の例外はログに書き込み、通知の文面を返却する
        reason, log_path = _log_unexpected(component, exc, env, session_id)
        output = _create_notice(
            component, partial(on_unexpected, reason, log_path), env, session_id
        )
    if output is not None:
        stdout.write(json.dumps(output) + "\n")
    return 0
