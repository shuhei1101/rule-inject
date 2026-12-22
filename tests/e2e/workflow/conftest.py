"""workflow の E2E テストが共有する fixture。検証用のブランチを push し、gh で workflow の実行を操作して結果を取得する。"""

from __future__ import annotations

import hashlib
import json
import random
import re
import shutil
import subprocess
import time
import uuid
import warnings
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

if TYPE_CHECKING:
    from tests.json_tree import JsonTree

PROJECT_ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = "test.yml"
ARTIFACT = "test-log"
LOG_FILE = "test.log"
BRANCH_PREFIX = "test-workflow/"

# キャッシュのキーのハッシュを求めるファイル（workflow の hashFiles の引数の順）
LOCK_FILES = ("uv.lock", ".python-version")
CACHE_KEY_PREFIX = "python-deps-Linux-"

# git・gh の 1 回の操作を待つ上限の秒数。最長の実測（gh run download の 6.87 秒）の 10 倍を切り上げた値
COMMAND_TIMEOUT_SEC = 70
# ランナーの割り当てを待つ上限の秒数。GitHub Actions のジョブ 116 件の、作成から開始までの最長の実測（22 秒）の 10 倍を分に切り上げた値
RUNNER_WAIT_SEC = 4 * 60
# 実行の終了を待つ上限の秒数。ジョブ test の timeout-minutes（23 分）に、ランナーの割り当ての待ちを加えた値
RUN_TIMEOUT_SEC = 23 * 60 + RUNNER_WAIT_SEC
# step の開始を待つ上限の秒数。テスト以外の step の上限（4 分）に、ランナーの割り当ての待ちを加えた値
STEP_TIMEOUT_SEC = 4 * 60 + RUNNER_WAIT_SEC
# 起動した実行を参照できるまで試す回数（1 秒間隔）。claude-balancer の workflow のテストでの実測（約 0.7 秒）の 10 倍を切り上げた値
VISIBLE_TRIES = 10
# push で起動した実行が一覧に現れるまで試す回数（1 秒間隔）。claude-balancer の workflow のテストでの実測（約 3 秒）の 10 倍
PUSH_RUN_TRIES = 30
# 実行の状態を確認する間隔の秒数。gh run watch は 1 回の確認で REST API を 3 回呼ぶため、1 時間の消費は 360 回になる。
# 全リポジトリで共有する利用上限（1 時間 5,000 回）を使い切らないように、利用者が指定した下限（30 秒）にする
POLL_SEC = 30

RUN_URL = re.compile(r"https://\S+/actions/runs/(\d+)")


@dataclass(frozen=True)
class StepResult:
    """step の状態・結論・実行時間。"""

    status: str
    conclusion: str
    seconds: float


@dataclass(frozen=True)
class JobResult:
    """ジョブの結論と、step の名前ごとの結果。"""

    conclusion: str
    steps: dict[str, StepResult]


@dataclass(frozen=True)
class RunResult:
    """workflow の実行の状態・結論と、ジョブの名前ごとの結果。"""

    status: str
    conclusion: str
    jobs: dict[str, JobResult]


# 検証用のブランチを push する前に、worktree へ適用する変更
type Mutation = Callable[[Path], None]
type BranchFactory = Callable[[Mutation], str]
type WorkflowDispatcher = Callable[[str, Mapping[str, str]], str]
type PushRunFinder = Callable[[str], str]
type RunWaiter = Callable[[str], RunResult]
type StepWaiter = Callable[[str, str, str], None]
type RunCanceller = Callable[[str], None]
type LogReader = Callable[[str], str]
type ArtifactLister = Callable[[str], list[str]]
type CacheLister = Callable[[str], list[str]]


def _describe_failure(result: subprocess.CompletedProcess[str]) -> str:
    """0 以外で終わったコマンドの、終了コードと標準エラーの説明を返却する。"""
    command = " ".join(cast("list[str]", result.args))
    return f"{command} が終了コード {result.returncode} で終わりました: {result.stderr}"


def _check(result: subprocess.CompletedProcess[str]) -> subprocess.CompletedProcess[str]:
    """コマンドが 0 以外で終わった場合に、標準エラーを出してテストを失敗にする。"""
    if result.returncode != 0:
        pytest.fail(_describe_failure(result))
    return result


