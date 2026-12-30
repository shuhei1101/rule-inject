"""サーバー自身の状態の確認・設定の再読込・再起動・更新のツールの本体。"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Mapping
from pathlib import Path
from typing import cast

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from rule_inject.server._format import respond
from rule_inject.server.clone import (
    RunCommand,
    UpdateFailedError,
    head_commit,
    plan_migrations,
    pull,
    read_version,
    sync_dependencies,
)
from rule_inject.server.control import ServerControl
from rule_inject.server.types import (
    ConfigState,
    ReloadSettingsResult,
    RestartResult,
    ServerStatusResult,
    UpdateResult,
    UpdateState,
)
from rule_inject.shared.errors import SettingsReadError
from rule_inject.shared.settings import (
    PROJECT_DIR_ENV,
    Settings,
    config_path,
    load_settings,
    load_timeouts,
)
from rule_inject.shared.settings_keys import GLOBAL_KEY_SPECS, TIMEOUT_KEY_SPECS
from rule_inject.shared.timeouts import TimeLimit, Timeouts

logger = logging.getLogger(__name__)


def _reported_value(value: object) -> object:
    """`Settings` の値を応答の値にする（`Path` は文字列、タプルは文字列のリスト、`Timeouts` はキーと秒数のマップ）。"""
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, tuple):
        return [str(item) for item in cast("tuple[object, ...]", value)]
    if isinstance(value, Timeouts):
        # `Timeouts` のフィールドは全て `TimeLimit` で、設定から作った秒数は整数
        return {
            spec.name: int(cast("TimeLimit", getattr(value, spec.name)).seconds)
            for spec in TIMEOUT_KEY_SPECS
            if spec.reported
        }
    return value


def get_server_status(
    *, env: Mapping[str, str], control: ServerControl, clone: Path, run: RunCommand
) -> CallToolResult:
    """待ち受けのポート・プロセス・起動した時刻・バージョン・クローンの commit と、設定ファイルを読めるかを返却する。"""
    # 設定ファイルが読めなくてもエラーにせず、読めない理由を記載する
    try:
        _read_settings(None, env)
        config = ConfigState(path=_read_config_path(env), readable=True, error=None)
    except ToolError as exc:
        config = ConfigState(path=_read_config_path(env), readable=False, error=str(exc))
    version = read_version(clone)
    commit = head_commit(clone, run=run, timeout=_current_timeouts(env).git_seconds)
    result = ServerStatusResult(
        success=True,
        output=(
            f"rule-inject {version or 'バージョン不明'}（{(commit or 'commit 不明')[:7]}）を "
            f"127.0.0.1:{control.port} で待ち受けています"
        ),
        port=control.port,
        pid=control.pid,
        started_at=control.started_at.isoformat(),
        version=version,
        clone=str(clone),
        commit=commit,
        config=config,
        restarting=control.restarting,
    )
    return respond(result, "json")


def reload_settings(*, project_dir: str | None = None, env: Mapping[str, str]) -> CallToolResult:
    """設定ファイルを再読込、読めたかと読んだ値を返却する。"""
    settings = _read_settings(project_dir, env)
    path = _read_config_path(env)
    # 応答の項目は `GLOBAL_KEY_SPECS` の `reported` が真のキー
    reported = {
        spec.name: _reported_value(cast("object", getattr(settings, spec.name)))
        for spec in GLOBAL_KEY_SPECS
        if spec.reported
    }
    result = ReloadSettingsResult.model_validate(
        {
            "success": True,
            "output": f"{path or '既定値'} を読みました（索引 {len(settings.indexes)} つ）",
            "config_path": path,
            **reported,
        }
    )
    return respond(result, "json")


async def restart_server(*, env: Mapping[str, str], control: ServerControl) -> CallToolResult:
    """再起動を始める。停止は、この応答を返却し終えた後に control が作ったタスクが進める。"""
    control.begin_restart(drain=_current_timeouts(env).restart_drain_seconds)
    result = RestartResult(
        success=True,
        output="再起動を始めました。再接続してから get_server_status で確認してください",
        pid=control.pid,
        restarting=True,
    )
    return respond(result, "json")


async def update_server(
    *, env: Mapping[str, str], control: ServerControl, clone: Path, run: RunCommand
) -> CallToolResult:
    """クローンへ上流の commit を取り込み、依存を再インストール、移し替えが要らなければ再起動を始める。"""
    control.begin_update()
    try:
        # 更新の途中で設定ファイルが変わっても、始めた時点の上限を使用する
        timeouts = _current_timeouts(env)
        # git・uv はブロックするため、スレッドで動かしてイベントループを止めない
        outcome = await asyncio.to_thread(pull, clone, run=run, timeout=timeouts.git_seconds)
        # 取り込む commit が無い: 何も変えずに返却する
        if not outcome.pulled:
            return _update_result(
                "up_to_date", outcome.before, outcome.after, [], "最新のため何も変えませんでした"
            )
        # 取り込んだ後の失敗は、クローンが進んだことが分かるよう取り込んだ commit を添える
        try:
            await asyncio.to_thread(
                sync_dependencies, clone, env, run=run, timeout=timeouts.dependency_sync_seconds
            )
            migrations = await asyncio.to_thread(
                plan_migrations, clone, env, run=run, timeout=timeouts.migration_plan_seconds
            )
        except UpdateFailedError as exc:
            msg = f"{exc}（取り込んだ commit: {outcome.after}）"
            raise UpdateFailedError(msg) from exc
        # 移し替えが要る: 再起動せず、手順と global-setup を案内する
        if migrations:
            return _update_result(
                "migration_required",
                outcome.before,
                outcome.after,
                migrations,
                f"{outcome.before[:7]} から {outcome.after[:7]} へ取り込みましたが、"
                "設定の移し替えが要るため再起動していません。"
                "/rule-inject:global-setup で移し替えてから restart_server を呼んでください",
            )
        # 移し替えが要らない: 更新のマーカーを下ろすのと再起動の開始を 1 回で行う
        control.finish_update_and_restart(drain=timeouts.restart_drain_seconds)
        return _update_result(
            "restarting",
            outcome.before,
            outcome.after,
            [],
            f"{outcome.before[:7]} から {outcome.after[:7]} へ更新し、再起動を始めました",
        )
    finally:
        control.end_update()


def _update_result(
    state: UpdateState, before: str, after: str, steps: list[str], output: str
) -> CallToolResult:
    """更新の応答を作る。"""
    result = UpdateResult(
        success=True, output=output, state=state, before=before, after=after, steps=steps
    )
    return respond(result, "json")


def _read_settings(project_dir: str | None, env: Mapping[str, str]) -> Settings:
    """フックと同じ規則で設定を読む。project_dir があればそのプロジェクトとして読む。"""
    if project_dir is not None and not os.path.isabs(project_dir):
        msg = f"project_dir は絶対パスで指定してください: {project_dir}"
        raise ToolError(msg)
    values = {key: value for key, value in env.items() if key != PROJECT_DIR_ENV}
    if project_dir is not None:
        values[PROJECT_DIR_ENV] = project_dir
    try:
        return load_settings(values)
    except SettingsReadError as exc:
        msg = f"{exc.path}: {exc.reason}"
        raise ToolError(msg) from exc


def _current_timeouts(env: Mapping[str, str]) -> Timeouts:
    """呼び出した時点の設定ファイルのタイムアウトを返却する。読めなければ警告を書き込んで既定値を返却する。"""
    timeouts, error = load_timeouts(env)
    if error is not None:
        logger.warning(
            "%s を読めないため、タイムアウトを既定値にします: %s", error.path, error.reason
        )
    return timeouts


def _read_config_path(env: Mapping[str, str]) -> str | None:
    """読んだ設定ファイルの場所。既定のパスにファイルが無く読まなかったときは None。"""
    # tools.configured_config_path は、既定のパスのファイルを読んだ場合も None を返却するため使用しない
    path = config_path(env)
    return str(path) if path.is_file() else None
