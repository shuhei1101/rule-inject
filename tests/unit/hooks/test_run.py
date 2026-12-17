"""hooks/run.py の単体テスト。"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, cast

import pytest

if TYPE_CHECKING:
    from tests.json_tree import JsonTree

    from rule_inject.shared.json_types import JsonObject


RUN_PY = Path(__file__).resolve().parents[3] / "hooks" / "run.py"


@pytest.fixture
def run_module() -> ModuleType:
    """hooks/run.py をモジュールとして読み込む。"""
    spec = importlib.util.spec_from_file_location("hook_run", RUN_PY)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def imported_rule_inject_modules() -> Callable[[], list[str]]:
    """import 済みの rule_inject のモジュール名を返却する関数。"""

    def _names() -> list[str]:
        """sys.modules にある rule_inject 配下のモジュール名を返却する。"""
        return [name for name in sys.modules if name.split(".")[0] == "rule_inject"]

    return _names


@pytest.fixture
def without_rule_inject(
    monkeypatch: pytest.MonkeyPatch,
    imported_rule_inject_modules: Callable[[], list[str]],
) -> None:
    """import 済みの rule_inject のモジュールを除外し、テストの後に戻す。"""
    for name in imported_rule_inject_modules():
        monkeypatch.delitem(sys.modules, name)


def test_main(
    hook_env: dict[str, str],
    hook_payload: Callable[..., JsonObject],
    write_record: Callable[[Sequence[str]], Path],
    state_dir: Path,
    unwritable: Callable[[Path, int], Path],
) -> None:
    """子プロセスとして動かして終了コード 0 を返却する（正常系）。"""
    # 準備
    write_record(["/r/a.md"])
    unwritable(state_dir, 0o555)
    payload = hook_payload("SessionStart", source="compact")
    # 実行
    completed = subprocess.run(
        [sys.executable, str(RUN_PY), "work_rules"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env={**os.environ, **hook_env},
        check=False,
    )
    # 検証
    assert completed.returncode == 0
    output = cast("JsonTree", json.loads(completed.stdout))["hookSpecificOutput"]
    assert output.get("additionalContext", "")


def test_main_when_python_too_old(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    run_module: ModuleType,
    xdg_state_home: Path,
    hook_payload: Callable[..., JsonObject],
    imported_rule_inject_modules: Callable[[], list[str]],
    without_rule_inject: None,
) -> None:
    """バージョンが足りないとき通知して終える（正常系）。"""
    # 準備
    monkeypatch.setenv("XDG_STATE_HOME", str(xdg_state_home))
    payload = hook_payload("PreToolUse", tool_name="Write", tool_input={"file_path": "/p/a.py"})
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    monkeypatch.setattr(sys, "version_info", (3, 11, 0, "final", 0))
    # 実行
    code = cast("Callable[[list[str]], int]", run_module.main)(["rule_guide"])
    # 検証
    assert code == 0
    context = cast("JsonTree", json.loads(capsys.readouterr().out))["hookSpecificOutput"][
        "additionalContext"
    ]
    assert "3.12" in context
    assert "3.11" in context
    assert imported_rule_inject_modules() == []


def test_main_when_python_too_old_and_sweep_read(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    run_module: ModuleType,
    xdg_state_home: Path,
    default_log_folder: Path,
    hook_payload: Callable[..., JsonObject],
    read_lines: Callable[[Path], list[str]],
    without_rule_inject: None,
) -> None:
    """掃除のフックはバージョンが足りなくても通知を重ねない（正常系）。"""
    # 準備
    monkeypatch.setenv("XDG_STATE_HOME", str(xdg_state_home))
    payload = hook_payload("SessionStart", source="startup")
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    monkeypatch.setattr(sys, "version_info", (3, 11, 0, "final", 0))
    # 実行
    code = cast("Callable[[list[str]], int]", run_module.main)(["sweep_read"])
    # 検証
    assert code == 0
    assert capsys.readouterr().out == ""
    today_log = default_log_folder / f"{datetime.now(UTC):%Y%m%d}_rule-inject.log"
    assert len(read_lines(today_log)) == 1
    assert not (xdg_state_home / "rule-inject" / "rule-inject.log").exists()


def test_main_when_python_too_old_and_start_server(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    run_module: ModuleType,
    xdg_state_home: Path,
    default_log_folder: Path,
    hook_payload: Callable[..., JsonObject],
    read_lines: Callable[[Path], list[str]],
    without_rule_inject: None,
) -> None:
    """サーバーの起動の補助もバージョンが足りなくても通知を重ねない（正常系）。"""
    # 準備
    monkeypatch.setenv("XDG_STATE_HOME", str(xdg_state_home))
    payload = hook_payload("SessionStart", source="startup")
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    monkeypatch.setattr(sys, "version_info", (3, 11, 0, "final", 0))
    # 実行
    code = cast("Callable[[list[str]], int]", run_module.main)(["start_server"])
    # 検証
    assert code == 0
    assert capsys.readouterr().out == ""
    today_log = default_log_folder / f"{datetime.now(UTC):%Y%m%d}_rule-inject.log"
    assert len(read_lines(today_log)) == 1
