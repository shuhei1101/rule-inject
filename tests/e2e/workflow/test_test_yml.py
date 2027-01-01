"""テストの全件実行の workflow の E2E テスト。検証用のブランチを push し、本物の GitHub Actions で実行して確認する。"""

from __future__ import annotations

import re
import shutil
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from tests.e2e.workflow.conftest import (
        ArtifactLister,
        BranchFactory,
        CacheKeyReader,
        CacheKeys,
        CacheLister,
        JobLogReader,
        JobResult,
        LogReader,
        PushRunFinder,
        RunCanceller,
        RunWaiter,
        StepWaiter,
        WorkflowDispatcher,
    )

CHECKOUT = "ブランチを取得する"
SETUP_UV = "uv をインストールする"
RESTORE = "Python のキャッシュを復元する"
SYNC = "依存をインストールする"
RUN_TESTS = "テストを実行する"
SAVE_LOG = "ログを成果物に保存する"

# 依存のインストールの前までの step
SETUP_STEPS = {
    CHECKOUT: "success",
    SETUP_UV: "success",
    RESTORE: "success",
}
# 全件が pass したジョブ test の step
PASSED_STEPS = {
    **SETUP_STEPS,
    SYNC: "success",
    RUN_TESTS: "success",
    SAVE_LOG: "success",
}

PASSING_TEST = '"""検証用のテスト。"""\n\n\ndef test_pass() -> None:\n    """必ず pass する。"""\n'
FAILING_TEST = (
    '"""検証用のテスト。"""\n\n\ndef test_always_fail() -> None:\n'
    '    """必ず fail する。"""\n    assert False\n'
)
# 出力せずに待つ秒数。無出力の上限（180 秒）より長く、step の上限（10 分）より短くする
SILENT_SEC = 300
# マーカーでテスト 1 件の上限を無効にし、無出力の上限で停止させる
SILENT_TEST = (
    '"""検証用のテスト。"""\n\nimport time\n\nimport pytest\n\n\n'
    "@pytest.mark.timeout(0)\ndef test_silent() -> None:\n"
    f'    """出力せずに待つ。"""\n    time.sleep({SILENT_SEC})\n'
)
INVALID_LOCK = "TOML として解釈できない内容 [[[\n"

# pytest の最終行の集計
SUMMARY = re.compile(r"^=+ .*\d+ (?:passed|failed).* in [\d.]+s", re.MULTILINE)


def _replace_tests(worktree: Path, files: dict[str, str]) -> None:
    """files の最初の 2 階層（tests/{層}）を削除し、files のファイルのみを配置する。"""
    for root in {Path(*Path(name).parts[:2]) for name in files}:
        shutil.rmtree(worktree / root)
    for name, content in files.items():
        path = worktree / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def _change_cache_key(worktree: Path) -> None:
    """uv.lock の末尾に実行ごとに異なるコメントを追加し、uv のキャッシュのキーのみを変える。"""
    with (worktree / "uv.lock").open("a", encoding="utf-8") as file:
        file.write(f"# {uuid.uuid4().hex}\n")


def _break_lock(worktree: Path) -> None:
    """uv.lock を TOML として解釈できない内容に置き換える。"""
    # 失敗した実行はキャッシュを保存しないため、内容が毎回同じでも復元されない
    (worktree / "uv.lock").write_text(INVALID_LOCK, encoding="utf-8")


def _enable_push(worktree: Path) -> None:
    """on.push.branches に検証用のブランチを追加する。"""
    workflow = worktree / ".github/workflows/test.yml"
    content = workflow.read_text(encoding="utf-8")
    assert content.count("branches: [develop]") == 1
    workflow.write_text(
        content.replace("branches: [develop]", "branches: [develop, 'test-workflow/**']"),
        encoding="utf-8",
    )


