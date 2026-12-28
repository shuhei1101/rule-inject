"""server/__main__.py の単体テスト。"""

from __future__ import annotations

import os
import socket
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, cast

import pytest
import uvicorn

if TYPE_CHECKING:
    from starlette.types import ASGIApp


@pytest.fixture
def run_spy(monkeypatch: pytest.MonkeyPatch) -> list[uvicorn.Config]:
    """`uvicorn.Server.run` を、呼ばれたサーバーの設定を記録するだけの関数へ差し替える。"""
    calls: list[uvicorn.Config] = []

    def _run(self: uvicorn.Server, *args: object, **kwargs: object) -> None:
        """呼ばれたサーバーの設定を記録する（待ち受けない）。"""
        calls.append(self.config)

    monkeypatch.setattr(uvicorn.Server, "run", _run)
    return calls


@pytest.fixture
def execv_spy(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, list[str]]]:
    """`os.execv` を、呼ばれた引数を記録するだけの関数へ差し替える。"""
    calls: list[tuple[str, list[str]]] = []

    def _execv(path: str, args: list[str]) -> None:
        """呼ばれた引数を記録する（プロセスを置き換えない）。"""
        calls.append((path, list(args)))

    monkeypatch.setattr(os, "execv", _execv)
    return calls


@pytest.fixture
def free_port_env(monkeypatch: pytest.MonkeyPatch) -> int:
    """設定ファイルを指さず、空いているポートを `RULE_INJECT_PORT` に配置する。"""
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = cast("tuple[str, int]", probe.getsockname())[1]
    monkeypatch.delenv("RULE_INJECT_CONFIG", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", "/nonexistent-rule-inject-config")
    monkeypatch.setenv("RULE_INJECT_PORT", str(port))
    return port


def test_main_when_settings_unreadable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    run_spy: list[uvicorn.Config],
) -> None:
    """設定ファイルが読めなければ待ち受けずに終わる（異常系）。"""
    from rule_inject.server.__main__ import main

    # 準備
    config = tmp_path / "config" / "missing.yaml"
    monkeypatch.setenv("RULE_INJECT_CONFIG", str(config))
    monkeypatch.delenv("RULE_INJECT_PORT", raising=False)
    # 実行・検証
    with pytest.raises(SystemExit) as raised:
        main()
    assert raised.value.code == 1
    assert str(config) in capsys.readouterr().err
    assert run_spy == []


def test_main_when_port_in_use(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    run_spy: list[uvicorn.Config],
) -> None:
    """ポートが使用されていれば待ち受けずに終わる（異常系）。"""
    from rule_inject.server.__main__ import main

    # 準備
    monkeypatch.delenv("RULE_INJECT_CONFIG", raising=False)
    with socket.create_server(("127.0.0.1", 0)) as occupied:
        port = cast("tuple[str, int]", occupied.getsockname())[1]
        monkeypatch.setenv("RULE_INJECT_PORT", str(port))
        # 実行・検証
        with pytest.raises(SystemExit) as raised:
            main()
    assert raised.value.code == 1
    assert str(port) in capsys.readouterr().err
    assert run_spy == []


def test_main_when_restart_requested(
    monkeypatch: pytest.MonkeyPatch,
    free_port_env: int,
    run_spy: list[uvicorn.Config],
    execv_spy: list[tuple[str, list[str]]],
) -> None:
    """再起動で待ち受けを閉じたら同じプロセスで再起動する（正常系）。"""
    from rule_inject.server.__main__ import main
    from rule_inject.server.control import ServerControl

    # 準備
    def _restart_requested(self: ServerControl) -> bool:
        """再起動を求められた状態を返却する。"""
        return True

    monkeypatch.setattr(ServerControl, "restart_requested", property(_restart_requested))
    # 実行
    main()
    # 検証
    assert len(run_spy) == 1
    assert execv_spy == [(sys.executable, [sys.executable, "-m", "rule_inject.server"])]


def test_main_when_stopped(
    make_settings: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    free_port_env: int,
    run_spy: list[uvicorn.Config],
    execv_spy: list[tuple[str, list[str]]],
) -> None:
    """Ctrl+C・SIGTERM で終わったときは再起動しない（正常系）。"""
    from rule_inject.server.__main__ import main
    from rule_inject.server.control import ServerControl

    # 準備
    config = make_settings("global:\n  timeouts:\n    connection_close_seconds: 4\n")
    monkeypatch.setenv("RULE_INJECT_CONFIG", str(config))
    tracked: list[ASGIApp] = []

    def _track(self: ServerControl, app: ASGIApp) -> ASGIApp:
        """包んだことが分かるマーカーのアプリを返却する。"""
        wrapped = cast("ASGIApp", object())
        tracked.append(wrapped)
        return wrapped

    monkeypatch.setattr(ServerControl, "track", _track)
    # 実行
    main()
    # 検証
    assert execv_spy == []
    assert len(run_spy) == 1
    assert run_spy[0].timeout_graceful_shutdown == 4
    assert run_spy[0].port == free_port_env
    assert len(tracked) == 1
    assert run_spy[0].app is tracked[0]


def test_main_when_prompt_unreadable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    free_port_env: int,
    run_spy: list[uvicorn.Config],
) -> None:
    """プロンプトファイルが読めなければ待ち受けずに終わる（異常系）。"""
    from rule_inject.server import __main__ as entry
    from rule_inject.server.prompts import PromptLoadError

    # 準備
    prompt = tmp_path / "content" / "prompts" / "mcp" / "rule-inject" / "instructions.yaml"

    def _build_server(*args: object, **kwargs: object) -> NoReturn:
        """プロンプトファイルが読めない組み立てを再現する。"""
        raise PromptLoadError(str(prompt), "ファイルがありません")

    monkeypatch.setattr(entry, "build_server", _build_server)
    # 実行・検証
    with pytest.raises(SystemExit) as raised:
        entry.main()
    err = capsys.readouterr().err
    assert raised.value.code == 1
    assert str(prompt) in err
    assert "ファイルがありません" in err
    assert run_spy == []
