"""hooks/fill_config.py の単体テスト。"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from rule_inject.hooks._runner import HookOutput, PreToolUseOutput
from rule_inject.hooks.fill_config import DECISION_REASON, fill_config
from rule_inject.shared.errors import PromptLoadError
from rule_inject.shared.json_types import JsonObject
from rule_inject.shared.prompts import load_hook_prompt

if TYPE_CHECKING:
    from tests.json_tree import JsonTree


TOOL_PREFIX = "mcp__plugin_rule-inject_rule-inject__"
SEARCH_RULES = f"{TOOL_PREFIX}search_rules"
# 変数参照を持つエントリと、無効にした変数参照のエントリを持つ索引
VARIABLE_INDEX = (
    "rules:\n"
    '  - rule: "!{RULE_ROOT}/a.md"\n'
    "    paths:\n"
    '      - "**/*.py"\n'
    '  - rule: "!{OFF_ROOT}/b.md"\n'
    "    enabled: false\n"
    "    paths:\n"
    '      - "**/*.py"\n'
)
# セッションに無い変数参照を持つ索引
MISSING_INDEX = 'rules:\n  - rule: "!{MISSING}/a.md"\n    paths:\n      - "**/*.py"\n'
# 別のプロジェクトの直下の索引
OTHER_PROJECT_INDEX = 'rules:\n  - rule: "!{OTHER_ROOT}/a.md"\n    paths:\n      - "**/*.py"\n'


def _pre_tool_use(result: HookOutput | None) -> PreToolUseOutput:
    """PreToolUse の出力の `hookSpecificOutput` を取り出す。"""
    assert result is not None
    return cast("PreToolUseOutput", result["hookSpecificOutput"])


def _session_env(result: HookOutput | None) -> JsonObject:
    """書き換えた入力の `session_env` を取り出す。"""
    session_env = _pre_tool_use(result).get("updatedInput", {})["session_env"]
    assert isinstance(session_env, dict)
    return session_env


def test_fill_config(
    tmp_path: Path,
    settings_env: Callable[..., dict[str, str]],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """3 つの環境変数を `session_env` に入れて許可する（正常系）。"""
    # 準備
    env = {
        **settings_env(indexes=[]),
        "XDG_CONFIG_HOME": str(tmp_path / "xdg_config"),
        "XDG_STATE_HOME": str(tmp_path / "xdg_state"),
        "HOME": str(tmp_path / "home"),
    }
    payload = hook_payload(
        "PreToolUse",
        tool_name=SEARCH_RULES,
        tool_input={"path": "/p/a.py", "session_env": {"RULE_INJECT_CONFIG": "/other.yaml"}},
    )
    # 実行
    result = fill_config(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert output["hookEventName"] == "PreToolUse"
    assert output.get("permissionDecision", "") == "allow"
    assert output.get("permissionDecisionReason", "") == load_hook_prompt(DECISION_REASON)
    assert output.get("updatedInput", {})["session_env"] == {
        "RULE_INJECT_CONFIG": env["RULE_INJECT_CONFIG"],
        "XDG_CONFIG_HOME": str(tmp_path / "xdg_config"),
        "XDG_STATE_HOME": str(tmp_path / "xdg_state"),
    }
    assert output.get("updatedInput", {})["path"] == "/p/a.py"


def test_fill_config_when_env_absent(
    tmp_path: Path,
    hook_payload: Callable[..., JsonObject],
) -> None:
    """無い環境変数はキーに持たない（正常系）。"""
    # 準備
    env = {"XDG_CONFIG_HOME": str(tmp_path / "xdg_config")}
    payload = hook_payload("PreToolUse", tool_name=SEARCH_RULES, tool_input={"path": "/p/a.py"})
    # 実行
    result = fill_config(payload, env)
    # 検証
    assert result is not None
    assert _session_env(result) == {
        "XDG_CONFIG_HOME": str(tmp_path / "xdg_config"),
    }


@pytest.mark.parametrize(
    "tool_name",
    [
        pytest.param(f"{TOOL_PREFIX}get_server_status", id="get_server_status"),
        pytest.param(f"{TOOL_PREFIX}reload_settings", id="reload_settings"),
        pytest.param(f"{TOOL_PREFIX}restart_server", id="restart_server"),
        pytest.param(f"{TOOL_PREFIX}update_server", id="update_server"),
        pytest.param("mcp__other__list_rules", id="other_server"),
    ],
)
def test_fill_config_when_tool_not_targeted(
    tool_name: str,
    hook_env: dict[str, str],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """対象外のツールには何も返却しない（正常系）。"""
    # 準備
    payload = hook_payload("PreToolUse", tool_name=tool_name, tool_input={})
    # 実行
    result = fill_config(payload, hook_env)
    # 検証
    assert result is None


def test_fill_config_when_input_not_object(
    hook_env: dict[str, str],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """`tool_input` がオブジェクトでなければ何も返却しない（正常系）。"""
    # 準備
    payload = hook_payload("PreToolUse", tool_name=SEARCH_RULES)
    payload["tool_input"] = "path"
    # 実行
    result = fill_config(payload, hook_env)
    # 検証
    assert result is None


def test_fill_config_when_index_has_variable(
    settings_env: Callable[..., dict[str, str]],
    make_index: Callable[..., Path],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """索引に出る変数参照の値も入れる（正常系）。"""
    # 準備
    env = {
        **settings_env(indexes=[str(make_index(VARIABLE_INDEX))]),
        "RULE_ROOT": "/rules",
        "OFF_ROOT": "/off",
        "OTHER": "other",
    }
    payload = hook_payload("PreToolUse", tool_name=SEARCH_RULES, tool_input={})
    # 実行
    result = fill_config(payload, env)
    # 検証
    assert result is not None
    session_env = _session_env(result)
    assert session_env["RULE_ROOT"] == "/rules"
    assert "OFF_ROOT" not in session_env
    assert "OTHER" not in session_env


def test_fill_config_when_variable_unset(
    settings_env: Callable[..., dict[str, str]],
    make_index: Callable[..., Path],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """セッションに無い変数参照の名前は入れない（正常系）。"""
    # 準備
    env = settings_env(indexes=[str(make_index(MISSING_INDEX))])
    payload = hook_payload("PreToolUse", tool_name=SEARCH_RULES, tool_input={})
    # 実行
    result = fill_config(payload, env)
    # 検証
    assert result is not None
    assert "MISSING" not in _session_env(result)


def test_fill_config_when_settings_unreadable(
    unreadable_env: Callable[[str], dict[str, str]],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """設定ファイルが読めなくても環境変数を入れる（正常系）。"""
    # 準備
    env = unreadable_env("missing")
    payload = hook_payload("PreToolUse", tool_name=SEARCH_RULES, tool_input={})
    # 実行
    result = fill_config(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert output.get("permissionDecision", "") == "allow"
    assert _session_env(result)["RULE_INJECT_CONFIG"] == env["RULE_INJECT_CONFIG"]


def test_fill_config_when_project_dir_differs(
    tmp_path: Path,
    settings_env: Callable[..., dict[str, str]],
    hook_payload: Callable[..., JsonObject],
) -> None:
    """ツールの `project_dir` のプロジェクトの索引の変数参照の名前を入れる（正常系）。"""
    # 準備
    session_project = tmp_path / "session_project"
    session_project.mkdir()
    other_project = tmp_path / "other_project"
    other_project.mkdir()
    (other_project / "rules.yaml").write_text(OTHER_PROJECT_INDEX, encoding="utf-8")
    env = {
        **settings_env(),
        "CLAUDE_PROJECT_DIR": str(session_project),
        "OTHER_ROOT": "/other",
    }
    payload = hook_payload(
        "PreToolUse",
        tool_name=SEARCH_RULES,
        tool_input={"project_dir": str(other_project)},
    )
    # 実行
    result = fill_config(payload, env)
    # 検証
    assert result is not None
    assert _session_env(result)["OTHER_ROOT"] == "/other"


def test_fill_config_when_prompt_unreadable(
    tmp_path: Path,
    hook_payload: Callable[..., JsonObject],
    monkeypatch: pytest.MonkeyPatch,
    read_logs_in: Callable[[Path], list[JsonTree]],
) -> None:
    """許可の理由のプロンプトファイルが読めなければ理由を除いて入力を書き換える（異常系）。"""
    # 準備
    xdg_state = tmp_path / "xdg_state"
    env = {"XDG_STATE_HOME": str(xdg_state), "XDG_CONFIG_HOME": str(tmp_path / "xdg_config")}
    payload = hook_payload("PreToolUse", tool_name=SEARCH_RULES, tool_input={"path": "/p/a.py"})

    def unreadable(name: str, values: object = None) -> str:
        msg = f"/p/{name}.yaml"
        raise PromptLoadError(msg, "FileNotFoundError: 無い")

    # `rule_inject.hooks` が同じ名前の関数を公開するため、モジュールは import_module で取る
    fill_config_module = importlib.import_module("rule_inject.hooks.fill_config")
    monkeypatch.setattr(fill_config_module, "load_hook_prompt", unreadable)
    # 実行
    result = fill_config(payload, env)
    # 検証
    assert result is not None
    output = _pre_tool_use(result)
    assert output.get("permissionDecision", "") == "allow"
    assert "session_env" in output.get("updatedInput", {})
    assert "permissionDecisionReason" not in output
    logged = read_logs_in(xdg_state / "rule-inject" / "logs")
    assert [entry["operation"] for entry in logged] == ["read_prompt"]