def _assert_steps(job: JobResult, expected: dict[str, str]) -> None:
    """workflow のファイルにある step の結論が、全て期待値と一致することを確認する。"""
    # GitHub が追加する step（Set up job・Post など）は確認しない
    assert {name: job.steps[name].conclusion for name in expected} == expected


def _assert_restored(log: str, keys: CacheKeys) -> None:
    """ジョブのログに、uv と Python のキャッシュをキーで復元した行があることを確認する。"""
    uv_message = "cache restored from GitHub Actions cache with key: "
    uv_keys = [line.split(uv_message)[1] for line in log.splitlines() if uv_message in line]
    assert [key for key in uv_keys if keys.matches_uv(key)]
    assert f"Cache restored from key: {keys.python}" in log


def test_normal(
    develop_cache: CacheKeys,
    branch_factory: BranchFactory,
    workflow_dispatcher: WorkflowDispatcher,
    run_waiter: RunWaiter,
    job_log_reader: JobLogReader,
    log_reader: LogReader,
) -> None:
    """develop の uv と Python のキャッシュを復元し、層の全件が pass して成功で終わる（正常系）。"""
    # 準備
    branch = branch_factory(
        lambda worktree: _replace_tests(worktree, {"tests/unit/test_probe.py": PASSING_TEST})
    )

    # 実行
    run_id = workflow_dispatcher(branch, {"layer": "unit"})
    result = run_waiter(run_id)

    # 検証
    assert result.conclusion == "success"
    _assert_steps(result.jobs["test"], PASSED_STEPS)
    _assert_restored(job_log_reader(run_id, "test"), develop_cache)
    assert result.jobs["cache"].conclusion == "skipped"
    assert re.search(r"^=+ 1 passed in ", log_reader(run_id), re.MULTILINE)


def test_normal_when_paths_given(
    branch_factory: BranchFactory,
    workflow_dispatcher: WorkflowDispatcher,
    run_waiter: RunWaiter,
    log_reader: LogReader,
) -> None:
    """指定した結合テストのみを実行して成功で終わる（正常系: 結合テストのパスを指定）。"""
    # 準備
    branch = branch_factory(
        lambda worktree: _replace_tests(
            worktree,
            {
                "tests/integration/a/test_probe_a.py": PASSING_TEST,
                "tests/integration/b/test_probe_b.py": PASSING_TEST,
            },
        )
    )

    # 実行
    run_id = workflow_dispatcher(branch, {"layer": "integration", "paths": "tests/integration/a"})
    result = run_waiter(run_id)

    # 検証
    assert result.conclusion == "success"
    _assert_steps(result.jobs["test"], PASSED_STEPS)
    log = log_reader(run_id)
    assert "tests/integration/a/test_probe_a.py::test_pass PASSED" in log
    assert "tests/integration/b/" not in log


def test_normal_when_cache_missing(
    branch_factory: BranchFactory,
    workflow_dispatcher: WorkflowDispatcher,
    run_waiter: RunWaiter,
    cache_key_reader: CacheKeyReader,
    cache_lister: CacheLister,
) -> None:
    """依存を取得してテストを実行し、uv のキャッシュを保存する（正常系: キャッシュが無い）。"""
    # 準備
    keys: list[CacheKeys] = []

    def _mutate(worktree: Path) -> None:
        _replace_tests(worktree, {"tests/nfr/test_probe.py": PASSING_TEST})
        _change_cache_key(worktree)
        keys.append(cache_key_reader(worktree))

    branch = branch_factory(_mutate)

    # 実行
    result = run_waiter(workflow_dispatcher(branch, {"layer": "nfr"}))

    # 検証
    assert result.conclusion == "success"
    _assert_steps(result.jobs["test"], PASSED_STEPS)
    assert [key for key in cache_lister(branch) if keys[0].matches_uv(key)]


