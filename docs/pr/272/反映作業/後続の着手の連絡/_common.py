"""反映作業『後続の着手の連絡』の共通の処理（gh の呼び出し・バージョンの検索・投稿済みのコメントの検索）。"""

from __future__ import annotations

import json
import re
import subprocess
import time
from typing import cast

SOURCE_REPO = "shuhei1101/rule-inject"
SOURCE_PR = 272
TARGET_REPO = "shuhei1101/ai-monitor"
TARGET_ISSUE = 4026
# 投稿済みかを判定する、コメントの先頭の行（表示されない）
MARKER = "<!-- rule-inject-272-follow-up -->"
VERSION_PATTERN = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
# 1 回の要求の上限（秒）と、参照だけの要求を試す回数・最初の間隔（秒）。コマンドの待ちの上限 300 秒に収まる値
REQUEST_TIMEOUT = 20
READ_ATTEMPTS = 3
RETRY_INTERVAL = 1.0
# 一覧の 1 ページの件数（GitHub の API の上限）
PER_PAGE = 100


class StepFailedError(Exception):
    """手順の失敗（実行したコマンドと、返った内容を持つ）。"""


def gh(*args: str, body: dict[str, str] | None = None) -> str:
    """`gh api` を 1 回呼び、標準出力を返却する。失敗は StepFailedError。"""
    command = ["gh", "api", *args]
    if body is not None:
        command += ["--input", "-"]
    try:
        done = subprocess.run(
            command,
            input=None if body is None else json.dumps(body),
            capture_output=True,
            text=True,
            timeout=REQUEST_TIMEOUT,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        msg = f"{' '.join(command)}\n{exc}"
        raise StepFailedError(msg) from exc
    if done.returncode != 0:
        msg = f"{' '.join(command)}\n終了コード {done.returncode}\n{done.stderr.strip()}"
        raise StepFailedError(msg)
    return done.stdout


def read(path: str) -> object:
    """参照だけの要求を、間隔を倍に延ばしながら `READ_ATTEMPTS` 回まで試し、JSON の値を返却する。"""
    interval = RETRY_INTERVAL
    for _ in range(1, READ_ATTEMPTS):
        try:
            return cast("object", json.loads(gh(path)))
        except StepFailedError:
            time.sleep(interval)
            interval *= 2
    return cast("object", json.loads(gh(path)))


def merge_commit() -> str:
    """作業 PR のマージの commit を返却する。マージされていなければ StepFailedError。"""
    pull = cast("dict[str, object]", read(f"repos/{SOURCE_REPO}/pulls/{SOURCE_PR}"))
    if not pull["merged_at"]:
        msg = f"{SOURCE_REPO}#{SOURCE_PR} はマージされていません"
        raise StepFailedError(msg)
    return str(pull["merge_commit_sha"])


def _contains(tag: str, commit: str) -> bool:
    """タグが commit を含むかを返却する。"""
    compared = cast(
        "dict[str, object]", read(f"repos/{SOURCE_REPO}/compare/{commit}...{tag}?per_page=1")
    )
    return compared["status"] in {"ahead", "identical"}


def find_version(commit: str) -> str:
    """commit を含む最も古いバージョンのタグを返却する。無ければ StepFailedError。"""
    listed = cast("list[dict[str, object]]", read(f"repos/{SOURCE_REPO}/tags?per_page={PER_PAGE}"))
    versions: list[tuple[tuple[int, ...], str]] = []
    for tag in listed:
        name = str(tag["name"])
        matched = VERSION_PATTERN.fullmatch(name)
        if matched is not None:
            versions.append((tuple(int(part) for part in matched.groups()), name))
    found = ""
    # 新しい順に確認し、含まないタグが出たら止める
    for _, name in sorted(versions, reverse=True):
        if not _contains(name, commit):
            break
        found = name
    if not found:
        msg = f"{commit} を含むバージョンのタグがありません"
        raise StepFailedError(msg)
    return found


def posted_comment() -> dict[str, object] | None:
    """この作業が投稿したコメントを返却する。無ければ None。"""
    page = 1
    while True:
        comments = cast(
            "list[dict[str, object]]",
            read(
                f"repos/{TARGET_REPO}/issues/{TARGET_ISSUE}/comments?per_page={PER_PAGE}&page={page}"
            ),
        )
        for comment in comments:
            if str(comment["body"]).startswith(MARKER):
                return comment
        if len(comments) < PER_PAGE:
            return None
        page += 1


def comment_body(version: str) -> str:
    """後続に着手できる旨と、使用するキーを記載したコメントの本文を返却する。"""
    return f"""{MARKER}
## rule-inject {version} で、Bash のコマンドにルールを案内できます

[{SOURCE_REPO}#{SOURCE_PR}](https://github.com/{SOURCE_REPO}/pull/{SOURCE_PR}) を含む {version} をリリースしました。
`gh issue create` を実行する前に起票の決まりを案内するエントリを、`rules.global.yaml` に登録する後続へ着手できます。

| キー | 記載する内容 |
| --- | --- |
| `commands` | 照合するコマンドのパターン（例 `gh issue create*`） |
| `on` | 操作を止める場合は `[command]`。止めずに案内する場合は `command` を含めない |

- `tools` に `Bash` を記載しても照合されず、索引のチェックで違反になります
- 照合の規則は [索引の書式](https://github.com/{SOURCE_REPO}/blob/{version}/docs/guide/%E7%B4%A2%E5%BC%95%E3%81%AE%E6%9B%B8%E5%BC%8F.md) の `commands` に記載しています
- `commands` を読めない以前のバージョンは、このキーを持つ索引の全体を読めません。登録は、端末のプラグインと MCP サーバーを {version} 以降に更新した後にしてください
"""
