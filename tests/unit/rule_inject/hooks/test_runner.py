"""hooks/_runner.py の単体テスト。"""

from __future__ import annotations

import io
import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast

from rule_inject.features.guidance import INDEX_FAILURE, build_failure_notice
from rule_inject.hooks import _runner
from rule_inject.hooks._runner import (
    HookOutput,
    index_failure_notice,
    log_settings_failure,
    run_hook,
)
from rule_inject.shared.errors import (
    IndexReadError,
    PromptLoadError,
    RecordWriteError,
    SettingsReadError,
)
from rule_inject.shared.json_types import JsonObject
from rule_inject.shared.logger import Component, LogOperation

if TYPE_CHECKING:
    from tests.json_tree import JsonTree


OUTPUT: HookOutput = {
    "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "案内"}
}


def _handle_output(payload: JsonObject, env: Mapping[str, str]) -> HookOutput:
    """出力する JSON を返却する処理。"""
    return OUTPUT


def _handle_none(payload: JsonObject, env: Mapping[str, str]) -> None:
    """出すものが無い処理。"""
    return


def _handle_error(payload: JsonObject, env: Mapping[str, str]) -> None:
    """想定外の例外を送出する処理。"""
    msg = "boom"
    raise RuntimeError(msg)


def _handle_prompt_error(payload: JsonObject, env: Mapping[str, str]) -> None:
    """プロンプトファイルを読めない処理。"""
    msg = "/p/a.yaml"
    raise PromptLoadError(msg, "FileNotFoundError: 無い")


def _notice_prompt_error(message: str, log_path: Path) -> HookOutput:
    """通知のプロンプトファイルを読めない通知方法。"""
    msg = "/p/unexpected.yaml"
    raise PromptLoadError(msg, "FileNotFoundError: 無い")


def _notice_of_unexpected(message: str, log_path: Path) -> HookOutput:
    """想定外の例外の文面とログの場所を記載した通知を作る。"""
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "additionalContext": f"{message} / {log_path}",
        }
    }


def test_run_hook(hook_env: dict[str, str], session_id: str) -> None:
    """処理の結果を出す（正常系）。"""
    # 準備
    stdin = io.StringIO(json.dumps({"session_id": session_id}))
    stdout = io.StringIO()
    # 実行
    code = run_hook(
        Component("rule_guide"),
        _handle_output,
        _notice_of_unexpected,
        stdin=stdin,
        stdout=stdout,
        env=hook_env,
    )
    # 検証
    assert code == 0
    assert cast("JsonTree", json.loads(stdout.getvalue())) == OUTPUT


def test_run_hook_when_none(hook_env: dict[str, str], session_id: str) -> None:
    """出すものが無ければ何も出さない（正常系）。"""
    # 準備
    stdin = io.StringIO(json.dumps({"session_id": session_id}))
    stdout = io.StringIO()
    # 実行
    code = run_hook(
        Component("rule_guide"),
        _handle_none,
        _notice_of_unexpected,
        stdin=stdin,
        stdout=stdout,
        env=hook_env,
    )
    # 検証
    assert code == 0
    assert stdout.getvalue() == ""


def test_run_hook_when_unexpected(
    hook_env: dict[str, str],
    session_id: str,
    log_folder: Path,
    read_daily_log: Callable[[], list[JsonTree]],
) -> None:
    """想定外の例外を捕まえる（正常系）。"""
    # 準備
    stdin = io.StringIO(json.dumps({"session_id": session_id}))
    stdout = io.StringIO()
    # 実行
    code = run_hook(
        Component("rule_guide"),
        _handle_error,
        _notice_of_unexpected,
        stdin=stdin,
        stdout=stdout,
        env=hook_env,
    )
    # 検証
    assert code == 0
    logged = read_daily_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "unexpected"
    assert logged[0]["component"] == "rule_guide"
    context = cast("JsonTree", json.loads(stdout.getvalue()))["hookSpecificOutput"][
        "additionalContext"
    ]
    assert str(log_folder / f"{datetime.now(UTC):%Y%m%d}_rule-inject.log") in context


def test_run_hook_when_unexpected_and_settings_unreadable(
    unreadable_env: Callable[[str], dict[str, str]],
    session_id: str,
    read_default_log: Callable[[], list[JsonTree]],
) -> None:
    """設定ファイルが読めなくても想定外の例外を既定のログのフォルダへ書き込む（正常系）。"""
    # 準備
    env = unreadable_env("broken")
    stdin = io.StringIO(json.dumps({"session_id": session_id}))
    stdout = io.StringIO()
    # 実行
    code = run_hook(
        Component("rule_guide"),
        _handle_error,
        _notice_of_unexpected,
        stdin=stdin,
        stdout=stdout,
        env=env,
    )
    # 検証
    assert code == 0
    logged = read_default_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "unexpected"


