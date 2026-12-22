"""ルール案内のフックの実行時間を、破棄の記録が無い条件と 10,000 行の条件で交互に 1,000 回ずつ測る。"""

from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
RUNS = 1000
# 索引の件数・操作に該当するルールの件数・破棄の記録の行数
ENTRIES = 231
MATCHED = 20
DISCARDED_LINES = 10_000
SESSION_ID = "measure"


def percentile(values: list[float], rate: float) -> float:
    """昇順に並べた値の、rate の順位の値を返却する。"""
    return sorted(values)[math.ceil(len(values) * rate) - 1]


def prepare(folder: Path) -> tuple[dict[str, str], str, Path, str]:
    """ルール・索引・設定ファイル・入力を作り、環境変数・入力・破棄の記録の場所と中身を返却する。"""
    rules = folder / "rules"
    rules.mkdir()
    lines = ["rules:"]
    rows: list[str] = []
    for number in range(ENTRIES):
        rule = rules / f"rule-{number:03}.md"
        body = f"# {number}\n" + "本文\n" * 500
        _ = rule.write_text(body, encoding="utf-8")
        digest = hashlib.sha256(body.encode()).hexdigest()
        rows.append(f"{rule}\tsha256:{digest}\n")
        suffix = "py" if number < MATCHED else f"x{number}"
        lines += [
            f"  - rule: {rule}",
            "    paths:",
            f'      - "**/src/**/*.{suffix}"',
            f'      - "**/lib-{number}/**/*.{suffix}"',
            "    on: [write]",
        ]
    index = folder / "index.yaml"
    _ = index.write_text("\n".join(lines) + "\n", encoding="utf-8")
    state = folder / "state"
    state.mkdir()
    settings = folder / "settings.yaml"
    _ = settings.write_text(
        f"global:\n  indexes:\n    - {index}\n  state_dir: {state}\n  log_dir: {folder / 'logs'}\n",
        encoding="utf-8",
    )
    env = {**os.environ, "RULE_INJECT_CONFIG": str(settings)}
    _ = env.pop("RULE_INJECT_STATE_DIR", None)
    payload = {
        "session_id": SESSION_ID,
        "cwd": str(folder),
        "hook_event_name": "PreToolUse",
        "tool_name": "Write",
        "tool_input": {"file_path": str(folder / "src" / "app" / "main.py"), "content": ""},
    }
    # 該当するルールは 1 行だけにして、止める経路で全行を数えさせる
    others = rows[MATCHED:]
    repeated = [others[number % len(others)] for number in range(DISCARDED_LINES - MATCHED)]
    text = "".join([*rows[:MATCHED], *repeated])
    return env, json.dumps(payload), state / f"{SESSION_ID}.discarded.txt", text


def run_once(env: dict[str, str], payload: str) -> float:
    """フックを 1 回実行し、止める案内が返ったことを確認して、かかった時間（ミリ秒）を返却する。"""
    start = time.perf_counter()
    done = subprocess.run(
        ["python3", str(ROOT / "hooks" / "run.py"), "rule_guide"],
        input=payload,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    elapsed = (time.perf_counter() - start) * 1000
    if '"permissionDecision": "deny"' not in done.stdout:
        sys.exit(f"止める案内が返っていません: {done.stdout[:300]}{done.stderr[:300]}")
    return elapsed


def main() -> None:
    """2 つの条件を交互に測り、分位点を出す。"""
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else RUNS
    results: dict[str, list[float]] = {"破棄の記録なし": [], "破棄の記録 10,000 行": []}
    with tempfile.TemporaryDirectory() as name:
        env, payload, discarded, text = prepare(Path(name))
        for _ in range(runs):
            discarded.unlink(missing_ok=True)
            results["破棄の記録なし"].append(run_once(env, payload))
            _ = discarded.write_text(text, encoding="utf-8")
            results["破棄の記録 10,000 行"].append(run_once(env, payload))
    print(f"索引 {ENTRIES} 件・該当 {MATCHED} 件・各 {runs} 回・load average {os.getloadavg()}")
    for title, values in results.items():
        points = " / ".join(
            f"{label} {percentile(values, rate):.0f} ms"
            for label, rate in (("p50", 0.5), ("p99", 0.99), ("p99.9", 0.999), ("最大", 1.0))
        )
        print(f"{title}: {points}")


if __name__ == "__main__":
    main()