def test_normal_when_cache_job(
    branch_factory: BranchFactory,
    push_run_finder: PushRunFinder,
    run_waiter: RunWaiter,
    cache_key_reader: CacheKeyReader,
    cache_lister: CacheLister,
) -> None:
    """push で、テストを実行せずに依存のキャッシュを保存する（正常系: キャッシュの作成）。"""
    # 準備
    keys: list[CacheKeys] = []

    def _mutate(worktree: Path) -> None:
        _enable_push(worktree)
        _change_cache_key(worktree)
        keys.append(cache_key_reader(worktree))

    # 実行
    branch = branch_factory(_mutate)
    result = run_waiter(push_run_finder(branch))

    # 検証
    assert result.conclusion == "success"
    assert result.jobs["test"].conclusion == "skipped"
    _assert_steps(result.jobs["cache"], {**SETUP_STEPS, SYNC: "success"})
    assert [key for key in cache_lister(branch) if keys[0].matches_uv(key)]


def test_normal_when_cache_job_restored(
    develop_cache: CacheKeys,
    branch_factory: BranchFactory,
    push_run_finder: PushRunFinder,
    run_waiter: RunWaiter,
    job_log_reader: JobLogReader,
) -> None:
    """push で、キャッシュを復元して依存をインストールし、テストを実行せずに終わる（正常系: キャッシュが残っている）。"""
    # 実行
    branch = branch_factory(_enable_push)
    run_id = push_run_finder(branch)
    result = run_waiter(run_id)

    # 検証
    assert result.conclusion == "success"
    assert result.jobs["test"].conclusion == "skipped"
    _assert_steps(result.jobs["cache"], {**SETUP_STEPS, SYNC: "success"})
    _assert_restored(job_log_reader(run_id, "cache"), develop_cache)


def test_error_when_test_fails(
    branch_factory: BranchFactory,
    workflow_dispatcher: WorkflowDispatcher,
    run_waiter: RunWaiter,
    log_reader: LogReader,
) -> None:
    """テストが fail し、ログを保存して失敗で終わる（異常系: テストの fail）。"""
    # 準備
    branch = branch_factory(
        lambda worktree: _replace_tests(worktree, {"tests/unit/test_probe.py": FAILING_TEST})
    )

    # 実行
    run_id = workflow_dispatcher(branch, {"layer": "unit"})
    result = run_waiter(run_id)

    # 検証
    assert result.conclusion == "failure"
    _assert_steps(result.jobs["test"], {**PASSED_STEPS, RUN_TESTS: "failure"})
    log = log_reader(run_id)
    assert "tests/unit/test_probe.py::test_always_fail FAILED" in log
    assert re.search(r"^=+ 1 failed in ", log, re.MULTILINE)


def test_error_when_output_stops(
    branch_factory: BranchFactory,
    workflow_dispatcher: WorkflowDispatcher,
    run_waiter: RunWaiter,
    log_reader: LogReader,
) -> None:
    """テストの出力が止まり、テストを停止してログを保存し、失敗で終わる（異常系: 無出力の時間の超過）。"""
    # 準備
    branch = branch_factory(
        lambda worktree: _replace_tests(worktree, {"tests/unit/test_probe.py": SILENT_TEST})
    )

    # 実行
    run_id = workflow_dispatcher(branch, {"layer": "unit"})
    result = run_waiter(run_id)

    # 検証
    assert result.conclusion == "failure"
    _assert_steps(result.jobs["test"], {**PASSED_STEPS, RUN_TESTS: "failure"})
    assert 0 < result.jobs["test"].steps[RUN_TESTS].seconds < SILENT_SEC
    assert "秒を超えて変わらないため、テストを停止しました" in log_reader(run_id)


