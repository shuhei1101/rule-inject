"""ルールの一覧・検索・エントリの書き込み・削除のツールの本体と、設定・書き込める索引の解決。"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from pydantic import Field

from rule_inject.features.command import (
    READ_COMMANDS,
    command_texts,
    extract_read_paths,
    reads_only,
)
from rule_inject.features.index import (
    exclude_project,
    match_bash,
    match_path,
    match_tool,
    read_index,
    rule_locations,
)
from rule_inject.features.index.edit import IndexLocks, delete_entry, write_entry
from rule_inject.features.index.edit.types import CheckChange
from rule_inject.features.index.types import (
    BASH_TOOL_NAME,
    OPERATIONS,
    EntryOutcome,
    IndexContent,
    IndexEntry,
    MatchedRule,
    Operation,
)
from rule_inject.server._format import fit_page, respond
from rule_inject.server.types import (
    DeleteEntryResult,
    EntryIssue,
    EntryRef,
    IndexIssue,
    ListRulesResult,
    ResponseFormat,
    RuleEntry,
    RuleMatch,
    SearchRulesResult,
    WriteEntryResult,
)
from rule_inject.shared.errors import IndexEditError, IndexReadError, SettingsReadError
from rule_inject.shared.json_types import JsonObject
from rule_inject.shared.settings import CONFIG_ENV, PROJECT_DIR_ENV, Settings, load_settings

# `list_rules` の `limit` の既定と上限
DEFAULT_LIST_LIMIT = 100
MAX_LIST_LIMIT = 500
# `cursor` が受け付ける値（有効なエントリの並びの中の位置を 10 進で記載した文字列）
CURSOR_PATTERN = r"^[0-9]+$"


def project_settings(project_dir: str, env: Mapping[str, str]) -> Settings:
    """`project_dir` を `CLAUDE_PROJECT_DIR` として、フックと同じ規則で設定を読む。呼び出しのたびに再読込する。"""
    if not os.path.isabs(project_dir):
        msg = f"project_dir は絶対パスで指定してください: {project_dir}"
        raise ToolError(msg)
    try:
        return load_settings({**env, PROJECT_DIR_ENV: project_dir})
    except SettingsReadError as exc:
        msg = f"{exc.path}: {exc.reason}"
        raise ToolError(msg) from exc


def configured_config_path(env: Mapping[str, str]) -> str | None:
    """サーバーが読んだ設定ファイルの場所を返却する。`RULE_INJECT_CONFIG` が無いときは None。"""
    configured = env.get(CONFIG_ENV)
    return os.path.expanduser(configured) if configured else None


def _editable_index(index: str, settings: Settings) -> str:
    """`index` が設定で読む索引のどれかを確認し、シンボリックリンクを解いた場所を返却する。"""
    resolved = os.path.realpath(os.path.expanduser(index))
    readable = {os.path.realpath(path) for path in settings.indexes}
    if resolved not in readable:
        locations = "、".join(settings.indexes) or "なし"
        msg = f"{index} は設定ファイルで読む索引でない。読む索引: {locations}"
        raise ToolError(msg)
    return resolved


def _read_indexes(
    settings: Settings, project_dir: str, env: Mapping[str, str]
) -> tuple[list[IndexContent], list[IndexIssue]]:
    """設定で読む索引を順に読み、`project_dir` での除外を適用した索引と、読めなかった索引の理由を返却する。"""
    contents: list[IndexContent] = []
    unreadable: list[IndexIssue] = []
    for index in settings.indexes:
        try:
            contents.append(exclude_project(read_index(index, env), project_dir))
        except IndexReadError as exc:
            unreadable.append(IndexIssue(index=exc.path, reason=exc.reason))
    return contents, unreadable


def _issue(content: IndexContent, outcome: EntryOutcome) -> EntryIssue:
    """読み飛ばした・無効・除外したエントリを、応答の 1 件にする。"""
    return EntryIssue(
        index=content.path,
        position=outcome.position,
        rev=outcome.rev,
        rule=str(outcome.raw["rule"]),
        reason=outcome.reason,
    )


def _rule_entry(content: IndexContent, outcome: EntryOutcome, entry: IndexEntry) -> RuleEntry:
    """有効なエントリを、索引に書き込んだままのパターンと解いたルールの場所の応答にする。"""
    raw = outcome.raw
    return RuleEntry(
        index=content.path,
        position=outcome.position,
        rev=outcome.rev,
        rule=entry.location,
        paths=list(raw.get("paths", [])),
        exclude=list(raw.get("exclude", [])),
        tools=list(raw.get("tools", [])),
        args=dict(raw.get("args", {})),
        exclude_args=dict(raw.get("exclude_args", {})),
        commands=list(raw.get("commands", [])),
        projects={"exclude": list(raw["projects"]["exclude"])} if "projects" in raw else {},
        on=[operation for operation in OPERATIONS if operation in entry.on],
        read_by=list(raw.get("read_by", [])),
        read_tool=raw.get("read_tool"),
        name=raw.get("name"),
    )


def _issues(contents: list[IndexContent], status: str) -> list[EntryIssue]:
    """状態が `status` のエントリを、索引の順に応答の一覧にする。"""
    return [
        _issue(content, outcome)
        for content in contents
        for outcome in content.outcomes
        if outcome.status == status
    ]


def list_rules(
    *,
    project_dir: str,
    limit: Annotated[int, Field(ge=1, le=MAX_LIST_LIMIT)] = DEFAULT_LIST_LIMIT,
    cursor: Annotated[str | None, Field(pattern=CURSOR_PATTERN)] = None,
    format: ResponseFormat = "markdown",
    env: Mapping[str, str],
) -> CallToolResult:
    """プロジェクトで読む索引と、有効なエントリを返却する。読めない索引・読み飛ばしたエントリ・無効のエントリ・除外したエントリも返却する。"""
    settings = project_settings(project_dir, env)
    contents, unreadable = _read_indexes(settings, project_dir, env)
    effective = [
        _rule_entry(content, outcome, outcome.entry)
        for content in contents
        for outcome in content.outcomes
        if outcome.status == "effective" and outcome.entry is not None
    ]
    skipped = _issues(contents, "skipped")
    disabled = _issues(contents, "disabled")
    excluded = _issues(contents, "excluded")
    start = int(cursor or 0)
    page = effective[start : start + limit]
    # 理由の一覧は先頭のページだけに記載する
    first_page = cursor is None

    def build(count: int) -> ListRulesResult:
        """ページの先頭から count 件を持つ応答を作る。"""
        end = start + count
        return ListRulesResult(
            success=True,
            output=(
                f"索引 {len(settings.indexes)} 件・有効なエントリ {len(effective)} 件・"
                f"読めない索引 {len(unreadable)} 件・読み飛ばしたエントリ {len(skipped)} 件・"
                f"無効のエントリ {len(disabled)} 件・除外したエントリ {len(excluded)} 件"
            ),
            config_path=configured_config_path(env),
            indexes=list(settings.indexes),
            entries=page[:count],
            unreadable_indexes=unreadable if first_page else [],
            skipped_entries=skipped if first_page else [],
            disabled_entries=disabled if first_page else [],
            excluded_entries=excluded if first_page else [],
            total=len(effective),
            next_cursor=str(end) if end < len(effective) else None,
        )

    result, _ = fit_page(build, len(page), format)
    return respond(result, format)


def _search_arguments_error(
    project_dir: str,
    path: str | None,
    operation: Literal["read", "write"] | None,
    tool_name: str | None,
    arguments: JsonObject | None,
) -> ToolError | None:
    """検索の引数の組み合わせの誤りを、引き渡し方を添えた ToolError にする。誤りが無ければ None。"""
    if (path is None) == (tool_name is None):
        return ToolError("path か tool_name のどちらか 1 つだけを指定してください")
    if path is not None and operation is None:
        return ToolError("path を指定するときは operation（read か write）も指定してください")
    if path is not None and not os.path.isabs(path):
        return ToolError(f"path は絶対パスで指定してください: {path}")
    if tool_name == BASH_TOOL_NAME and not isinstance((arguments or {}).get("command"), str):
        return ToolError(
            "tool_name に Bash を指定するときは arguments.command にコマンドを文字列で指定してください"
        )
    return None


def _entry_matcher(
    entries: Sequence[IndexEntry],
    *,
    project_dir: str,
    path: str | None,
    operation: Literal["read", "write"] | None,
    tool_name: str,
    arguments: JsonObject,
) -> tuple[Operation, Callable[[IndexEntry], list[MatchedRule]]]:
    """検索の引数から、照合に使用する操作の種別と、エントリ 1 件を照合する関数を決める。"""
    # パスでの検索
    if path is not None and operation is not None:
        return operation, lambda entry: match_path([entry], path, operation)
    # Bash のコマンドでの検索（`command` が文字列であることは確認済み）
    if tool_name == BASH_TOOL_NAME:
        command = str(arguments["command"])
        # コマンドの解析は 1 回だけ行い、ルールのファイルを読む操作は読む索引の全てのルールの場所で判定する
        read_paths = extract_read_paths(command, Path(project_dir), READ_COMMANDS)
        texts = command_texts(command)
        only_reads = reads_only(command, READ_COMMANDS)
        rules = rule_locations(entries)
        return "command", lambda entry: match_bash(
            [entry], read_paths=read_paths, texts=texts, reads_only=only_reads, rules=rules
        )
    # MCP のツールの呼び出しでの検索
    return "mcp", lambda entry: match_tool([entry], tool_name, arguments)


def search_rules(
    *,
    project_dir: str,
    path: str | None = None,
    operation: Literal["read", "write"] | None = None,
    tool_name: str | None = None,
    arguments: JsonObject | None = None,
    format: ResponseFormat = "markdown",
    env: Mapping[str, str],
) -> CallToolResult:
    """ファイルのパスと操作の種別か、MCP のツール・Bash の呼び出しを受け、フックと同じ照合で該当するルールを返却する。"""
    error = _search_arguments_error(project_dir, path, operation, tool_name, arguments)
    if error is not None:
        raise error
    settings = project_settings(project_dir, env)
    contents, unreadable = _read_indexes(settings, project_dir, env)
    entries = [
        outcome.entry
        for content in contents
        for outcome in content.outcomes
        if outcome.status == "effective" and outcome.entry is not None
    ]
    used_operation, match_entry = _entry_matcher(
        entries,
        project_dir=project_dir,
        path=path,
        operation=operation,
        tool_name=tool_name or "",
        arguments=arguments or {},
    )
    # 有効なエントリを 1 件ずつ照合し、ルールの場所ごとに初めて該当した順でまとめる
    blocking: dict[str, bool] = {}
    refs: dict[str, list[EntryRef]] = {}
    for content in contents:
        for outcome in content.outcomes:
            if outcome.status != "effective" or outcome.entry is None:
                continue
            for rule in match_entry(outcome.entry):
                blocking[rule.location] = blocking.get(rule.location, False) or rule.blocking
                refs.setdefault(rule.location, []).append(
                    EntryRef(index=content.path, position=outcome.position)
                )
    matches = [
        RuleMatch(rule=location, blocking=blocking[location], entries=refs[location])
        for location in blocking
    ]
    result = SearchRulesResult(
        success=True,
        output=(
            f"該当したルール {len(matches)} 件・"
            f"止めるルール {sum(match.blocking for match in matches)} 件"
        ),
        config_path=configured_config_path(env),
        operation=used_operation,
        matched=matches,
        unreadable_indexes=unreadable,
        skipped_entries=_issues(contents, "skipped"),
    )
    return respond(result, format)


def _write_arguments_error(
    entry: Mapping[str, object],
    position: int | None,
    expected_rev: str | None,
    remove_keys: list[str] | None,
) -> ToolError | None:
    """書き込みの引数の組み合わせの誤りを、引き渡し方を添えた ToolError にする。誤りが無ければ None。"""
    if position is not None and expected_rev is None:
        return ToolError("position を指定するときは expected_rev も指定してください")
    if position is None and remove_keys:
        return ToolError("remove_keys は position を指定するときだけ使用できます")
    overlapped = sorted(set(remove_keys or []) & set(entry))
    if overlapped:
        return ToolError(f"entry と remove_keys に同じキーがあります: {'、'.join(overlapped)}")
    return None


def write_index_entry(
    *,
    project_dir: str,
    index: str,
    entry: JsonObject,
    position: Annotated[int | None, Field(ge=0)] = None,
    expected_rev: str | None = None,
    remove_keys: list[str] | None = None,
    dry_run: bool = False,
    env: Mapping[str, str],
    locks: IndexLocks,
    check_change: CheckChange,
) -> CallToolResult:
    """設定ファイルで読む索引に、エントリを末尾へ新規作成するか、位置で指したエントリのキーを書き換える。"""
    error = _write_arguments_error(entry, position, expected_rev, remove_keys)
    if error is not None:
        raise error
    settings = project_settings(project_dir, env)
    index_path = _editable_index(index, settings)
    try:
        edited = write_entry(
            index_path,
            entry,
            position=position,
            expected_rev=expected_rev,
            remove_keys=remove_keys or [],
            dry_run=dry_run,
            locks=locks,
            check_change=check_change,
        )
    except IndexEditError as exc:
        msg = f"{exc.path}: {exc.reason}"
        raise ToolError(msg) from exc
    action = "書き込まずに確認しました" if dry_run else "書き込みました"
    result = WriteEntryResult(
        success=True,
        output=f"{edited.index} の rules[{edited.position}] を{action}",
        index=edited.index,
        position=edited.position,
        rev=edited.rev or "",
        written=edited.written,
        diff=edited.diff,
    )
    return respond(result, "json")


def delete_index_entry(
    *,
    project_dir: str,
    index: str,
    position: Annotated[int, Field(ge=0)],
    expected_rev: str,
    dry_run: bool = False,
    env: Mapping[str, str],
    locks: IndexLocks,
) -> CallToolResult:
    """設定ファイルで読む索引から、位置で指したエントリを削除する。"""
    settings = project_settings(project_dir, env)
    index_path = _editable_index(index, settings)
    try:
        edited = delete_entry(
            index_path, position=position, expected_rev=expected_rev, dry_run=dry_run, locks=locks
        )
    except IndexEditError as exc:
        msg = f"{exc.path}: {exc.reason}"
        raise ToolError(msg) from exc
    action = "削除せずに確認しました" if dry_run else "削除しました"
    result = DeleteEntryResult(
        success=True,
        output=f"{edited.index} の rules[{edited.position}] を{action}",
        index=edited.index,
        rule=edited.rule or "",
        written=edited.written,
        diff=edited.diff,
    )
    return respond(result, "json")
