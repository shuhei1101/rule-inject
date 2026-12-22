"""索引の読み込みと、パス・ツール名・コマンド・既読にする呼び出しの照合。"""

from rule_inject.features.index.service import (
    entry_matches_path,
    entry_rev,
    entry_revs,
    exempt_rule_reads,
    load_indexes,
    match_arg_pattern,
    match_bash,
    match_command,
    match_path,
    match_read_by,
    match_read_tool,
    match_tool,
    merge_matched,
    read_index,
    read_index_text,
    rule_locations,
)

__all__ = [
    "entry_matches_path",
    "entry_rev",
    "entry_revs",
    "exempt_rule_reads",
    "load_indexes",
    "match_arg_pattern",
    "match_bash",
    "match_command",
    "match_path",
    "match_read_by",
    "match_read_tool",
    "match_tool",
    "merge_matched",
    "read_index",
    "read_index_text",
    "rule_locations",
]
