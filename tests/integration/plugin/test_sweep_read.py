"""既読の記録の掃除（SessionStart フック）の結合テスト。"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from tests.json_tree import JsonTree


def test_normal(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    write_record: Callable[..., Path],
    write_guided: Callable[..., Path],
    write_discarded: Callable[..., Path],
    write_history: Callable[..., Path],
    set_age_days: Callable[[Path, int], Path],
    state_dir: Path,
) -> None:
    """保持期間を過ぎた既読の記録ファイル・案内済みの記録ファイル・破棄の記録ファイル・既読の履歴ファイルだけを削除する（正常系）。"""
    # 準備
    expired = set_age_days(write_record(["/r/a.md"], "expired-session"), 11)
    within = set_age_days(write_record(["/r/b.md"], "within-session"), 9)
    expired_guided = set_age_days(write_guided(["/r/a.md"], "expired-session"), 11)
    within_guided = set_age_days(write_guided(["/r/b.md"], "within-session"), 9)
    not_record = state_dir / "a b.txt"
    not_record.write_text("メモ\n", encoding="utf-8")
    set_age_days(not_record, 11)
    not_guided = state_dir / "a b.guided.txt"
    not_guided.write_text("メモ\n", encoding="utf-8")
    set_age_days(not_guided, 11)
    expired_discarded = set_age_days(write_discarded(["/r/a.md"], "expired-session"), 11)
    within_discarded = set_age_days(write_discarded(["/r/b.md"], "within-session"), 9)
    not_discarded = state_dir / "a b.discarded.txt"
    not_discarded.write_text("メモ\n", encoding="utf-8")
    set_age_days(not_discarded, 11)
    expired_history = set_age_days(write_history("expired-session"), 11)
    within_history = set_age_days(write_history("within-session"), 9)
    not_history = state_dir / "a b.history.jsonl"
    not_history.write_text("メモ\n", encoding="utf-8")
    set_age_days(not_history, 11)
    payload = hook_payload("SessionStart", source="startup")
    # 実行
    completed = run_hook("sweep_read", payload, global_values={"record_retention_days": 10})
    # 検証
    assert not expired.exists()
    assert not expired_guided.exists()
    assert within.exists()
    assert within_guided.exists()
    assert not_record.exists()
    assert not_guided.exists()
    assert not expired_discarded.exists()
    assert within_discarded.exists()
    assert not_discarded.exists()
    assert not expired_history.exists()
    assert within_history.exists()
    assert not_history.exists()
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_normal_when_own_record_old(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    write_record: Callable[..., Path],
    set_age_days: Callable[[Path, int], Path],
) -> None:
    """始まったセッション自身の記録ファイルは、保持期間を過ぎていても削除しない（正常系）。"""
    # 準備
    own = set_age_days(write_record(["/r/a.md"]), 11)
    other = set_age_days(write_record(["/r/b.md"], "other-session"), 11)
    payload = hook_payload("SessionStart", source="resume")
    # 実行
    completed = run_hook("sweep_read", payload, global_values={"record_retention_days": 10})
    # 検証
    assert own.exists()
    assert not other.exists()
    assert completed.returncode == 0


def test_normal_when_no_state_dir(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    state_dir: Path,
) -> None:
    """記録フォルダがまだ無くても正常に終える（正常系）。"""
    # 準備
    payload = hook_payload("SessionStart", source="startup")
    # 実行
    completed = run_hook("sweep_read", payload)
    # 検証
    assert not state_dir.exists()
    assert completed.returncode == 0


def test_error_when_record_undeletable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    write_record: Callable[[Sequence[str], str], Path],
    set_age_days: Callable[[Path, int], Path],
    state_dir: Path,
    log_folder: Path,
    unwritable: Callable[[Path, int], Path],
) -> None:
    """記録を削除できず、ログにも書き込めないとき、セッションの開始は止めずに標準エラー出力に書き込む（異常系）。"""
    # 準備
    expired = set_age_days(write_record(["/r/a.md"], "expired-session"), 11)
    unwritable(state_dir, 0o555)
    log_folder.mkdir()
    unwritable(log_folder, 0o555)
    payload = hook_payload("SessionStart", source="startup")
    # 実行
    completed = run_hook("sweep_read", payload, global_values={"record_retention_days": 10})
    # 検証
    assert completed.stdout == ""
    assert '"component": "sweep_read"' in completed.stderr
    assert '"operation": "delete_record"' in completed.stderr
    assert expired.exists()
    assert completed.returncode == 0


def test_normal_when_old_logs(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    write_dated_log: Callable[[date], Path],
    log_folder: Path,
) -> None:
    """日付が保持日数以上前のログのファイルだけを削除する（正常系）。"""
    # 準備
    today = datetime.now(UTC).date()
    today_log = write_dated_log(today)
    within_log = write_dated_log(today - timedelta(days=4))
    expired_log = write_dated_log(today - timedelta(days=5))
    notes = log_folder / "notes.txt"
    notes.write_text("メモ\n", encoding="utf-8")
    payload = hook_payload("SessionStart", source="startup")
    # 実行
    completed = run_hook("sweep_read", payload, global_values={"log_retention_days": 5})
    # 検証
    assert not expired_log.exists()
    assert within_log.exists()
    assert today_log.exists()
    assert notes.exists()
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_normal_when_retention_configured(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    write_record: Callable[..., Path],
    set_age_days: Callable[[Path, int], Path],
    write_dated_log: Callable[[date], Path],
) -> None:
    """設定ファイルの保持の値で、記録ファイルとログのファイルを削除する（正常系）。"""
    # 準備
    expired_record = set_age_days(write_record(["/r/a.md"], "expired-session"), 2)
    today = datetime.now(UTC).date()
    today_log = write_dated_log(today)
    expired_log = write_dated_log(today - timedelta(days=1))
    payload = hook_payload("SessionStart", source="startup")
    global_values = {"record_retention_days": 1, "log_retention_days": 1}
    # 実行
    completed = run_hook("sweep_read", payload, global_values=global_values)
    # 検証
    assert not expired_record.exists()
    assert not expired_log.exists()
    assert today_log.exists()
    assert completed.returncode == 0


def test_error_when_log_undeletable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    write_dated_log: Callable[[date], Path],
    log_folder: Path,
    unwritable: Callable[[Path, int], Path],
) -> None:
    """ログを削除できず、ログにも書き込めないとき、セッションの開始は止めずに標準エラー出力に書き込む（異常系）。"""
    # 準備
    expired_log = write_dated_log(datetime.now(UTC).date() - timedelta(days=5))
    unwritable(log_folder, 0o555)
    payload = hook_payload("SessionStart", source="startup")
    # 実行
    completed = run_hook("sweep_read", payload, global_values={"log_retention_days": 5})
    # 検証
    assert completed.stdout == ""
    assert '"component": "sweep_read"' in completed.stderr
    assert '"operation": "delete_log"' in completed.stderr
    assert expired_log.exists()
    assert completed.returncode == 0


def test_normal_when_legacy_log(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    state_dir: Path,
) -> None:
    """記録フォルダに残った変更前のログを、最終更新によらず削除する（正常系）。"""
    # 準備
    state_dir.mkdir()
    legacy_log = state_dir / "rule-inject.log"
    legacy_log.write_text("{}\n", encoding="utf-8")
    payload = hook_payload("SessionStart", source="startup")
    # 実行
    completed = run_hook("sweep_read", payload)
    # 検証
    assert not legacy_log.exists()
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_error_when_settings_unreadable(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    hook_payload: Callable[..., dict[str, object]],
    default_log_folder: Path,
    read_lines: Callable[[Path], list[str]],
) -> None:
    """設定ファイルの保持の値が 1 以上の整数でないとき、既定の値でも掃除せず、ログに書き込む（異常系）。"""
    # 準備
    today = datetime.now(UTC).date()
    default_log_folder.mkdir(parents=True)
    expired_log = default_log_folder / f"{today - timedelta(days=365):%Y%m%d}_rule-inject.log"
    expired_log.write_text("{}\n", encoding="utf-8")
    payload = hook_payload("SessionStart", source="startup")
    # 実行
    completed = run_hook("sweep_read", payload, global_values={"log_retention_days": 0})
    # 検証
    assert expired_log.exists()
    today_log = default_log_folder / f"{today:%Y%m%d}_rule-inject.log"
    logged = [cast("JsonTree", json.loads(line)) for line in read_lines(today_log)]
    assert len(logged) == 1
    assert logged[0]["operation"] == "read_settings"
    assert completed.stdout == ""
    assert completed.returncode == 0


def test_error_when_hook_timed_out(
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    read_log: Callable[[], list[JsonTree]],
) -> None:
    """処理が上限を過ぎた場合、何も出力せず、ログへ上限の設定のキーを記録する（異常系）。"""
    # 実行
    completed = run_hook("sweep_read", None, global_values={"timeouts": {"hook_seconds": 1}})
    # 検証
    assert completed.stdout == ""
    logged = read_log()
    assert len(logged) == 1
    assert logged[0]["component"] == "sweep_read"
    assert logged[0]["operation"] == "hook_timeout"
    assert "1 秒" in str(logged[0]["reason"])
    assert "global.timeouts.hook_seconds" in str(logged[0]["reason"])
    assert completed.returncode == 0
