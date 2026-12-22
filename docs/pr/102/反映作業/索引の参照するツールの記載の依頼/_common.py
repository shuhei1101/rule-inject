"""各プロジェクトへ索引の参照するツールの記載を依頼する反映作業の、対象と Issue の文面と gh の呼び出し。"""

from __future__ import annotations

import json
import random
import subprocess
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TypedDict, cast

# 依頼する Issue のタイトル（既に起票したかの判定にも使う）
ISSUE_TITLE = "索引のエントリに参照するツール（read_tool）を記載する"
# 依頼した Issue を計画に入れるため、起票するときに付けるラベル
ISSUE_LABEL = "確認:task-planner"
# 依頼先: 索引に read_tool の無いエントリがあり、同じ依頼の Issue がまだ無いリポジトリ
TARGET_REPOS = ("shuhei1101/aituber",)
ISSUE_BODY = """\
rule-inject の索引のエントリに、ルールを参照する MCP のツールと引数を記載できるようになりました（[rule-inject#102](https://github.com/shuhei1101/rule-inject/pull/102)）。
記載したルールは、案内でツールの名前と引数が載り、Claude Code がそのツールで必要な部分だけを参照します。
記載したツールと引数に一致する呼び出しは、結果の範囲によらずルールを既読にします。

## 依頼

このプロジェクトの索引（`rules.yaml`）のエントリのうち、project-index の配信元の文書を指すエントリに `read_tool` を記載してください。
次の 4 つのエントリに `read_tool` がありません。どれも配信元 `aituber` の文書で、ID で取得できます。

| `rule` | 文書の ID |
| --- | --- |
| `docs/rule/prompt-and-value-location.yaml` | `prompt-and-value-location` |
| `docs/rule/tag-and-description.yaml` | `tag-and-description` |
| `docs/rule/prompt-technique-examples.yaml` | `prompt-technique-examples` |
| `docs/rule/prompt-template-writing.yaml` | `prompt-template-writing` |

```yaml
  - rule: docs/rule/prompt-template-writing.yaml
    paths: ['**/content/prompts/**/*.yaml']
    read_tool:
      tool: mcp__plugin_project-index_project-index__search_docs
      args: '{"source": "aituber", "filter": {"field": "id", "op": "eq", "values": ["prompt-template-writing"]}, "view": "full", "outside_scope": true}'
```

- `args` には、どの文書を参照するかを決める引数（`source`・`filter`）を記載します。既読の判定に使用します
- `source` には、文書を配信する project-index の配信元の ID を記載します
- `outside_scope` に `true` を記載すると、ほかのリポジトリで作業しているときも参照できます
- 範囲を絞るのみの引数（`sections`・`fields`）は `optional_args` に記載します。案内に「省略可」として記載され、既読の判定には使用しません
- 記載方法は、rule-inject の公開ドキュメント[「索引の書式」](https://github.com/shuhei1101/rule-inject/blob/develop/docs/guide/%E7%B4%A2%E5%BC%95%E3%81%AE%E6%9B%B8%E5%BC%8F.md)の `read_tool` の行を参照してください
"""


# 索引を探すリポジトリの直下からのパス
INDEX_PATHS = ("rules.yaml", "docs/rules.yaml")
# 索引を探すブランチ（無いブランチは飛ばす。既定のブランチも探す）
INDEX_BRANCHES = ("develop",)
# Issue の一覧の取得件数の上限（aituber の Issue は 460 件。増えても全件を取得できる値にする）
ISSUE_LIST_LIMIT = 2000

# gh がファイルやブランチが無いときに stderr に出す HTTP の状態
NOT_FOUND = "HTTP 404"
# 一時的な通信エラーとして再試行する stderr の文字列（小文字で比べる）
TRANSIENT_ERRORS = (
    "http 5",
    "error connecting to",
    "dial tcp",
    "timeout",
    "connection reset",
    "connection refused",
    "unexpected eof",
)
# レートリミットの応答の stderr に入る文字列（小文字で比べる）
RATE_LIMITED = "rate limit"

# gh の 1 回の打ち切り（秒）。最も重い Issue の一覧の取得の実測 4.24 秒の 10 倍を切り上げた値
ATTEMPT_TIMEOUT_SECONDS = 43.0
# 1 つの操作の試行の上限（最初の 1 回と再試行 2 回）
MAX_ATTEMPTS = 3
# 再試行の間隔の元の値（秒）。試行ごとに 2 倍にし、0.5〜1.5 倍のジッターを掛ける
BACKOFF_SECONDS = 1.0
# スクリプト全体の待ちの上限（秒）。コマンドの待ちの上限 300 秒から、内側の待ちの 50% の余裕を除いた値
TOTAL_TIMEOUT_SECONDS = 200.0
# 回復の時刻が分からないレートリミットの待ち（秒）。GitHub の文書が定める 1 分以上に合わせる
SECONDARY_RATE_LIMIT_WAIT_SECONDS = 60.0

_deadline = time.monotonic() + TOTAL_TIMEOUT_SECONDS


class GhError(RuntimeError):
    """gh の失敗。実行したコマンドと stderr を持つ。"""

    def __init__(self, args: list[str], stderr: str) -> None:
        """実行した引数と stderr を受け取る。"""
        super().__init__(stderr)
        self.command = " ".join(["gh", *args])
        self.stderr = stderr


class _LabelJson(TypedDict):
    """gh が返却するラベル 1 件。"""

    name: str


class _IssueJson(TypedDict):
    """gh が返却する Issue 1 件（`--json` で指定した項目）。"""

    number: int
    title: str
    state: str
    labels: list[_LabelJson]


