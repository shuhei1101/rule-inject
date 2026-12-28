"""server/dev_docs.py の単体テスト。"""

from __future__ import annotations

import asyncio
import json
import socket
from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import TYPE_CHECKING, cast

import pytest
from mcp import ClientSession
from mcp.types import CallToolResult, TextContent

if TYPE_CHECKING:
    from rule_inject.shared.timeouts import TimeLimit

DEV_DOCS_URL = "http://127.0.0.1:8786/mcp"
PROJECT_DIR = "/p/project"

OpenSession = Callable[[str], AbstractAsyncContextManager[ClientSession]]


class FakeSession:
    """受けた呼び出しを記録し、決めた結果を返却する project-index のセッションの偽物。"""

    def __init__(
        self, result: CallToolResult, delay: float, calls: list[dict[str, object]]
    ) -> None:
        """返却する結果と、返却する前に待つ秒数と、呼び出しを記録するリストを持つ。"""
        self._result = result
        self._delay = delay
        self._calls = calls

    async def call_tool(
        self, name: str, arguments: dict[str, object] | None = None
    ) -> CallToolResult:
        """ツール名と引数を記録し、delay 秒待ってから結果を返却する。"""
        self._calls.append({"name": name, "arguments": arguments})
        await asyncio.sleep(self._delay)
        return self._result


@pytest.fixture
def query_limit(make_limit: Callable[..., TimeLimit]) -> TimeLimit:
    """応答を待ち終えられる、問い合わせの待ちの上限（5 秒）。"""
    return make_limit(5, "project_index_query_seconds")


@pytest.fixture
def fake_open_session() -> Callable[..., tuple[OpenSession, list[dict[str, object]]]]:
    """決めた結果を返却する偽のセッションを開く関数と、受けた呼び出しの記録を返却する factory。"""

    def _make(
        text: str, *, is_error: bool = False, delay: float = 0.0
    ) -> tuple[OpenSession, list[dict[str, object]]]:
        """text を結果の文字列にする偽のセッションを開く関数を作る。"""
        calls: list[dict[str, object]] = []
        result = CallToolResult(content=[TextContent(type="text", text=text)], is_error=is_error)

        @asynccontextmanager
        async def open_session(url: str) -> AsyncGenerator[FakeSession]:
            """接続先を記録し、偽のセッションを引き渡す。"""
            calls.append({"url": url})
            yield FakeSession(result, delay, calls)

        # 偽のセッションを、本物のセッションとして引き渡す
        return cast("OpenSession", open_session), calls

    return _make


def test_fetch_used_tags(
    fake_open_session: Callable[..., tuple[OpenSession, list[dict[str, object]]]],
    query_limit: TimeLimit,
) -> None:
    """groups の値を使用中のタグにする（正常系）。"""
    from rule_inject.server.dev_docs import fetch_used_tags

    # 準備
    body = {
        "total_count": 3,
        "groups": [{"value": "Python", "count": 2}, {"value": "mcp", "count": 1}],
    }
    open_session, calls = fake_open_session(json.dumps(body))
    # 実行
    result = asyncio.run(
        fetch_used_tags(DEV_DOCS_URL, PROJECT_DIR, timeout=query_limit, open_session=open_session)
    )
    # 検証
    assert result.tags == ("Python", "mcp")
    assert result.reason is None
    assert calls == [
        {"url": DEV_DOCS_URL},
        {
            "name": "search_docs",
            "arguments": {"source": "*", "group_by": "tags", "format": "json", "cwd": PROJECT_DIR},
        },
    ]


def test_fetch_used_tags_when_no_tag_group(
    fake_open_session: Callable[..., tuple[OpenSession, list[dict[str, object]]]],
    query_limit: TimeLimit,
) -> None:
    """タグを持たない文書のグループは使用中のタグに含めない（正常系）。"""
    from rule_inject.server.dev_docs import fetch_used_tags

    # 準備
    body = {
        "total_count": 3,
        "groups": [{"value": "python", "count": 2}, {"value": "（なし）", "count": 1}],
    }
    open_session, _ = fake_open_session(json.dumps(body))
    # 実行
    result = asyncio.run(
        fetch_used_tags(DEV_DOCS_URL, PROJECT_DIR, timeout=query_limit, open_session=open_session)
    )
    # 検証
    assert result.tags == ("python",)
    assert result.reason is None


