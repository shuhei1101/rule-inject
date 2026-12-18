"""検索結果の案内（PostToolUse）。検索の結果に出たファイルに該当する未読・未案内のルールを案内する。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from rule_inject.features.command import extract_result_paths, search_output_base
from rule_inject.features.guidance import (
    GUIDANCE_LIMIT,
    GUIDED_READ_FAILURE,
    GUIDED_WRITE_FAILURE,
    RECORD_READ_FAILURE,
    Guidance,
    build_failure_notice,
    build_search_guidance,
)
from rule_inject.features.index import load_indexes, match_path, merge_matched
from rule_inject.features.index.types import MatchedRule
from rule_inject.features.record import (
    append_guided,
    current_read_locations,
    is_valid_session_id,
    read_guided,
    read_record,
)
from rule_inject.hooks._runner import HookOutput, index_failure_notice, settings_failure_notice
from rule_inject.hooks._tools import (
    BashInput,
    BashResponse,
    PostToolUsePayload,
    SearchResponse,
    find_tool,
)
from rule_inject.shared.errors import RecordReadError, RecordWriteError, SettingsReadError
from rule_inject.shared.json_types import JsonObject
from rule_inject.shared.logger import Component, LogOperation, log_file_path, write_log
from rule_inject.shared.settings import load_settings

NOTICE_SEPARATOR = "\n\n"


def _result_lines(payload: PostToolUsePayload) -> tuple[list[str], Path] | None:
    """結果の行と、その相対パスを解く基準を返却する（検索の結果でなければ None）。"""
    spec = find_tool(payload["tool_name"])
    if spec is None or spec.result is None:
        return None
    response = payload.get("tool_response")
    # 結果が辞書で届かなければ、読める行が無い
    if not isinstance(response, Mapping):
        return None
    cwd = Path(payload["cwd"])
    if spec.result == "search":
        # Grep の files_with_matches と Glob は filenames、Grep の content・count は content の各行
        search = cast("SearchResponse", response)
        lines = [
            *(search.get("filenames") or ()),
            *str(search.get("content") or "").splitlines(),
        ]
        return lines, cwd
    # Bash は検索のコマンドのときだけ、標準出力の各行を、そのコマンドの出力の基準から解く
    command = cast("BashInput", payload["tool_input"]).get("command", "")
    base = search_output_base(command, cwd)
    if base is None:
        return None
    return str(cast("BashResponse", response).get("stdout") or "").splitlines(), base


def _log_record_failure(
    log_folder: Path,
    operation: LogOperation,
    session_id: str,
    failure: RecordReadError | RecordWriteError,
) -> None:
    """記録の読み込み・書き込みの失敗をログへ書き込む（案内は止めない）。"""
    write_log(
        log_folder,
        component=Component.SEARCH_GUIDE,
        operation=operation,
        reason=failure.reason,
        session_id=session_id,
        path=failure.path,
    )


def _build(rules: Sequence[MatchedRule], unchecked: int, notices: Sequence[str]) -> Guidance | None:
    """通知の分を除いた字数に収めた案内文を組み立てる（案内するルールが無ければ None）。"""
    if not rules:
        return None
    budget = GUIDANCE_LIMIT - (
        len(NOTICE_SEPARATOR) + len(NOTICE_SEPARATOR.join(notices)) if notices else 0
    )
    return build_search_guidance(rules, unchecked=unchecked, limit=budget)


def search_guide(payload: JsonObject, env: Mapping[str, str]) -> HookOutput | None:
    """検索の結果に出たファイルに該当する未読・未案内のルールを案内する PostToolUse の出力を作る。"""
    hook_input = cast("PostToolUsePayload", payload)
    session_id = hook_input.get("session_id")
    # 案内済みを記録できないと毎回同じ案内が出るため、形式に合わない session_id では何も出さない
    if not is_valid_session_id(session_id):
        return None
    result_lines = _result_lines(hook_input)
    if result_lines is None:
        return None
    lines, base = result_lines
    found = extract_result_paths(lines, base)
    if not found.paths:
        return None
    # 設定ファイルが読めなければ、既定値でも動かさず、照合せずに通知だけを返却する
    try:
        settings = load_settings(env)
    except SettingsReadError as exc:
        notice = settings_failure_notice(Component.SEARCH_GUIDE, exc, env, session_id)
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": notice}}
    folder = settings.state_dir
    log_folder = settings.log_dir
    log_path = log_file_path(log_folder, datetime.now(UTC).date())
    notices: list[str] = []
    # 読めない索引と読み飛ばしたエントリは、ログと通知の文に回して、読めたエントリでの案内は続ける
    loaded = load_indexes(settings.indexes, env)
    index_notice = index_failure_notice(
        Component.SEARCH_GUIDE, loaded.failures, log_folder, log_path, session_id
    )
    if index_notice is not None:
        notices.append(index_notice)
    # 読む操作として該当するルールを、場所ごとに 1 件へまとめる（出た順。参照するツールも合わせる）
    matched_rules = merge_matched(
        [rule for path in found.paths for rule in match_path(loaded.entries, path, "read")]
    )
    excluded = _excluded_locations(
        [rule.location for rule in matched_rules],
        folder=folder,
        session_id=session_id,
        log_folder=log_folder,
        log_path=log_path,
        notices=notices,
    )
    remaining = [rule for rule in matched_rules if rule.location not in excluded]
    guidance = _record_guided(
        _build(remaining, found.unchecked, notices),
        remaining,
        found.unchecked,
        folder=folder,
        session_id=session_id,
        log_folder=log_folder,
        log_path=log_path,
        notices=notices,
    )
    text = NOTICE_SEPARATOR.join(
        part for part in (guidance.text if guidance else "", *notices) if part
    )
    if not text:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}


def _excluded_locations(
    locations: Sequence[str],
    *,
    folder: Path,
    session_id: str,
    log_folder: Path,
    log_path: Path,
    notices: list[str],
) -> set[str]:
    """既読と案内済みの場所を返却する（読んだ後に本文が変わったルールは既読にしない）。読めない記録は空として扱い、理由を通知する。"""
    excluded: set[str] = set()
    if not locations:
        return excluded

    def read_current(directory: Path, session: str) -> frozenset[str]:
        """既読の記録のうち、今の本文のハッシュの組がある場所を返却する。"""
        return current_read_locations(read_record(directory, session), locations)

    for read, summary in (
        (read_current, RECORD_READ_FAILURE),
        (read_guided, GUIDED_READ_FAILURE),
    ):
        try:
            excluded |= read(folder, session_id)
        except RecordReadError as exc:
            _log_record_failure(log_folder, LogOperation.READ_RECORD, session_id, exc)
            notices.append(build_failure_notice(summary, [exc], log_path))
    return excluded


def _record_guided(
    guidance: Guidance | None,
    rules: Sequence[MatchedRule],
    unchecked: int,
    *,
    folder: Path,
    session_id: str,
    log_folder: Path,
    log_path: Path,
    notices: list[str],
) -> Guidance | None:
    """案内に記載した場所だけを案内済みにする。書き込めなければ理由を通知し、案内を再度収める。"""
    if guidance is None or not guidance.shown:
        return guidance
    try:
        append_guided(folder, session_id, guidance.shown)
    except RecordWriteError as exc:
        _log_record_failure(log_folder, LogOperation.WRITE_RECORD, session_id, exc)
        notices.append(build_failure_notice(GUIDED_WRITE_FAILURE, [exc], log_path))
        # 通知の分を除いた字数に、案内を再度収める
        return _build(rules, unchecked, notices)
    return guidance
