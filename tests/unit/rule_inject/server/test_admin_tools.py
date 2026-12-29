"""server/admin_tools.py の単体テスト。"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from mcp.server.mcpserver.exceptions import ToolError

if TYPE_CHECKING:
    import uvicorn
    from tests.json_tree import JsonTree

    from rule_inject.server.clone import RunCommand
    from rule_inject.server.control import ServerControl
    from rule_inject.shared.timeouts import TimeLimit


PORT = 8783
COMMIT_BEFORE = "a" * 40
COMMIT_AFTER = "b" * 40


def _commit_run(commit: str) -> RunCommand:
    """`git rev-parse HEAD` に commit を返却する `RunCommand`。"""
    from rule_inject.server.clone import CommandResult

    def _run(
        args: Sequence[str],
        *,
        cwd: Path,
        timeout: TimeLimit,
        env: Mapping[str, str] | None = None,
    ) -> CommandResult:
        """commit を標準出力に返却する。"""
        return CommandResult(returncode=0, stdout=f"{commit}\n", stderr="")

    return _run


@pytest.fixture
def clone_dir(tmp_path: Path) -> Path:
    """`version.ini` を配置したクローンの代わりのフォルダ。"""
    clone = tmp_path / "clone"
    clone.mkdir()
    (clone / "version.ini").write_text("v0.2.4\n", encoding="utf-8")
    return clone


@pytest.fixture
def control() -> ServerControl:
    """`should_exit` だけを持つ代わりのサーバーを受け取った `ServerControl`。"""
    from rule_inject.server.control import ServerControl

    server_control = ServerControl(port=PORT)
    fake_server = cast("uvicorn.Server", SimpleNamespace(should_exit=False))
    server_control.attach(fake_server)
    return server_control


@pytest.fixture
def stub_update(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[str]]:
    """`pull`・`sync_dependencies`・`plan_migrations` を差し替え、呼ばれた順を返却する factory。"""
    from rule_inject.server import admin_tools
    from rule_inject.server.clone import PullOutcome, UpdateFailedError

    def _stub(
        *, pulled: bool, migrations: list[str] | None = None, sync_fails: bool = False
    ) -> list[str]:
        """差し替える関数の結果を決める。"""
        calls: list[str] = []

        def _pull(clone: Path, *, run: RunCommand, timeout: TimeLimit) -> PullOutcome:
            calls.append("pull")
            after = COMMIT_AFTER if pulled else COMMIT_BEFORE
            return PullOutcome(before=COMMIT_BEFORE, after=after, pulled=pulled)

        def _sync(
            clone: Path, env: Mapping[str, str], *, run: RunCommand, timeout: TimeLimit
        ) -> None:
            calls.append("sync")
            if sync_fails:
                msg = "uv sync --extra server が終了コード 1 で終わった"
                raise UpdateFailedError(msg)

        def _plan(
            clone: Path, env: Mapping[str, str], *, run: RunCommand, timeout: TimeLimit
        ) -> list[str]:
            calls.append("plan")
            return list(migrations or [])

        monkeypatch.setattr(admin_tools, "pull", _pull)
        monkeypatch.setattr(admin_tools, "sync_dependencies", _sync)
        monkeypatch.setattr(admin_tools, "plan_migrations", _plan)
        return calls

    return _stub


def test_get_server_status(
    server_env: Callable[..., dict[str, str]], clone_dir: Path, control: ServerControl
) -> None:
    """稼働の状態とクローンを返却する（正常系）。"""
    from rule_inject.server.admin_tools import get_server_status

    # 準備
    env = server_env("global:\n  indexes: []\n")
    # 実行
    result = get_server_status(
        env=env, control=control, clone=clone_dir, run=_commit_run(COMMIT_BEFORE)
    )
    # 検証
    content = cast("JsonTree", result.structured_content)
    assert result.is_error is False
    assert content["version"] == "v0.2.4"
    assert content["commit"] == COMMIT_BEFORE
    assert content["port"] == PORT
    assert content["pid"] == control.pid
    assert content["config"]["readable"] is True
    assert content["config"]["path"] == env["RULE_INJECT_CONFIG"]
    assert content["restarting"] is False


def test_get_server_status_when_settings_unreadable(
    server_env: Callable[..., dict[str, str]], clone_dir: Path, control: ServerControl
) -> None:
    """設定ファイルが読めなくてもエラーにしない（正常系）。"""
    from rule_inject.server.admin_tools import get_server_status

    # 準備
    env = server_env("global:\n  unknown_key: 1\n")
    # 実行
    result = get_server_status(
        env=env, control=control, clone=clone_dir, run=_commit_run(COMMIT_BEFORE)
    )
    # 検証
    content = cast("JsonTree", result.structured_content)
    assert result.is_error is False
    assert content["config"]["readable"] is False
    assert content["config"]["path"] == env["RULE_INJECT_CONFIG"]
    assert env["RULE_INJECT_CONFIG"] in content["config"]["error"]
    assert "unknown_key" in content["config"]["error"]


def test_reload_settings(server_env: Callable[..., dict[str, str]], tmp_path: Path) -> None:
    """読んだ値を返却する（正常系）。"""
    from rule_inject.server.admin_tools import reload_settings
    from rule_inject.shared.settings_keys import TIMEOUT_KEY_SPECS

    # 準備
    first = tmp_path / "first.yaml"
    second = tmp_path / "second.yaml"
    env = server_env(
        f"global:\n  indexes:\n    - {first}\n    - {second}\n  log_retention_days: 7\n"
        "  timeouts:\n    project_index_query_seconds: 120\n"
    )
    # 実行
    result = reload_settings(env=env)
    # 検証
    content = cast("JsonTree", result.structured_content)
    assert content["indexes"] == [str(first), str(second)]
    assert content["log_retention_days"] == 7
    assert set(content["timeouts"]) == {spec.name for spec in TIMEOUT_KEY_SPECS if spec.reported}
    assert content["timeouts"]["project_index_query_seconds"] == 120
    assert content["timeouts"]["restart_drain_seconds"] == 180
    assert content["config_path"] == env["RULE_INJECT_CONFIG"]


def test_reload_settings_when_unreadable(server_env: Callable[..., dict[str, str]]) -> None:
    """読めない設定ファイル（異常系）。"""
    from rule_inject.server.admin_tools import reload_settings

    # 準備
    env = server_env("global:\n  unknown_key: 1\n")
    # 実行・検証
    with pytest.raises(ToolError, match=r"settings\.yaml"):
        reload_settings(env=env)


def test_restart_server(control: ServerControl) -> None:
    """再起動を始める（正常系）。"""
    from rule_inject.server.admin_tools import restart_server

    # 実行
    result = asyncio.run(restart_server(env={}, control=control))
    # 検証
    assert cast("JsonTree", result.structured_content)["restarting"] is True
    assert cast("JsonTree", result.structured_content)["pid"] == control.pid
    assert control.restarting is True


def test_restart_server_when_timeouts(
    server_env: Callable[..., dict[str, str]],
    control: ServerControl,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """再起動を始めた時点の設定ファイルの停止の待ちを引き渡す（正常系）。"""
    from rule_inject.server.admin_tools import restart_server

    # 準備
    env = server_env("global:\n  timeouts:\n    restart_drain_seconds: 70\n")
    received: list[float] = []

    def _begin_restart(*, drain: TimeLimit) -> None:
        """停止の待ちの上限を記録する。"""
        received.append(drain.seconds)

    monkeypatch.setattr(control, "begin_restart", _begin_restart)
    # 実行
    asyncio.run(restart_server(env=env, control=control))
    # 検証
    assert received == [70]


def test_update_server(
    control: ServerControl, clone_dir: Path, stub_update: Callable[..., list[str]]
) -> None:
    """取り込んで再起動を始める（正常系）。"""
    from rule_inject.server.admin_tools import update_server

    # 準備
    calls = stub_update(pulled=True, migrations=[])
    # 実行
    result = asyncio.run(
        update_server(env={}, control=control, clone=clone_dir, run=_commit_run(COMMIT_AFTER))
    )
    # 検証
    content = cast("JsonTree", result.structured_content)
    assert content["state"] == "restarting"
    assert content["before"] == COMMIT_BEFORE
    assert content["after"] == COMMIT_AFTER
    assert calls == ["pull", "sync", "plan"]
    assert control.restarting is True


def test_update_server_when_up_to_date(
    control: ServerControl, clone_dir: Path, stub_update: Callable[..., list[str]]
) -> None:
    """新しい commit が無ければ何もしない（正常系）。"""
    from rule_inject.server.admin_tools import update_server

    # 準備
    calls = stub_update(pulled=False)
    # 実行
    result = asyncio.run(
        update_server(env={}, control=control, clone=clone_dir, run=_commit_run(COMMIT_BEFORE))
    )
    # 検証
    assert cast("JsonTree", result.structured_content)["state"] == "up_to_date"
    assert calls == ["pull"]
    assert control.restarting is False


def test_update_server_when_migration_required(
    control: ServerControl, clone_dir: Path, stub_update: Callable[..., list[str]]
) -> None:
    """移し替えが要れば再起動しない（正常系）。"""
    from rule_inject.server.admin_tools import update_server

    # 準備
    stub_update(
        pulled=True, migrations=["global.server_port を削除し、env の RULE_INJECT_PORT へ移す"]
    )
    # 実行
    result = asyncio.run(
        update_server(env={}, control=control, clone=clone_dir, run=_commit_run(COMMIT_AFTER))
    )
    # 検証
    content = cast("JsonTree", result.structured_content)
    assert content["state"] == "migration_required"
    assert content["steps"] == ["global.server_port を削除し、env の RULE_INJECT_PORT へ移す"]
    assert "global-setup" in content["output"]
    assert control.restarting is False


def test_update_server_when_failed(
    control: ServerControl, clone_dir: Path, stub_update: Callable[..., list[str]]
) -> None:
    """失敗したら更新のマーカーを下ろす（異常系）。"""
    from rule_inject.server.admin_tools import update_server
    from rule_inject.server.clone import UpdateFailedError

    # 準備
    stub_update(pulled=True, sync_fails=True)
    # 実行・検証
    with pytest.raises(UpdateFailedError, match="uv sync"):
        asyncio.run(
            update_server(env={}, control=control, clone=clone_dir, run=_commit_run(COMMIT_AFTER))
        )
    control.begin_update()
    assert control.restarting is False


def test_reload_settings_when_key_specs() -> None:
    """応答の項目が global のキーの定義と一致する（正常系）。"""
    from rule_inject.server.types import ReloadSettingsResult
    from rule_inject.shared.settings_keys import GLOBAL_KEY_SPECS

    # 実行
    fields = set(ReloadSettingsResult.model_fields) - {"success", "output", "config_path"}
    # 検証
    assert fields == {spec.name for spec in GLOBAL_KEY_SPECS if spec.reported}


def test_update_server_when_timeouts(
    server_env: Callable[..., dict[str, str]],
    clone_dir: Path,
    control: ServerControl,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """更新を始めた時点の設定ファイルのタイムアウトを引き渡す（正常系）。"""
    from rule_inject.server import admin_tools
    from rule_inject.server.clone import PullOutcome

    # 準備
    env = server_env(
        "global:\n"
        "  timeouts:\n"
        "    git_seconds: 180\n"
        "    dependency_sync_seconds: 600\n"
        "    migration_plan_seconds: 90\n"
        "    restart_drain_seconds: 70\n"
    )
    received: list[tuple[str, float]] = []

    def _pull(clone: Path, *, run: RunCommand, timeout: TimeLimit) -> PullOutcome:
        """上限を記録して、取り込んだ結果を返却する。"""
        received.append(("pull", timeout.seconds))
        return PullOutcome(before=COMMIT_BEFORE, after=COMMIT_AFTER, pulled=True)

    def _sync(clone: Path, env: Mapping[str, str], *, run: RunCommand, timeout: TimeLimit) -> None:
        """上限を記録する。"""
        received.append(("sync_dependencies", timeout.seconds))

    def _plan(
        clone: Path, env: Mapping[str, str], *, run: RunCommand, timeout: TimeLimit
    ) -> list[str]:
        """上限を記録して、移し替えの無い結果を返却する。"""
        received.append(("plan_migrations", timeout.seconds))
        return []

    def _finish(*, drain: TimeLimit) -> None:
        """停止の待ちの上限を記録する。"""
        received.append(("finish_update_and_restart", drain.seconds))

    monkeypatch.setattr(admin_tools, "pull", _pull)
    monkeypatch.setattr(admin_tools, "sync_dependencies", _sync)
    monkeypatch.setattr(admin_tools, "plan_migrations", _plan)
    monkeypatch.setattr(control, "finish_update_and_restart", _finish)
    # 実行
    asyncio.run(
        admin_tools.update_server(
            env=env, control=control, clone=clone_dir, run=_commit_run(COMMIT_AFTER)
        )
    )
    # 検証
    assert received == [
        ("pull", 180),
        ("sync_dependencies", 600),
        ("plan_migrations", 90),
        ("finish_update_and_restart", 70),
    ]


def test_current_timeouts_when_unreadable(
    server_env: Callable[..., dict[str, str]], caplog: pytest.LogCaptureFixture
) -> None:
    """設定ファイルを読み込めなければ警告を書き込んで既定値を返却する（正常系）。"""
    from rule_inject.server.admin_tools import _current_timeouts  # pyright: ignore[reportPrivateUsage] 非公開の処理を直接確認する単体テストのため
    from rule_inject.shared.settings_keys import TIMEOUT_KEY_SPECS

    # 準備
    defaults = {spec.name: spec.default for spec in TIMEOUT_KEY_SPECS}
    env = server_env("global:\n  unknown_key: 1\n  timeouts:\n    git_seconds: 180\n")
    # 実行
    timeouts = _current_timeouts(env)
    # 検証
    assert timeouts.git_seconds.seconds == defaults["git_seconds"]
    assert len(caplog.records) == 1
    assert caplog.records[0].levelname == "WARNING"
    message = caplog.records[0].getMessage()
    assert env["RULE_INJECT_CONFIG"] in message
    assert "unknown_key" in message
