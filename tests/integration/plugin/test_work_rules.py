"""圧縮の後の通知（SessionStart フック）の結合テスト。"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast

from rule_inject.shared.json_types import JsonObject

if TYPE_CHECKING:
    from tests.json_tree import JsonTree


def test_normal(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., JsonObject],
    write_record: Callable[[Sequence[str]], Path],
    write_guided: Callable[..., Path],
) -> None:
    """圧縮の後でなければ、記録を削除せず何も出力しない（正常系）。"""
    # 準備
    record_file = write_record(["/r/a.md"])
    guided_file = write_guided(["/r/b.md"])
    payload = hook_payload("SessionStart", source="startup")
    # 実行
    completed = run_hook("work_rules", payload)
    # 検証
    assert record_file.exists()
    assert guided_file.exists()
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_normal_when_compact(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., JsonObject],
    write_record: Callable[..., Path],
    write_guided: Callable[..., Path],
    write_history: Callable[..., Path],
) -> None:
    """圧縮の後に、そのセッションの既読の記録ファイルと案内済みの記録ファイルだけを削除する（正常系）。"""
    # 準備
    record_file = write_record(["/r/a.md"])
    other_record = write_record(["/r/a.md"], name="other")
    guided_file = write_guided(["/r/b.md"])
    other_guided = write_guided(["/r/b.md"], name="other")
    history_file = write_history()
    history_text = history_file.read_text(encoding="utf-8")
    payload = hook_payload("SessionStart", source="compact")
    # 実行
    completed = run_hook("work_rules", payload)
    # 検証
    assert not record_file.exists()
    assert not guided_file.exists()
    assert history_file.read_text(encoding="utf-8") == history_text
    assert other_record.exists()
    assert other_guided.exists()
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_normal_when_no_record_after_compact(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """圧縮の後でも、記録ファイルが無ければ何も出力しない（正常系）。"""
    # 準備
    payload = hook_payload("SessionStart", source="compact")
    # 実行
    completed = run_hook("work_rules", payload)
    # 検証
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_error_when_record_undeletable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., JsonObject],
    write_record: Callable[[Sequence[str]], Path],
    state_dir: Path,
    log_folder: Path,
    unwritable: Callable[[Path, int], Path],
) -> None:
    """圧縮の後に記録ファイルを削除できないとき、削除できなかったことを通知する（異常系）。"""
    # 準備
    record_file = write_record(["/r/a.md"])
    unwritable(state_dir, 0o555)
    log_folder.mkdir()
    unwritable(log_folder, 0o555)
    payload = hook_payload("SessionStart", source="compact")
    # 実行
    completed = run_hook("work_rules", payload)
    # 検証
    context = str(
        cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]["additionalContext"]
    )
    assert "削除できませんでした" in context
    assert str(record_file) in context
    assert str(log_folder / f"{datetime.now(UTC):%Y%m%d}_rule-inject.log") in context
    assert "空の内容で作り" not in context
    assert completed.stderr.count('"operation": "delete_record"') == 1
    assert record_file.exists()
    assert completed.returncode == 0


def test_error_when_settings_unreadable(
    tmp_path: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., JsonObject],
    default_state_folder: Path,
    session_id: str,
    read_default_log: Callable[[], list[JsonObject]],
) -> None:
    """圧縮の後に設定ファイルが読めないとき、何も削除せずに理由を通知する（異常系）。"""
    # 準備
    missing = tmp_path / "config" / "missing.yaml"
    record_file = default_state_folder / f"{session_id}.txt"
    record_file.parent.mkdir(parents=True)
    record_file.write_text("/r/a.md\n", encoding="utf-8")
    payload = hook_payload("SessionStart", source="compact")
    # 実行
    completed = run_hook(
        "work_rules", payload, no_config=True, extra_env={"RULE_INJECT_CONFIG": str(missing)}
    )
    # 検証
    context = str(
        cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]["additionalContext"]
    )
    assert str(missing) in context
    assert "FileNotFoundError" in context
    assert "空の内容で作り" not in context
    assert record_file.exists()
    logged = read_default_log()
    assert [entry["operation"] for entry in logged] == ["read_settings"]
    assert completed.returncode == 0


def test_error_when_prompt_unreadable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., JsonObject],
    write_record: Callable[[Sequence[str]], Path],
    state_dir: Path,
    unwritable: Callable[[Path, int], Path],
    plugin_copy: Path,
    remove_hook_prompt: Callable[[str], Path],
    read_log: Callable[[], list[JsonObject]],
) -> None:
    """圧縮の後に記録を削除できず、通知のプロンプトファイルも読めないときは何も出力せず、ログへ記録する（異常系）。"""
    # 準備
    write_record(["/r/a.md"])
    unwritable(state_dir, 0o555)
    removed = remove_hook_prompt("compact-leftover")
    payload = hook_payload("SessionStart", source="compact")
    # 実行
    completed = run_hook("work_rules", payload, plugin_root=plugin_copy)
    # 検証
    assert completed.stdout == ""
    logged = read_log()
    assert [entry["operation"] for entry in logged] == ["delete_record", "read_prompt"]
    assert logged[1]["path"] == str(removed)
    assert completed.returncode == 0


def test_error_when_session_id_invalid(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., JsonObject],
    state_dir: Path,
) -> None:
    """圧縮の後でも、`session_id` が形式に合わないときは何も削除しない（異常系）。"""
    # 準備
    state_dir.mkdir(parents=True, exist_ok=True)
    outside_record = state_dir.parent / "x.txt"
    outside_guided = state_dir.parent / "x.guided.txt"
    outside_record.write_text("/r/a.md\n", encoding="utf-8")
    outside_guided.write_text("/r/b.md\n", encoding="utf-8")
    payload = hook_payload("SessionStart", source="compact", session_id="../x")
    # 実行
    completed = run_hook("work_rules", payload)
    # 検証
    assert outside_record.exists()
    assert outside_guided.exists()
    assert completed.stdout == ""
    assert completed.returncode == 0
