"""端末の設定ファイルの手順の算出と適用。"""

from __future__ import annotations

import importlib.metadata
import shutil
from collections.abc import MutableMapping
from datetime import datetime
from pathlib import Path
from typing import cast

from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.error import YAMLError

from rule_inject.features.migrate.migrations import v0_2_3
from rule_inject.features.migrate.types import MigrationResult, MigrationStep, SettingsNewerError
from rule_inject.shared.errors import SettingsReadError, describe
from rule_inject.shared.ruamel_yaml import YamlFormat, dump_yaml, insert_key, load_yaml

PACKAGE_NAME = "rule-inject"
VERSION_KEY = "version"
BACKUP_NAME_FORMAT = "settings.%Y%m%d%H%M%S.yaml"
# コメントと引用符を残して書き込む round-trip の書式（字下げと行の長さは ruamel.yaml の既定）
YAML_FORMAT = YamlFormat(preserve_quotes=True)
# バージョンの古い順の手順
MIGRATIONS: tuple[MigrationStep, ...] = (v0_2_3,)


def _tool_version() -> str:
    """動いているツールのバージョンを返却する。"""
    return importlib.metadata.version(PACKAGE_NAME)


def _version_key(path: Path, version: str) -> tuple[int, ...]:
    """バージョンを比べられる並びにする。"""
    try:
        return tuple(int(part) for part in version.split("."))
    except ValueError as exc:
        raise SettingsReadError(path=str(path), reason=f"version: {version}") from exc


def _load(path: Path) -> CommentedMap:
    """コメントを残して書き込めるように設定ファイルを読み取る。"""
    try:
        data = load_yaml(path.read_text(encoding="utf-8"), YAML_FORMAT)
    except (OSError, UnicodeDecodeError, YAMLError) as exc:
        raise SettingsReadError(path=str(path), reason=describe(exc)) from exc
    # 空のファイルは空のマップとして扱う。設定ファイルの最上位はマップ
    return CommentedMap() if data is None else cast("CommentedMap", data)


def _values(data: CommentedMap) -> MutableMapping[str, object]:
    """round-trip で読み取ったマップを、キーと値の型を付けたマップとして扱う。"""
    return cast("MutableMapping[str, object]", data)


def _steps(path: Path, data: CommentedMap) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """適用する手順の説明と、そのうち `version` の更新を除いた移し替えの手順を並べる。"""
    version = _values(data).get(VERSION_KEY)
    tool_version = _tool_version()
    # 設定のほうが新しければ、手順を求めずに止める
    if version is not None and _version_key(path, str(version)) > _version_key(path, tool_version):
        raise SettingsNewerError(
            path=str(path), settings_version=str(version), tool_version=tool_version
        )
    migrations = tuple(step.DESCRIPTION for step in MIGRATIONS if step.applies(_values(data)))
    # 手順の有無によらず、古いバージョンは更新する
    if str(version) != tool_version:
        return (*migrations, f"version を {tool_version} にする"), migrations
    return migrations, migrations


def plan_migration(path: Path) -> MigrationResult:
    """設定ファイルに適用する手順を求め、書き換えずに返却する。"""
    tool_version = _tool_version()
    if not path.is_file():
        return MigrationResult(
            source_version=None, target_version=tool_version, steps=(), backup=None, env={}
        )
    data = _load(path)
    version = _values(data).get(VERSION_KEY)
    steps, migrations = _steps(path, data)
    return MigrationResult(
        source_version=None if version is None else str(version),
        target_version=tool_version,
        steps=steps,
        migrations=migrations,
        backup=None,
        env={},
    )


def apply_migration(path: Path, backup_dir: Path, *, now: datetime) -> MigrationResult:
    """バックアップを作成して手順を適用し、設定ファイルを書き換える。"""
    plan = plan_migration(path)
    if not plan.steps:
        return plan
    # 書き換える前の内容を残す
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / now.strftime(BACKUP_NAME_FORMAT)
    shutil.copyfile(path, backup)
    data = _load(path)
    values = _values(data)
    env: dict[str, str] = {}
    for step in MIGRATIONS:
        if step.applies(values):
            env.update(step.apply(values))
    # 既にあれば値を変え、無ければ先頭へ追加する
    if VERSION_KEY in values:
        values[VERSION_KEY] = plan.target_version
    else:
        insert_key(data, 0, VERSION_KEY, plan.target_version)
    path.write_text(dump_yaml(data, YAML_FORMAT), encoding="utf-8")
    return MigrationResult(
        source_version=plan.source_version,
        target_version=plan.target_version,
        steps=plan.steps,
        migrations=plan.migrations,
        backup=str(backup),
        env=env,
    )