def test_fetch_used_tags_when_no_documents(
    fake_open_session: Callable[..., tuple[OpenSession, list[dict[str, object]]]],
    query_limit: TimeLimit,
) -> None:
    """読める文書が 0 件なら飛ばす理由を返却する（正常系）。"""
    from rule_inject.server.dev_docs import fetch_used_tags

    # 準備
    open_session, _ = fake_open_session(json.dumps({"total_count": 0, "returned": 0}))
    # 実行
    result = asyncio.run(
        fetch_used_tags(DEV_DOCS_URL, PROJECT_DIR, timeout=query_limit, open_session=open_session)
    )
    # 検証
    assert result.tags == ()
    assert result.reason is not None
    assert DEV_DOCS_URL in result.reason
    assert "0 件" in result.reason


def test_fetch_used_tags_when_tool_error(
    fake_open_session: Callable[..., tuple[OpenSession, list[dict[str, object]]]],
    query_limit: TimeLimit,
) -> None:
    """ツールのエラーを飛ばす理由にする（正常系）。"""
    from rule_inject.server.dev_docs import fetch_used_tags

    # 準備
    open_session, _ = fake_open_session("bad argument", is_error=True)
    # 実行
    result = asyncio.run(
        fetch_used_tags(DEV_DOCS_URL, PROJECT_DIR, timeout=query_limit, open_session=open_session)
    )
    # 検証
    assert result.tags == ()
    assert result.reason is not None
    assert DEV_DOCS_URL in result.reason
    assert "bad argument" in result.reason


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("not json", id="not_json"),
        pytest.param(json.dumps({"groups": []}), id="no_total_count"),
    ],
)
def test_fetch_used_tags_when_unreadable(
    fake_open_session: Callable[..., tuple[OpenSession, list[dict[str, object]]]],
    text: str,
    query_limit: TimeLimit,
) -> None:
    """読めない応答を飛ばす理由にする（正常系）。"""
    from rule_inject.server.dev_docs import fetch_used_tags

    # 準備
    open_session, _ = fake_open_session(text)
    # 実行
    result = asyncio.run(
        fetch_used_tags(DEV_DOCS_URL, PROJECT_DIR, timeout=query_limit, open_session=open_session)
    )
    # 検証
    assert result.tags == ()
    assert result.reason is not None
    assert DEV_DOCS_URL in result.reason
    assert "読めない" in result.reason


def test_fetch_used_tags_when_timeout(
    fake_open_session: Callable[..., tuple[OpenSession, list[dict[str, object]]]],
    make_limit: Callable[..., TimeLimit],
) -> None:
    """待ち時間の上限を超えたら飛ばす理由を返却する（正常系）。"""
    from rule_inject.server.dev_docs import fetch_used_tags

    # 準備
    open_session, _ = fake_open_session(json.dumps({"total_count": 1, "groups": []}), delay=1)
    # 実行
    result = asyncio.run(
        fetch_used_tags(
            DEV_DOCS_URL,
            PROJECT_DIR,
            timeout=make_limit(0.01, "project_index_query_seconds"),
            open_session=open_session,
        )
    )
    # 検証
    assert result.tags == ()
    assert result.reason is not None
    assert DEV_DOCS_URL in result.reason
    assert "0.01 秒" in result.reason
    assert "global.timeouts.project_index_query_seconds" in result.reason


def test_fetch_used_tags_when_unreachable(query_limit: TimeLimit) -> None:
    """接続できないときは飛ばす理由を返却する（正常系）。"""
    from rule_inject.server.dev_docs import fetch_used_tags

    # 準備: 接続先のポートは、SO_REUSEADDR を付けずに bind して listen しないまま握る
    # （接続は拒否され、呼び終わるまで他のプロセスはそのポートで待ち受けられない）
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as held:
        held.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{cast('tuple[str, int]', held.getsockname())[1]}/mcp"
        # 実行
        result = asyncio.run(fetch_used_tags(url, PROJECT_DIR, timeout=query_limit))
    # 検証
    assert result.tags == ()
    assert result.reason is not None
    assert url in result.reason
    assert "接続できな" in result.reason
