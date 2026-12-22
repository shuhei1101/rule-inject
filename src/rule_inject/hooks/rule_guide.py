"""ルール案内（PreToolUse）。操作の対象に該当する未読のルールを案内する。"""

from __future__ import annotations

import dataclasses
import os
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from rule_inject.features.command import READ_COMMANDS, extract_read_paths
from rule_inject.features.guidance import (
    DISCARDED_READ_FAILURE,
    GUIDANCE_LIMIT,
    GUIDED_READ_FAILURE,
    GUIDED_WRITE_FAILURE,
    RECORD_READ_FAILURE,
    Guidance,
    build_failure_notice,
    build_guidance,
)
from rule_inject.features.index import (
    load_indexes,
    match_path,
    match_tool,
    merge_matched,
    rule_locations,
)
from rule_inject.features.index.types import IndexEntry, MatchedRule
from rule_inject.features.record import (
    append_guided,
    current_read_locations,
    is_valid_session_id,
    read_discarded,
    read_guided,
    read_record,
    repeatedly_discarded_locations,
)
from rule_inject.hooks._runner import (
    HookOutput,
    PreToolUseOutput,
    index_failure_notice,
    log_failure,
    settings_failure_notice,
)
from rule_inject.hooks._tools import (
    BashInput,
    FilePathInput,
    GrepInput,
    NotebookEditInput,
    PreToolUsePayload,
    TargetSource,
    find_tool,
)
from rule_inject.shared.errors import RecordReadError, RecordWriteError, SettingsReadError
from rule_inject.shared.json_types import JsonObject
from rule_inject.shared.logger import Component, LogOperation, log_file_path
from rule_inject.shared.paths import resolve_location
from rule_inject.shared.settings import load_settings

NOTICE_SEPARATOR = "\n\n"


def _target_paths(payload: PreToolUsePayload, target: TargetSource) -> list[str]:
    """ツールの入力から、照合する操作の対象の絶対パスを取り出す。"""
    cwd = Path(payload["cwd"])
    # Bash は読むコマンドの引数から取り出す
    if target == "command":
        bash_input = cast("BashInput", payload["tool_input"])
        return extract_read_paths(bash_input.get("command", ""), cwd, READ_COMMANDS)
    # Grep は、ファイルを指すときだけ照合する（フォルダは中のどのファイルを読むかが決まらない）
    if target == "grep_path":
        grep_path = cast("GrepInput", payload["tool_input"]).get("path")
        resolved = resolve_location(grep_path, cwd) if grep_path else ""
        return [resolved] if resolved and os.path.isfile(resolved) else []
    if target == "notebook_path":
        raw = cast("NotebookEditInput", payload["tool_input"]).get("notebook_path")
    else:
        raw = cast("FilePathInput", payload["tool_input"]).get("file_path")
    return [resolve_location(raw, cwd)] if raw else []


def _match(payload: PreToolUsePayload, entries: Sequence[IndexEntry]) -> list[MatchedRule]:
    """操作の対象のパスかツール名に該当するルールを、ルールごとに 1 件へまとめて返却する。"""
    tool_name = payload["tool_name"]
    spec = find_tool(tool_name)
    # 扱いが無いか操作の種別を持たないツールは照合しない
    if spec is None or spec.operation is None:
        return []
    if spec.operation == "mcp":
        return match_tool(entries, tool_name, payload["tool_input"])
    operation = spec.operation
    targets = _target_paths(payload, spec.target) if spec.target else []
    matches: list[MatchedRule] = []
    for path in targets:
        matches.extend(match_path(entries, path, operation))
    merged = merge_matched(matches)
    # 読む操作は、ルールのファイル自身を読むことをそのルールの未読で止めない
    if operation == "read" and targets:
        return _exempt_rule_reads(merged, targets, entries)
    return merged


