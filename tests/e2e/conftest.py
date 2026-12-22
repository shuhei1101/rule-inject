"""E2E テストの共通設定。`--run-e2e` の指定が無い場合は、E2E テストを全て skip する。"""

from __future__ import annotations

from pathlib import Path

import pytest

RUN_E2E_OPTION = "--run-e2e"
E2E_ROOT = Path(__file__).resolve().parent


def pytest_addoption(parser: pytest.Parser) -> None:
    """E2E テストを実行するオプションを追加する。"""
    parser.addoption(
        RUN_E2E_OPTION,
        action="store_true",
        default=False,
        help="本物の GitHub Actions を使用する E2E テストを実行する（origin にブランチを push する）",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """オプションの指定が無ければ、E2E テストを skip にする。"""
    # tests/ から収集した場合はオプションが未登録のため、default で未指定として扱う
    if config.getoption(RUN_E2E_OPTION, default=False):
        return
    skip_marker = pytest.mark.skip(reason=f"{RUN_E2E_OPTION} の指定が無いため実行しない")
    for item in items:
        # items は収集した全てのテストのため、このフォルダのテストに限定する
        if item.path.is_relative_to(E2E_ROOT):
            item.add_marker(skip_marker)
