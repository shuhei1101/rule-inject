"""『ルール索引の切り替え』のスクリプトが共有する、対象の固定値と索引の編集・照合の処理。"""

from __future__ import annotations

import json
import os
import random
import re
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "src"))
try:
    from rule_inject.features.index import match_path, match_tool, read_index_text
    from rule_inject.features.index.types import IndexEntry, MatchedRule
except ImportError as error:
    print("前提確認: failed")
    print(f"rule_inject を import できない（rule-inject のリポジトリの直下で実行する）: {error}")
    sys.exit(1)

# 端末の rule-inject が参照する knowledge の develop の worktree
KNOWLEDGE = Path("/home/shuhei2441/repo/knowledge/.claude/worktrees/develop")
INDEX_NAME = "rules.yaml"
BRANCH = "develop"
OLD_REF = "design-schemas/v16.0.2"
# 変更前のタグを指定するエントリの数
OLD_ENTRY_COUNT = 40
PROJECT = "rule-inject"
# 切り替えの影響を受けないことを確認する、ほかの監視対象
OTHER_PROJECT = "alias-inject"
OLD_REFS: frozenset[str | None] = frozenset({OLD_REF})
NEW_REFS: frozenset[str | None] = frozenset({None})
EXCLUDE_LINE = f'      - "**/{PROJECT}/**"'
EXCLUDE_ARGS_LINES = ["    exclude_args:", "      source:", f"        - {PROJECT}"]
# 追加したエントリの名前の末尾。切り戻しは、この末尾を持つエントリのみを削除する
NAME_SUFFIX = "（rule-inject の試行）"
V_MODEL_RULE = "docs/rule/dev-v-model.yaml"
CODE_ENTRY_NAME = f"dev-v-model の実装ファイル{NAME_SUFFIX}"
CODE_GLOB = f"**/{PROJECT}/**/{{src,hooks,scripts}}/**/*.py"
WRITE_TOOL = "mcp__plugin_project-index_project-index__write_docs"
# git の 1 回の実行の上限（秒）。rule-inject の非機能要件「更新のコマンドの打ち切り」の git と同じ値
GIT_TIMEOUT_SECONDS = 60
# origin との通信の試行回数の上限。最も長い `publish` は、fetch 3 回・push 3 回・push の前の再判定の fetch 2 回で
# 8 × 60 秒 + 間隔 12 秒 = 492 秒になり、コマンドの待ちの上限（600 秒）に収まる。4 回にすると 600 秒を超える
NETWORK_ATTEMPTS = 3
# 再試行の間隔の基準（秒）。試行ごとに 2 倍にし、ジッターで 50〜100% にする
RETRY_BASE_SECONDS = 2
# 一時的な通信エラーの stderr。認証の失敗と push の拒否は含めない
TRANSIENT_ERROR = re.compile(
    r"Could not resolve host|Temporary failure in name resolution|Failed to connect"
    r"|Couldn't connect|Connection (?:timed out|reset|refused|closed)|Operation timed out"
    r"|requested URL returned error: 5\d\d|RPC failed|early EOF|unexpected disconnect"
    r"|SSL_ERROR_SYSCALL|SSL_read|GnuTLS recv error",
    re.IGNORECASE,
)
APPLY_SUBJECT = (
    "ルール索引の設計書のスキーマの案内を、rule-inject のみ design-schemas/v17.0.0 以降へ切り替える"
)
REVERT_SUBJECT = "ルール索引の設計書のスキーマの案内の、rule-inject のみの切り替えを取り消す"


class StepError(Exception):
    """手順の失敗。`step` は結果の行の手順の名前。"""

    def __init__(self, *, step: str, reason: str) -> None:
        super().__init__(reason)
        self.step = step


class TransientError(StepError):
    """再試行で解消する見込みがある、origin との通信の失敗。"""


@dataclass(frozen=True, slots=True, kw_only=True)
class Case:
    """照合を確認する操作 1 つ。"""

    # 失敗した操作を示す表示名
    name: str
    # 案内されるルール（索引の `rule` の値）
    rule: str
    # 索引のエントリとの照合
    match: Callable[[Sequence[IndexEntry]], list[MatchedRule]]
    # 切り替えの前と後に案内される文書の `ref`。`ref` を指定しない案内は None
    before: frozenset[str | None]
    after: frozenset[str | None]


