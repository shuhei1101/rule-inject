"""反映作業『後続の Issue の起票』の共通の処理（起票する Issue の内容と、GitHub の参照）。"""

from __future__ import annotations

import json
import re
import subprocess
import time
from dataclasses import dataclass
from typing import cast

REPOSITORY = "shuhei1101/knowledge"
LABEL = "確認:task-planner"
# 除外するプロジェクトのキーを追加した、索引のスキーマのファイル
SCHEMA_FILE = "src/rule_inject/features/index/check/index.schema.yaml"
# 一覧で参照する Issue の件数の上限。knowledge の全ての Issue を含む
ISSUE_LIMIT = 1000
# `gh` の 1 回の上限（秒）と試行回数。3 回と間隔 6 秒の合計が、コマンドの待ちの上限 600 秒に収まる
GH_TIMEOUT = 60
GH_ATTEMPTS = 3
RETRY_INTERVAL = 2.0
# 一時的な通信エラーの stderr
TRANSIENT_ERROR = re.compile(
    r"HTTP 5\d\d|timeout|timed out|connection (?:reset|refused)|no such host|EOF", re.IGNORECASE
)
# ai-monitor#4245 で起票した、各リポジトリの移行の Issue
MIGRATIONS = (
    "shuhei1101/ai-monitor#4267",
    "shuhei1101/aituber#928",
    "shuhei1101/alias-inject#197",
    "shuhei1101/cat-game#12",
    "shuhei1101/claude-balancer#473",
    "shuhei1101/dev-docs#565",
    "shuhei1101/gui-support#372",
    "shuhei1101/knowledge#814",
    "shuhei1101/mdmark#1156",
    "shuhei1101/media-transcript#101",
    "shuhei1101/mindstella#1116",
    "shuhei1101/observability#185",
    "shuhei1101/project-index#478",
    "shuhei1101/shuhdev-gateway#145",
    "shuhei1101/voice-paste#465",
)


class StepFailedError(Exception):
    """手順の失敗（実行したコマンドと、返った内容を持つ）。"""


class TransientError(StepFailedError):
    """再試行で解消する見込みがある、通信の失敗。"""


@dataclass(frozen=True, slots=True, kw_only=True)
class Draft:
    """起票する Issue 1 件。"""

    title: str
    # 本文の 1 行目に記載し、起票済みかの判定に使用する
    marker: str
    # `marker` の後ろに続く本文
    text: str
    # 本文に必ず含む、依存の Issue
    dependencies: tuple[str, ...]

    @property
    def body(self) -> str:
        """Issue の本文。"""
        return f"{self.marker}\n\n{self.text}"


EXCLUDE_DRAFT = Draft(
    title="ルール索引の design-schemas/v16.0.2 のエントリに、除外するプロジェクトを追加する",
    marker="<!-- shuhei1101/rule-inject#300: 除外するプロジェクトの追加の依頼 -->",
    text=f"""## 背景

shuhei1101/rule-inject#300 で、索引のエントリを起動したプロジェクトで除外するキー `projects.exclude` を追加しました。
`rules.yaml` の `design-schemas/v16.0.2` を指定する 40 エントリは、`exclude`・`exclude_args` で rule-inject を除外しています。
`source` を省略した `write_docs` は `exclude_args` に該当しないため、移行済みのプロジェクトにも変更前の文書が案内されます。

## 要望

1. `project-index.yaml` の `rule_index` のスキーマの `ref` を、rule-inject の `{SCHEMA_FILE}` に `projects` が追加された commit 以降へ更新する
2. `design-schemas/v16.0.2` を指定する 40 エントリに `projects.exclude` を追加し、rule-inject と、着手の時点で移行済みのプロジェクトを記載する。`exclude`・`exclude_args` は残す（ほかのプロジェクトで起動したセッションが、移行済みのリポジトリの設計書を変更する場合の除外に必要なため）

## 反映の前に確認すること

変更前の rule-inject は、知らないキーを持つ索引の全体を読み込めません。
変更前のプラグインで動くセッションでは、knowledge の全てのルールが案内されなくなります。
`rules.yaml` を develop へ入れる前に、次の全てが `projects` に対応済みであることを確認してください。

- 端末にインストールされた全てのスコープのプラグイン（`~/.claude/plugins/installed_plugins.json`。2026-12-30 の時点で、project スコープに変更前の `a45e954` が残っている）
- 使用中のセッション。起動した後にプラグインが更新されても、再起動か `/reload-plugins` まで変更前のコードで動く。`~/.local/state/rule-inject/{{セッション}}.history.jsonl` の最初と最後の時刻で、更新の前に始まり、現在も使用中のセッションを判別できる
- 常駐の MCP サーバーと、索引のエントリの検査のコマンド（`rule-inject-validate-entry`）

## 終了の条件

- rule-inject で起動したセッションの、`source` を省略した `write_docs` に、変更前の文書が案内されない
- 未移行のプロジェクトでは、変更前の文書が案内される

## 依存・後続

- 依存: なし（shuhei1101/rule-inject#300 はマージ済み）
- 後続: タグの固定の解除の Issue で、キーごと削除する
""",
    dependencies=(),
)
UNPIN_DRAFT = Draft(
    title="全リポジトリの移行後に、ルール索引の design-schemas/v16.0.2 の指定を削除する",
    marker="<!-- shuhei1101/rule-inject#300: タグの固定の解除の依頼 -->",
    text=f"""## 背景

shuhei1101/rule-inject#293 で、ファイル単位のモジュール構成を廃止した工程を試行し、利用者が全リポジトリへの展開を承認しました。
`rules.yaml` は、移行の途中のリポジトリのために、`design-schemas/v16.0.2` を指定するエントリと、移行済みのリポジトリ用のエントリ（名前の末尾が「（rule-inject の試行）」のものなど）を並べて持っています。

## 要望

1. `design-schemas/v16.0.2` を指定するエントリと移行済みのリポジトリ用のエントリを、`ref` を指定しない全リポジトリ共通のエントリへ統合する
2. 統合の後に `projects.exclude` を使用するエントリが残らない場合は、rule-inject のキー `projects` の削除を shuhei1101/rule-inject へ起票する

## 終了の条件

- `rules.yaml` に `design-schemas/v16.0.2` の指定と、移行済みのリポジトリ用のエントリが無い
- 全てのリポジトリで、変更後の文書が案内される

## 依存・後続

- 依存: {", ".join(MIGRATIONS)}
""",
    dependencies=MIGRATIONS,
)
DRAFTS = (EXCLUDE_DRAFT, UNPIN_DRAFT)


