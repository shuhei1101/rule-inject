"""project-index への使用中のタグの問い合わせを 1 回ずつ順に実行し、所要時間を JSON Lines で出力する。

Usage:
PYTHONPATH=src python measure_query.py {回数} {出力ファイル} {cwd に指定するフォルダ}...
"""

import asyncio
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from rule_inject.server.dev_docs import fetch_used_tags
from rule_inject.shared.timeouts import TimeLimit

URL = "http://127.0.0.1:8786/mcp"
# 測定の打ち切り（秒）。遅い応答も記録できるように、現在の上限より長くする
LIMIT = TimeLimit(key="global.timeouts.project_index_query_seconds", seconds=600)


def main() -> None:
    """指定した回数だけ、フォルダを順に替えて測定する。"""
    count, output, folders = int(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
    with output.open("a", encoding="utf-8") as file:
        for index in range(count):
            folder = folders[index % len(folders)]
            started = time.monotonic()
            result = asyncio.run(fetch_used_tags(URL, folder, timeout=LIMIT))
            row = {
                "index": index,
                "time": datetime.now(UTC).isoformat(),
                "cwd": folder,
                "seconds": round(time.monotonic() - started, 3),
                "tags": len(result.tags or ()),
                "reason": result.reason,
            }
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
            file.flush()


if __name__ == "__main__":
    main()
