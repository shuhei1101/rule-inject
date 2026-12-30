"""反映作業『後続の Issue の起票』の共通の処理（起票する Issue の内容と、GitHub の参照）。"""

from __future__ import annotations

import json
import re
import subprocess
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast
from urllib.parse import quote

type JsonObject = dict[str, object]

REPOSITORY = "shuhei1101/knowledge"
LABEL = "確認:task-planner"
# 除外するプロジェクトのキーを追加した、索引のスキーマのファイル
SCHEMA_FILE = "src/rule_inject/features/index/check/index.schema.yaml"
# 起票した Issue を検索する期間の始まり（この作業 PR を作成した日）
SEARCH_SINCE = "2026-12-29T00:00:00Z"
PAGE_SIZE = 100
# スクリプト全体の待ちの上限（秒）。コマンドの待ちの上限 600 秒から、安全率 20% を除いた値。
# レートリミットの回復もこの範囲で待ち、超える場合は待たずに回復の時刻を出して止める
TOTAL_TIMEOUT = 480
# `gh` の 1 回の上限（秒）。外部 API の応答を待つ下限値
GH_TIMEOUT = 60
# 一時的な通信エラーの試行回数の上限と、間隔の基準（秒。試行ごとに 2 倍）
GH_ATTEMPTS = 3
RETRY_INTERVAL = 2.0
# 回復の時刻を持たないレートリミットの応答で待つ時間（秒）。GitHub の資料が示す最短の 1 分
RATE_LIMIT_FALLBACK = 60
RATE_LIMIT_STATUSES = (403, 429)
SERVER_ERROR = 500
STATUS_PATTERN = re.compile(r"HTTP/\S+ (\d{3})")
# HTTP の応答が無い、一時的な通信エラーの stderr
TRANSIENT_ERROR = re.compile(
    r"timeout|timed out|connection (?:reset|refused)|no such host|EOF|error connecting",
    re.IGNORECASE,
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


class RetryableError(StepFailedError):
    """再試行で解消する見込みがある失敗。"""

    def __init__(self, message: str, *, recovery: float | None = None) -> None:
        super().__init__(message)
        # レートリミットの回復までの秒数。通信エラーは None
        self.recovery = recovery


class Deadline:
    """スクリプト全体の残り時間。"""

    def __init__(self) -> None:
        """今から `TOTAL_TIMEOUT` 秒後を期限にする。"""
        self._end = time.monotonic() + TOTAL_TIMEOUT

    def remaining(self) -> float:
        """残りの秒数を返却する。過ぎていれば StepFailedError。"""
        left = self._end - time.monotonic()
        if left <= 0:
            msg = f"待ちの合計の上限 {TOTAL_TIMEOUT} 秒を過ぎました"
            raise StepFailedError(msg)
        return left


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


def _recovery_seconds(headers: Mapping[str, str], body: str) -> float | None:
    """403・429 の応答から、レートリミットの回復までの秒数を返却する。レートリミットでなければ None。"""
    if "retry-after" in headers:
        return float(headers["retry-after"])
    # `x-ratelimit-reset` は全ての応答が持つため、残りの回数が 0 の場合だけ使用する
    if headers.get("x-ratelimit-remaining") == "0" and "x-ratelimit-reset" in headers:
        return max(0.0, float(headers["x-ratelimit-reset"]) - time.time())
    return RATE_LIMIT_FALLBACK if "rate limit" in body.lower() else None


def _request_once(command: list[str], payload: str | None, timeout: float) -> str:
    """`gh api -i` を 1 回実行し、応答の本文を返却する。"""
    shown = " ".join(command)
    try:
        done = subprocess.run(
            command, input=payload, capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as exc:
        msg = f"{shown}\n{timeout:.0f} 秒を過ぎました"
        raise RetryableError(msg) from exc
    head, _, body = done.stdout.replace("\r\n", "\n").partition("\n\n")
    status_line, *header_lines = head.split("\n")
    status = STATUS_PATTERN.match(status_line)
    if done.returncode == 0 and status is not None:
        return body
    msg = f"{shown}\n{status_line}\n{done.stderr.strip()}"
    # HTTP の応答が無い失敗は、stderr で通信エラーかを分ける
    if status is None:
        raise (RetryableError if TRANSIENT_ERROR.search(done.stderr) else StepFailedError)(msg)
    code = int(status[1])
    if code >= SERVER_ERROR:
        raise RetryableError(msg)
    if code in RATE_LIMIT_STATUSES:
        pairs = (line.partition(":") for line in header_lines)
        headers = {name.strip().lower(): value.strip() for name, _, value in pairs}
        recovery = _recovery_seconds(headers, body)
        if recovery is not None:
            raise RetryableError(msg, recovery=recovery)
    raise StepFailedError(msg)


def wait_before_retry(error: RetryableError, attempt: int, deadline: Deadline) -> None:
    """`attempt` 回目（1 始まり）の失敗の後、再試行できるまで待つ。待てなければ StepFailedError。"""
    # レートリミットは、回復の時刻まで待っても要求 1 回分の時間が残る場合だけ待つ
    if error.recovery is not None:
        if error.recovery + GH_TIMEOUT > deadline.remaining():
            at = datetime.now(UTC) + timedelta(seconds=error.recovery)
            msg = f"{error}\nレートリミットの回復の時刻: {at.isoformat(timespec='seconds')}"
            raise StepFailedError(msg) from error
        time.sleep(error.recovery)
        return
    if attempt >= GH_ATTEMPTS:
        raise error
    time.sleep(RETRY_INTERVAL * (1 << (attempt - 1)))


def request(
    path: str,
    deadline: Deadline,
    *,
    method: str = "GET",
    payload: Mapping[str, object] | None = None,
    applied: Callable[[], JsonObject | None] | None = None,
) -> object:
    """GitHub の REST API を呼び、応答の JSON を返却する。書き込みは、再試行の前に `applied` で適用済みかを再判定する。"""
    command = ["gh", "api", "-i", path, "--method", method]
    text = None
    if payload is not None:
        command += ["--input", "-"]
        text = json.dumps(payload)
    attempt = 0
    while True:
        attempt += 1
        try:
            body = _request_once(command, text, min(GH_TIMEOUT, deadline.remaining()))
            return cast("object", json.loads(body))
        except RetryableError as error:
            wait_before_retry(error, attempt, deadline)
        done = applied() if applied is not None else None
        if done is not None:
            return done


def find_issue(draft: Draft, deadline: Deadline) -> JsonObject | None:
    """本文の 1 行目が `marker` の Issue を、閉じたものも含めて返却する。無ければ None、2 件以上あれば StepFailedError。"""
    found: list[JsonObject] = []
    page = 0
    while True:
        page += 1
        query = f"state=all&since={SEARCH_SINCE}&per_page={PAGE_SIZE}&page={page}"
        issues = cast("list[JsonObject]", request(f"repos/{REPOSITORY}/issues?{query}", deadline))
        found += [issue for issue in issues if str(issue["body"]).startswith(draft.marker)]
        if len(issues) < PAGE_SIZE:
            break
    if len(found) > 1:
        msg = f"同じ依頼の Issue が複数あります: {[issue['html_url'] for issue in found]}"
        raise StepFailedError(msg)
    return found[0] if found else None


def check_label(deadline: Deadline) -> None:
    """起票に使用するラベルがあることを確認する（無ければ 404 の StepFailedError）。"""
    _ = request(f"repos/{REPOSITORY}/labels/{quote(LABEL, safe='')}", deadline)


def is_merged(deadline: Deadline) -> bool:
    """作業 PR #300 がマージ済みかを返却する。"""
    pull = cast("JsonObject", request("repos/shuhei1101/rule-inject/pulls/300", deadline))
    return pull["merged"] is True
