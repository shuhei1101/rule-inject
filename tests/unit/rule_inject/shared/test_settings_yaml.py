"""shared/_settings_yaml.py の単体テスト。"""

from __future__ import annotations

import re

import pytest

from rule_inject.shared._settings_yaml import parse_settings


def test_parse_settings() -> None:
    """`global` と `projects` を読む（正常系）。"""
    # 準備
    text = (
        "# 設定ファイル\n"
        "global:\n"
        "  indexes:\n"
        "    - ~/rules/a.yaml  # 行末のコメント\n"
        '  state_dir: "/s/state"\n'
        "  log_retention_days: 5\n"
        "projects:\n"
        "  - match: repo\n"
        "    indexes: [rules/b.yaml, rules/c.yaml]\n"
        "  - match: other\n"
    )
    # 実行
    result = parse_settings(text)
    # 検証
    assert result == {
        "global": {
            "indexes": ["~/rules/a.yaml"],
            "state_dir": "/s/state",
            "log_retention_days": "5",
        },
        "projects": [
            {"match": "repo", "indexes": ["rules/b.yaml", "rules/c.yaml"]},
            {"match": "other"},
        ],
    }


def test_parse_settings_when_empty() -> None:
    """コメントだけの設定ファイルは空の dict にする（正常系）。"""
    # 実行
    result = parse_settings("# コメントだけ\n\n")
    # 検証
    assert result == {}


def test_parse_settings_when_empty_lists() -> None:
    """空のリストを読む（正常系）。"""
    # 実行
    result = parse_settings("global:\n  indexes: []\nprojects: []\n")
    # 検証
    assert result == {"global": {"indexes": []}, "projects": []}


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("foo: 1\n", id="top_level"),
        pytest.param("global:\n  index:\n    - /a.yaml\n", id="global"),
        pytest.param("projects:\n  - match: repo\n    state_dir: /s\n", id="projects"),
    ],
)
def test_parse_settings_when_unknown_key(text: str) -> None:
    """許さないキーを拒む（異常系）。"""
    # 実行・検証
    with pytest.raises(ValueError, match=re.compile(r"\d+行目")):
        parse_settings(text)


def test_parse_settings_when_flow_map() -> None:
    """フローのマップを拒む（異常系）。"""
    # 実行・検証
    with pytest.raises(ValueError, match=re.compile(r"\d+行目")):
        parse_settings("global: {state_dir: /s}\n")


def test_parse_settings_when_duplicate_key() -> None:
    """キーの重複を拒む（異常系）。"""
    # 実行・検証
    with pytest.raises(ValueError, match=re.compile(r"\d+行目")):
        parse_settings("global:\n  log_dir: /a\n  log_dir: /b\n")


def test_parse_settings_when_version() -> None:
    """`version` を読む（正常系）。"""
    # 実行
    result = parse_settings("version: 0.3.0\nglobal:\n  log_dir: /a\n")
    # 検証
    assert result.get("version") == "0.3.0"


def test_parse_settings_when_removed_key() -> None:
    """廃止したキーに移し替えを案内する（異常系）。"""
    # 実行・検証
    with pytest.raises(ValueError, match=re.compile(r"\d+行目.*global-setup")):
        parse_settings("global:\n  server_port: 9000\n")


def test_parse_settings_when_every_key() -> None:
    """キーの定義の全てのキーを読み込み、型と一致する（正常系）。"""
    from rule_inject.shared.settings_keys import (
        GLOBAL_KEY_SPECS,
        PROJECT_KEY_SPECS,
        GlobalTable,
        ProjectTable,
    )

    # 準備
    text = (
        "global:\n"
        "  indexes: [a.yaml]\n"
        "  state_dir: /s/state\n"
        "  log_dir: /s/logs\n"
        "  record_retention_days: 30\n"
        "  log_retention_days: 3\n"
        "  dev_docs_url: http://127.0.0.1:8786/mcp\n"
        "  server_service: rule-inject\n"
        "projects:\n"
        "  - match: repo\n"
        "    indexes: [b.yaml]\n"
    )
    # 実行
    result = parse_settings(text)
    # 検証
    assert result == {
        "global": {
            "indexes": ["a.yaml"],
            "state_dir": "/s/state",
            "log_dir": "/s/logs",
            "record_retention_days": "30",
            "log_retention_days": "3",
            "dev_docs_url": "http://127.0.0.1:8786/mcp",
            "server_service": "rule-inject",
        },
        "projects": [{"match": "repo", "indexes": ["b.yaml"]}],
    }
    assert set(GlobalTable.__annotations__) == {spec.name for spec in GLOBAL_KEY_SPECS}
    assert set(ProjectTable.__annotations__) == {spec.name for spec in PROJECT_KEY_SPECS}
