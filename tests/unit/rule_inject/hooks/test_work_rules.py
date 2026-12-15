"""hooks/work_rules.py の単体テスト。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from rule_inject.hooks._runner import SETTINGS_FAILURE_SUMMARY
from rule_inject.hooks.work_rules import work_rules
from rule_inject.shared.json_types import JsonObject
from rule_inject.shared.prompts import load_hook_prompt


def test_work_rules(
    hook_env: dict[str, str],
    hook_payload: Callable[..., JsonObject],
    write_record: Callable[[Sequence[str]], Path],
    write_guided: Callable[[Sequence[str]], Path],
) -> None:
    """圧縮の後でなければ記録を削除せず、何も返却しない（正常系）。"""
    # 準備
    record_file = write_record(["/r/a.md"])
    guided_file = write_guided(["/r/b.md"])
    payload = hook_payload("SessionStart", source="startup")
    # 実行
    result = work_rules(payload, hook_env)
    # 検証
    assert result is None
    assert record_file.exists()
    assert guided_file.exists()


def test_work_rules_when_undeletable_after_compact(
    hook_env: dict[str, str],
    hook_payload: Callable[..., JsonObject],
    state_dir: Path,
    log_folder: Path,
    write_record: Callable[[Sequence[str]], Path],
    unwritable: Callable[[Path, int], Path],
    read_logs_in: Callable[[Path], list[JsonObject]],
) -> None:
    """圧縮の後に削除できなかった記録を通知する（正常系）。"""
    # 準備
    record_file = write_record(["/r/a.md"])
    unwritable(state_dir, 0o555)
    payload = hook_payload("SessionStart", source="compact")
    # 実行
    result = work_rules(payload, hook_env)
    # 検証
    assert result is not None
    output = result["hookSpecificOutput"]
    assert output["hookEventName"] == "SessionStart"
    log_file = log_folder / f"{datetime.now(UTC):%Y%m%d}_rule-inject.log"
    assert output.get("additionalContext", "") == load_hook_prompt(
        "compact-leftover", {"record": str(record_file), "log": str(log_file)}
    )
    assert record_file.exists()
    logged = read_logs_in(log_folder)
    assert len(logged) == 1
    assert logged[0]["operation"] == "delete_record"


def test_work_rules_when_no_record_after_compact(
    hook_env: dict[str, str],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """圧縮の後でも記録が無ければ何も返却しない（正常系）。"""
    # 準備
    payload = hook_payload("SessionStart", source="compact")
    # 実行
    result = work_rules(payload, hook_env)
    # 検証
    assert result is None


def test_work_rules_when_settings_unreadable_after_compact(
    unreadable_env: Callable[[str], dict[str, str]],
    hook_payload: Callable[..., JsonObject],
    xdg_state_home: Path,
    session_id: str,
    default_log_folder: Path,
    read_default_log: Callable[[], list[JsonObject]],
) -> None:
    """圧縮の後に設定ファイルが読み込めなければ理由を通知する（正常系）。"""
    # 準備
    env = unreadable_env("missing")
    record_file = xdg_state_home / "rule-inject" / f"{session_id}.txt"
    record_file.parent.mkdir(parents=True)
    record_file.write_text("/r/a.md\n", encoding="utf-8")
    payload = hook_payload("SessionStart", source="compact")
    # 実行
    result = work_rules(payload, env)
    # 検証
    assert result is not None
    context = result["hookSpecificOutput"].get("additionalContext", "")
    assert context.startswith(load_hook_prompt(SETTINGS_FAILURE_SUMMARY))
    assert env["RULE_INJECT_CONFIG"] in context
    assert str(default_log_folder / f"{datetime.now(UTC):%Y%m%d}_rule-inject.log") in context
    logged = read_default_log()
    assert len(logged) == 1
    assert logged[0]["operation"] == "read_settings"
    assert record_file.exists()


def test_work_rules_when_settings_unreadable_at_startup(
    unreadable_env: Callable[[str], dict[str, str]],
    hook_payload: Callable[..., JsonObject],
    default_log_folder: Path,
) -> None:
    """圧縮の後でなければ設定ファイルを読み込まない（正常系）。"""
    # 準備
    env = unreadable_env("missing")
    payload = hook_payload("SessionStart", source="startup")
    # 実行
    result = work_rules(payload, env)
    # 検証
    assert result is None
    assert not default_log_folder.exists()


def test_work_rules_when_compact(
    hook_env: dict[str, str],
    hook_payload: Callable[..., JsonObject],
    state_dir: Path,
    session_id: str,
    write_record: Callable[[Sequence[str]], Path],
    write_guided: Callable[[Sequence[str]], Path],
) -> None:
    """圧縮の後にそのセッションの既読の記録と案内済みの記録だけを削除する（正常系）。"""
    # 準備
    record_file = write_record(["/r/a.md"])
    guided_file = write_guided(["/r/b.md"])
    history_file = state_dir / f"{session_id}.history.jsonl"
    history_file.write_text('{"location": "/r/a.md"}\n', encoding="utf-8")
    other_record = state_dir / "other-session.txt"
    other_record.write_text("/r/a.md\n", encoding="utf-8")
    other_guided = state_dir / "other-session.guided.txt"
    other_guided.write_text("/r/b.md\n", encoding="utf-8")
    payload = hook_payload("SessionStart", source="compact")
    # 実行
    result = work_rules(payload, hook_env)
    # 検証
    assert result is None
    assert not record_file.exists()
    assert not guided_file.exists()
    assert history_file.exists()
    assert other_record.exists()
    assert other_guided.exists()


def test_work_rules_when_session_id_invalid(
    hook_env: dict[str, str],
    hook_payload: Callable[..., JsonObject],
    state_dir: Path,
) -> None:
    """session_id が形式に合わなければ何も削除しない（正常系）。"""
    # 準備
    state_dir.mkdir()
    outside_record = state_dir.parent / "x.txt"
    outside_record.write_text("/r/a.md\n", encoding="utf-8")
    outside_guided = state_dir.parent / "x.guided.txt"
    outside_guided.write_text("/r/b.md\n", encoding="utf-8")
    payload = hook_payload("SessionStart", source="compact", session_id="../x")
    # 実行
    result = work_rules(payload, hook_env)
    # 検証
    assert result is None
    assert outside_record.exists()
    assert outside_guided.exists()
