"""Claude Code が呼ぶフックの入口。run.py の引数の名前から、処理と通知方を取得する。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from rule_inject.hooks._runner import HookHandler, HookOutput, UnexpectedNotifier, run_hook
from rule_inject.hooks.discard_read import discard_read
from rule_inject.hooks.fill_config import fill_config
from rule_inject.hooks.record_read import record_read
from rule_inject.hooks.rule_guide import guide_rules
from rule_inject.hooks.search_guide import search_guide
from rule_inject.hooks.start_server import start_server
from rule_inject.hooks.sweep_read import sweep_read
from rule_inject.hooks.work_rules import work_rules
from rule_inject.shared.logger import Component
from rule_inject.shared.prompts import load_hook_prompt

__all__ = ["HOOKS", "HOOK_SPECS", "HookSpec", "find_hook", "run_hook"]


def _notice_of(event: Literal["PreToolUse", "PostToolUse"], prompt: str) -> UnexpectedNotifier:
    """想定外の例外を、プロンプト `prompt` の文面の additionalContext で通知する関数を作る。"""

    def _notify(message: str, log_path: Path) -> HookOutput:
        """何が動かなかったかと、ログの場所を通知する。"""
        text = load_hook_prompt(prompt, {"message": message, "log_path": log_path})
        if event == "PreToolUse":
            return {
                "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}
            }
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}

    return _notify


def _silent(message: str, log_path: Path) -> None:
    """想定外の例外を何も出力せずに終える。"""
    return


@dataclass(frozen=True, slots=True, kw_only=True)
class HookSpec:
    """フック 1 つの出した元・処理・想定外の例外の通知方法。"""

    # ログの `component` の値。値が run.py の引数の名前になる
    component: Component
    handle: HookHandler
    on_unexpected: UnexpectedNotifier


# フックを追加・削除するときに触る唯一の登録
HOOK_SPECS: tuple[HookSpec, ...] = (
    HookSpec(
        component=Component.RULE_GUIDE,
        handle=guide_rules,
        on_unexpected=_notice_of("PreToolUse", "unexpected-rule-guide"),
    ),
    HookSpec(
        component=Component.RECORD_READ,
        handle=record_read,
        on_unexpected=_notice_of("PostToolUse", "unexpected-record-read"),
    ),
    HookSpec(
        component=Component.SEARCH_GUIDE,
        handle=search_guide,
        on_unexpected=_notice_of("PostToolUse", "unexpected-search-guide"),
    ),
    HookSpec(component=Component.DISCARD_READ, handle=discard_read, on_unexpected=_silent),
    HookSpec(component=Component.WORK_RULES, handle=work_rules, on_unexpected=_silent),
    HookSpec(component=Component.SWEEP_READ, handle=sweep_read, on_unexpected=_silent),
    HookSpec(component=Component.START_SERVER, handle=start_server, on_unexpected=_silent),
    HookSpec(component=Component.FILL_CONFIG, handle=fill_config, on_unexpected=_silent),
)
# run.py の引数の名前（`Component` の値）→ 登録
HOOKS: dict[str, HookSpec] = {spec.component.value: spec for spec in HOOK_SPECS}


def find_hook(name: str) -> HookSpec | None:
    """run.py の引数の名前からフックの登録を返却する。登録の無い名前は None。"""
    return HOOKS.get(name)
