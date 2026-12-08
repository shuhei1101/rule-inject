"""既読の記録（PostToolUse）。Read・Bash で全体を読んだルールと、MCP のツールの結果に載った全文のルールの場所（書式に従う文書が無ければ `read_by` に該当したルールの場所）と `read_tool` に一致したルールの場所を、本文のハッシュと一緒に既読にし、既読の履歴へ残す。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from rule_inject.features.command import FULL_READ_COMMANDS, extract_read_paths
from rule_inject.features.document import DocumentScope, extract_documents
from rule_inject.features.guidance import build_failure_notice
from rule_inject.features.index import (
    load_indexes,
    match_read_by,
    match_read_tool,
    rule_locations,
)
from rule_inject.features.index.types import IndexEntry
from rule_inject.features.record import (
    ReadMethod,
    append_history,
    append_record,
    hash_locations,
    is_valid_session_id,
)
from rule_inject.hooks._runner import HookOutput, settings_failure_notice
from rule_inject.hooks._tools import (
    BashInput,
    FilePathInput,
    PostToolUsePayload,
    ReadResponse,
    find_tool,
)
from rule_inject.shared.errors import (
    HistoryWriteError,
    RecordWriteError,
    RuleInjectError,
    SettingsReadError,
)
from rule_inject.shared.json_types import JsonObject
from rule_inject.shared.logger import Component, LogOperation, log_file_path, write_log
from rule_inject.shared.paths import resolve_location
from rule_inject.shared.settings import load_settings

URL_SCHEMES = ("http://", "https://")
# 既読の記録・既読の履歴に書き込めなかったときに `build_failure_notice` へ引き渡す 1 文のプロンプトの名前（変数 `locations`）
RECORD_WRITE_FAILURE = "record-write-failure"
HISTORY_WRITE_FAILURE = "history-write-failure"


def _is_whole_file(tool_response: object) -> bool:
    """Read の `tool_response.file` が、ファイルの先頭から最後までを読んだ結果かを返却する。"""
    if not isinstance(tool_response, Mapping):
        return False
    file_info = cast("ReadResponse", tool_response).get("file")
    if not isinstance(file_info, Mapping):
        return False
    start_line = file_info.get("startLine")
    num_lines = file_info.get("numLines")
    total_lines = file_info.get("totalLines")
    # 3 つとも bool でない整数のときだけ、先頭から行数がそろっているかを比べる
    if not all(type(value) is int for value in (start_line, num_lines, total_lines)):
        return False
    return start_line == 1 and num_lines == total_lines


def _read_paths(payload: PostToolUsePayload, method: ReadMethod) -> list[str]:
    """全体を読んだパスを決める（Read は先頭から最後まで読んだ file_path、Bash は全体を読むコマンドの引数）。"""
    cwd = Path(payload["cwd"])
    if method == ReadMethod.READ:
        file_path = cast("FilePathInput", payload["tool_input"]).get("file_path")
        if not file_path or not _is_whole_file(payload.get("tool_response")):
            return []
        return [resolve_location(file_path, cwd)]
    command = cast("BashInput", payload["tool_input"]).get("command", "")
    return extract_read_paths(command, cwd, FULL_READ_COMMANDS)


def _document_paths(payload: PostToolUsePayload) -> list[str] | None:
    """MCP のツールの結果の全文の文書のパスを解いて返却する（書式に従う文書が無ければ None）。"""
    documents = extract_documents(payload.get("tool_response"))
    if not documents:
        return None
    cwd = Path(payload["cwd"])
    return [
        resolve_location(document.path, cwd)
        for document in documents
        if document.scope == DocumentScope.FULL and not document.path.startswith(URL_SCHEMES)
    ]


def _locations_and_method(
    payload: PostToolUsePayload, entries: tuple[IndexEntry, ...]
) -> tuple[list[str], ReadMethod] | None:
    """既読にする場所と読み方を決める。MCP のツールは結果の全文の文書（無ければ `read_by` に該当するエントリ）と `read_tool` に一致するエントリのルールの場所。それ以外は索引に載ったルールのパスだけ。既読にしないツールは None。"""
    tool_name = payload["tool_name"]
    spec = find_tool(tool_name)
    if spec is None or spec.read_method is None:
        return None
    method = spec.read_method
    listed = rule_locations(entries)
    if method == ReadMethod.MCP:
        tool_input = payload.get("tool_input") or {}
        paths = _document_paths(payload)
        # 書式に従う文書が無い結果は、`read_by` に該当する呼び出しで判断する
        if paths is None:
            found = match_read_by(entries, tool_name, tool_input)
        else:
            found = [path for path in paths if path in listed]
        # `read_tool` に一致する呼び出しは、文書の範囲と `read_by` によらず後ろに加える
        found.extend(match_read_tool(entries, tool_name, tool_input))
        return list(dict.fromkeys(found)), method
    # Read・Bash: 索引に載ったルールの場所と同じパスだけ
    locations = [path for path in dict.fromkeys(_read_paths(payload, method)) if path in listed]
    return locations, method


def _failure_context(
    summary: str, locations: list[str], error: RuleInjectError, log_path: Path
) -> HookOutput:
    """書き込めなかった場所と理由を記載した additionalContext を作る。"""
    notice = build_failure_notice(
        summary, [error], log_path, summary_values={"locations": ", ".join(locations)}
    )
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": notice}}


def record_read(payload: JsonObject, env: Mapping[str, str]) -> HookOutput | None:
    """既読にする場所を既読の記録と既読の履歴へ書き込み、書き込めなければ理由を返却する。"""
    hook_input = cast("PostToolUsePayload", payload)
    session_id = hook_input.get("session_id")
    if not is_valid_session_id(session_id):
        return None
    tool_name = hook_input["tool_name"]
    # 設定ファイルが読めなければ、既定値でも動かさず、記録せずに通知だけを返却する
    try:
        settings = load_settings(env)
    except SettingsReadError as exc:
        notice = settings_failure_notice(Component.RECORD_READ, exc, env, session_id)
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": notice}}
    decided = _locations_and_method(hook_input, load_indexes(settings.indexes, env).entries)
    if decided is None:
        return None
    locations, method = decided
    # 本文のハッシュを取れない場所は既読にしない
    read_entries = hash_locations(locations)
    if not read_entries:
        return None
    locations = [entry.location for entry in read_entries]
    folder = settings.state_dir
    log_folder = settings.log_dir
    try:
        append_record(folder, session_id, read_entries)
    except RecordWriteError as exc:
        write_log(
            log_folder,
            component=Component.RECORD_READ,
            operation=LogOperation.WRITE_RECORD,
            reason=exc.reason,
            session_id=session_id,
            path=exc.path,
        )
        return _failure_context(
            RECORD_WRITE_FAILURE,
            locations,
            exc,
            log_file_path(log_folder, datetime.now(UTC).date()),
        )
    try:
        append_history(folder, session_id, locations, method=method, tool=tool_name)
    except HistoryWriteError as exc:
        # 既読の記録は残したまま、履歴にだけ書き込めなかったことを通知する
        write_log(
            log_folder,
            component=Component.RECORD_READ,
            operation=LogOperation.WRITE_HISTORY,
            reason=exc.reason,
            session_id=session_id,
            path=exc.path,
        )
        return _failure_context(
            HISTORY_WRITE_FAILURE,
            locations,
            exc,
            log_file_path(log_folder, datetime.now(UTC).date()),
        )
    return None
