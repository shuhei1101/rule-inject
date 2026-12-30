"""反映作業『MCP サーバーの再起動』の共通の処理（MCP の呼び出し・git・稼働中のプロセスの判定）。"""

from __future__ import annotations

import http.client
import json
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import cast

CLONE = Path("/home/shuhei2441/repo/rule-inject/.claude/worktrees/develop")
SERVICE = "rule-inject.service"
MCP_URL = "http://127.0.0.1:8783/mcp"
UV = "/home/shuhei2441/.local/bin/uv"
BRANCH = "develop"
# この作業のための ref（`FETCH_HEAD` を参照しない）
REFLECTION_REF = "refs/reflection/rule-inject-server-restart-300"
# サーバーのユニットが環境変数 `RULE_INJECT_CONFIG` で指す設定ファイル（起動したセッションの値は使用しない）
SERVER_CONFIG = "/home/shuhei2441/.config/rule-inject/settings.yaml"
# サーバーは description を起動時に 1 回読む。この文字列があれば、作業 PR #300 を取り込んだ後に起動したプロセス
MARKER_TOOL = "list_rules"
MARKER = "プロジェクトを除外するエントリ"
MARKER_FILE = "content/prompts/mcp/rule-inject/tools/list-rules.yaml"
# 更新と切り戻しの待ちの合計の上限（秒）。依存の同期の上限（300 秒。`global.timeouts.dependency_sync_seconds` の既定値）に、
# ほかの工程の実測の最大の合計（fetch 2.0・移し替えの確認 5.7・処理中の呼び出しの終了 35・起動 3.8 の 46.5 秒）の 2 倍を加え、
# 切り上げた値。fetch と起動は 2026-12-30 に、起動は CPU の全コアに負荷をかけた条件を含めて測った。
# 処理中の呼び出しは、最も長い `check_indexes` の上限を使用した。コマンドの待ちの上限 600 秒に収まる
TOTAL_TIMEOUT = 420
# 起動した後の確認の待ちの合計の上限（秒）。起動の実測の最大（3.8 秒）の 10 倍に、参照の要求 1 回の上限を加えて切り上げた値
CHECK_TIMEOUT = 60
# origin と通信する git の 1 回の上限（秒）。`global.timeouts.git_seconds` の既定値と同じ
GIT_TIMEOUT = 60
# 参照だけの要求とローカルのコマンドの 1 回の上限（秒）。起動の実測の最大（3.8 秒）の約 5 倍
READ_TIMEOUT = 20
READ_ATTEMPTS = 3
RETRY_INTERVAL = 1.0
# 再起動の後の応答を確認する間隔（秒）
POLL_INTERVAL = 2.0


class StepFailedError(Exception):
    """手順の失敗（実行したコマンドか要求と、返った内容を持つ）。"""


class Deadline:
    """スクリプト全体の残り時間。"""

    def __init__(self, total: float = TOTAL_TIMEOUT) -> None:
        """今から `total` 秒後を期限にする。"""
        self._total = total
        self._end = time.monotonic() + total

    def remaining(self) -> float:
        """残りの秒数を返却する。過ぎていれば StepFailedError。"""
        left = self._end - time.monotonic()
        if left <= 0:
            msg = f"待ちの合計の上限 {self._total:g} 秒を過ぎました"
            raise StepFailedError(msg)
        return left


def run(
    args: list[str],
    deadline: Deadline,
    *,
    limit: float | None = READ_TIMEOUT,
    env: dict[str, str] | None = None,
) -> str:
    """コマンドをクローンで実行して標準出力を返却する。0 以外の終了コードは StepFailedError。"""
    left = deadline.remaining()
    timeout = left if limit is None else min(left, limit)
    command = " ".join(args)
    try:
        done = subprocess.run(
            args, cwd=CLONE, env=env, capture_output=True, text=True, timeout=timeout, check=False
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        msg = f"{command}\n{exc}"
        raise StepFailedError(msg) from exc
    if done.returncode != 0:
        msg = f"{command}\n終了コード {done.returncode}\n{done.stderr.strip()}"
        raise StepFailedError(msg)
    return done.stdout.strip()


def run_network(args: list[str], deadline: Deadline) -> str:
    """origin と通信する冪等な git を、間隔を倍に延ばしながら `READ_ATTEMPTS` 回まで試す。"""
    interval = RETRY_INTERVAL
    for _ in range(1, READ_ATTEMPTS):
        try:
            return run(args, deadline, limit=GIT_TIMEOUT)
        except StepFailedError:
            time.sleep(interval)
            interval *= 2
    return run(args, deadline, limit=GIT_TIMEOUT)


def _post(
    body: dict[str, object], session: str | None, timeout: float
) -> tuple[str | None, dict[str, object]]:
    """JSON-RPC の要求を 1 回送信し、セッションの ID と応答の本体（無ければ空）を返却する。"""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session is not None:
        headers["Mcp-Session-Id"] = session
    request = urllib.request.Request(MCP_URL, json.dumps(body).encode(), headers)
    # `urlopen` は http の URL で HTTPResponse を返却する（型の定義は Any）
    with cast(
        "http.client.HTTPResponse", urllib.request.urlopen(request, timeout=timeout)
    ) as response:
        text = response.read().decode()
        session_id = response.getheader("mcp-session-id")
    # 応答は SSE の `data:` の行か、JSON の 1 行で返る
    for line in text.splitlines():
        payload = line.removeprefix("data:").strip()
        if payload.startswith("{"):
            return session_id, cast("dict[str, object]", json.loads(payload))
    return session_id, {}


def request(method: str, params: dict[str, object], timeout: float) -> dict[str, object]:
    """MCP のセッションを開いて要求を 1 回送信し、要求の `result` を返却する。"""
    initialize: dict[str, object] = {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "rule-inject-reflection", "version": "1"},
    }
    limit = min(timeout, READ_TIMEOUT)
    try:
        session, opened = _post(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": initialize}, None, limit
        )
        _ = _post({"jsonrpc": "2.0", "method": "notifications/initialized"}, session, limit)
        _, answer = _post(
            {"jsonrpc": "2.0", "id": 2, "method": method, "params": params}, session, timeout
        )
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as exc:
        msg = f"{MCP_URL} {method}: {exc!r}"
        raise StepFailedError(msg) from exc
    for name, body in (("initialize", opened), (method, answer)):
        if "result" not in body:
            msg = f"{MCP_URL} {name}: {json.dumps(body, ensure_ascii=False)[:500]}"
            raise StepFailedError(msg)
    return cast("dict[str, object]", answer["result"])


