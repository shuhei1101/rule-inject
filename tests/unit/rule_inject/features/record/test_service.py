"""features/record/service.py の単体テスト。"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from rule_inject.features.record import service
from rule_inject.features.record import types as record_types
from rule_inject.features.record.service import (
    append_history,
    append_record,
    delete_record,
    is_valid_session_id,
    read_record,
)
from rule_inject.features.record.types import ReadMethod
from rule_inject.shared.errors import (
    HistoryWriteError,
    RecordDeleteError,
    RecordReadError,
    RecordWriteError,
)

if TYPE_CHECKING:
    from tests.json_tree import JsonTree


HASH_A = "sha256:aaaa"
HASH_B = "sha256:bbbb"
HASH_TEST = "sha256:9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
HASH_EMPTY = "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
HASH_CHANGED = "sha256:d67e2e944994496c8d8ec76eed0cf9f09679448d584b532bebf941852a37f5ed"


def test_is_valid_session_id(session_id: str) -> None:
    """UUID を許す（正常系）。"""
    # 実行
    result = is_valid_session_id(session_id)
    # 検証
    assert result is True


@pytest.mark.parametrize(
    "value",
    [
        pytest.param("../x", id="traversal"),
        pytest.param("", id="empty"),
        pytest.param("a" * 129, id="too_long"),
        pytest.param(None, id="none"),
    ],
)
def test_is_valid_session_id_when_invalid(value: object) -> None:
    """形式に合わない値を拒む（正常系）。"""
    # 実行
    result = is_valid_session_id(value)
    # 検証
    assert result is False


def test_read_record(
    state_dir: Path,
    session_id: str,
    write_record: Callable[[Sequence[str]], Path],
) -> None:
    """行を集合で返却する（正常系）。"""
    # 準備
    write_record(
        [
            f"/r/a.md\t{HASH_A}",
            f"/r/a.md\t{HASH_A}",
            f"/r/a.md\t{HASH_B}",
        ]
    )
    # 実行
    result = read_record(state_dir, session_id)
    # 検証
    assert result == frozenset(
        {
            record_types.ReadEntry(location="/r/a.md", hash=HASH_A),
            record_types.ReadEntry(location="/r/a.md", hash=HASH_B),
        }
    )


def test_read_record_when_without_hash(
    state_dir: Path,
    session_id: str,
    write_record: Callable[[Sequence[str]], Path],
) -> None:
    """ハッシュを持たない行は読み飛ばす（正常系）。"""
    # 準備
    write_record(
        [
            "/r/a.md",
            f"\t{HASH_A}",
            "/r/b.md\tmd5:cccc",
            f"/r/c.md\t{HASH_A}",
        ]
    )
    # 実行
    result = read_record(state_dir, session_id)
    # 検証
    assert result == frozenset({record_types.ReadEntry(location="/r/c.md", hash=HASH_A)})


def test_read_record_when_missing(state_dir: Path, session_id: str) -> None:
    """ファイルが無ければ空を返却する（正常系）。"""
    # 実行
    result = read_record(state_dir, session_id)
    # 検証
    assert result == frozenset()


def test_read_record_when_unreadable(
    state_dir: Path,
    session_id: str,
    write_record: Callable[[Sequence[str]], Path],
    unwritable: Callable[[Path, int], Path],
) -> None:
    """読めない記録ファイルを RecordReadError にする（異常系）。"""
    # 準備
    record_file = unwritable(write_record(["/r/a.md"]), 0o000)
    # 実行・検証
    with pytest.raises(RecordReadError) as excinfo:
        read_record(state_dir, session_id)
    assert excinfo.value.path == str(record_file)


def test_append_record(
    state_dir: Path,
    session_id: str,
    read_lines: Callable[[Path], list[str]],
) -> None:
    """フォルダを作って追記する（正常系）。"""
    # 実行
    append_record(
        state_dir,
        session_id,
        [
            record_types.ReadEntry(location="/r/a.md", hash=HASH_A),
            record_types.ReadEntry(location="/r/b.md", hash=HASH_B),
        ],
    )
    append_record(
        state_dir,
        session_id,
        [
            record_types.ReadEntry(location="/r/c.md", hash=HASH_A),
            record_types.ReadEntry(location="/r/d.md", hash=HASH_B),
        ],
    )
    # 検証
    assert read_lines(state_dir / f"{session_id}.txt") == [
        f"/r/a.md\t{HASH_A}",
        f"/r/b.md\t{HASH_B}",
        f"/r/c.md\t{HASH_A}",
        f"/r/d.md\t{HASH_B}",
    ]


def test_append_record_when_empty(state_dir: Path, session_id: str) -> None:
    """空なら書き込まない（正常系）。"""
    # 実行
    append_record(state_dir, session_id, [])
    # 検証
    assert not state_dir.exists()


def test_append_record_when_unwritable(
    state_dir: Path,
    session_id: str,
    unwritable: Callable[[Path, int], Path],
) -> None:
    """追記できないとき RecordWriteError にする（異常系）。"""
    # 準備
    state_dir.mkdir()
    unwritable(state_dir, 0o555)
    # 実行・検証
    with pytest.raises(RecordWriteError) as excinfo:
        append_record(
            state_dir,
            session_id,
            [record_types.ReadEntry(location="/r/a.md", hash=HASH_A)],
        )
    assert excinfo.value.path in {str(state_dir), str(state_dir / f"{session_id}.txt")}


def test_delete_record(
    state_dir: Path,
    session_id: str,
    write_record: Callable[[Sequence[str]], Path],
) -> None:
    """対象のセッションだけを削除する（正常系）。"""
    # 準備
    target = write_record(["/r/a.md"])
    other = state_dir / "other-session.txt"
    other.write_text("/r/b.md\n", encoding="utf-8")
    # 実行
    delete_record(state_dir, session_id)
    # 検証
    assert not target.exists()
    assert other.exists()


def test_delete_record_when_missing(state_dir: Path, session_id: str) -> None:
    """記録ファイルが無ければ何もしない（正常系）。"""
    # 実行
    delete_record(state_dir, session_id)
    # 検証
    assert not state_dir.exists()


def test_delete_record_when_undeletable(
    state_dir: Path,
    session_id: str,
    write_record: Callable[[Sequence[str]], Path],
    unwritable: Callable[[Path, int], Path],
) -> None:
    """削除できない記録ファイルを RecordDeleteError にする（異常系）。"""
    # 準備
    write_record(["/r/a.md"])
    unwritable(state_dir, 0o555)
    # 実行・検証
    with pytest.raises(RecordDeleteError):
        delete_record(state_dir, session_id)


def test_sweep_records(
    state_dir: Path,
    session_id: str,
    now: Callable[[], float],
    write_aged_record: Callable[..., Path],
) -> None:
    """保持期間を過ぎた記録ファイルだけを削除する（正常系）。"""
    # 準備
    expired = write_aged_record("expired-session", 31, base=now())
    within = write_aged_record("within-session", 29, base=now())
    # 実行
    result = service.sweep_records(state_dir, session_id, now=now, retention_days=30)
    # 検証
    assert not expired.exists()
    assert within.exists()
    assert result == ()


def test_sweep_records_when_kept_session(
    state_dir: Path,
    session_id: str,
    now: Callable[[], float],
    write_aged_record: Callable[..., Path],
) -> None:
    """始まったセッションの記録は削除しない（正常系）。"""
    # 準備
    kept = write_aged_record(session_id, 31, base=now())
    # 実行
    service.sweep_records(state_dir, session_id, now=now, retention_days=30)
    # 検証
    assert kept.exists()


def test_sweep_records_when_not_record(
    tmp_path: Path,
    state_dir: Path,
    session_id: str,
    now: Callable[[], float],
) -> None:
    """記録ファイルでないものは削除しない（正常系）。"""
    # 準備
    state_dir.mkdir()
    # 固定した now の 31 日前
    old = 1_797_321_600.0
    log_file = state_dir / "rule-inject.log"
    log_file.write_text("{}\n", encoding="utf-8")
    invalid_name = state_dir / "a b.txt"
    invalid_name.write_text("/r/a.md\n", encoding="utf-8")
    folder = state_dir / "folder.txt"
    folder.mkdir()
    link_target = tmp_path / "link-target.txt"
    link_target.write_text("/r/a.md\n", encoding="utf-8")
    link = state_dir / "link.txt"
    link.symlink_to(link_target)
    # 名前を除いて、削除する対象の全ての条件を満たすよう最終更新を戻す
    for path in (log_file, invalid_name, folder, link_target):
        os.utime(path, (old, old))
    # 実行
    service.sweep_records(state_dir, session_id, now=now, retention_days=30)
    # 検証
    assert log_file.exists()
    assert invalid_name.exists()
    assert folder.is_dir()
    assert link.is_symlink()
    assert link_target.exists()


def test_sweep_records_when_missing(state_dir: Path, session_id: str) -> None:
    """記録フォルダが無ければ何もしない（正常系）。"""
    # 実行
    result = service.sweep_records(state_dir, session_id, retention_days=30)
    # 検証
    assert result == ()
    assert not state_dir.exists()


def test_sweep_records_when_undeletable(
    state_dir: Path,
    session_id: str,
    now: Callable[[], float],
    write_aged_record: Callable[..., Path],
    unwritable: Callable[[Path, int], Path],
) -> None:
    """削除できない記録ファイルを返却する（異常系）。"""
    # 準備
    expired = write_aged_record("expired-session", 31, base=now())
    unwritable(state_dir, 0o555)
    # 実行
    result = service.sweep_records(state_dir, session_id, now=now, retention_days=30)
    # 検証
    assert len(result) == 1
    assert isinstance(result[0], RecordDeleteError)
    assert result[0].path == str(expired)
    assert expired.exists()


def test_sweep_records_when_guided(
    state_dir: Path,
    session_id: str,
    now: Callable[[], float],
    write_aged_record: Callable[..., Path],
) -> None:
    """保持期間を過ぎた案内済みの記録ファイルも削除する（正常系）。"""
    # 準備
    suffix = ".guided.txt"
    expired = write_aged_record("expired-session", 31, base=now(), suffix=suffix)
    within = write_aged_record("within-session", 29, base=now(), suffix=suffix)
    kept = write_aged_record(session_id, 31, base=now(), suffix=suffix)
    invalid_name = write_aged_record("a b", 31, base=now(), suffix=suffix)
    # 実行
    result = service.sweep_records(state_dir, session_id, now=now, retention_days=30)
    # 検証
    assert not expired.exists()
    assert within.exists()
    assert kept.exists()
    assert invalid_name.exists()
    assert result == ()


def test_sweep_records_when_history(
    state_dir: Path,
    session_id: str,
    now: Callable[[], float],
    write_aged_record: Callable[..., Path],
) -> None:
    """保持期間を過ぎた既読の履歴ファイルも削除する（正常系）。"""
    # 準備
    suffix = ".history.jsonl"
    expired = write_aged_record("expired-session", 31, base=now(), suffix=suffix)
    within = write_aged_record("within-session", 29, base=now(), suffix=suffix)
    kept = write_aged_record(session_id, 31, base=now(), suffix=suffix)
    invalid_name = write_aged_record("a b", 31, base=now(), suffix=suffix)
    # 実行
    result = service.sweep_records(state_dir, session_id, now=now, retention_days=30)
    # 検証
    assert not expired.exists()
    assert within.exists()
    assert kept.exists()
    assert invalid_name.exists()
    assert result == ()


def test_sweep_records_when_discarded(
    state_dir: Path,
    session_id: str,
    now: Callable[[], float],
    write_aged_record: Callable[..., Path],
) -> None:
    """保持期間を過ぎた破棄の記録ファイルも削除する（正常系）。"""
    # 準備
    suffix = ".discarded.txt"
    expired = write_aged_record("expired-session", 31, base=now(), suffix=suffix)
    within = write_aged_record("within-session", 29, base=now(), suffix=suffix)
    kept = write_aged_record(session_id, 31, base=now(), suffix=suffix)
    invalid_name = write_aged_record("a b", 31, base=now(), suffix=suffix)
    # 実行
    result = service.sweep_records(state_dir, session_id, now=now, retention_days=30)
    # 検証
    assert not expired.exists()
    assert within.exists()
    assert kept.exists()
    assert invalid_name.exists()
    assert result == ()


def test_read_guided(
    state_dir: Path,
    session_id: str,
    write_record: Callable[[Sequence[str]], Path],
    write_guided: Callable[[Sequence[str]], Path],
) -> None:
    """案内済みの記録を集合で返却する（正常系）。"""
    # 準備
    write_record([f"/r/a.md\t{HASH_A}"])
    write_guided(["/r/b.md", "/r/b.md"])
    # 実行
    result = service.read_guided(state_dir, session_id)
    # 検証
    assert result == frozenset({"/r/b.md"})


def test_read_guided_when_missing(state_dir: Path, session_id: str) -> None:
    """ファイルが無ければ空を返却する（正常系）。"""
    # 実行
    result = service.read_guided(state_dir, session_id)
    # 検証
    assert result == frozenset()


def test_read_guided_when_unreadable(
    state_dir: Path,
    session_id: str,
    write_guided: Callable[[Sequence[str]], Path],
    unwritable: Callable[[Path, int], Path],
) -> None:
    """読めない案内済みの記録ファイルを RecordReadError にする（異常系）。"""
    # 準備
    guided_file = unwritable(write_guided(["/r/b.md"]), 0o000)
    # 実行・検証
    with pytest.raises(RecordReadError) as excinfo:
        service.read_guided(state_dir, session_id)
    assert excinfo.value.path == str(guided_file)


def test_append_guided(
    state_dir: Path,
    session_id: str,
    read_lines: Callable[[Path], list[str]],
) -> None:
    """案内済みの記録ファイルへ追記する（正常系）。"""
    # 実行
    service.append_guided(state_dir, session_id, ["/r/a.md", "/r/b.md"])
    # 検証
    assert read_lines(state_dir / f"{session_id}.guided.txt") == ["/r/a.md", "/r/b.md"]
    assert not (state_dir / f"{session_id}.txt").exists()


def test_append_guided_when_unwritable(
    state_dir: Path,
    session_id: str,
    unwritable: Callable[[Path, int], Path],
) -> None:
    """追記できないとき RecordWriteError にする（異常系）。"""
    # 準備
    state_dir.mkdir()
    unwritable(state_dir, 0o500)
    # 実行・検証
    with pytest.raises(RecordWriteError) as excinfo:
        service.append_guided(state_dir, session_id, ["/r/a.md"])
    assert excinfo.value.path == str(state_dir / f"{session_id}.guided.txt")


def test_delete_guided(
    state_dir: Path,
    session_id: str,
    write_record: Callable[[Sequence[str]], Path],
    write_guided: Callable[[Sequence[str]], Path],
) -> None:
    """案内済みの記録ファイルだけを削除する（正常系）。"""
    # 準備
    record_file = write_record(["/r/a.md"])
    guided_file = write_guided(["/r/b.md"])
    # 実行
    service.delete_guided(state_dir, session_id)
    # 検証
    assert not guided_file.exists()
    assert record_file.exists()


def test_delete_guided_when_missing(state_dir: Path, session_id: str) -> None:
    """ファイルが無ければ何もしない（正常系）。"""
    # 実行
    service.delete_guided(state_dir, session_id)
    # 検証
    assert not state_dir.exists()


def test_delete_guided_when_undeletable(
    state_dir: Path,
    session_id: str,
    write_guided: Callable[[Sequence[str]], Path],
    unwritable: Callable[[Path, int], Path],
) -> None:
    """削除できない案内済みの記録ファイルを RecordDeleteError にする（異常系）。"""
    # 準備
    guided_file = write_guided(["/r/b.md"])
    unwritable(state_dir, 0o555)
    # 実行・検証
    with pytest.raises(RecordDeleteError) as excinfo:
        service.delete_guided(state_dir, session_id)
    assert excinfo.value.path == str(guided_file)


def test_append_history(
    state_dir: Path,
    session_id: str,
    read_history: Callable[[], list[JsonTree]],
) -> None:
    """場所ごとに JSON を 1 行ずつ追記する（正常系）。"""

    def fixed_now() -> datetime:
        """固定した現在の時刻を返却する。"""
        return datetime(2026, 10, 24, 9, 30, 0, 500_000, tzinfo=UTC)

    # 実行
    append_history(
        state_dir,
        session_id,
        ["/r/a.md", "/r/b.md"],
        method=ReadMethod.MCP,
        tool="mcp__docs__get_doc",
        now=fixed_now,
    )
    # 検証
    assert read_history() == [
        {
            "time": "2026-10-24T09:30:00Z",
            "session_id": session_id,
            "method": "mcp",
            "tool": "mcp__docs__get_doc",
            "location": "/r/a.md",
        },
        {
            "time": "2026-10-24T09:30:00Z",
            "session_id": session_id,
            "method": "mcp",
            "tool": "mcp__docs__get_doc",
            "location": "/r/b.md",
        },
    ]
    assert not (state_dir / f"{session_id}.txt").exists()


def test_append_history_when_empty(state_dir: Path, session_id: str) -> None:
    """空なら書き込まない（正常系）。"""
    # 実行
    append_history(state_dir, session_id, [], method=ReadMethod.READ, tool="Read")
    # 検証
    assert not state_dir.exists()


def test_append_history_when_unwritable(state_dir: Path, session_id: str) -> None:
    """書き込めないとき HistoryWriteError にする（異常系）。"""
    # 準備
    history = state_dir / f"{session_id}.history.jsonl"
    history.mkdir(parents=True)
    # 実行・検証
    with pytest.raises(HistoryWriteError) as excinfo:
        append_history(state_dir, session_id, ["/r/a.md"], method=ReadMethod.READ, tool="Read")
    assert excinfo.value.path == str(history)


def test_hash_locations(tmp_path: Path) -> None:
    """場所ごとに本文のハッシュを付ける（正常系）。"""
    # 準備
    with_body = tmp_path / "with_body.md"
    with_body.write_text("test", encoding="utf-8")
    empty = tmp_path / "empty.md"
    empty.write_text("", encoding="utf-8")
    # 実行
    result = service.hash_locations([str(with_body), str(empty)])
    # 検証
    assert result == (
        record_types.ReadEntry(location=str(with_body), hash=HASH_TEST),
        record_types.ReadEntry(location=str(empty), hash=HASH_EMPTY),
    )


def test_hash_locations_when_unreadable(
    tmp_path: Path,
    unwritable: Callable[[Path, int], Path],
) -> None:
    """読めない場所は含めない（正常系）。"""
    # 準備
    missing = tmp_path / "missing.md"
    folder = tmp_path / "folder.md"
    folder.mkdir()
    no_permission = tmp_path / "no_permission.md"
    no_permission.write_text("test", encoding="utf-8")
    unwritable(no_permission, 0o000)
    readable = tmp_path / "readable.md"
    readable.write_text("test", encoding="utf-8")
    # 実行
    result = service.hash_locations([str(missing), str(folder), str(no_permission), str(readable)])
    # 検証
    assert result == (record_types.ReadEntry(location=str(readable), hash=HASH_TEST),)


def test_current_read_locations(tmp_path: Path) -> None:
    """今の本文のハッシュの組がある場所を既読にする（正常系）。"""
    # 準備
    read_rule = tmp_path / "read.md"
    read_rule.write_text("test", encoding="utf-8")
    other_rule = tmp_path / "other.md"
    other_rule.write_text("test", encoding="utf-8")
    entries = frozenset({record_types.ReadEntry(location=str(read_rule), hash=HASH_TEST)})
    # 実行
    result = service.current_read_locations(entries, [str(read_rule), str(other_rule)])
    # 検証
    assert result == frozenset({str(read_rule)})


def test_current_read_locations_when_changed(tmp_path: Path) -> None:
    """本文が変わった場所は未読にする（正常系）。"""
    # 準備
    rule = tmp_path / "rule.md"
    rule.write_text("test", encoding="utf-8")
    entries = frozenset({record_types.ReadEntry(location=str(rule), hash=HASH_TEST)})
    rule.write_text("changed", encoding="utf-8")
    # 実行
    result = service.current_read_locations(entries, [str(rule)])
    # 検証
    assert result == frozenset()


def test_current_read_locations_when_reread(tmp_path: Path) -> None:
    """再読込した新しいハッシュの行があれば既読にする（正常系）。"""
    # 準備
    rule = tmp_path / "rule.md"
    rule.write_text("changed", encoding="utf-8")
    entries = frozenset(
        {
            record_types.ReadEntry(location=str(rule), hash=HASH_TEST),
            record_types.ReadEntry(location=str(rule), hash=HASH_CHANGED),
        }
    )
    # 実行
    result = service.current_read_locations(entries, [str(rule)])
    # 検証
    assert result == frozenset({str(rule)})


def test_current_read_locations_when_unreadable(tmp_path: Path) -> None:
    """今のハッシュを取れない場所は未読にする（正常系）。"""
    # 準備
    rule = tmp_path / "rule.md"
    entries = frozenset({record_types.ReadEntry(location=str(rule), hash=HASH_TEST)})
    # 実行
    result = service.current_read_locations(entries, [str(rule)])
    # 検証
    assert result == frozenset()


def test_list_read_entries(
    state_dir: Path,
    session_id: str,
    write_record: Callable[[Sequence[str]], Path],
) -> None:
    """行の順を保ち、ハッシュを持たない行は空のハッシュで残す（正常系）。"""
    # 準備
    write_record(
        [
            f"/r/b.md\t{HASH_A}",
            f"/r/a.md\t{HASH_A}",
            f"/r/b.md\t{HASH_B}",
            "",
            "/r/c.md",
        ]
    )
    # 実行
    result = service.list_read_entries(state_dir, session_id)
    # 検証
    assert result == (
        record_types.ReadEntry(location="/r/b.md", hash=HASH_A),
        record_types.ReadEntry(location="/r/a.md", hash=HASH_A),
        record_types.ReadEntry(location="/r/b.md", hash=HASH_B),
        record_types.ReadEntry(location="/r/c.md", hash=""),
    )


def test_list_read_entries_when_missing(state_dir: Path, session_id: str) -> None:
    """記録の無いセッションは空を返却する（正常系）。"""
    # 実行
    result = service.list_read_entries(state_dir, session_id)
    # 検証
    assert result == ()


def test_list_rule_states(tmp_path: Path) -> None:
    """場所ごとに既読・本文が変わった・ファイルが無いを返却する（正常系）。"""
    # 準備
    current = tmp_path / "current.md"
    current.write_text("test", encoding="utf-8")
    changed = tmp_path / "changed.md"
    changed.write_text("test", encoding="utf-8")
    removed = tmp_path / "removed.md"
    removed.write_text("test", encoding="utf-8")
    removed.unlink()
    without_hash = tmp_path / "without_hash.md"
    without_hash.write_text("test", encoding="utf-8")
    entries = (
        record_types.ReadEntry(location=str(current), hash=HASH_A),
        record_types.ReadEntry(location=str(current), hash=HASH_TEST),
        record_types.ReadEntry(location=str(changed), hash=HASH_A),
        record_types.ReadEntry(location=str(removed), hash=HASH_TEST),
        record_types.ReadEntry(location=str(without_hash), hash=""),
    )
    # 実行
    result = service.list_rule_states(entries)
    # 検証
    assert result == (
        (str(current), "current"),
        (str(changed), "changed"),
        (str(removed), "missing"),
        (str(without_hash), "changed"),
    )


def test_read_history(state_dir: Path, session_id: str) -> None:
    """読める行を行の順に返却し、壊れた行を読み飛ばす（正常系）。"""
    # 準備
    service.append_history(
        state_dir,
        session_id,
        ["/r/a.md"],
        method=ReadMethod.READ,
        tool="Read",
        now=lambda: datetime(2026, 10, 24, 9, 30, 0, tzinfo=UTC),
    )
    with (state_dir / f"{session_id}.history.jsonl").open("a", encoding="utf-8") as stream:
        stream.write("not json\n")
        stream.write('{"time": "2026-10-24T09:30:10Z", "method": "read", "location": "/r/x.md"}\n')
        stream.write(
            '{"time": "2026-10-24T09:30:20Z", "method": "other", "tool": "Read",'
            ' "location": "/r/y.md"}\n'
        )
    service.append_history(
        state_dir,
        session_id,
        ["/r/b.md"],
        method=ReadMethod.BASH,
        tool="Bash",
        now=lambda: datetime(2026, 10, 24, 9, 30, 30, tzinfo=UTC),
    )
    # 実行
    result = service.read_history(state_dir, session_id)
    # 検証
    assert result == (
        record_types.HistoryEntry(
            time="2026-10-24T09:30:00Z",
            method=ReadMethod.READ,
            tool="Read",
            location="/r/a.md",
        ),
        record_types.HistoryEntry(
            time="2026-10-24T09:30:30Z",
            method=ReadMethod.BASH,
            tool="Bash",
            location="/r/b.md",
        ),
    )


def test_list_record_sessions(state_dir: Path) -> None:
    """既読の記録ファイルだけを最終更新の新しい順に返却する（正常系）。"""
    # 準備
    state_dir.mkdir()
    newer = state_dir / "a.txt"
    newer.write_text(f"/r/a.md\t{HASH_A}\n/r/a.md\t{HASH_B}\n/r/b.md\t{HASH_A}\n", encoding="utf-8")
    older = state_dir / "b.txt"
    older.write_text(f"/r/a.md\t{HASH_A}\n", encoding="utf-8")
    (state_dir / "a.guided.txt").write_text("/r/a.md\n", encoding="utf-8")
    (state_dir / "a.discarded.txt").write_text(f"/r/a.md\t{HASH_A}\n", encoding="utf-8")
    (state_dir / "a.history.jsonl").write_text("{}\n", encoding="utf-8")
    (state_dir / "bad name.txt").write_text(f"/r/a.md\t{HASH_A}\n", encoding="utf-8")
    os.utime(newer, (2_000_000_000, 2_000_000_000))
    os.utime(older, (1_900_000_000, 1_900_000_000))
    # 実行
    result = service.list_record_sessions(state_dir)
    # 検証
    assert [(session.session_id, session.rule_count) for session in result] == [
        ("a", 2),
        ("b", 1),
    ]
    assert result[0].updated_at == datetime.fromtimestamp(2_000_000_000, UTC)


def test_list_record_sessions_when_missing(state_dir: Path) -> None:
    """記録フォルダが無ければ空を返却する（正常系）。"""
    # 実行
    result = service.list_record_sessions(state_dir)
    # 検証
    assert result == ()
    assert not state_dir.exists()


def test_read_discarded(
    state_dir: Path,
    session_id: str,
    write_record: Callable[[Sequence[str]], Path],
    write_discarded: Callable[[Sequence[str]], Path],
) -> None:
    """重なった行を落とさずに行の順で返却する（正常系）。"""
    # 準備
    write_record([f"/r/d.md\t{HASH_A}"])
    write_discarded([f"/r/a.md\t{HASH_A}", f"/r/a.md\t{HASH_A}", f"/r/b.md\t{HASH_B}", "/r/c.md"])
    # 実行
    result = service.read_discarded(state_dir, session_id)
    # 検証
    assert result == (
        record_types.ReadEntry(location="/r/a.md", hash=HASH_A),
        record_types.ReadEntry(location="/r/a.md", hash=HASH_A),
        record_types.ReadEntry(location="/r/b.md", hash=HASH_B),
    )


def test_read_discarded_when_missing(state_dir: Path, session_id: str) -> None:
    """ファイルが無ければ空を返却する（正常系）。"""
    # 実行
    result = service.read_discarded(state_dir, session_id)
    # 検証
    assert result == ()


def test_read_discarded_when_unreadable(
    state_dir: Path,
    session_id: str,
    write_discarded: Callable[[Sequence[str]], Path],
    unwritable: Callable[[Path, int], Path],
) -> None:
    """読み込めない破棄の記録ファイルを RecordReadError にする（異常系）。"""
    # 準備
    discarded_file = unwritable(write_discarded([f"/r/a.md\t{HASH_A}"]), 0o000)
    # 実行・検証
    with pytest.raises(RecordReadError) as excinfo:
        service.read_discarded(state_dir, session_id)
    assert excinfo.value.path == str(discarded_file)


def test_append_discarded(
    state_dir: Path,
    session_id: str,
    read_lines: Callable[[Path], list[str]],
) -> None:
    """1 回の追記の中の重なりのみを除いて追記する（正常系）。"""
    # 準備
    entries = [
        record_types.ReadEntry(location="/r/a.md", hash=HASH_A),
        record_types.ReadEntry(location="/r/a.md", hash=HASH_A),
        record_types.ReadEntry(location="/r/a.md", hash=HASH_B),
        record_types.ReadEntry(location="/r/b.md", hash=HASH_A),
        record_types.ReadEntry(location="/r/c.md", hash=""),
    ]
    # 実行
    service.append_discarded(state_dir, session_id, entries)
    service.append_discarded(state_dir, session_id, entries)
    # 検証
    assert read_lines(state_dir / f"{session_id}.discarded.txt") == [
        f"/r/a.md\t{HASH_A}",
        f"/r/a.md\t{HASH_B}",
        f"/r/b.md\t{HASH_A}",
        f"/r/a.md\t{HASH_A}",
        f"/r/a.md\t{HASH_B}",
        f"/r/b.md\t{HASH_A}",
    ]
    assert not (state_dir / f"{session_id}.txt").exists()


def test_append_discarded_when_empty(state_dir: Path, session_id: str) -> None:
    """追記する行が無ければ記載しない（正常系）。"""
    # 準備
    without_hash = [record_types.ReadEntry(location="/r/a.md", hash="")]
    # 実行
    service.append_discarded(state_dir, session_id, [])
    service.append_discarded(state_dir, session_id, without_hash)
    # 検証
    assert not state_dir.exists()


def test_append_discarded_when_unwritable(
    state_dir: Path,
    session_id: str,
    write_discarded: Callable[[Sequence[str]], Path],
    unwritable: Callable[[Path, int], Path],
) -> None:
    """追記できないとき RecordWriteError にする（異常系）。"""
    # 準備
    discarded_file = unwritable(write_discarded([f"/r/a.md\t{HASH_A}"]), 0o444)
    entries = [record_types.ReadEntry(location="/r/a.md", hash=HASH_A)]
    # 実行・検証
    with pytest.raises(RecordWriteError) as excinfo:
        service.append_discarded(state_dir, session_id, entries)
    assert excinfo.value.path == str(discarded_file)


def test_delete_discarded(
    state_dir: Path,
    session_id: str,
    write_record: Callable[[Sequence[str]], Path],
    write_discarded: Callable[[Sequence[str]], Path],
) -> None:
    """破棄の記録ファイルのみを削除する（正常系）。"""
    # 準備
    record_file = write_record([f"/r/a.md\t{HASH_A}"])
    discarded_file = write_discarded([f"/r/a.md\t{HASH_A}"])
    # 実行
    service.delete_discarded(state_dir, session_id)
    # 検証
    assert not discarded_file.exists()
    assert record_file.exists()


def test_delete_discarded_when_missing(state_dir: Path, session_id: str) -> None:
    """ファイルが無ければ何もしない（正常系）。"""
    # 実行
    service.delete_discarded(state_dir, session_id)
    # 検証
    assert not state_dir.exists()


def test_delete_discarded_when_undeletable(
    state_dir: Path,
    session_id: str,
    write_discarded: Callable[[Sequence[str]], Path],
    unwritable: Callable[[Path, int], Path],
) -> None:
    """削除できない破棄の記録ファイルを RecordDeleteError にする（異常系）。"""
    # 準備
    discarded_file = write_discarded([f"/r/a.md\t{HASH_A}"])
    unwritable(state_dir, 0o555)
    # 実行・検証
    with pytest.raises(RecordDeleteError) as excinfo:
        service.delete_discarded(state_dir, session_id)
    assert excinfo.value.path == str(discarded_file)


def test_repeatedly_discarded_locations(rule_file: Callable[..., Path]) -> None:
    """今の本文の組が 2 行以上ある場所のみを返却する（正常系）。"""
    # 準備
    twice = str(rule_file("twice.md", "test"))
    once = str(rule_file("once.md", "test"))
    thrice = str(rule_file("thrice.md", "test"))
    never = str(rule_file("never.md", "test"))
    entries = [
        record_types.ReadEntry(location=twice, hash=HASH_TEST),
        record_types.ReadEntry(location=once, hash=HASH_TEST),
        record_types.ReadEntry(location=thrice, hash=HASH_TEST),
        record_types.ReadEntry(location=twice, hash=HASH_TEST),
        record_types.ReadEntry(location=thrice, hash=HASH_TEST),
        record_types.ReadEntry(location=thrice, hash=HASH_TEST),
    ]
    # 実行
    result = service.repeatedly_discarded_locations(entries, [twice, once, thrice, never])
    # 検証
    assert result == frozenset({twice, thrice})


def test_repeatedly_discarded_locations_when_changed(rule_file: Callable[..., Path]) -> None:
    """本文が変わった場所は含めない（正常系）。"""
    # 準備
    rule = str(rule_file("python.md", "changed"))
    entries = [
        record_types.ReadEntry(location=rule, hash=HASH_TEST),
        record_types.ReadEntry(location=rule, hash=HASH_TEST),
        record_types.ReadEntry(location=rule, hash=HASH_CHANGED),
    ]
    # 実行
    result = service.repeatedly_discarded_locations(entries, [rule])
    # 検証
    assert result == frozenset()


def test_repeatedly_discarded_locations_when_unreadable(tmp_path: Path) -> None:
    """今のハッシュを取れない場所は含めない（正常系）。"""
    # 準備
    missing = str(tmp_path / "missing.md")
    entries = [
        record_types.ReadEntry(location=missing, hash=HASH_TEST),
        record_types.ReadEntry(location=missing, hash=HASH_TEST),
    ]
    # 実行
    result = service.repeatedly_discarded_locations(entries, [missing])
    # 検証
    assert result == frozenset()


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        pytest.param(("s1.txt", "s1.guided.txt"), ("s1.txt", "s1.guided.txt"), id="both"),
        pytest.param(("s1.txt",), ("s1.txt",), id="record_only"),
        pytest.param((), (), id="none"),
    ],
)
def test_list_remaining_records(
    state_dir: Path, written: tuple[str, ...], expected: tuple[str, ...]
) -> None:
    """残っているファイルのみを返却する（正常系）。"""
    # 準備
    state_dir.mkdir()
    for name in (*written, "s2.txt", "s2.guided.txt"):
        (state_dir / name).write_text("", encoding="utf-8")
    # 実行
    result = service.list_remaining_records(state_dir, "s1")
    # 検証
    assert result == tuple(str(state_dir / name) for name in expected)