def _run(
    args: list[str],
    cwd: Path = PROJECT_ROOT,
    *,
    timeout: int = COMMAND_TIMEOUT_SEC,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """コマンドを終わるまで待つ。check が真なら、0 以外で終わった場合に標準エラーを出してテストを失敗にする。"""
    result = subprocess.run(
        args,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
        check=False,
    )
    return _check(result) if check else result


def _retry(
    operation: Callable[[], subprocess.CompletedProcess[str]],
) -> subprocess.CompletedProcess[str]:
    """読み取りの操作が失敗した場合に、間隔を空けて再試行する。最後の結果を返却し、最後の時間切れは送出する。"""
    # 試す回数の上限。全て時間切れになっても約 3.6 分で終わり、テスト 1 件の上限に収まる
    tries = 3
    # 次に試すまで待つ秒数。試すごとに 2 倍にする
    backoff = 1
    for attempt in range(1, tries):
        # gh は、接続の時間切れなどの通信の失敗を 0 以外の終了コードで返却する
        try:
            result = operation()
        except subprocess.TimeoutExpired as error:
            failure = str(error)
        else:
            if result.returncode == 0:
                return result
            failure = _describe_failure(result)
        # 再試行で回復した場合も、失敗の原因を pytest の警告の一覧に残す
        warnings.warn(f"{attempt}/{tries} 回目が失敗したため再試行します: {failure}", stacklevel=2)
        # 同時に実行したテストの再試行が重ならないように、間隔をばらつかせる
        jitter = random.uniform(0.5, 1.5)  # noqa: S311 - 間隔のばらつきのみに使用する
        time.sleep(backoff * jitter)
        backoff *= 2
    return operation()


def _read(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    """外部から読み取るのみのコマンドを、失敗した場合に再試行して実行する。繰り返すと結果が変わる操作には使用しない。"""
    result = _retry(lambda: _run(args, check=False))
    return _check(result) if check else result


def _seconds(started: str, completed: str) -> float:
    """step の開始から終了までの秒数を返却する。始まっていないか終わっていない場合は 0 を返却する。"""
    # gh は、値の無い時刻を空文字か 0001 年で出力する
    if not started or not completed or completed.startswith("0001"):
        return 0.0
    return (
        datetime.fromisoformat(completed).timestamp() - datetime.fromisoformat(started).timestamp()
    )


def _view(run_id: str) -> RunResult:
    """実行の今の状態を取得する。"""
    result = _read(["gh", "run", "view", run_id, "--json", "status,conclusion,jobs"])
    data = cast("JsonTree", json.loads(result.stdout))
    jobs = {
        str(job["name"]): JobResult(
            conclusion=str(job["conclusion"]),
            steps={
                str(step["name"]): StepResult(
                    status=str(step["status"]),
                    conclusion=str(step["conclusion"]),
                    seconds=_seconds(str(step["startedAt"]), str(step["completedAt"])),
                )
                for step in job["steps"]
            },
        )
        for job in data["jobs"]
    }
    return RunResult(status=str(data["status"]), conclusion=str(data["conclusion"]), jobs=jobs)


def _wait_visible(run_id: str) -> None:
    """起動した実行を参照できるまで待つ。"""
    path = f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}?exclude_pull_requests=true"
    for _ in range(VISIBLE_TRIES):
        # まだ参照できない場合も 0 以外で終わる。失敗と時間切れの再試行は、このループのみで行う
        try:
            if _run(["gh", "api", path], check=False).returncode == 0:
                return
        except subprocess.TimeoutExpired as error:
            warnings.warn(f"時間切れのため再試行します: {error}", stacklevel=2)
        time.sleep(1)
    pytest.fail(f"実行 {run_id} を {VISIBLE_TRIES} 回試しても参照できません")


def _list_caches(ref: str) -> dict[str, str]:
    """ref のキャッシュの ID とキーの対応を返却する。"""
    result = _read(["gh", "cache", "list", "--ref", ref, "--limit", "100", "--json", "id,key"])
    return {
        str(cache["id"]): str(cache["key"]) for cache in cast("JsonTree", json.loads(result.stdout))
    }


def _clean_up(branch: str, worktree: Path) -> list[str]:
    """ブランチで実行中の workflow・保存されたキャッシュ・ブランチ・worktree を削除し、失敗した操作を返却する。"""
    failures: list[str] = []

    def _attempt(args: list[str], *, read_only: bool = False) -> list[str]:
        """コマンドの出力の行を返却する。失敗と時間切れは failures に記録し、次の処理へ進めるように空を返却する。"""
        try:
            # 一覧の取得のみ再試行する。取り消しと削除は 1 回のみ実行する
            result = _read(args, check=False) if read_only else _run(args, check=False)
        except subprocess.TimeoutExpired as error:
            failures.append(str(error))
            return []
        if result.returncode != 0:
            failures.append(f"{' '.join(args)}: {result.stderr}")
            return []
        return result.stdout.split()

    # 失敗したテストの実行が、ブランチの削除の後にランナーを使用し続けないように取り消す
    running = '.[] | select(.status != "completed") | .databaseId'
    runs = ["gh", "run", "list", "--branch", branch, "--json", "databaseId,status", "--jq", running]
    for run_id in _attempt(runs, read_only=True):
        _attempt(["gh", "run", "cancel", run_id])
    ref = f"refs/heads/{branch}"
    for cache_id in _attempt(
        ["gh", "cache", "list", "--ref", ref, "--json", "id", "--jq", ".[].id"], read_only=True
    ):
        _attempt(["gh", "cache", "delete", cache_id])
    _attempt(["git", "push", "--no-verify", "origin", "--delete", branch])
    _attempt(["git", "worktree", "remove", "--force", str(worktree)])
    return failures


@pytest.fixture
def branch_factory(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[BranchFactory]:
    """今の HEAD に変更を適用した検証用のブランチを push する関数を返却し、テストの後に削除する。"""
    # parametrize の ID は、ブランチ名に使用できない文字を含む
    test_name = re.sub(r"[^A-Za-z0-9_]+", "-", cast("str", request.node.name)).strip("-")  # pyright: ignore[reportUnknownMemberType] - FixtureRequest.node は型を持たない
    created: dict[str, Path] = {}

    def _create(mutation: Mutation) -> str:
        # 時刻と乱数を含め、同時に実行したテストと重ならない名前にする
        suffix = f"{time.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:8]}"
        branch = f"{BRANCH_PREFIX}{test_name}-{suffix}"
        worktree = tmp_path / f"worktree-{len(created)}"
        _read(["git", "fetch", "origin", "develop"])
        _run(["git", "worktree", "add", "--detach", str(worktree), "HEAD"])
        created[branch] = worktree
        # develop のキャッシュのキーに一致させてから、フローごとの変更を適用する
        _run(["git", "checkout", "origin/develop", "--", *LOCK_FILES], worktree)
        mutation(worktree)
        _run(["git", "add", "--all"], worktree)
        message = f"test: {test_name} の検証用の変更"
        _run(["git", "commit", "--no-verify", "--allow-empty", "--message", message], worktree)
        _run(["git", "push", "--no-verify", "origin", f"HEAD:refs/heads/{branch}"], worktree)
        return branch

    yield _create
    # 1 つの削除が失敗しても残りを削除し、最後にまとめて失敗にする
    failures = [
        failure
        for branch, worktree in reversed(created.items())
        for failure in _clean_up(branch, worktree)
    ]
    assert not failures, "\n".join(failures)


@pytest.fixture
def develop_cache() -> None:
    """develop に依存のキャッシュがあることを確認する。"""
    _read(["git", "fetch", "origin", "develop"])
    digest = hashlib.sha256()
    for name in LOCK_FILES:
        content = _run(["git", "show", f"origin/develop:{name}"]).stdout
        digest.update(hashlib.sha256(content.encode()).digest())
    key = CACHE_KEY_PREFIX + digest.hexdigest()
    if key not in _list_caches("refs/heads/develop").values():
        pytest.fail(f"前提の develop のキャッシュがありません: {key}")


@pytest.fixture
def workflow_dispatcher() -> WorkflowDispatcher:
    """ブランチで workflow を workflow_dispatch で起動し、実行の ID を返却する関数を返却する。"""

    def _dispatch(branch: str, inputs: Mapping[str, str]) -> str:
        fields = [arg for name, value in inputs.items() for arg in ("-f", f"{name}={value}")]
        result = _run(["gh", "workflow", "run", WORKFLOW, "--ref", branch, *fields])
        match = RUN_URL.search(result.stdout + result.stderr)
        assert match is not None, f"実行の URL がありません: {result.stdout}{result.stderr}"
        _wait_visible(match[1])
        return match[1]

    return _dispatch


@pytest.fixture
def push_run_finder() -> PushRunFinder:
    """ブランチへの push で起動した実行の ID を返却する関数を返却する。"""

    def _find(branch: str) -> str:
        args = ["gh", "run", "list", "--workflow", WORKFLOW, "--branch", branch, "--event", "push"]
        for _ in range(PUSH_RUN_TRIES):
            result = _read([*args, "--json", "databaseId", "--jq", ".[].databaseId"])
            run_ids = result.stdout.split()
            if run_ids:
                return run_ids[0]
            time.sleep(1)
        pytest.fail(f"{branch} への push で起動した実行を {PUSH_RUN_TRIES} 秒参照できません")

    return _find


@pytest.fixture
def run_waiter() -> RunWaiter:
    """実行が終わるまで待ち、結果を返却する関数を返却する。"""

    def _wait(run_id: str) -> RunResult:
        deadline = time.monotonic() + RUN_TIMEOUT_SEC
        # 異常系は 0 以外で終わるため、終了コードではなく結論で確認する
        watch = ["gh", "run", "watch", run_id, "--interval", str(POLL_SEC), "--exit-status"]
        _run(watch, timeout=RUN_TIMEOUT_SEC, check=False)
        # gh run watch が実行の終了の前に終わる場合があるため、状態を再確認する
        while (result := _view(run_id)).status != "completed":
            if time.monotonic() >= deadline:
                pytest.fail(f"実行 {run_id} が {RUN_TIMEOUT_SEC} 秒で終わりません")
            time.sleep(POLL_SEC)
        return result

    return _wait


@pytest.fixture
def step_waiter() -> StepWaiter:
    """ジョブの step が実行中になるまで待つ関数を返却する。"""

    def _wait(run_id: str, job: str, step: str) -> None:
        deadline = time.monotonic() + STEP_TIMEOUT_SEC
        while time.monotonic() < deadline:
            result = _view(run_id)
            # step の開始の前に実行が終わった場合は、上限まで待たずに失敗にする
            if result.status == "completed":
                pytest.fail(f"実行 {run_id} が「{step}」の前に {result.conclusion} で終わりました")
            current = result.jobs.get(job)
            running = None if current is None else current.steps.get(step)
            if running is not None and running.status == "in_progress":
                return
            time.sleep(POLL_SEC)
        pytest.fail(f"実行 {run_id} の「{step}」が {STEP_TIMEOUT_SEC} 秒で始まりません")

    return _wait


@pytest.fixture
def run_canceller() -> RunCanceller:
    """実行を取り消す関数を返却する。"""

    def _cancel(run_id: str) -> None:
        _run(["gh", "run", "cancel", run_id])

    return _cancel


@pytest.fixture
def log_reader(tmp_path: Path) -> LogReader:
    """実行の成果物から test.log の本文を返却する関数を返却する。"""

    def _read_log(run_id: str) -> str:
        destination = tmp_path / f"artifact-{run_id}"

        def _download() -> subprocess.CompletedProcess[str]:
            # gh は同じ名前のファイルがあるフォルダに取得できないため、前の試行のファイルを削除する
            shutil.rmtree(destination, ignore_errors=True)
            args = ["gh", "run", "download", run_id, "-n", ARTIFACT, "-D", str(destination)]
            return _run(args, check=False)

        _check(_retry(_download))
        return (destination / LOG_FILE).read_text(encoding="utf-8")

    return _read_log


@pytest.fixture
def artifact_lister() -> ArtifactLister:
    """実行の成果物の名前の一覧を返却する関数を返却する。"""

    def _list(run_id: str) -> list[str]:
        path = f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}/artifacts"
        return _read(["gh", "api", path, "--jq", ".artifacts[].name"]).stdout.split()

    return _list


@pytest.fixture
def cache_lister() -> CacheLister:
    """ブランチの ref のキャッシュのキーの一覧を返却する関数を返却する。"""

    def _list(branch: str) -> list[str]:
        return list(_list_caches(f"refs/heads/{branch}").values())

    return _list