def run_git(step: str, *args: str, cwd: Path = KNOWLEDGE) -> str:
    """git を 1 回実行して標準出力を返却する。失敗は StepError にする。"""
    command = ["git", *args]
    try:
        done = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
            # stderr を英語にして分類し、認証の入力待ちで止まらないようにする
            env={**os.environ, "LC_ALL": "C", "GIT_TERMINAL_PROMPT": "0"},
        )
    except subprocess.TimeoutExpired as error:
        raise TransientError(
            step=step, reason=f"{' '.join(command)}\n{GIT_TIMEOUT_SECONDS} 秒を過ぎた"
        ) from error
    if done.returncode != 0:
        kind = TransientError if TRANSIENT_ERROR.search(done.stderr) else StepError
        raise kind(step=step, reason=f"{' '.join(command)}\n{done.stderr.strip()}")
    return done.stdout


def wait_before_retry(attempt: int) -> None:
    """`attempt` 回目（1 始まり）の失敗の後、再試行の間隔だけ待つ。"""
    limit = RETRY_BASE_SECONDS * (1 << (attempt - 1))
    time.sleep(random.SystemRandom().uniform(limit / 2, limit))


def run_git_network(step: str, *args: str) -> str:
    """origin と通信する冪等な git を、一時的な通信エラーの場合のみ上限まで再試行する。"""
    for attempt in range(1, NETWORK_ATTEMPTS):
        try:
            return run_git(step, *args)
        except TransientError:
            wait_before_retry(attempt)
    return run_git(step, *args)


def contains(step: str, descendant: str, commit: str) -> bool:
    """`descendant` の履歴が `commit` を含むかを返却する。"""
    return not run_git(step, "rev-list", "-n", "1", commit, "--not", descendant).strip()


def push_commit(step: str, commit: str, ref: str) -> None:
    """コミットを origin の develop へプッシュする。再試行の前に、プッシュ済みかを再判定する。"""
    attempt = 1
    while True:
        try:
            if attempt > 1:
                run_git(step, "fetch", "origin", f"+refs/heads/{BRANCH}:{ref}")
                if contains(step, ref, commit):
                    return
            run_git(step, "push", "origin", f"{commit}:refs/heads/{BRANCH}")
        except TransientError:
            if attempt == NETWORK_ATTEMPTS:
                raise
            wait_before_retry(attempt)
            attempt += 1
        else:
            return


def split_entries(text: str) -> tuple[list[str], list[list[str]]]:
    """索引を、エントリの前の行と、エントリごとの行に分ける。"""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith("  - ")]
    if not starts:
        raise StepError(step="前提確認", reason=f"{INDEX_NAME} にエントリが無い")
    ends = [*starts[1:], len(lines)]
    return lines[: starts[0]], [lines[a:b] for a, b in zip(starts, ends, strict=True)]


def join_entries(head: Sequence[str], blocks: Sequence[Sequence[str]]) -> str:
    """`split_entries` の逆に、索引の文字列へ戻す。"""
    return "\n".join([*head, *(line for block in blocks for line in block)]) + "\n"


def is_old(block: Sequence[str]) -> bool:
    """変更前のタグを指定するエントリかを返却する。"""
    return any(OLD_REF in line for line in block)


def is_added(block: Sequence[str]) -> bool:
    """この作業が追加したエントリかを返却する。"""
    return any(line.startswith("    name: ") and NAME_SUFFIX in line for line in block)


def rule_of(block: Sequence[str]) -> str:
    """エントリの `rule` の値を返却する。"""
    return block[0].removeprefix("  - rule: ").strip()


def key_range(block: Sequence[str], key: str) -> tuple[int, int] | None:
    """エントリの中の、キーの行と、その値の行の範囲を返却する。キーが無ければ None。"""
    start = next((i for i, line in enumerate(block) if line.startswith(f"    {key}:")), None)
    if start is None:
        return None
    end = start + 1
    while end < len(block) and block[end].startswith("      "):
        end += 1
    return start, end