def test_run_hook_when_prompt_unreadable(
    hook_env: dict[str, str],
    session_id: str,
    read_daily_log: Callable[[], list[JsonTree]],
) -> None:
    """処理のプロンプトファイルが読めなければ何も出さずにログへ書き込む（異常系）。"""
    # 準備
    stdin = io.StringIO(json.dumps({"session_id": session_id}))
    stdout = io.StringIO()
    notified: list[str] = []

    def notice(message: str, log_path: Path) -> HookOutput:
        notified.append(message)
        return _notice_of_unexpected(message, log_path)

    # 実行
    code = run_hook(
        Component("rule_guide"),
        _handle_prompt_error,
        notice,
        stdin=stdin,
        stdout=stdout,
        env=hook_env,
    )
    # 検証
    assert code == 0
    assert stdout.getvalue() == ""
    assert notified == []
    logged = read_daily_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "read_prompt"
    assert logged[0]["path"] == "/p/a.yaml"


def test_run_hook_when_notice_prompt_unreadable(
    hook_env: dict[str, str],
    session_id: str,
    read_daily_log: Callable[[], list[JsonTree]],
) -> None:
    """想定外の例外の通知のプロンプトファイルが読めなければ何も出さない（異常系）。"""
    # 準備
    stdin = io.StringIO(json.dumps({"session_id": session_id}))
    stdout = io.StringIO()
    # 実行
    code = run_hook(
        Component("rule_guide"),
        _handle_error,
        _notice_prompt_error,
        stdin=stdin,
        stdout=stdout,
        env=hook_env,
    )
    # 検証
    assert code == 0
    assert stdout.getvalue() == ""
    operations = sorted(entry["operation"] for entry in read_daily_log())
    assert operations == ["read_prompt", "unexpected"]


def test_log_settings_failure(
    xdg_state_home: Path,
    default_log_folder: Path,
    session_id: str,
    read_default_log: Callable[[], list[JsonTree]],
) -> None:
    """既定のログのフォルダへ書き込む（正常系）。"""
    # 準備
    error = SettingsReadError("/c/settings.yaml", "FileNotFoundError: 無い")
    env = {"XDG_STATE_HOME": str(xdg_state_home)}
    # 実行
    result = log_settings_failure(Component("rule_guide"), error, env, session_id)
    # 検証
    assert result == default_log_folder / f"{datetime.now(UTC):%Y%m%d}_rule-inject.log"
    logged = read_default_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "read_settings"
    assert logged[0]["path"] == "/c/settings.yaml"
    assert "FileNotFoundError" in logged[0]["reason"]


def test_index_failure_notice(
    tmp_path: Path,
    session_id: str,
    read_logs_in: Callable[[Path], list[JsonTree]],
) -> None:
    """失敗をログへ書き込んで通知の文を返却する（正常系）。"""
    # 準備
    log_folder = tmp_path / "logs"
    log_path = log_folder / "20261218_rule-inject.log"
    failures = [
        IndexReadError("/p/a.yaml", "FileNotFoundError: 無い"),
        IndexReadError("/p/b.yaml", "YAMLError: 解釈できない"),
    ]
    # 実行
    result = index_failure_notice(
        Component("rule_guide"), failures, log_folder, log_path, session_id
    )
    # 検証
    assert result == build_failure_notice(INDEX_FAILURE, failures, log_path)
    logged = read_logs_in(log_folder)
    assert [line["operation"] for line in logged] == ["read_index", "read_index"]
    assert [line["path"] for line in logged] == ["/p/a.yaml", "/p/b.yaml"]
    assert [line["reason"] for line in logged] == [
        "FileNotFoundError: 無い",
        "YAMLError: 解釈できない",
    ]
    assert all(line["session_id"] == session_id for line in logged)


def test_index_failure_notice_when_none(tmp_path: Path, session_id: str) -> None:
    """失敗が無ければ何も書き込まない（正常系）。"""
    # 準備
    log_folder = tmp_path / "logs"
    # 実行
    result = index_failure_notice(
        Component("rule_guide"), [], log_folder, log_folder / "x.log", session_id
    )
    # 検証
    assert result is None
    assert not log_folder.exists()


def test_log_failure(
    tmp_path: Path,
    session_id: str,
    read_logs_in: Callable[[Path], list[JsonTree]],
) -> None:
    """失敗の場所と理由を 1 行書き込む（正常系）。"""
    # 準備
    log_folder = tmp_path / "logs"
    failure = RecordWriteError("/s/a.discarded.txt", "PermissionError: 書き込めない")
    # 実行
    _runner.log_failure(
        Component.WORK_RULES, LogOperation.WRITE_RECORD, failure, log_folder, session_id
    )
    # 検証
    logged = read_logs_in(log_folder)
    assert len(logged) == 1
    assert logged[0]["component"] == "work_rules"
    assert logged[0]["operation"] == "write_record"
    assert logged[0]["path"] == "/s/a.discarded.txt"
    assert logged[0]["reason"] == "PermissionError: 書き込めない"
    assert logged[0]["session_id"] == session_id