def _exempt_rule_reads(
    matched: Sequence[MatchedRule], targets: Sequence[str], entries: Sequence[IndexEntry]
) -> list[MatchedRule]:
    """読む対象と同じ場所のルールを除き、対象が全てルールのファイルなら残りを止めない案内にする。"""
    # シンボリックリンクを解いた場所で比べる
    real_targets = {os.path.realpath(target) for target in targets}
    real_locations = {os.path.realpath(location) for location in rule_locations(entries)}
    # 読む対象と同じ場所のルールは案内しない（読んだ後に既読の記録が既読にする）
    remaining = [rule for rule in matched if os.path.realpath(rule.location) not in real_targets]
    # 対象が全てルールのファイルのとき: ほかにヒットしたルールは止めずに案内する（互いのファイルにヒットするルールも読める）
    if real_targets <= real_locations:
        return [dataclasses.replace(rule, blocking=False) for rule in remaining]
    # ルールでないファイルも読むとき: 自身を除いた残りを今までどおり照合した結果のまま返却する
    return remaining


def guide_rules(payload: JsonObject, env: Mapping[str, str]) -> HookOutput | None:
    """操作の対象に該当する未読のルールを案内する PreToolUse の出力を作る。"""
    hook_input = cast("PreToolUsePayload", payload)
    raw_session_id = hook_input.get("session_id")
    # 形式に合わない session_id は記録の読み込み・書き込みに使用せず、None として扱う
    session_id = raw_session_id if is_valid_session_id(raw_session_id) else None
    # 設定ファイルが読めなければ、既定値でも動かさず、照合せずに止めない通知だけを返却する
    try:
        settings = load_settings(env)
    except SettingsReadError as exc:
        notice = settings_failure_notice(Component.RULE_GUIDE, exc, env, session_id)
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": notice}}
    folder = settings.state_dir
    log_folder = settings.log_dir
    log_path = log_file_path(log_folder, datetime.now(UTC).date())
    notices: list[str] = []
    # 読めない索引と読み飛ばしたエントリは、ログと通知の文に回して、読めたエントリでの案内は続ける
    loaded = load_indexes(settings.indexes, env)
    index_notice = index_failure_notice(
        Component.RULE_GUIDE, loaded.failures, log_folder, log_path, session_id
    )
    if index_notice is not None:
        notices.append(index_notice)
    unread = _exclude_read(
        _match(hook_input, loaded.entries),
        folder=folder,
        session_id=session_id,
        log_folder=log_folder,
        log_path=log_path,
        notices=notices,
    )
    # 圧縮のたびに参照したルールは、次の圧縮から止めない案内にする
    unread = _unblock_discarded(
        unread,
        folder=folder,
        session_id=session_id,
        log_folder=log_folder,
        log_path=log_path,
        notices=notices,
    )
    # 止めるルールが無いときは、このセッションで案内済みの場所を除き、案内した場所を案内済みにする
    track_guided = bool(unread) and not any(rule.blocking for rule in unread)
    if track_guided:
        unread = _exclude_guided(
            unread,
            folder=folder,
            session_id=session_id,
            log_folder=log_folder,
            log_path=log_path,
            notices=notices,
        )
    if not unread and not notices:
        return None
    guidance = _build(unread, notices)
    if track_guided:
        guidance = _record_guided(
            guidance,
            unread,
            folder=folder,
            session_id=session_id,
            log_folder=log_folder,
            log_path=log_path,
            notices=notices,
        )
    return _output(guidance, unread, notices)


def _exclude_read(
    matched: Sequence[MatchedRule],
    *,
    folder: Path,
    session_id: str | None,
    log_folder: Path,
    log_path: Path,
    notices: list[str],
) -> list[MatchedRule]:
    """そのセッションで読んだルールを除き、記録が読めなければ止めない案内にして理由を通知する。"""
    if session_id is None or not matched:
        return list(matched)
    # 読んだ後に本文が変わったルールは未読のまま残す
    try:
        already_read = current_read_locations(
            read_record(folder, session_id), [rule.location for rule in matched]
        )
    except RecordReadError as exc:
        log_failure(Component.RULE_GUIDE, LogOperation.READ_RECORD, exc, log_folder, session_id)
        notices.append(build_failure_notice(RECORD_READ_FAILURE, [exc], log_path))
        # 既読か分からないため、止めずに案内する
        return [dataclasses.replace(rule, blocking=False) for rule in matched]
    return [rule for rule in matched if rule.location not in already_read]