def run_gh(*args: str, stdin: str | None = None) -> str:
    """`gh` を 1 回実行して標準出力を返却する。失敗は StepFailedError。"""
    command = ["gh", *args]
    shown = " ".join(command)
    try:
        done = subprocess.run(
            command, input=stdin, capture_output=True, text=True, timeout=GH_TIMEOUT, check=False
        )
    except subprocess.TimeoutExpired as exc:
        msg = f"{shown}\n{GH_TIMEOUT} 秒を過ぎました"
        raise TransientError(msg) from exc
    if done.returncode != 0:
        kind = TransientError if TRANSIENT_ERROR.search(done.stderr) else StepFailedError
        msg = f"{shown}\n終了コード {done.returncode}\n{done.stderr.strip()}"
        raise kind(msg)
    return done.stdout


def wait_before_retry(attempt: int) -> None:
    """`attempt` 回目（1 始まり）の失敗の後、試行ごとに 2 倍になる間隔だけ待つ。"""
    time.sleep(RETRY_INTERVAL * (1 << (attempt - 1)))


def read_gh(*args: str) -> str:
    """参照だけの `gh` を、一時的な通信エラーの場合だけ上限まで再試行する。"""
    for attempt in range(1, GH_ATTEMPTS):
        try:
            return run_gh(*args)
        except TransientError:
            wait_before_retry(attempt)
    return run_gh(*args)


def find_issues(draft: Draft) -> list[dict[str, object]]:
    """本文の 1 行目が `marker` の Issue を、閉じたものも含めて返却する。"""
    text = read_gh(
        *("issue", "list", "--repo", REPOSITORY, "--state", "all", "--limit", str(ISSUE_LIMIT)),
        *("--json", "number,title,body,state,labels,url"),
    )
    issues = cast("list[dict[str, object]]", json.loads(text))
    return [issue for issue in issues if str(issue["body"]).startswith(draft.marker)]


def find_issue(draft: Draft) -> dict[str, object] | None:
    """起票済みの Issue を返却する。無ければ None、2 件以上あれば StepFailedError。"""
    found = find_issues(draft)
    if len(found) > 1:
        msg = f"同じ依頼の Issue が複数あります: {[issue['url'] for issue in found]}"
        raise StepFailedError(msg)
    return found[0] if found else None


def check_premise() -> None:
    """展開が承認されて作業 PR がマージ済みで、起票に使用するラベルがあることを確認する。"""
    state = read_gh(
        *("pr", "view", "300", "--repo", "shuhei1101/rule-inject", "--json", "state"),
        *("--jq", ".state"),
    ).strip()
    if state != "MERGED":
        msg = f"作業 PR #300 がマージされていません: {state}"
        raise StepFailedError(msg)
    check_label()


def check_label() -> None:
    """起票に使用するラベルがあることを確認する。"""
    labels = read_gh(
        *("label", "list", "--repo", REPOSITORY, "--limit", "200", "--json", "name"),
        *("--jq", ".[].name"),
    ).splitlines()
    if LABEL not in labels:
        msg = f"{REPOSITORY} にラベル {LABEL} がありません"
        raise StepFailedError(msg)
