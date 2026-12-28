"""shared/settings.py の単体テスト。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from rule_inject.shared.errors import SettingsReadError
from rule_inject.shared.settings import (
    _matches_project,  # pyright: ignore[reportPrivateUsage] 非公開の処理を直接確認する単体テストのため
    backup_dir,
    config_path,
    load_settings,
)


@pytest.fixture
def project_dir(tmp_path: Path) -> Path:
    """起動したプロジェクトの直下（`CLAUDE_PROJECT_DIR`）。"""
    path = tmp_path / "repo"
    path.mkdir()
    return path


def test_load_settings(
    tmp_path: Path,
    project_dir: Path,
    make_settings: Callable[..., Path],
) -> None:
    """設定ファイルの値を使用する（正常系）。"""
    # 準備
    (project_dir / "rules.yaml").write_text("rules: []\n", encoding="utf-8")
    config = make_settings(
        "global:\n"
        "  indexes:\n"
        "    - /g/rules.yaml\n"
        f"  state_dir: {tmp_path / 'state'}\n"
        f"  log_dir: {tmp_path / 'logs'}\n"
        "  record_retention_days: 7\n"
        "  log_retention_days: 5\n"
        "projects:\n"
        f"  - match: {project_dir.name}\n"
        "    indexes:\n"
        "      - rules/a.yaml\n"
    )
    env = {"RULE_INJECT_CONFIG": str(config), "CLAUDE_PROJECT_DIR": str(project_dir)}
    # 実行
    result = load_settings(env)
    # 検証
    assert result.indexes == ("/g/rules.yaml", str(project_dir / "rules" / "a.yaml"))
    assert result.state_dir == tmp_path / "state"
    assert result.log_dir == tmp_path / "logs"
    assert result.record_retention_days == 7
    assert result.log_retention_days == 5


def test_load_settings_when_no_config(tmp_path: Path, project_dir: Path) -> None:
    """`RULE_INJECT_CONFIG` が無ければ既定値を使用する（正常系）。"""
    # 準備
    user_index = tmp_path / "xdg_config" / "rule-inject" / "rules.yaml"
    user_index.parent.mkdir(parents=True)
    user_index.write_text("rules: []\n", encoding="utf-8")
    project_index = project_dir / "rules.yaml"
    project_index.write_text("rules: []\n", encoding="utf-8")
    env = {
        "XDG_CONFIG_HOME": str(tmp_path / "xdg_config"),
        "XDG_STATE_HOME": str(tmp_path / "xdg_state"),
        "CLAUDE_PROJECT_DIR": str(project_dir),
    }
    # 実行
    result = load_settings(env)
    # 検証
    assert result.indexes == (str(user_index), str(project_index))
    assert result.state_dir == tmp_path / "xdg_state" / "rule-inject"
    assert result.log_dir == tmp_path / "xdg_state" / "rule-inject" / "logs"
    assert result.record_retention_days == 30
    assert result.log_retention_days == 3


def test_load_settings_when_default_missing(tmp_path: Path, project_dir: Path) -> None:
    """既定の配置場所に索引が無ければ並べない（正常系）。"""
    # 準備
    (tmp_path / "xdg_config").mkdir()
    env = {
        "XDG_CONFIG_HOME": str(tmp_path / "xdg_config"),
        "CLAUDE_PROJECT_DIR": str(project_dir),
    }
    # 実行
    result = load_settings(env)
    # 検証
    assert result.indexes == ()


def test_load_settings_when_projects_order(
    project_dir: Path,
    make_settings: Callable[..., Path],
) -> None:
    """該当した要素を並びの順に重ねる（正常系）。"""
    # 準備
    config = make_settings(
        "global:\n"
        "  indexes: [/g.yaml]\n"
        "projects:\n"
        f"  - match: {project_dir.name}\n"
        "    indexes: [/a.yaml]\n"
        "  - match: other\n"
        "    indexes: [/b.yaml]\n"
        f"  - match: {project_dir}\n"
        "    indexes: [/c.yaml]\n"
    )
    env = {"RULE_INJECT_CONFIG": str(config), "CLAUDE_PROJECT_DIR": str(project_dir)}
    # 実行
    result = load_settings(env)
    # 検証
    assert result.indexes == ("/g.yaml", "/a.yaml", "/c.yaml")


def test_load_settings_when_indexes_empty(
    tmp_path: Path,
    project_dir: Path,
    make_settings: Callable[..., Path],
) -> None:
    """空の並びは既定の配置場所も読まない（正常系）。"""
    # 準備
    user_index = tmp_path / "xdg_config" / "rule-inject" / "rules.yaml"
    user_index.parent.mkdir(parents=True)
    user_index.write_text("rules: []\n", encoding="utf-8")
    (project_dir / "rules.yaml").write_text("rules: []\n", encoding="utf-8")
    config = make_settings(
        f"global:\n  indexes: []\nprojects:\n  - match: {project_dir.name}\n    indexes: []\n"
    )
    env = {
        "RULE_INJECT_CONFIG": str(config),
        "XDG_CONFIG_HOME": str(tmp_path / "xdg_config"),
        "CLAUDE_PROJECT_DIR": str(project_dir),
    }
    # 実行
    result = load_settings(env)
    # 検証
    assert result.indexes == ()


def test_load_settings_when_no_project_dir(
    project_dir: Path,
    make_settings: Callable[..., Path],
) -> None:
    """`CLAUDE_PROJECT_DIR` が無ければどの要素も照合しない（正常系）。"""
    # 準備
    config = make_settings(
        "global:\n"
        "  indexes: [/g.yaml]\n"
        "projects:\n"
        f"  - match: {project_dir}\n"
        "    indexes: [/a.yaml]\n"
        f"  - match: {project_dir.name}\n"
        "    indexes: [/b.yaml]\n"
    )
    env = {"RULE_INJECT_CONFIG": str(config)}
    # 実行
    result = load_settings(env)
    # 検証
    assert result.indexes == ("/g.yaml",)


def test_load_settings_when_home(isolated_home: Path) -> None:
    """`RULE_INJECT_CONFIG` の `~` を展開する（正常系）。"""
    # 準備
    config = isolated_home / "c" / "settings.yaml"
    config.parent.mkdir(parents=True)
    config.write_text("global:\n  log_retention_days: 5\n", encoding="utf-8")
    env = {"RULE_INJECT_CONFIG": "~/c/settings.yaml"}
    # 実行
    result = load_settings(env)
    # 検証
    assert result.log_retention_days == 5


def test_load_settings_when_missing(tmp_path: Path) -> None:
    """指したファイルが無ければ拒む（異常系）。"""
    # 準備
    missing = tmp_path / "missing.yaml"
    env = {"RULE_INJECT_CONFIG": str(missing)}
    # 実行・検証
    with pytest.raises(SettingsReadError, match="FileNotFoundError") as raised:
        load_settings(env)
    assert raised.value.path == str(missing)


def test_load_settings_when_unknown_key(make_settings: Callable[..., Path]) -> None:
    """知らないキーを拒む（異常系）。"""
    # 準備
    config = make_settings("projects:\n  - match: repo\n    index:\n      - /a.yaml\n")
    env = {"RULE_INJECT_CONFIG": str(config)}
    # 実行・検証
    with pytest.raises(SettingsReadError, match=r"\d+行目") as raised:
        load_settings(env)
    assert raised.value.path == str(config)
    assert "index" in raised.value.reason


@pytest.mark.parametrize(
    ("text", "key", "value"),
    [
        pytest.param(
            "global:\n  indexes:\n    - rules.yaml\n",
            "global.indexes",
            "rules.yaml",
            id="indexes",
        ),
        pytest.param("global:\n  state_dir: state\n", "global.state_dir", "state", id="state_dir"),
        pytest.param("global:\n  log_dir: logs\n", "global.log_dir", "logs", id="log_dir"),
    ],
)
def test_load_settings_when_relative_global_path(
    make_settings: Callable[..., Path],
    text: str,
    key: str,
    value: str,
) -> None:
    """`global` の相対パスを拒む（異常系）。"""
    # 準備
    config = make_settings(text)
    env = {"RULE_INJECT_CONFIG": str(config)}
    # 実行・検証
    with pytest.raises(SettingsReadError) as raised:
        load_settings(env)
    assert key in raised.value.reason
    assert value in raised.value.reason


@pytest.mark.parametrize(
    "key",
    [
        pytest.param("record_retention_days", id="record"),
        pytest.param("log_retention_days", id="log"),
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        pytest.param("0", id="zero"),
        pytest.param("-1", id="negative"),
        pytest.param("abc", id="not_number"),
        pytest.param("1.5", id="decimal"),
    ],
)
def test_load_settings_when_invalid_retention(
    make_settings: Callable[..., Path],
    key: str,
    value: str,
) -> None:
    """1 以上の整数でない保持日数を拒む（異常系）。"""
    # 準備
    config = make_settings(f"global:\n  {key}: {value}\n")
    env = {"RULE_INJECT_CONFIG": str(config)}
    # 実行・検証
    with pytest.raises(SettingsReadError) as raised:
        load_settings(env)
    assert f"global.{key}" in raised.value.reason
    assert value in raised.value.reason


def test_load_settings_when_match_missing(make_settings: Callable[..., Path]) -> None:
    """`match` の無い要素を拒む（異常系）。"""
    # 準備
    config = make_settings("projects:\n  - indexes:\n      - /a.yaml\n")
    env = {"RULE_INJECT_CONFIG": str(config)}
    # 実行・検証
    with pytest.raises(SettingsReadError) as raised:
        load_settings(env)
    assert "projects[0].match" in raised.value.reason


def test_load_settings_when_not_utf8(tmp_path: Path) -> None:
    """UTF-8 として読めない設定ファイルを拒む（異常系）。"""
    # 準備
    config = tmp_path / "settings.yaml"
    config.write_bytes(b"\xff\xfe")
    env = {"RULE_INJECT_CONFIG": str(config)}
    # 実行・検証
    with pytest.raises(SettingsReadError) as raised:
        load_settings(env)
    assert raised.value.path == str(config)


@pytest.mark.parametrize(
    ("current_dir", "expected"),
    [
        pytest.param("/w/repo", True, id="same"),
        pytest.param("/w/repo/sub", True, id="under"),
        pytest.param("/w/repo2", False, id="prefix_only"),
    ],
)
def test_matches_project_when_absolute(*, current_dir: str, expected: bool) -> None:
    """絶対パスはそのパスと配下に照合する（正常系）。"""
    # 実行
    result = _matches_project("/w/repo", current_dir)
    # 検証
    assert result is expected


@pytest.mark.parametrize(
    ("current_dir", "expected"),
    [
        pytest.param("/w/repo", True, id="same_name"),
        pytest.param("/w/other", False, id="other_name"),
    ],
)
def test_matches_project_when_name(*, current_dir: str, expected: bool) -> None:
    """プロジェクト名はフォルダ名で照合する（正常系）。"""
    # 実行
    result = _matches_project("repo", current_dir)
    # 検証
    assert result is expected


@pytest.mark.parametrize(
    ("match", "expected"),
    [
        pytest.param("repo", True, id="name"),
        pytest.param("/w/repo", True, id="absolute"),
        pytest.param("feat", False, id="worktree_name"),
    ],
)
def test_matches_project_when_worktree(*, match: str, expected: bool) -> None:
    """worktree は本体で照合する（正常系）。"""
    # 実行
    result = _matches_project(match, "/w/repo/.claude/worktrees/feat")
    # 検証
    assert result is expected


def test_load_settings_when_default_config(tmp_path: Path) -> None:
    """`RULE_INJECT_CONFIG` が無ければ既定のパスの設定ファイルを読む（正常系）。"""
    # 準備
    config_home = tmp_path / "xdg_config"
    config = config_home / "rule-inject" / "settings.yaml"
    config.parent.mkdir(parents=True)
    config.write_text("global:\n  log_retention_days: 5\n", encoding="utf-8")
    # 実行
    settings = load_settings({"XDG_CONFIG_HOME": str(config_home)})
    # 検証
    assert settings.log_retention_days == 5


def test_load_settings_when_removed_port_key(make_settings: Callable[..., Path]) -> None:
    """廃止したキーを拒む（異常系）。"""
    # 準備
    config = make_settings("global:\n  server_port: 9000\n")
    # 実行・検証
    with pytest.raises(SettingsReadError) as raised:
        load_settings({"RULE_INJECT_CONFIG": str(config)})
    assert "global.server_port" in raised.value.reason
    assert "global-setup" in raised.value.reason


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        pytest.param({"RULE_INJECT_PORT": "9100"}, 9100, id="from_env"),
        pytest.param({}, 8783, id="default"),
    ],
)
def test_load_settings_when_port_env(env: dict[str, str], expected: int) -> None:
    """ポートを環境変数から読み、無ければ既定にする（正常系）。"""
    # 実行
    settings = load_settings(env)
    # 検証
    assert settings.server_port == expected


def test_load_settings_when_invalid_port_env() -> None:
    """許す範囲の外の環境変数のポートを拒む（異常系）。"""
    # 準備
    env = {"RULE_INJECT_PORT": "80"}
    # 実行・検証
    with pytest.raises(SettingsReadError) as raised:
        load_settings(env)
    assert raised.value.path == "RULE_INJECT_PORT"
    assert "80" in raised.value.reason


@pytest.mark.parametrize(
    ("global_text", "expected"),
    [
        pytest.param(
            "global:\n  dev_docs_url: https://docs.example/mcp\n",
            "https://docs.example/mcp",
            id="from_config",
        ),
        pytest.param(
            "global:\n  log_retention_days: 5\n",
            "http://127.0.0.1:8786/mcp",
            id="default",
        ),
    ],
)
def test_load_settings_when_dev_docs_url(
    make_settings: Callable[..., Path],
    global_text: str,
    expected: str,
) -> None:
    """project-index の接続先を設定ファイルから読み、無ければ既定にする（正常系）。"""
    # 準備
    config = make_settings(global_text)
    env = {"RULE_INJECT_CONFIG": str(config)}
    # 実行
    settings = load_settings(env)
    # 検証
    assert settings.dev_docs_url == expected


@pytest.mark.parametrize(
    "value",
    [
        pytest.param("127.0.0.1:8786/mcp", id="no_scheme"),
        pytest.param("ftp://h/mcp", id="ftp"),
    ],
)
def test_load_settings_when_invalid_dev_docs_url(
    make_settings: Callable[..., Path],
    value: str,
) -> None:
    """http か https で始まらない接続先を誤りにする（異常系）。"""
    # 準備
    config = make_settings(f"global:\n  dev_docs_url: {value}\n")
    env = {"RULE_INJECT_CONFIG": str(config)}
    # 実行・検証
    with pytest.raises(SettingsReadError) as raised:
        load_settings(env)
    assert "global.dev_docs_url" in raised.value.reason
    assert value in raised.value.reason


@pytest.mark.parametrize(
    ("projects_block", "relative_index"),
    [
        pytest.param(
            "projects:\n  - match: repo\n    indexes:\n      - rules/a.yaml\n",
            "rules/a.yaml",
            id="projects_element",
        ),
        pytest.param("", "rules.yaml", id="default_location"),
    ],
)
def test_load_settings_when_project_indexes(
    project_dir: Path,
    make_settings: Callable[..., Path],
    projects_block: str,
    relative_index: str,
) -> None:
    """プロジェクトの索引だけを `project_indexes` に分ける（正常系）。"""
    # 準備
    (project_dir / "rules.yaml").write_text("rules: []\n", encoding="utf-8")
    config = make_settings(f"global:\n  indexes:\n    - /g/rules.yaml\n{projects_block}")
    env = {"RULE_INJECT_CONFIG": str(config), "CLAUDE_PROJECT_DIR": str(project_dir)}
    # 実行
    result = load_settings(env)
    # 検証
    assert result.indexes == ("/g/rules.yaml", str(project_dir / relative_index))
    assert result.project_indexes == (str(project_dir / relative_index),)


def test_load_settings_when_state_dir_env(
    tmp_path: Path, make_settings: Callable[..., Path]
) -> None:
    """環境変数の状態の配置場所が設定ファイルより優先する（正常系）。"""
    # 準備
    config = make_settings(f"global:\n  state_dir: {tmp_path / 'a'}\n")
    env = {"RULE_INJECT_CONFIG": str(config), "RULE_INJECT_STATE_DIR": str(tmp_path / "b")}
    # 実行
    settings = load_settings(env)
    # 検証
    assert settings.state_dir == tmp_path / "b"
    assert settings.log_dir == tmp_path / "b" / "logs"


def test_config_path(isolated_home: Path) -> None:
    """環境変数のパスを返却する（正常系）。"""
    # 実行
    result = config_path({"RULE_INJECT_CONFIG": "~/c.yaml"})
    # 検証
    assert result == isolated_home / "c.yaml"


def test_config_path_when_default() -> None:
    """既定のパスを返却する（正常系）。"""
    # 実行
    result = config_path({"XDG_CONFIG_HOME": "/x"})
    # 検証
    assert result == Path("/x/rule-inject/settings.yaml")


def test_backup_dir() -> None:
    """設定フォルダの下を返却する（正常系）。"""
    # 実行
    result = backup_dir({"XDG_CONFIG_HOME": "/x"})
    # 検証
    assert result == Path("/x/rule-inject/bk")


@pytest.mark.parametrize(
    ("global_text", "expected"),
    [
        pytest.param(
            "global:\n  server_service: rule-inject-ut\n",
            "rule-inject-ut",
            id="from_config",
        ),
        pytest.param(
            "global:\n  log_retention_days: 5\n",
            "rule-inject",
            id="default",
        ),
    ],
)
def test_load_settings_when_server_service(
    make_settings: Callable[..., Path],
    global_text: str,
    expected: str,
) -> None:
    """サービス名を設定ファイルから読み、無ければ既定にする（正常系）。"""
    # 準備
    config = make_settings(global_text)
    env = {"RULE_INJECT_CONFIG": str(config)}
    # 実行
    settings = load_settings(env)
    # 検証
    assert settings.server_service == expected


@pytest.mark.parametrize(
    "value",
    [
        pytest.param('"a b"', id="space"),
        pytest.param("x.service", id="suffix"),
        pytest.param('""', id="empty"),
        pytest.param("a" * 65, id="too_long"),
    ],
)
def test_load_settings_when_invalid_server_service(
    make_settings: Callable[..., Path],
    value: str,
) -> None:
    """許す値の外のサービス名を拒む（異常系）。"""
    # 準備
    config = make_settings(f"global:\n  server_service: {value}\n")
    env = {"RULE_INJECT_CONFIG": str(config)}
    # 実行・検証
    with pytest.raises(SettingsReadError, match=r"global\.server_service"):
        load_settings(env)


def test_load_settings_when_key_specs(
    project_dir: Path,
    make_settings: Callable[..., Path],
) -> None:
    """global のキーの定義と Settings が一致する（正常系）。"""
    from rule_inject.shared.settings import Settings
    from rule_inject.shared.settings_keys import GLOBAL_KEY_SPECS

    # 準備
    config = make_settings("")
    env = {"RULE_INJECT_CONFIG": str(config), "CLAUDE_PROJECT_DIR": str(project_dir)}
    # 実行
    settings = load_settings(env)
    # 検証
    assert {spec.name for spec in GLOBAL_KEY_SPECS} <= set(Settings.__dataclass_fields__)
    assert settings.record_retention_days == 30
    assert settings.log_retention_days == 3
    assert settings.dev_docs_url == "http://127.0.0.1:8786/mcp"
    assert settings.server_service == "rule-inject"
    assert {spec.name: spec.default for spec in GLOBAL_KEY_SPECS if spec.default is not None} == {
        "record_retention_days": 30,
        "log_retention_days": 3,
        "dev_docs_url": "http://127.0.0.1:8786/mcp",
        "server_service": "rule-inject",
    }


def test_load_timeouts(make_settings: Callable[..., Path]) -> None:
    """設定ファイルの値を返却する（正常系）。"""
    from rule_inject.shared.settings import load_timeouts

    # 準備
    config = make_settings("global:\n  timeouts:\n    git_seconds: 180\n")
    # 実行
    timeouts, error = load_timeouts({"RULE_INJECT_CONFIG": str(config)})
    # 検証
    assert timeouts.git_seconds.seconds == 180
    assert error is None


def test_load_timeouts_when_unreadable(make_settings: Callable[..., Path]) -> None:
    """設定ファイルを読み込めなければ既定値と理由を返却する（正常系）。"""
    from rule_inject.shared.settings import load_timeouts

    # 準備
    config = make_settings("global:\n  unknown_key: 1\n  timeouts:\n    git_seconds: 180\n")
    # 実行
    timeouts, error = load_timeouts({"RULE_INJECT_CONFIG": str(config)})
    # 検証
    assert timeouts.git_seconds.seconds == 60
    assert isinstance(error, SettingsReadError)
    assert error.path == str(config)


def test_resolve_timeouts() -> None:
    """記載が無ければ全て既定値にする（正常系）。"""
    from rule_inject.shared.settings import _resolve_timeouts  # pyright: ignore[reportPrivateUsage] 非公開の処理を直接確認する単体テストのため
    from rule_inject.shared.settings_keys import TIMEOUT_KEY_SPECS
    from rule_inject.shared.timeouts import Timeouts

    # 実行
    timeouts = _resolve_timeouts("/c/settings.yaml", {})
    # 検証
    assert timeouts.hook_seconds.seconds == 5
    assert timeouts.server_start_hook_seconds.seconds == 10
    assert timeouts.server_probe_seconds.seconds == 2
    assert timeouts.systemctl_seconds.seconds == 5
    assert timeouts.project_index_query_seconds.seconds == 30
    assert timeouts.file_scan_seconds.seconds == 30
    assert timeouts.restart_drain_seconds.seconds == 60
    assert timeouts.connection_close_seconds.seconds == 3
    assert timeouts.git_seconds.seconds == 60
    assert timeouts.dependency_sync_seconds.seconds == 300
    assert timeouts.migration_plan_seconds.seconds == 60
    assert timeouts.git_seconds.key == "global.timeouts.git_seconds"
    assert set(Timeouts.__dataclass_fields__) == {spec.name for spec in TIMEOUT_KEY_SPECS}


@pytest.mark.parametrize(
    ("written", "outer", "expected"),
    [
        pytest.param(
            {"project_index_query_seconds": "120"}, "restart_drain_seconds", 180, id="query"
        ),
        pytest.param({"systemctl_seconds": "10"}, "server_start_hook_seconds", 20, id="systemctl"),
        pytest.param({"file_scan_seconds": "31"}, "restart_drain_seconds", 60, id="default"),
    ],
)
def test_resolve_timeouts_when_inner_extended(
    written: dict[str, str], outer: str, expected: int
) -> None:
    """内側を延長すると、省いた外側も延長する（正常系）。"""
    from rule_inject.shared.settings import _resolve_timeouts  # pyright: ignore[reportPrivateUsage] 非公開の処理を直接確認する単体テストのため
    from rule_inject.shared.timeouts import TimeLimit

    # 実行
    timeouts = _resolve_timeouts("/c/settings.yaml", written)
    # 検証
    assert getattr(timeouts, outer) == TimeLimit(key=f"global.timeouts.{outer}", seconds=expected)


def test_resolve_timeouts_when_outer_written() -> None:
    """外側に記載した値を使用する（正常系）。"""
    from rule_inject.shared.settings import _resolve_timeouts  # pyright: ignore[reportPrivateUsage] 非公開の処理を直接確認する単体テストのため

    # 準備
    written = {"project_index_query_seconds": "120", "restart_drain_seconds": "120"}
    # 実行
    timeouts = _resolve_timeouts("/c/settings.yaml", written)
    # 検証
    assert timeouts.restart_drain_seconds.seconds == 120


@pytest.mark.parametrize(
    ("written", "outer", "inner"),
    [
        pytest.param(
            {"restart_drain_seconds": "20"},
            "restart_drain_seconds",
            "file_scan_seconds",
            id="drain",
        ),
        pytest.param(
            {"server_start_hook_seconds": "4"},
            "server_start_hook_seconds",
            "systemctl_seconds",
            id="start_hook",
        ),
    ],
)
def test_resolve_timeouts_when_outer_below_inner(
    written: dict[str, str], outer: str, inner: str
) -> None:
    """内側を下回る外側を拒む（異常系）。"""
    from rule_inject.shared.settings import _resolve_timeouts  # pyright: ignore[reportPrivateUsage] 非公開の処理を直接確認する単体テストのため

    # 実行・検証
    with pytest.raises(SettingsReadError) as raised:
        _resolve_timeouts("/c/settings.yaml", written)
    assert raised.value.path == "/c/settings.yaml"
    assert f"global.timeouts.{outer}" in raised.value.reason
    assert f"global.timeouts.{inner}" in raised.value.reason


def test_resolve_timeouts_when_derived_too_large() -> None:
    """算出した値が最大を超える設定を拒む（異常系）。"""
    from rule_inject.shared.settings import _resolve_timeouts  # pyright: ignore[reportPrivateUsage] 非公開の処理を直接確認する単体テストのため

    # 実行・検証
    with pytest.raises(SettingsReadError) as raised:
        _resolve_timeouts("/c/settings.yaml", {"systemctl_seconds": "14"})
    assert "global.timeouts.server_start_hook_seconds" in raised.value.reason
    assert "global.timeouts.systemctl_seconds" in raised.value.reason
    assert "30" in raised.value.reason


@pytest.mark.parametrize(
    ("written", "maximum", "allowed"),
    [
        pytest.param("0", None, "1 以上の整数", id="zero"),
        pytest.param("-1", None, "1 以上の整数", id="negative"),
        pytest.param("1.5", None, "1 以上の整数", id="decimal"),
        pytest.param("abc", None, "1 以上の整数", id="not_number"),
        pytest.param("21", 20, "1〜20 の整数", id="above_maximum"),
    ],
)
def test_integer_value_when_invalid(written: str, maximum: int | None, allowed: str) -> None:
    """許可しない値を拒む（異常系）。"""
    from rule_inject.shared.settings import _integer_value  # pyright: ignore[reportPrivateUsage] 非公開の処理を直接確認する単体テストのため

    # 実行・検証
    with pytest.raises(SettingsReadError) as raised:
        _integer_value("/c/settings.yaml", "global.x", written, minimum=1, maximum=maximum)
    assert raised.value.path == "/c/settings.yaml"
    assert raised.value.reason == f"global.x: {written} は {allowed}ではない"
