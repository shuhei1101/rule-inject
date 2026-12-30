"""結合テストが共有する fixture。フックは子プロセスとして起動し、標準入力へ JSON を引き渡す。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

if TYPE_CHECKING:
    from tests.json_tree import JsonTree


SESSION_ID = "2f9c1b7e-0d54-4b7a-9d4f-5c3a1e2b7f10"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
HOOK_RUN = PROJECT_ROOT / "hooks" / "run.py"
SECONDS_PER_DAY = 86_400


@pytest.fixture
def session_id() -> str:
    """テストで使用するセッションの識別子。"""
    return SESSION_ID


@pytest.fixture
def state_dir(tmp_path: Path) -> Path:
    """既読の記録とログを配置する記録フォルダ（まだ作らない）。"""
    return tmp_path / "state"


@pytest.fixture
def log_folder(tmp_path: Path) -> Path:
    """日付ごとのログを配置するログのフォルダ（まだ作らない）。"""
    return tmp_path / "logs"


@pytest.fixture
def xdg_state_home(tmp_path: Path) -> Path:
    """既定の記録フォルダとログのフォルダの元になる `XDG_STATE_HOME`（まだ作らない）。"""
    return tmp_path / "xdg_state"


@pytest.fixture
def default_state_folder(xdg_state_home: Path) -> Path:
    """`XDG_STATE_HOME` の下の既定の記録フォルダ。"""
    return xdg_state_home / "rule-inject"


@pytest.fixture
def default_log_folder(default_state_folder: Path) -> Path:
    """`XDG_STATE_HOME` の下の既定のログのフォルダ。"""
    return default_state_folder / "logs"


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    """`RULE_INJECT_CONFIG` が指す設定ファイルの場所（まだ作らない）。"""
    return tmp_path / "config" / "settings.yaml"


@pytest.fixture
def settings_text(state_dir: Path, log_folder: Path) -> Callable[..., str]:
    """記録フォルダとログのフォルダに global の値を重ねた設定ファイルの YAML の文字列を返却する factory。"""

    def _text(**global_values: object) -> str:
        """global の値（マップは 1 段深いキー、リストはブロックのリスト、空のリストは `[]`）を並べた設定ファイルの文字列を返却する。"""
        values: dict[str, object] = {"state_dir": str(state_dir), "log_dir": str(log_folder)}
        values.update(global_values)
        lines = ["global:"]
        for key, value in values.items():
            if isinstance(value, dict):
                entries = cast("Mapping[str, object]", value)
                lines.append(f"  {key}:")
                lines.extend(f"    {name}: {entry}" for name, entry in entries.items())
            elif isinstance(value, (list, tuple)):
                items = cast("Sequence[object]", value)
                lines.append(f"  {key}: []" if not items else f"  {key}:")
                lines.extend(f'    - "{item}"' for item in items)
            else:
                lines.append(f'  {key}: "{value}"')
        return "\n".join(lines) + "\n"

    return _text


@pytest.fixture
def base_env(tmp_path: Path, xdg_state_home: Path) -> dict[str, str]:
    """このプラグインの環境変数を除外し、プロジェクトの直下・索引の無い設定フォルダ・状態フォルダだけを追加した環境変数。"""
    env = {name: value for name, value in os.environ.items() if not name.startswith("RULE_INJECT_")}
    env["CLAUDE_PROJECT_DIR"] = str(tmp_path)
    # 既定の索引が実際の設定フォルダの索引を読まないよう、索引の無い一時フォルダを指す
    env["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    # 既定の記録フォルダとログのフォルダが実際の状態フォルダを使用しないよう、一時フォルダを指す
    env["XDG_STATE_HOME"] = str(xdg_state_home)
    return env


@pytest.fixture
def run_with_open_stdin() -> Callable[
    [Sequence[str], Mapping[str, str]], subprocess.CompletedProcess[str]
]:
    """標準入力へ何も書き込まず、終わるまで開いたままにしてコマンドを実行する関数。"""

    def _run(args: Sequence[str], env: Mapping[str, str]) -> subprocess.CompletedProcess[str]:
        """args を env で実行し、終わってから標準入力のパイプを閉じる。"""
        read_end, write_end = os.pipe()
        try:
            return subprocess.run(
                list(args),
                stdin=read_end,
                capture_output=True,
                text=True,
                env=dict(env),
                check=False,
            )
        finally:
            os.close(read_end)
            os.close(write_end)

    return _run


@pytest.fixture
def run_hook(
    base_env: dict[str, str],
    config_path: Path,
    settings_text: Callable[..., str],
    run_with_open_stdin: Callable[..., subprocess.CompletedProcess[str]],
) -> Callable[..., subprocess.CompletedProcess[str]]:
    """フックを子プロセスとして起動し、標準入力へ JSON を引き渡して結果を返却する factory。"""

    def _run(
        name: str,
        payload: dict[str, object] | None,
        *,
        index: Path | str | Sequence[Path | str] | None = None,
        global_values: Mapping[str, object] | None = None,
        config_text: str | None = None,
        no_config: bool = False,
        project_dir: Path | None = None,
        extra_env: Mapping[str, str] | None = None,
        plugin_root: Path | None = None,
        timeout: float | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """hooks/run.py に name を引き渡して起動する。

        設定ファイルは、config_text があればその文字列で、無ければ記録フォルダとログのフォルダに
        index（`global.indexes`）と global_values を重ねた文字列で書き込み、`RULE_INJECT_CONFIG` で指す。
        no_config なら設定ファイルを引き渡さない。project_dir は `CLAUDE_PROJECT_DIR` を差し替え、extra_env を環境変数に追加する。
        plugin_root があれば、そのフォルダの hooks/run.py を起動する。timeout があれば、その秒数以内に終わらないときに例外を送出する。
        payload が None なら、標準入力へ何も書き込まず、フックが終わるまで開いたままにする。
        """
        env = {**base_env, **(extra_env or {})}
        if project_dir is not None:
            env["CLAUDE_PROJECT_DIR"] = str(project_dir)
        if not no_config:
            values: dict[str, object] = dict(global_values or {})
            if index is not None:
                values["indexes"] = (
                    [str(index)]
                    if isinstance(index, (str, Path))
                    else [str(item) for item in index]
                )
            config_path.parent.mkdir(parents=True, exist_ok=True)
            config_path.write_text(
                config_text if config_text is not None else settings_text(**values),
                encoding="utf-8",
            )
            env["RULE_INJECT_CONFIG"] = str(config_path)
        args = [
            sys.executable,
            str((plugin_root / "hooks" / "run.py") if plugin_root else HOOK_RUN),
            name,
        ]
        if payload is None:
            return run_with_open_stdin(args, env)
        return subprocess.run(
            args,
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            env=env,
            timeout=timeout,
            check=False,
        )

    return _run


@pytest.fixture
def plugin_copy(tmp_path: Path) -> Path:
    """プラグインのフックの実行に要るフォルダ（hooks・src・content）を一時フォルダへコピーし、そのルートを返却する。"""
    root = tmp_path / "plugin"
    for name in ("hooks", "src", "content"):
        shutil.copytree(
            PROJECT_ROOT / name, root / name, ignore=shutil.ignore_patterns("__pycache__")
        )
    return root


@pytest.fixture
def remove_hook_prompt(plugin_copy: Path) -> Callable[[str], Path]:
    """コピーのフックのプロンプトファイルを名前で削除し、削除したファイルの場所を返却する関数。"""

    def _remove(name: str) -> Path:
        """`content/prompts/hook/rule-inject/{name}.yaml` を削除する。"""
        path = plugin_copy / "content" / "prompts" / "hook" / "rule-inject" / f"{name}.yaml"
        path.unlink()
        return path

    return _remove


@pytest.fixture
def unwritable() -> Iterator[Callable[[Path, int], Path]]:
    """権限を取り除いたフォルダ・ファイルにする factory。root は権限を無視するため skip する。"""
    changed: list[tuple[Path, int]] = []

    def _apply(path: Path, mode: int) -> Path:
        """path の権限を mode にして返却する。"""
        # root は権限の判定を受けないため、確認できない
        if os.geteuid() == 0:
            pytest.skip("root は権限を無視する")
        changed.append((path, path.stat().st_mode))
        path.chmod(mode)
        return path

    yield _apply
    # 後始末で削除できるよう、権限を戻す
    for path, original in reversed(changed):
        # フックが削除したファイルは、戻す権限が無い
        if path.exists():
            path.chmod(original)


@pytest.fixture
def make_index(tmp_path: Path) -> Callable[..., Path]:
    """索引の YAML を書き込み、そのパスを返却する factory。"""

    def _make(text: str, name: str = "index.yaml") -> Path:
        """text を tmp_path の下の name に書き込む。"""
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    return _make


def _pattern_map_lines(key: str, conditions: JsonTree | None, indent: str) -> list[str]:
    """キーごとにパターンのリストを並べたブロックのマップの行を返却する。条件が無ければ行を返却しない。"""
    if not conditions:
        return []
    lines = [f"{indent}{key}:"]
    for arg_key, patterns in conditions.items():
        lines.append(f"{indent}  {arg_key}:")
        lines.extend(f'{indent}    - "{pattern}"' for pattern in patterns)
    return lines


def _condition_lines(entry: JsonTree) -> list[str]:
    """エントリの `paths`・`exclude`・`tools`・`commands` のリストと、`args`・`exclude_args` のマップの行を返却する。"""
    lines: list[str] = []
    # 記載された条件だけをエントリに追加する
    for key in ("paths", "exclude", "tools", "commands"):
        values = entry.get(key)
        if values:
            lines.append(f"    {key}:")
            lines.extend(f'      - "{value}"' for value in values)
    # 引数の条件は、キーごとにパターンのリストを並べたブロックのマップで記載する
    for key in ("args", "exclude_args"):
        lines.extend(_pattern_map_lines(key, entry.get(key), "    "))
    return lines


def _read_lines(entry: JsonTree) -> list[str]:
    """エントリの `read_by` のブロックのリストと、`read_tool` のブロックのマップの行を返却する。"""
    lines: list[str] = []
    # 既読にする呼び出しは、`tools` のリストと任意の `args` のマップを持つ要素のブロックのリストで記載する
    read_by = entry.get("read_by")
    if read_by:
        lines.append("    read_by:")
        for condition in read_by:
            lines.append("      - tools:")
            lines.extend(f'          - "{pattern}"' for pattern in condition["tools"])
            lines.extend(_pattern_map_lines("args", condition.get("args"), "        "))
    # 参照するツールは、`tool` と JSON の文字列の `args`・`optional_args` を単一引用符で記載する
    read_tool = entry.get("read_tool")
    if read_tool:
        lines.append("    read_tool:")
        for tool_key, value in read_tool.items():
            text = value if tool_key == "tool" else f"'{value}'"
            lines.append(f"      {tool_key}: {text}")
    return lines


@pytest.fixture
def index_text() -> Callable[..., str]:
    """エントリの dict を並べた索引の YAML の文字列を返却する factory。"""

    def _text(*entries: Mapping[str, object], default_on: Sequence[str] | None = None) -> str:
        """各エントリの rule・paths・exclude・tools・commands・args・exclude_args・projects・on・read_by・read_tool・enabled から索引の文字列を組み立てる。"""
        lines: list[str] = []
        # 索引の既定の止める操作
        if default_on is not None:
            lines.append(f"default_on: [{', '.join(default_on)}]")
        lines.append("rules:")
        for raw_entry in entries:
            # エントリの値を、中をたどれる値として読む
            entry = cast("JsonTree", raw_entry)
            lines.append(f"  - rule: {entry['rule']}")
            lines.extend(_condition_lines(entry))
            # プロジェクトの条件は、`exclude` のリストを持つブロックのマップで記載する
            lines.extend(_pattern_map_lines("projects", entry.get("projects"), "    "))
            on = entry.get("on")
            if on is not None:
                lines.append(f"    on: [{', '.join(str(value) for value in on)}]")
            # 有効・無効は、真偽値なら `true` / `false`、文字列ならそのままの表記で記載する
            if "enabled" in entry:
                enabled = cast("object", entry["enabled"])
                lines.append(
                    f"    enabled: {str(enabled).lower() if isinstance(enabled, bool) else enabled}"
                )
            lines.extend(_read_lines(entry))
        return "\n".join(lines) + "\n"

    return _text


@pytest.fixture
def rule_file(tmp_path: Path) -> Callable[..., Path]:
    """ルールの本文のファイルを配置する factory。"""

    def _make(name: str = "python.md", body: str = "# 規約\n") -> Path:
        """tmp_path/rules の下に name のファイルを body で配置する。"""
        path = tmp_path / "rules" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        return path

    return _make


@pytest.fixture
def write_record(state_dir: Path, session_id: str) -> Callable[[Sequence[str]], Path]:
    """既読の記録ファイルを、行を 1 行ずつ書き込んで配置する factory（既読の行は `{場所}\\t{ハッシュ}`）。"""

    def _write(lines: Sequence[str], name: str | None = None) -> Path:
        """lines を 1 行ずつ、name（無ければこのセッション）の記録ファイルに書き込む。"""
        path = state_dir / f"{name or session_id}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
        return path

    return _write


@pytest.fixture
def write_guided(state_dir: Path, session_id: str) -> Callable[..., Path]:
    """案内済みの記録ファイルを、場所を 1 行ずつ書き込んで配置する factory。"""

    def _write(locations: Sequence[str], name: str | None = None) -> Path:
        """locations を 1 行ずつ、name（無ければこのセッション）の案内済みの記録ファイルに書き込む。"""
        path = state_dir / f"{name or session_id}.guided.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(f"{location}\n" for location in locations), encoding="utf-8")
        return path

    return _write


@pytest.fixture
def write_discarded(state_dir: Path, session_id: str) -> Callable[..., Path]:
    """破棄の記録ファイルを、行を 1 行ずつ書き込んで配置する factory（行は `{場所}\\t{ハッシュ}`）。"""

    def _write(lines: Sequence[str], name: str | None = None) -> Path:
        """lines を 1 行ずつ、name（無ければこのセッション）の破棄の記録ファイルに書き込む。"""
        path = state_dir / f"{name or session_id}.discarded.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
        return path

    return _write


@pytest.fixture
def write_history(state_dir: Path, session_id: str) -> Callable[..., Path]:
    """既読の履歴ファイルを、1 行の JSON を書き込んで配置する factory。"""

    def _write(name: str | None = None) -> Path:
        """name（無ければこのセッション）の既読の履歴ファイルに 1 行の JSON を書き込む。"""
        target = name or session_id
        path = state_dir / f"{target}.history.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        row = {
            "time": "2026-10-24T09:30:00Z",
            "session_id": target,
            "method": "read",
            "tool": "Read",
            "location": "/r/a.md",
        }
        path.write_text(json.dumps(row) + "\n", encoding="utf-8")
        return path

    return _write


@pytest.fixture
def read_history(state_dir: Path, session_id: str) -> Callable[[], list[JsonTree]]:
    """このセッションの既読の履歴ファイル（JSON Lines）を読み、1 行ごとの dict を返却する。"""

    def _read() -> list[JsonTree]:
        """{session_id}.history.jsonl の各行を JSON として読む。"""
        text = (state_dir / f"{session_id}.history.jsonl").read_text(encoding="utf-8")
        return [cast("JsonTree", json.loads(line)) for line in text.splitlines()]

    return _read


@pytest.fixture
def set_age_days() -> Callable[[Path, int], Path]:
    """ファイルの最終更新を、現在から指定の日数前に戻す factory。"""

    def _set(path: Path, age_days: int) -> Path:
        """path の最終更新を age_days 日前にして返却する。"""
        modified = time.time() - age_days * SECONDS_PER_DAY
        os.utime(path, (modified, modified))
        return path

    return _set


@pytest.fixture
def read_lines() -> Callable[[Path], list[str]]:
    """ファイルを UTF-8 で読み、行のリストを返却する。"""

    def _read(path: Path) -> list[str]:
        """path の行を返却する。"""
        return path.read_text(encoding="utf-8").splitlines()

    return _read


@pytest.fixture
def read_log(log_folder: Path) -> Callable[[], list[JsonTree]]:
    """ログのフォルダの日付ごとのログ（JSON Lines）を日付の順に読み、1 行ごとの dict を返却する。"""

    def _read() -> list[JsonTree]:
        """{yyyymmdd}_rule-inject.log の各行を JSON として読む。"""
        texts = [
            path.read_text(encoding="utf-8")
            for path in sorted(log_folder.glob("*_rule-inject.log"))
        ]
        return [cast("JsonTree", json.loads(line)) for text in texts for line in text.splitlines()]

    return _read


@pytest.fixture
def read_default_log(default_log_folder: Path) -> Callable[[], list[JsonTree]]:
    """既定のログのフォルダの日付ごとのログ（JSON Lines）を日付の順に読み、1 行ごとの dict を返却する。"""

    def _read() -> list[JsonTree]:
        """既定のログのフォルダの {yyyymmdd}_rule-inject.log の各行を JSON として読む。"""
        texts = [
            path.read_text(encoding="utf-8")
            for path in sorted(default_log_folder.glob("*_rule-inject.log"))
        ]
        return [cast("JsonTree", json.loads(line)) for text in texts for line in text.splitlines()]

    return _read


@pytest.fixture
def write_dated_log(log_folder: Path) -> Callable[[date], Path]:
    """日付を名前に持つログのファイルを、ログのフォルダに配置する factory。"""

    def _write(day: date) -> Path:
        """day の日付の `{yyyymmdd}_rule-inject.log` をログのフォルダに配置する。"""
        path = log_folder / f"{day:%Y%m%d}_rule-inject.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n", encoding="utf-8")
        return path

    return _write


@pytest.fixture
def hook_payload(tmp_path: Path, session_id: str) -> Callable[..., dict[str, object]]:
    """フックの標準入力の JSON（dict）を作る factory。"""

    def _make(
        event: str,
        *,
        tool_name: str | None = None,
        tool_input: dict[str, object] | None = None,
        cwd: Path | None = None,
        **extra: object,
    ) -> dict[str, object]:
        """出来事の名前とツールの入力から、フックの入力を組み立てる。"""
        payload: dict[str, object] = {
            "session_id": session_id,
            "cwd": str(cwd or tmp_path),
            "hook_event_name": event,
        }
        # ツールを呼ぶ出来事にだけ、ツール名と入力が届く
        if tool_name is not None:
            payload["tool_name"] = tool_name
            payload["tool_input"] = tool_input or {}
        payload.update(extra)
        return payload

    return _make