def exclude_project(block: Sequence[str]) -> list[str]:
    """変更前のエントリに、rule-inject を除外する条件を加える。既にある条件は加えない。"""
    result = list(block)
    paths = key_range(result, "paths")
    if paths is not None and EXCLUDE_LINE not in result:
        excluded = key_range(result, "exclude")
        if excluded is None:
            result[paths[1] : paths[1]] = ["    exclude:", EXCLUDE_LINE]
        else:
            result[excluded[1] : excluded[1]] = [EXCLUDE_LINE]
    args = key_range(result, "args")
    if args is not None and key_range(result, "exclude_args") is None:
        result[args[1] : args[1]] = EXCLUDE_ARGS_LINES
    return result


def include_project(block: Sequence[str]) -> list[str]:
    """`exclude_project` が加えた条件のみを取り除く。"""
    result = [line for line in block if line != EXCLUDE_LINE]
    excluded = key_range(result, "exclude")
    # 除外するパスが無くなった `exclude` は、キーごと取り除く
    if excluded is not None and excluded[1] - excluded[0] == 1:
        del result[excluded[0]]
    args = key_range(result, "exclude_args")
    if args is not None and result[args[0] : args[1]] == EXCLUDE_ARGS_LINES:
        del result[args[0] : args[1]]
    return result


def new_entry(block: Sequence[str], number: int) -> list[str]:
    """変更前のエントリから、変更後の文書を rule-inject のみに案内するエントリを作る。"""
    result = [line.replace(f', "ref": "{OLD_REF}"', "") for line in include_project(block)]
    paths = key_range(result, "paths")
    if paths is not None:
        for i in range(paths[0] + 1, paths[1]):
            result[i] = result[i].replace('"**/', f'"**/{PROJECT}/**/', 1)
    args = key_range(result, "args")
    if args is not None:
        result[args[1] : args[1]] = [f"      source: [{PROJECT}]"]
    stem = Path(rule_of(block)).name.removesuffix(".yaml").removesuffix(".schema")
    result.insert(1, f"    name: {stem} {number}{NAME_SUFFIX}")
    return result


def code_entry(block: Sequence[str]) -> list[str]:
    """規約『V字モデル』のエントリから、Python の実装ファイルに案内するエントリを作る。"""
    read_tool = key_range(block, "read_tool")
    if read_tool is None:
        raise StepError(step="前提確認", reason=f"{V_MODEL_RULE} のエントリに read_tool が無い")
    tool = [line.replace(f', "ref": "{OLD_REF}"', "") for line in block[slice(*read_tool)]]
    return [block[0], f"    name: {CODE_ENTRY_NAME}", "    paths:", f'      - "{CODE_GLOB}"', *tool]


def switched(text: str) -> str:
    """rule-inject のみを変更後の文書へ切り替えた索引を返却する。切り替え済みなら同じ文字列になる。"""
    head, blocks = split_entries(text)
    kept = [block for block in blocks if not is_added(block)]
    old_count = sum(is_old(block) for block in kept)
    if old_count != OLD_ENTRY_COUNT:
        raise StepError(
            step="前提確認",
            reason=f"{OLD_REF} のエントリが {old_count} 件ある（想定は {OLD_ENTRY_COUNT} 件）",
        )
    result: list[list[str]] = []
    number = 0
    for block in kept:
        if not is_old(block):
            result.append(block)
            continue
        number += 1
        result += [exclude_project(block), new_entry(block, number)]
    v_model = next(block for block in kept if is_old(block) and rule_of(block) == V_MODEL_RULE)
    return join_entries(head, [*result, code_entry(v_model)])


def restored(text: str) -> str:
    """`switched` が加えた条件とエントリのみを取り除いた索引を返却する。"""
    head, blocks = split_entries(text)
    kept = [block for block in blocks if not is_added(block)]
    return join_entries(head, [include_project(b) if is_old(b) else b for b in kept])