class _RateJson(TypedDict):
    """gh が返却するレートリミット 1 種類の残りと回復の時刻（UNIX 時刻）。"""

    remaining: int
    reset: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Issue:
    """依頼の Issue 1 件（番号・状態・ラベル）。"""

    number: int
    state: str
    labels: tuple[str, ...]


def print_failed(step: str, error: GhError) -> None:
    """failed の行と、実行したコマンドと stderr を出す。"""
    print(f"{step}: failed")
    print(f"  コマンド: {error.command}")
    print(f"  stderr: {error.stderr}")


def _call_once(args: list[str], stdin: str | None = None) -> str:
    """gh を引数の配列で 1 回呼び（シェルを通さない）、stdout を返す。失敗したら GhError を投げる。"""
    timeout = min(ATTEMPT_TIMEOUT_SECONDS, _deadline - time.monotonic())
    # 全体の待ちの上限に達していたら呼ばない
    if timeout <= 0:
        raise GhError(args, f"待ちの合計が上限の {TOTAL_TIMEOUT_SECONDS:.0f} 秒に達した")
    try:
        result = subprocess.run(
            ["gh", *args], input=stdin, capture_output=True, text=True, check=False, timeout=timeout
        )
    except subprocess.TimeoutExpired as exc:
        raise GhError(args, f"timeout（{timeout:.0f} 秒で打ち切った）") from exc
    if result.returncode != 0:
        raise GhError(args, result.stderr.strip())
    return result.stdout.strip()


def _rate_limit_wait() -> float:
    """レートリミットの回復までの秒数を返す。使い切った種類が無ければ、決めた秒数を返す。"""
    output = _call_once(["api", "rate_limit", "--jq", "[.resources[] | {remaining, reset}]"])
    rates = cast("list[_RateJson]", json.loads(output))
    resets = [rate["reset"] for rate in rates if rate["remaining"] == 0]
    if not resets:
        return SECONDARY_RATE_LIMIT_WAIT_SECONDS
    # 回復の時刻ちょうどの呼び出しを避けるため、1 秒足す
    return max(max(resets) - time.time(), 0.0) + 1.0


def _wait_for_retry(error: GhError, attempt: int) -> None:
    """再試行してよい失敗なら間隔を空ける。再試行しない失敗と、上限を超える待ちは GhError を投げる。"""
    message = error.stderr.lower()
    if attempt >= MAX_ATTEMPTS:
        raise error
    if RATE_LIMITED in message:
        wait = _rate_limit_wait()
    elif any(text in message for text in TRANSIENT_ERRORS):
        jitter = random.SystemRandom().uniform(0.5, 1.5)
        wait = BACKOFF_SECONDS * (1 << (attempt - 1)) * jitter
    else:
        raise error
    # 待つと全体の上限を超えるなら、待たずに回復の時刻を出して止める
    if wait > _deadline - time.monotonic():
        recovery = datetime.fromtimestamp(time.time() + wait, UTC).isoformat(timespec="seconds")
        error.stderr += f"（待ちの上限を超えるため再試行しない。回復の時刻: {recovery}）"
        raise error
    time.sleep(wait)


def run_gh(args: list[str]) -> str:
    """読み取りか冪等な操作を、上限つきで再試行しながら呼び、stdout を返す。"""
    attempt = 1
    while True:
        try:
            return _call_once(args)
        except GhError as exc:
            _wait_for_retry(exc, attempt)
        attempt += 1


def find_issue(repo: str) -> Issue | None:
    """リポジトリにある依頼の Issue（タイトルが同じもの。状態は問わない）を返す。無ければ None。"""
    fields = "number,title,state,labels"
    options = ["--state", "all", "--limit", str(ISSUE_LIST_LIMIT), "--json", fields]
    # 起票した直後の Issue も見つけるため、検索を使用せずに一覧から探す
    output = run_gh(["issue", "list", "--repo", repo, *options])
    for item in cast("list[_IssueJson]", json.loads(output)):
        if item["title"] == ISSUE_TITLE:
            return Issue(
                number=item["number"],
                state=item["state"],
                labels=tuple(label["name"] for label in item["labels"]),
            )
    return None


def create_issue(repo: str) -> str:
    """依頼の Issue をラベルつきで起票し、URL か番号を返す。再試行の前に、起票済みかを確認する。"""
    options = ["--title", ISSUE_TITLE, "--label", ISSUE_LABEL, "--body-file", "-"]
    attempt = 1
    while True:
        try:
            return _call_once(["issue", "create", "--repo", repo, *options], stdin=ISSUE_BODY)
        except GhError as exc:
            _wait_for_retry(exc, attempt)
        # 応答だけが失敗して起票は済んでいることがあるため、重ねて起票しない
        created = find_issue(repo)
        if created is not None:
            return f"#{created.number}"
        attempt += 1


def _default_branch(repo: str) -> str:
    """リポジトリの既定のブランチ名を返す。"""
    return run_gh(["api", f"repos/{repo}", "--jq", ".default_branch"])


def has_index(repo: str) -> str | None:
    """リポジトリに索引があれば `{ブランチ}:{パス}` を、無ければ None を返す。"""
    branches = dict.fromkeys((*INDEX_BRANCHES, _default_branch(repo)))
    for branch in branches:
        for path in INDEX_PATHS:
            try:
                run_gh(["api", f"repos/{repo}/contents/{path}?ref={branch}", "--jq", ".path"])
            except GhError as exc:
                # ファイルかブランチが無いときだけ次を探し、それ以外の失敗は止める
                if NOT_FOUND not in exc.stderr:
                    raise
            else:
                return f"{branch}:{path}"
    return None