def read(method: str, params: dict[str, object], deadline: Deadline) -> dict[str, object]:
    """参照だけの要求を、間隔を倍に延ばしながら `READ_ATTEMPTS` 回まで試す。"""
    interval = RETRY_INTERVAL
    for _ in range(1, READ_ATTEMPTS):
        try:
            return request(method, params, min(deadline.remaining(), READ_TIMEOUT))
        except StepFailedError:
            time.sleep(interval)
            interval *= 2
    return request(method, params, min(deadline.remaining(), READ_TIMEOUT))


def call_tool(name: str, arguments: dict[str, object], timeout: float) -> dict[str, object]:
    """ツールを 1 回呼び、`structuredContent` を返却する。`isError` は StepFailedError。"""
    result = request("tools/call", {"name": name, "arguments": arguments}, timeout)
    if result.get("isError"):
        msg = f"{name}: {json.dumps(result.get('content'), ensure_ascii=False)[:500]}"
        raise StepFailedError(msg)
    return cast("dict[str, object]", result["structuredContent"])


def is_updated(timeout: float) -> bool:
    """対象のツールの description に、作業 PR の文字列があるか。"""
    tools = cast("list[dict[str, object]]", request("tools/list", {}, timeout)["tools"])
    return any(
        tool["name"] == MARKER_TOOL and MARKER in str(tool.get("description", "")) for tool in tools
    )


def is_stopped(deadline: Deadline) -> bool:
    """サーバーのユニットが停止しているか（起動の途中は稼働中として扱う）。"""
    state = run(
        ["systemctl", "--user", "show", SERVICE, "--property=ActiveState", "--value"], deadline
    )
    return state in {"inactive", "failed"}


def wait_updated(deadline: Deadline) -> bool:
    """応答するまで待ち、稼働中のプロセスが作業 PR を取り込んだ後に起動したものかを返却する。"""
    while True:
        try:
            return is_updated(min(deadline.remaining(), READ_TIMEOUT))
        except StepFailedError as exc:
            # 待つ間に停止した場合と、上限を過ぎた場合は、最後の失敗を添えて止める
            if is_stopped(deadline):
                msg = f"{SERVICE} が起動の途中で停止しました\n{exc}"
                raise StepFailedError(msg) from exc
        time.sleep(POLL_INTERVAL)


def fetch_change(deadline: Deadline) -> str:
    """上流の develop を取得し、description に作業 PR の文字列を初めて追加した commit を返却する。"""
    _ = run_network(["git", "fetch", "origin", f"+refs/heads/{BRANCH}:{REFLECTION_REF}"], deadline)
    log = ["git", "log", "--first-parent", "-m", "--reverse", "--format=%H", f"-S{MARKER}"]
    changes = run([*log, REFLECTION_REF, "--", MARKER_FILE], deadline).splitlines()
    if not changes:
        msg = f"origin/{BRANCH} の {MARKER_FILE} に作業 PR #300 の変更がありません"
        raise StepFailedError(msg)
    return changes[0]


def wait_until(*, updated: bool, deadline: Deadline) -> None:
    """応答するプロセスの description が期待の状態になるまで、期限まで確認を繰り返す。"""
    last = "description が期待の状態になりません"
    while True:
        try:
            left = deadline.remaining()
        except StepFailedError as exc:
            msg = f"{exc}\n最後の結果: {last}"
            raise StepFailedError(msg) from exc
        try:
            if is_updated(min(left, READ_TIMEOUT)) is updated:
                return
        except StepFailedError as exc:
            # 再起動の間は接続できない
            last = str(exc)
        time.sleep(POLL_INTERVAL)


def check_clone(deadline: Deadline) -> None:
    """クローンが develop を踏み、追跡しているファイルに commit していない変更が無いことを確認する。"""
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], deadline)
    dirty = run(["git", "status", "--porcelain", "--untracked-files=no"], deadline)
    if branch != BRANCH or dirty:
        msg = f"{CLONE} が {BRANCH} でないか、commit していない変更があります: {branch}\n{dirty}"
        raise StepFailedError(msg)