def _unblock_discarded(
    unread: Sequence[MatchedRule],
    *,
    folder: Path,
    session_id: str | None,
    log_folder: Path,
    log_path: Path,
    notices: list[str],
) -> list[MatchedRule]:
    """止めるルールのうち、今と同じ本文で繰り返し捨てられたものを止めない案内にする。"""
    blocking = [rule.location for rule in unread if rule.blocking]
    # 止めるルールが無ければ、破棄の記録を読み込まない
    if session_id is None or not blocking:
        return list(unread)
    try:
        repeated = repeatedly_discarded_locations(read_discarded(folder, session_id), blocking)
    except RecordReadError as exc:
        log_failure(Component.RULE_GUIDE, LogOperation.READ_RECORD, exc, log_folder, session_id)
        notices.append(build_failure_notice(DISCARDED_READ_FAILURE, [exc], log_path))
        # 捨てられた回数が分からないため、止めずに案内する
        return [dataclasses.replace(rule, blocking=False) for rule in unread]
    return [
        dataclasses.replace(rule, blocking=False) if rule.location in repeated else rule
        for rule in unread
    ]


def _exclude_guided(
    unread: Sequence[MatchedRule],
    *,
    folder: Path,
    session_id: str | None,
    log_folder: Path,
    log_path: Path,
    notices: list[str],
) -> list[MatchedRule]:
    """このセッションで案内済みの場所のルールを除く（記録が読めなければ未案内として扱う）。"""
    if session_id is None:
        return list(unread)
    try:
        guided = read_guided(folder, session_id)
    except RecordReadError as exc:
        log_failure(Component.RULE_GUIDE, LogOperation.READ_RECORD, exc, log_folder, session_id)
        notices.append(build_failure_notice(GUIDED_READ_FAILURE, [exc], log_path))
        return list(unread)
    return [rule for rule in unread if rule.location not in guided]


def _record_guided(
    guidance: Guidance | None,
    unread: Sequence[MatchedRule],
    *,
    folder: Path,
    session_id: str | None,
    log_folder: Path,
    log_path: Path,
    notices: list[str],
) -> Guidance | None:
    """止めない案内に記載した場所だけを案内済みにする。書き込めなければ理由を通知し、案内を収め直す。"""
    if session_id is None or guidance is None or not guidance.shown:
        return guidance
    try:
        append_guided(folder, session_id, guidance.shown)
    except RecordWriteError as exc:
        log_failure(Component.RULE_GUIDE, LogOperation.WRITE_RECORD, exc, log_folder, session_id)
        notices.append(build_failure_notice(GUIDED_WRITE_FAILURE, [exc], log_path))
        # 通知の分を除いた字数に、案内を再度収める
        return _build(unread, notices)
    return guidance


def _build(unread: Sequence[MatchedRule], notices: Sequence[str]) -> Guidance | None:
    """通知の分を除いた字数に収めた案内文を組み立てる（未読のルールが無ければ None）。"""
    if not unread:
        return None
    budget = GUIDANCE_LIMIT - (
        len(NOTICE_SEPARATOR) + len(NOTICE_SEPARATOR.join(notices)) if notices else 0
    )
    return build_guidance(unread, limit=budget)


def _output(
    guidance: Guidance | None, unread: Sequence[MatchedRule], notices: Sequence[str]
) -> HookOutput:
    """案内と通知から、止める出力か止めない出力を作る。"""
    text = NOTICE_SEPARATOR.join(
        part for part in (guidance.text if guidance else "", *notices) if part
    )
    output: PreToolUseOutput = {"hookEventName": "PreToolUse"}
    if any(rule.blocking for rule in unread):
        output["permissionDecision"] = "deny"
        output["permissionDecisionReason"] = text
    else:
        output["additionalContext"] = text
    return {"hookSpecificOutput": output}