@pytest.mark.parametrize(
    ("layer", "paths", "reason"),
    [
        pytest.param(
            "unit",
            "tests/integration/plugin",
            "paths は layer が integration の場合のみ指定できます",
            id="other_layer",
        ),
        pytest.param(
            "integration",
            "tests/unit",
            "tests/integration/ の外のパスがあります",
            id="outside",
        ),
        pytest.param(
            "integration",
            "tests/integration/../unit",
            ".. を含むパスがあります",
            id="parent",
        ),
        pytest.param(
            "integration",
            "tests/integration/*",
            "使用できない文字があります",
            id="character",
        ),
    ],
)
def test_error_when_paths_invalid(
    branch_factory: BranchFactory,
    workflow_dispatcher: WorkflowDispatcher,
    run_waiter: RunWaiter,
    log_reader: LogReader,
    layer: str,
    paths: str,
    reason: str,
) -> None:
    """paths が制限に合わず、テストを実行せずに失敗で終わる（異常系: パスの検証）。"""
    # 準備
    branch = branch_factory(lambda _: None)

    # 実行
    run_id = workflow_dispatcher(branch, {"layer": layer, "paths": paths})
    result = run_waiter(run_id)

    # 検証
    assert result.conclusion == "failure"
    _assert_steps(result.jobs["test"], {**PASSED_STEPS, RUN_TESTS: "failure"})
    log = log_reader(run_id)
    assert reason in log
    assert SUMMARY.search(log) is None


def test_error_when_sync_fails(
    branch_factory: BranchFactory,
    workflow_dispatcher: WorkflowDispatcher,
    run_waiter: RunWaiter,
    artifact_lister: ArtifactLister,
) -> None:
    """依存をインストールできず、テストを実行せずに失敗で終わる（異常系: 依存のインストールの失敗）。"""
    # 準備
    branch = branch_factory(_break_lock)

    # 実行
    run_id = workflow_dispatcher(branch, {"layer": "unit"})
    result = run_waiter(run_id)

    # 検証
    assert result.conclusion == "failure"
    _assert_steps(
        result.jobs["test"],
        {**SETUP_STEPS, SYNC: "failure", RUN_TESTS: "skipped", SAVE_LOG: "success"},
    )
    assert artifact_lister(run_id) == []


def test_error_when_cache_job_fails(
    branch_factory: BranchFactory,
    push_run_finder: PushRunFinder,
    run_waiter: RunWaiter,
    cache_lister: CacheLister,
) -> None:
    """push で依存をインストールできず、キャッシュを保存せずに失敗で終わる（異常系: キャッシュの作成の失敗）。"""

    # 準備
    def _mutate(worktree: Path) -> None:
        _enable_push(worktree)
        _break_lock(worktree)

    # 実行
    branch = branch_factory(_mutate)
    result = run_waiter(push_run_finder(branch))

    # 検証
    assert result.conclusion == "failure"
    assert result.jobs["test"].conclusion == "skipped"
    _assert_steps(result.jobs["cache"], {**SETUP_STEPS, SYNC: "failure"})
    assert cache_lister(branch) == []


def test_error_when_cancelled(
    branch_factory: BranchFactory,
    workflow_dispatcher: WorkflowDispatcher,
    step_waiter: StepWaiter,
    run_waiter: RunWaiter,
    run_canceller: RunCanceller,
    artifact_lister: ArtifactLister,
) -> None:
    """同じブランチ・同じ層の後の実行に取り消され、取り消しまでのログを保存して終わる（異常系: 後の実行による取り消し）。"""
    # 準備
    branch = branch_factory(
        lambda worktree: _replace_tests(worktree, {"tests/unit/test_probe.py": SILENT_TEST})
    )
    first_id = workflow_dispatcher(branch, {"layer": "unit"})
    step_waiter(first_id, "test", RUN_TESTS)

    # 実行
    second_id = workflow_dispatcher(branch, {"layer": "unit"})
    first = run_waiter(first_id)

    # 検証
    assert first.conclusion == "cancelled"
    _assert_steps(first.jobs["test"], {**PASSED_STEPS, RUN_TESTS: "cancelled"})
    assert artifact_lister(first_id) == ["test-log"]
    # 後の実行は、取り消されずにテストの実行まで進む
    step_waiter(second_id, "test", RUN_TESTS)
    run_canceller(second_id)
    run_waiter(second_id)
