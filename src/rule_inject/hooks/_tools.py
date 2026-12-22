"""フックが扱う Claude Code のツールごとの扱いと、ツールの入力・結果の型。"""

# Required・NotRequired を TypedDict が判別できるよう、注釈を文字列にしない
from dataclasses import dataclass
from typing import Literal, TypedDict

from rule_inject.features.index.types import BASH_TOOL_NAME, MCP_TOOL_PREFIX, Operation
from rule_inject.features.record import ReadMethod
from rule_inject.hooks._runner import HookPayloadBase
from rule_inject.shared.json_types import JsonValue

# ルール案内が操作の対象のパスを取り出す入力のキー
type TargetSource = Literal["file_path", "notebook_path", "grep_path", "command"]
# 検索結果の案内が結果の行を取り出す結果のキー
type ResultSource = Literal["search", "stdout"]


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolSpec:
    """ツール 1 つをフックがどう扱うか。"""

    # MCP のツールは `MCP_TOOL_PREFIX`
    name: str
    # ルール案内で照合する操作の種別。None のツールはルール案内で照合しない（Bash はパスの照合の種別。コマンドの照合は `command`）
    operation: Operation | None
    # ルール案内が操作の対象のパスを取り出す入力のキー。None はパスで照合しない
    target: TargetSource | None
    # 既読の記録で既読にする読み方。None のツールは既読にしない
    read_method: ReadMethod | None
    # 検索結果の案内で結果を取り出す方法。None のツールは案内しない
    result: ResultSource | None


class ToolHookPayload(HookPayloadBase):
    """PreToolUse・PostToolUse の入力に共通のキー。"""

    tool_name: str
    # 組み込みのツールは下の入力の型で受け、MCP のツールは引数のまま照合する
    tool_input: dict[str, JsonValue]


class PreToolUsePayload(ToolHookPayload):
    """PreToolUse のフックが標準入力で受ける JSON。"""

    hook_event_name: Literal["PreToolUse"]


class PostToolUsePayload(ToolHookPayload):
    """PostToolUse のフックが標準入力で受ける JSON。"""

    hook_event_name: Literal["PostToolUse"]
    # 組み込みのツールは下の結果の型で受け、MCP のツールは文字列・辞書・リストのまま扱う
    tool_response: JsonValue


class FilePathInput(TypedDict, total=False):
    """Read・Edit・Write の `tool_input`。"""

    file_path: str


class NotebookEditInput(TypedDict, total=False):
    """NotebookEdit の `tool_input`。"""

    notebook_path: str


class GrepInput(TypedDict, total=False):
    """Grep の `tool_input`。"""

    path: str


class BashInput(TypedDict, total=False):
    """Bash の `tool_input`。"""

    command: str


class ReadFileInfo(TypedDict, total=False):
    """Read の `tool_response.file`。値が bool でない整数かは `record_read` が確認する。"""

    startLine: int
    numLines: int
    totalLines: int


class ReadResponse(TypedDict, total=False):
    """Read の `tool_response`。"""

    file: ReadFileInfo


class SearchResponse(TypedDict, total=False):
    """Grep・Glob の `tool_response`。"""

    # Grep の `mode: content` では空
    filenames: list[str]
    content: str


class BashResponse(TypedDict, total=False):
    """Bash の `tool_response`。"""

    stdout: str


# フックが扱う組み込みのツール
TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="Read",
        operation="read",
        target="file_path",
        read_method=ReadMethod.READ,
        result=None,
    ),
    ToolSpec(name="Grep", operation="read", target="grep_path", read_method=None, result="search"),
    ToolSpec(name="Glob", operation=None, target=None, read_method=None, result="search"),
    ToolSpec(name="Edit", operation="write", target="file_path", read_method=None, result=None),
    ToolSpec(name="Write", operation="write", target="file_path", read_method=None, result=None),
    ToolSpec(
        name="NotebookEdit",
        operation="write",
        target="notebook_path",
        read_method=None,
        result=None,
    ),
    ToolSpec(
        name=BASH_TOOL_NAME,
        operation="read",
        target="command",
        read_method=ReadMethod.BASH,
        result="stdout",
    ),
)
# `MCP_TOOL_PREFIX` で始まる全てのツールの扱い
MCP_TOOL = ToolSpec(
    name=MCP_TOOL_PREFIX, operation="mcp", target=None, read_method=ReadMethod.MCP, result=None
)


def find_tool(tool_name: str) -> ToolSpec | None:
    """ツール名からフックの扱いを返却する。フックが扱わないツールは None。"""
    if tool_name.startswith(MCP_TOOL_PREFIX):
        return MCP_TOOL
    return next((spec for spec in TOOLS if spec.name == tool_name), None)
