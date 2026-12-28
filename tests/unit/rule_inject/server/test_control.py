"""server/control.py の単体テスト。"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, MutableMapping
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

if TYPE_CHECKING:
    import uvicorn
    from starlette.types import ASGIApp, Receive, Scope, Send

    from rule_inject.shared.timeouts import TimeLimit
from mcp.server.mcpserver.exceptions import ToolError

PORT = 8783


@pytest.fixture
def drain_limit(make_limit: Callable[..., TimeLimit]) -> TimeLimit:
    """処理中の呼び出しと要求の終わりを待ち終えられる、停止の待ちの上限（60 秒）。"""
    return make_limit(60, "restart_drain_seconds")


@pytest.fixture
def short_drain_limit(make_limit: Callable[..., TimeLimit]) -> TimeLimit:
    """上限を過ぎた動作を確認する、停止の待ちの上限（0.2 秒）。"""
    return make_limit(0.2, "restart_drain_seconds")


def _fake_server() -> uvicorn.Server:
    """`should_exit` だけを持つ `uvicorn.Server` の代わり。"""
    return cast("uvicorn.Server", SimpleNamespace(should_exit=False))


def test_guard() -> None:
    """呼び出しの間だけ処理中の数が増える（正常系）。"""
    from rule_inject.server.control import ServerControl

    # 準備
    control = ServerControl(port=PORT)
    seen: list[int] = []

    def sync_tool(value: int) -> int:
        """処理中の数を記録して値を返却する。"""
        seen.append(control._in_flight)  # pyright: ignore[reportPrivateUsage] 処理中の呼び出しの数を外から確認する手段が無いため、内部の値を確認する
        return value

    async def async_tool(value: int) -> int:
        """処理中の数を記録して値を返却する。"""
        seen.append(control._in_flight)  # pyright: ignore[reportPrivateUsage] 処理中の呼び出しの数を外から確認する手段が無いため、内部の値を確認する
        return value

    # 実行
    sync_result = control.guard(sync_tool)(1)
    async_result = asyncio.run(control.guard(async_tool)(2))
    # 検証
    assert sync_result == 1
    assert async_result == 2
    assert seen == [1, 1]
    assert control._in_flight == 0  # pyright: ignore[reportPrivateUsage] 処理中の呼び出しの数を外から確認する手段が無いため、内部の値を確認する


def test_guard_when_restarting(drain_limit: TimeLimit) -> None:
    """再起動を始めた後は断る（異常系）。"""
    from rule_inject.server.control import RestartInProgressError, ServerControl

    # 準備
    control = ServerControl(port=PORT)
    control.attach(_fake_server())
    called: list[int] = []

    def tool() -> None:
        """呼ばれたことを記録する。"""
        called.append(1)

    async def scenario() -> None:
        """イベントループの中で再起動を始め、包んだ関数を呼ぶ。"""
        control.begin_restart(drain=drain_limit)
        control.guard(tool)()

    # 実行・検証
    with pytest.raises(RestartInProgressError, match="再起動の途中"):
        asyncio.run(scenario())
    assert called == []


def test_guard_when_raises() -> None:
    """包んだ関数が例外を送出しても処理中の数を戻す（異常系）。"""
    from rule_inject.server.control import ServerControl

    # 準備
    control = ServerControl(port=PORT)

    def tool() -> None:
        """ToolError を送出する。"""
        msg = "失敗"
        raise ToolError(msg)

    # 実行・検証
    with pytest.raises(ToolError, match="失敗"):
        control.guard(tool)()
    assert control._in_flight == 0  # pyright: ignore[reportPrivateUsage] 処理中の呼び出しの数を外から確認する手段が無いため、内部の値を確認する


def test_begin_update_when_updating() -> None:
    """更新の途中の 2 回目を断る（異常系）。"""
    from rule_inject.server.control import RestartInProgressError, ServerControl

    # 準備
    control = ServerControl(port=PORT)
    control.begin_update()
    # 実行・検証
    with pytest.raises(RestartInProgressError, match="更新"):
        control.begin_update()


def test_begin_restart_when_restarting(drain_limit: TimeLimit) -> None:
    """再起動の途中の 2 回目を断る（異常系）。"""
    from rule_inject.server.control import RestartInProgressError, ServerControl

    # 準備
    control = ServerControl(port=PORT)
    control.attach(_fake_server())
    errors: list[str] = []

    async def scenario() -> int:
        """再起動を 2 回始め、作られたタスクの数を返却する。"""
        control.begin_restart(drain=drain_limit)
        try:
            control.begin_restart(drain=drain_limit)
        except RestartInProgressError as exc:
            errors.append(str(exc))
        return len(asyncio.all_tasks()) - 1

    # 実行
    task_count = asyncio.run(scenario())
    # 検証
    assert len(errors) == 1
    assert "再起動の途中" in errors[0]
    assert task_count == 1


def test_begin_restart_when_updating(drain_limit: TimeLimit) -> None:
    """更新の途中の再起動を断る（異常系）。"""
    from rule_inject.server.control import RestartInProgressError, ServerControl

    # 準備
    control = ServerControl(port=PORT)
    control.attach(_fake_server())
    control.begin_update()
    errors: list[str] = []

    async def scenario() -> int:
        """更新の途中に再起動を始め、作られたタスクの数を返却する。"""
        try:
            control.begin_restart(drain=drain_limit)
        except RestartInProgressError as exc:
            errors.append(str(exc))
        return len(asyncio.all_tasks()) - 1

    # 実行
    task_count = asyncio.run(scenario())
    # 検証
    assert len(errors) == 1
    assert "更新" in errors[0]
    assert control.restarting is False
    assert task_count == 0


def test_finish_update_and_restart(drain_limit: TimeLimit) -> None:
    """更新の途中から再起動を始める（正常系）。"""
    from rule_inject.server.control import RestartInProgressError, ServerControl

    # 準備
    control = ServerControl(port=PORT)
    control.attach(_fake_server())
    control.begin_update()

    async def scenario() -> int:
        """更新を終えて再起動を始め、作られたタスクの数を返却する。"""
        control.finish_update_and_restart(drain=drain_limit)
        return len(asyncio.all_tasks()) - 1

    # 実行
    task_count = asyncio.run(scenario())
    # 検証
    assert control.restarting is True
    assert control.restart_requested is True
    assert task_count == 1
    with pytest.raises(RestartInProgressError):
        control.begin_update()


def test_drain_and_stop(drain_limit: TimeLimit) -> None:
    """処理中の呼び出しが終わってから止める（正常系）。"""
    from rule_inject.server.control import ServerControl

    # 準備
    control = ServerControl(port=PORT)
    server = _fake_server()
    control.attach(server)
    observed: list[bool] = []
    started = asyncio.Event()

    async def slow_tool() -> None:
        """0.3 秒かかる呼び出し。途中で止める合図が出ていないかを記録する。"""
        started.set()
        await asyncio.sleep(0.3)
        observed.append(server.should_exit)

    async def scenario() -> None:
        """処理中の呼び出しがある間に再起動を始め、停止のタスクの終わりを待つ。"""
        call = asyncio.create_task(control.guard(slow_tool)())
        await started.wait()
        control.begin_restart(drain=drain_limit)
        await call
        assert control._stop_task is not None  # pyright: ignore[reportPrivateUsage] 停止のタスクの終わりを待つ手段が無いため、内部のタスクを待つ
        await control._stop_task  # pyright: ignore[reportPrivateUsage] 停止のタスクの終わりを待つ手段が無いため、内部のタスクを待つ

    # 実行
    asyncio.run(scenario())
    # 検証
    assert observed == [False]
    assert server.should_exit is True


def test_drain_and_stop_when_timeout(short_drain_limit: TimeLimit) -> None:
    """上限を過ぎたら待つのをやめて止める（正常系）。"""
    from rule_inject.server.control import ServerControl

    # 準備
    control = ServerControl(port=PORT)
    server = _fake_server()
    control.attach(server)

    called = asyncio.Event()

    async def endless_tool() -> None:
        """終わらない呼び出し。"""
        called.set()
        await asyncio.Event().wait()

    async def scenario() -> float:
        """終わらない呼び出しを処理中にしたまま再起動を始め、止まるまでの秒数を返却する。"""
        call = asyncio.create_task(control.guard(endless_tool)())
        await called.wait()
        started = time.monotonic()
        control.begin_restart(drain=short_drain_limit)
        assert control._stop_task is not None  # pyright: ignore[reportPrivateUsage] 停止のタスクの終わりを待つ手段が無いため、内部のタスクを待つ
        await control._stop_task  # pyright: ignore[reportPrivateUsage] 停止のタスクの終わりを待つ手段が無いため、内部のタスクを待つ
        elapsed = time.monotonic() - started
        call.cancel()
        return elapsed

    # 実行
    elapsed = asyncio.run(scenario())
    # 検証
    assert server.should_exit is True
    assert 0.15 <= elapsed < 1.0


def _http_scope(method: str, mcp_method: str | None = None) -> dict[str, object]:
    """`/mcp` への HTTP の要求の `scope`。`mcp_method` があれば `Mcp-Method` ヘッダーに入れる。"""
    headers = [] if mcp_method is None else [(b"mcp-method", mcp_method.encode())]
    return {"type": "http", "method": method, "path": "/mcp", "headers": headers}


async def _receive() -> dict[str, object]:
    """要求の本文を持たない `receive`。"""
    return {"type": "http.request", "body": b"", "more_body": False}


async def _send(message: MutableMapping[str, object]) -> None:
    """応答を捨てる `send`。"""


def _endless_app(started: asyncio.Event) -> ASGIApp:
    """呼ばれたら started を設定し、応答が終わらない ASGI のアプリを作る。"""

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        """終わらない応答。"""
        started.set()
        await asyncio.Event().wait()

    return app


async def _call(app: ASGIApp, method: str, send: Send, mcp_method: str | None = None) -> None:
    """ASGI のアプリを `/mcp` への要求で呼ぶ。"""
    await app(_http_scope(method, mcp_method), _receive, send)


def test_drain_and_stop_when_request_in_flight(drain_limit: TimeLimit) -> None:
    """要求の応答を送信し終えてから止める（正常系）。"""
    from rule_inject.server.control import ServerControl

    # 準備
    control = ServerControl(port=PORT)
    server = _fake_server()
    control.attach(server)
    observed: list[bool] = []
    sent: list[MutableMapping[str, object]] = []
    started = asyncio.Event()

    async def slow_app(scope: Scope, receive: Receive, send: Send) -> None:
        """0.3 秒待ってから応答を送信する。送信の前に止める合図が出ていないかを記録する。"""
        started.set()
        await asyncio.sleep(0.3)
        observed.append(server.should_exit)
        await send({"type": "http.response.body", "body": b"done", "more_body": False})

    async def send(message: MutableMapping[str, object]) -> None:
        """送信した応答を記録する。"""
        sent.append(message)

    async def scenario() -> None:
        """要求の応答を送信している間に再起動を始め、停止のタスクの終わりを待つ。"""
        request = asyncio.create_task(_call(control.track(slow_app), "POST", send))
        await started.wait()
        control.begin_restart(drain=drain_limit)
        await request
        assert control._stop_task is not None  # pyright: ignore[reportPrivateUsage] 停止のタスクの終わりを待つ手段が無いため、内部のタスクを待つ
        await control._stop_task  # pyright: ignore[reportPrivateUsage] 停止のタスクの終わりを待つ手段が無いため、内部のタスクを待つ

    # 実行
    asyncio.run(scenario())
    # 検証
    assert observed == [False]
    assert len(sent) == 1
    assert server.should_exit is True


def test_track() -> None:
    """POST の要求の応答を送信し終えるまでだけ数える（正常系）。"""
    from rule_inject.server.control import ServerControl

    # 準備
    control = ServerControl(port=PORT)
    seen: list[int] = []
    sent: list[MutableMapping[str, object]] = []
    response = {"type": "http.response.body", "body": b"ok", "more_body": False}

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        """処理中の要求の数を記録してから応答を送信する。"""
        await asyncio.sleep(0.05)
        seen.append(control._requests.total())  # pyright: ignore[reportPrivateUsage] 処理中の要求の数を外から確認する手段が無いため、内部の値を確認する
        await send(response)

    async def send(message: MutableMapping[str, object]) -> None:
        """送信した応答を記録する。"""
        sent.append(message)

    # 実行
    asyncio.run(_call(control.track(app), "POST", send))
    # 検証
    assert seen == [1]
    assert control._requests.total() == 0  # pyright: ignore[reportPrivateUsage] 処理中の要求の数を外から確認する手段が無いため、内部の値を確認する
    assert sent == [response]


def test_track_when_get() -> None:
    """GET の要求は数えない（正常系）。"""
    from rule_inject.server.control import ServerControl

    # 準備
    control = ServerControl(port=PORT)
    seen: list[int] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        """処理中の要求の数を記録する。"""
        seen.append(control._requests.total())  # pyright: ignore[reportPrivateUsage] 処理中の要求の数を外から確認する手段が無いため、内部の値を確認する

    async def send(message: MutableMapping[str, object]) -> None:
        """何もしない。"""

    # 実行
    asyncio.run(_call(control.track(app), "GET", send))
    # 検証
    assert seen == [0]
    assert control._requests.total() == 0  # pyright: ignore[reportPrivateUsage] 処理中の要求の数を外から確認する手段が無いため、内部の値を確認する


def test_track_when_raises() -> None:
    """包んだアプリが例外を送出しても数を戻す（異常系）。"""
    from rule_inject.server.control import ServerControl

    # 準備
    control = ServerControl(port=PORT)

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        """RuntimeError を送出する。"""
        msg = "失敗"
        raise RuntimeError(msg)

    async def send(message: MutableMapping[str, object]) -> None:
        """何もしない。"""

    # 実行・検証
    with pytest.raises(RuntimeError, match="失敗"):
        asyncio.run(_call(control.track(app), "POST", send))
    assert control._requests.total() == 0  # pyright: ignore[reportPrivateUsage] 処理中の要求の数を外から確認する手段が無いため、内部の値を確認する


def test_track_when_subscription() -> None:
    """通知の購読の POST は数えない（正常系）。"""
    from rule_inject.server.control import SUBSCRIPTION_METHOD, ServerControl

    # 準備
    control = ServerControl(port=PORT)
    seen: list[int] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        """処理中の要求の数を記録する。"""
        seen.append(control._requests.total())  # pyright: ignore[reportPrivateUsage] 処理中の要求の数を外から確認する手段が無いため、内部の値を確認する

    # 実行
    asyncio.run(_call(control.track(app), "POST", _send, SUBSCRIPTION_METHOD))
    # 検証
    assert seen == [0]


def test_track_when_method_header() -> None:
    """ほかのメソッド名の POST は、メソッド名ごとに数える（正常系）。"""
    from rule_inject.server.control import ServerControl

    # 準備
    control = ServerControl(port=PORT)
    seen: list[dict[str, int]] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        """メソッド名ごとの処理中の要求の数を記録する。"""
        seen.append(dict(control._requests))  # pyright: ignore[reportPrivateUsage] 処理中の要求の数を外から確認する手段が無いため、内部の値を確認する

    # 実行
    asyncio.run(_call(control.track(app), "POST", _send, "tools/call"))
    # 検証
    assert seen == [{"tools/call": 1}]
    assert control._requests.total() == 0  # pyright: ignore[reportPrivateUsage] 処理中の要求の数を外から確認する手段が無いため、内部の値を確認する


def test_drain_and_stop_when_subscription_open(
    drain_limit: TimeLimit, caplog: pytest.LogCaptureFixture
) -> None:
    """通知の購読が開いたままでも待たずに止める（正常系）。"""
    from rule_inject.server.control import SUBSCRIPTION_METHOD, ServerControl

    # 準備
    control = ServerControl(port=PORT)
    server = _fake_server()
    control.attach(server)

    started = asyncio.Event()

    async def scenario() -> None:
        """購読を開いたまま再起動を始め、停止のタスクの終わりを 5 秒まで待つ。"""
        request = asyncio.create_task(
            _call(control.track(_endless_app(started)), "POST", _send, SUBSCRIPTION_METHOD)
        )
        await started.wait()
        control.begin_restart(drain=drain_limit)
        assert control._stop_task is not None  # pyright: ignore[reportPrivateUsage] 停止のタスクの終わりを待つ手段が無いため、内部のタスクを待つ
        async with asyncio.timeout(5):
            await control._stop_task  # pyright: ignore[reportPrivateUsage] 停止のタスクの終わりを待つ手段が無いため、内部のタスクを待つ
        request.cancel()

    # 実行
    asyncio.run(scenario())
    # 検証
    assert server.should_exit is True
    assert caplog.records == []


def test_drain_and_stop_when_timeout_logged(
    short_drain_limit: TimeLimit, caplog: pytest.LogCaptureFixture
) -> None:
    """上限を過ぎた警告に、残った要求のメソッド名ごとの件数を記載する（正常系）。"""
    from rule_inject.server.control import UNKNOWN_METHOD, ServerControl

    # 準備
    control = ServerControl(port=PORT)
    server = _fake_server()
    control.attach(server)

    named = asyncio.Event()
    unnamed = asyncio.Event()

    async def scenario() -> None:
        """終わらない要求を 2 件処理中にしたまま再起動を始め、停止のタスクの終わりを待つ。"""
        requests = [
            asyncio.create_task(
                _call(control.track(_endless_app(named)), "POST", _send, "tools/call")
            ),
            asyncio.create_task(_call(control.track(_endless_app(unnamed)), "POST", _send)),
        ]
        await named.wait()
        await unnamed.wait()
        control.begin_restart(drain=short_drain_limit)
        assert control._stop_task is not None  # pyright: ignore[reportPrivateUsage] 停止のタスクの終わりを待つ手段が無いため、内部のタスクを待つ
        await control._stop_task  # pyright: ignore[reportPrivateUsage] 停止のタスクの終わりを待つ手段が無いため、内部のタスクを待つ
        for request in requests:
            request.cancel()

    # 実行
    asyncio.run(scenario())
    # 検証
    assert server.should_exit is True
    assert len(caplog.records) == 1
    message = caplog.records[0].getMessage()
    assert "tools/call 1 件" in message
    assert f"{UNKNOWN_METHOD} 1 件" in message
    assert "0.2 秒" in message
    assert "global.timeouts.restart_drain_seconds" in message