def _sample_paths(glob: str) -> list[str]:
    """glob の波括弧を展開し、ワイルドカードを固定の名前に置き換えた相対パスを返却する。"""
    match = re.search(r"\{([^}]*)\}", glob)
    if match is not None:
        return [
            path
            for option in match.group(1).split(",")
            for path in _sample_paths(glob[: match.start()] + option + glob[match.end() :])
        ]
    path = glob.removeprefix("**/").replace("**/", "sample/").replace("**", "sample.py")
    return [path.replace("*", "sample")]


def _path_match(path: str) -> Callable[[Sequence[IndexEntry]], list[MatchedRule]]:
    """ファイルへの書き込みとの照合を作る。"""
    return lambda entries: match_path(entries, path, "write")


def _tool_match(
    source: str, operation: dict[str, str]
) -> Callable[[Sequence[IndexEntry]], list[MatchedRule]]:
    """`write_docs` の呼び出しとの照合を作る。"""
    return lambda entries: match_tool(
        entries, WRITE_TOOL, {"source": source, "operations": [{**operation}]}
    )


def _list_values(block: Sequence[str], key: str) -> list[str]:
    """`args` の中のキーの値の並びを返却する（1 行のリストとブロックのリストの両方）。"""
    start = next((i for i, line in enumerate(block) if line.startswith(f"      {key}:")), None)
    if start is None:
        return []
    inline = block[start].split(":", 1)[1].strip()
    if inline:
        return [value.strip(" \"'") for value in inline.strip("[]").split(",")]
    values: list[str] = []
    for line in block[start + 1 :]:
        if not line.startswith("        - "):
            break
        values.append(line.removeprefix("        - ").strip(" \"'"))
    return values


def _sample_ids(pattern: str) -> list[str]:
    """`re:^SC-`・`re:^(NFR|ARCH)-` の形のパターンに該当する文書 ID を返却する。"""
    body = pattern.removeprefix("re:^").removesuffix("-").strip("()")
    return [f"{prefix}-1-1" for prefix in body.split("|")]


def build_cases(text: str) -> list[Case]:
    """変更前のエントリの全ての条件について、rule-inject とほかのリポジトリの操作を作る。"""
    cases: list[Case] = []
    for block in (b for b in split_entries(text)[1] if is_old(b)):
        rule = rule_of(block)
        paths = key_range(block, "paths")
        globs = (
            [
                line.strip().removeprefix("- ").strip("\"'")
                for line in block[paths[0] + 1 : paths[1]]
            ]
            if paths
            else []
        )
        operations = [{"kind": kind} for kind in _list_values(block, "operations.kind")]
        operations += [
            {"id": sample}
            for pattern in _list_values(block, "operations.id")
            for sample in _sample_ids(pattern)
        ]
        for project, after in ((PROJECT, NEW_REFS), (OTHER_PROJECT, OLD_REFS)):
            root = f"/home/shuhei2441/repo/{project}/.claude/worktrees/develop"
            for relative in (path for glob in globs for path in _sample_paths(glob)):
                cases.append(
                    Case(
                        name=f"{project}: {relative}",
                        rule=rule,
                        match=_path_match(f"{root}/{relative}"),
                        before=OLD_REFS,
                        after=after,
                    )
                )
            for operation in operations:
                cases.append(
                    Case(
                        name=f"{project}: write_docs {json.dumps(operation)}",
                        rule=rule,
                        match=_tool_match(project, operation),
                        before=OLD_REFS,
                        after=after,
                    )
                )
    for project, after in ((PROJECT, NEW_REFS), (OTHER_PROJECT, frozenset[str | None]())):
        for relative in ("src/sample/service.py", "hooks/run.py", "scripts/sample.py"):
            root = f"/home/shuhei2441/repo/{project}/.claude/worktrees/develop"
            cases.append(
                Case(
                    name=f"{project}: {relative}",
                    rule=V_MODEL_RULE,
                    match=_path_match(f"{root}/{relative}"),
                    before=frozenset(),
                    after=after,
                )
            )
    return cases


