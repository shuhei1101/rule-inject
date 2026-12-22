"""各プロジェクトへ索引の参照するツールの記載を依頼する反映作業の、対象と Issue の文面と gh の呼び出し。"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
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
# gh api がファイルやブランチが無いときに返す HTTP の状態
NOT_FOUND = "HTTP 404"


class _LabelJson(TypedDict):
    """gh が返却するラベル 1 件。"""

    name: str


class _IssueJson(TypedDict):
    """gh が返却する Issue 1 件（`--json` で指定した項目）。"""

    number: int
    title: str
    state: str
    labels: list[_LabelJson]


@dataclass(frozen=True, slots=True, kw_only=True)
class Issue:
    """依頼の Issue 1 件（番号・状態・ラベル）。"""

    number: int
    state: str
    labels: tuple[str, ...]


def run_gh(args: list[str], *, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    """gh を引数の配列で呼ぶ（シェルを通さない）。"""
    return subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, check=False)


def find_issue(repo: str) -> Issue | None:
    """リポジトリにある依頼の Issue（タイトルが同じもの。状態は問わない）を返す。無ければ None。"""
    result = run_gh(
        [
            "issue",
            "list",
            "--repo",
            repo,
            "--state",
            "all",
            "--search",
            f'"{ISSUE_TITLE}" in:title',
            "--json",
            "number,title,state,labels",
        ]
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    # 検索は部分一致のため、タイトルが完全に同じものだけを取る
    for item in cast("list[_IssueJson]", json.loads(result.stdout)):
        if item["title"] == ISSUE_TITLE:
            return Issue(
                number=item["number"],
                state=item["state"],
                labels=tuple(label["name"] for label in item["labels"]),
            )
    return None


def _default_branch(repo: str) -> str:
    """リポジトリの既定のブランチ名を返す。"""
    result = run_gh(["api", f"repos/{repo}", "--jq", ".default_branch"])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    return result.stdout.strip()


def has_index(repo: str) -> str | None:
    """リポジトリに索引があれば `{ブランチ}:{パス}` を、無ければ None を返す。"""
    branches = dict.fromkeys((*INDEX_BRANCHES, _default_branch(repo)))
    for branch in branches:
        for path in INDEX_PATHS:
            result = run_gh(["api", f"repos/{repo}/contents/{path}?ref={branch}", "--jq", ".path"])
            # 見つかれば、その場所を返す
            if result.returncode == 0:
                return f"{branch}:{path}"
            # ファイルかブランチが無いときだけ次を探し、それ以外の失敗は止める
            if NOT_FOUND not in result.stderr:
                raise RuntimeError(result.stderr.strip())
    return None
