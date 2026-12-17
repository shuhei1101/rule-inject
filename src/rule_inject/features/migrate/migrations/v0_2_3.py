"""`global.server_port` を環境変数 `RULE_INJECT_PORT` へ移す手順。"""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping
from typing import cast

from rule_inject.shared.settings import DEFAULT_SERVER_PORT, PORT_ENV

DESCRIPTION: str = "global.server_port を削除し、env の RULE_INJECT_PORT へ移す"
GLOBAL_KEY = "global"
PORT_KEY = "server_port"
# `.mcp.json` の既定と同じポートは `env` へ移さない
DEFAULT_PORT_TEXT = str(DEFAULT_SERVER_PORT)


def applies(data: MutableMapping[str, object]) -> bool:
    """`global.server_port` を持つかを返却する。"""
    global_section = data.get(GLOBAL_KEY)
    return isinstance(global_section, Mapping) and PORT_KEY in global_section


def apply(data: MutableMapping[str, object]) -> dict[str, str]:
    """`global.server_port` を削除し、`env` へ移す値を返却する。`applies` が真のときだけ呼ぶ。"""
    global_section = cast("MutableMapping[str, object]", data[GLOBAL_KEY])
    port = str(global_section.pop(PORT_KEY))
    # 既定のポートは `env` が無くても同じ接続先になる
    if port == DEFAULT_PORT_TEXT:
        return {}
    return {PORT_ENV: port}