def failed_cases(text: str, *, switched_index: bool) -> tuple[list[str], int]:
    """索引と全ての操作を照合し、期待と違う操作の説明と、照合した操作の数を返却する。"""
    content = read_index_text(str(KNOWLEDGE / INDEX_NAME), text, {})
    entries = [outcome.entry for outcome in content.outcomes if outcome.entry is not None]
    if len(entries) != len(content.outcomes):
        raise StepError(step="索引の読み込み", reason="読み飛ばされるエントリがある")
    failures: list[str] = []
    cases = build_cases(text)
    for case in cases:
        location = str(KNOWLEDGE / case.rule)
        tools = [t for r in case.match(entries) if r.location == location for t in r.read_tools]
        refs = frozenset(
            None if (ref := tool.args.get("ref")) is None else str(ref) for tool in tools
        )
        expected = case.after if switched_index else case.before
        if refs != expected:
            failures.append(
                f"{case.name}（{case.rule}）: {sorted(map(str, refs))}（期待は {sorted(map(str, expected))}）"
            )
    return failures, len(cases)


def commit_index(step: str, updated: str, subject: str, ref: str) -> str:
    """端末の worktree とブランチを切り替えずに、一時の worktree でコミットし、その SHA を返却する。"""
    folder = KNOWLEDGE.parent / "reflection-rule-index-switch"
    # 前の実行が強制終了で残した一時の worktree
    if folder.exists():
        run_git(step, "worktree", "remove", "--force", str(folder))
    run_git(step, "worktree", "add", "--detach", str(folder), ref)
    try:
        (folder / INDEX_NAME).write_text(updated, encoding="utf-8")
        body = "https://github.com/shuhei1101/rule-inject/issues/293 の試行で使用する。"
        run_git(step, "commit", "-m", subject, "-m", body, "--", INDEX_NAME, cwd=folder)
        return run_git(step, "rev-parse", "HEAD", cwd=folder).strip()
    finally:
        run_git(step, "worktree", "remove", "--force", str(folder))


def publish(
    step: str, transform: Callable[[str], str], subject: str, *, switched_index: bool
) -> None:
    """origin の develop への反映と、端末の worktree への取り込みを、未適用のもののみ実行する。"""
    ref = "refs/reflection/rule-index-switch"
    run_git_network(step, "fetch", "origin", f"+refs/heads/{BRANCH}:{ref}")
    if not contains("前提確認", ref, "HEAD"):
        raise StepError(
            step="前提確認", reason=f"{KNOWLEDGE} に、origin へ未プッシュのコミットがある"
        )
    text = run_git(step, "show", f"{ref}:{INDEX_NAME}")
    updated = transform(text)
    failures, _ = failed_cases(updated, switched_index=switched_index)
    if failures:
        raise StepError(step="検証", reason="\n".join(failures))
    print("検証: ok")
    target = ref
    if updated == text:
        print(f"{step}: skipped")
    else:
        target = commit_index(step, updated, subject, ref)
        push_commit(step, target, ref)
        print(f"{step}: changed")
    merge_step = "端末の worktree への取り込み"
    if contains(merge_step, "HEAD", target):
        print(f"{merge_step}: skipped")
        return
    run_git(merge_step, "merge", "--ff-only", target)
    print(f"{merge_step}: changed")


def check_worktree() -> str:
    """端末の worktree が develop で、未コミットの変更が無いことを確認し、索引の内容を返却する。"""
    branch = run_git("前提確認", "branch", "--show-current").strip()
    if branch != BRANCH:
        raise StepError(
            step="前提確認", reason=f"{KNOWLEDGE} のブランチが {branch}（想定は {BRANCH}）"
        )
    changed = run_git("前提確認", "status", "--porcelain", "--untracked-files=no").strip()
    if changed:
        raise StepError(step="前提確認", reason=f"{KNOWLEDGE} に未コミットの変更がある\n{changed}")
    return (KNOWLEDGE / INDEX_NAME).read_text(encoding="utf-8")


def report(error: StepError) -> int:
    """失敗した手順の結果の行と理由を出力し、終了コードを返却する。"""
    print(f"{error.step}: failed")
    print(error)
    return 1
