"""インターフェース定義『サーバーの再起動』の結合テスト。"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, cast

from mcp import Client
from mcp.client.subscriptions import SubscriptionLost

if TYPE_CHECKING:
    from mcp.types import CallToolResult
    from tests.integration.server.conftest import FakeDevDocs, RunningServer
    from tests.json_tree import JsonTree


# 偽の project-index が応答を返却するまでの秒数（check_indexes を処理中のままにする時間）
SLOW_DEV_DOCS_SEC = 10
# 処理中の呼び出しが偽の project-index に届いたかを確認する間隔（秒）
POLL_INTERVAL_SEC = 0.1


def _slow_server(
    start_server: Callable[..., RunningServer],
    start_fake_dev_docs: Callable[..., FakeDevDocs],
    make_index: Callable[..., Path],
    config_text: Callable[..., str],
    project_dir: Path,
) -> tuple[RunningServer, FakeDevDocs]:
    """タグのパターンを持つ索引と、応答の遅い偽の project-index を指した設定ファイルで、サーバーを起動する。サーバーと偽の project-index を返却する。"""
    fake = start_fake_dev_docs(
        {"total_count": 1, "groups": [{"value": "python", "count": 1}]}, delay=SLOW_DEV_DOCS_SEC
    )
    rule = make_index("# a\n", "rules/a.md")
    index = make_index(
        f'rules:\n  - rule: {rule}\n    args:\n      filter[tags]: ["python"]\n', "slow.yaml"
    )
    server = start_server(
        lambda: config_text(match=project_dir, project_indexes=[index], dev_docs_url=fake.url)
    )
    return server, fake


def _wait_called(fake: FakeDevDocs) -> None:
    """処理中の呼び出しの問い合わせが、偽の project-index に届くまで待つ。"""
    while not fake.calls():
        time.sleep(POLL_INTERVAL_SEC)


def _call_in_background(
    server: RunningServer, name: str, **arguments: object
) -> tuple[threading.Thread, list[CallToolResult]]:
    """別の接続でツールを呼ぶスレッドを始め、スレッドと結果を入れるリストを返却する。"""
    results: list[CallToolResult] = []
    thread = threading.Thread(
        target=lambda: results.append(server.call(name, **arguments)), daemon=True
    )
    thread.start()
    return thread, results


def _subscribe_in_background(
    server: RunningServer,
) -> tuple[threading.Thread, threading.Event, list[SubscriptionLost]]:
    """別の接続で通知を購読したままにするスレッドを始め、スレッド・購読を始めた合図・切断を入れるリストを返却する。"""
    subscribed = threading.Event()
    lost: list[SubscriptionLost] = []

    async def _listen() -> None:
        """購読を開き、切断されるまで通知を待つ。"""
        async with (
            Client(server.url) as client,
            client.listen(tools_list_changed=True) as subscription,
        ):
            subscribed.set()
            try:
                async for _ in subscription:
                    pass
            except SubscriptionLost as exc:
                lost.append(exc)

    # 購読が切れなくてもテストが終わるよう、デーモンのスレッドにする
    thread = threading.Thread(target=lambda: asyncio.run(_listen()), daemon=True)
    thread.start()
    return thread, subscribed, lost


def test_normal(
    start_server: Callable[..., RunningServer],
    config_text: Callable[..., str],
    wait_restarted: Callable[..., JsonTree],
) -> None:
    """応答を返却し、処理中の呼び出しの終わりを待ってから待ち受けを閉じ、同じプロセスで再起動する（正常系）。"""
    # 準備
    server = start_server(config_text)
    before = cast("JsonTree", server.call("get_server_status").structured_content)
    # 実行
    result = server.call("restart_server")
    after = wait_restarted(server, before["started_at"])
    # 検証
    assert cast("JsonTree", result.structured_content)["restarting"] is True
    assert cast("JsonTree", result.structured_content)["pid"] == before["pid"]
    assert after["pid"] == before["pid"]
    assert after["port"] == before["port"]
    assert after["started_at"] > before["started_at"]
    assert server.process.poll() is None


def test_normal_when_call_in_flight(
    start_server: Callable[..., RunningServer],
    start_fake_dev_docs: Callable[..., FakeDevDocs],
    make_index: Callable[..., Path],
    config_text: Callable[..., str],
    project_dir: Path,
    wait_restarted: Callable[..., JsonTree],
) -> None:
    """処理中の呼び出しの応答を返却し終えてから待ち受けを閉じる（正常系）。"""
    # 準備
    server, fake = _slow_server(
        start_server, start_fake_dev_docs, make_index, config_text, project_dir
    )
    before = cast("JsonTree", server.call("get_server_status").structured_content)
    thread, results = _call_in_background(
        server, "check_indexes", project_dir=str(project_dir), format="json"
    )
    _wait_called(fake)
    # 実行
    restarted = server.call("restart_server")
    thread.join()
    after = wait_restarted(server, before["started_at"])
    # 検証
    assert cast("JsonTree", restarted.structured_content)["restarting"] is True
    assert results[0].is_error is False
    assert cast("JsonTree", results[0].structured_content)["tag_check"]["state"] == "checked"
    assert after["started_at"] > before["started_at"]


def test_error_when_restart_in_progress(
    start_server: Callable[..., RunningServer],
    start_fake_dev_docs: Callable[..., FakeDevDocs],
    make_index: Callable[..., Path],
    config_text: Callable[..., str],
    project_dir: Path,
    wait_restarted: Callable[..., JsonTree],
    text_of: Callable[[CallToolResult], str],
) -> None:
    """処理中の呼び出しを待つ間の 2 回目の再起動を断る（異常系）。"""
    # 準備
    server, fake = _slow_server(
        start_server, start_fake_dev_docs, make_index, config_text, project_dir
    )
    before = cast("JsonTree", server.call("get_server_status").structured_content)
    thread, _ = _call_in_background(
        server, "check_indexes", project_dir=str(project_dir), format="json"
    )
    _wait_called(fake)
    server.call("restart_server")
    # 実行
    second = server.call("restart_server")
    listed = server.call("list_rules", project_dir=str(project_dir))
    status = server.call("get_server_status")
    thread.join()
    after = wait_restarted(server, before["started_at"])
    # 検証
    assert second.is_error is True
    assert "再起動の途中" in text_of(second)
    assert listed.is_error is True
    assert "再起動の途中" in text_of(listed)
    assert cast("JsonTree", status.structured_content)["restarting"] is True
    assert server.stderr_text().count("Uvicorn running on") == 2
    assert after["started_at"] > before["started_at"]


def test_normal_when_subscription_open(
    start_server: Callable[..., RunningServer],
    config_text: Callable[..., str],
    wait_restarted: Callable[..., JsonTree],
) -> None:
    """応答が終わらない購読の POST を待たずに再起動する（正常系）。"""
    # 準備
    server = start_server(config_text)
    before = cast("JsonTree", server.call("get_server_status").structured_content)
    thread, subscribed, lost = _subscribe_in_background(server)
    subscribed.wait()
    # 実行
    server.call("restart_server")
    after = wait_restarted(server, before["started_at"])
    thread.join()
    # 検証
    assert after["started_at"] > before["started_at"]
    assert "再起動の停止の待ちが" not in server.stderr_text()
    assert len(lost) == 1
