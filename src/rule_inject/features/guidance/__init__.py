"""フックが返却する案内文の組み立て。"""

from rule_inject.features.guidance.service import (
    BLOCKING_HEADER,
    DISCARDED_READ_FAILURE,
    GUIDANCE_LIMIT,
    GUIDED_READ_FAILURE,
    GUIDED_WRITE_FAILURE,
    INDEX_FAILURE,
    NON_BLOCKING_HEADER,
    READ_NOTE,
    READ_TOOL_NOTE,
    RECORD_READ_FAILURE,
    SEARCH_HEADER,
    SERVER_START_NOTICE,
    build_failure_notice,
    build_guidance,
    build_search_guidance,
    build_server_start_notice,
)
from rule_inject.features.guidance.types import Guidance, GuidedReadTool, GuidedRule

__all__ = [
    "BLOCKING_HEADER",
    "DISCARDED_READ_FAILURE",
    "GUIDANCE_LIMIT",
    "GUIDED_READ_FAILURE",
    "GUIDED_WRITE_FAILURE",
    "INDEX_FAILURE",
    "NON_BLOCKING_HEADER",
    "READ_NOTE",
    "READ_TOOL_NOTE",
    "RECORD_READ_FAILURE",
    "SEARCH_HEADER",
    "SERVER_START_NOTICE",
    "Guidance",
    "GuidedReadTool",
    "GuidedRule",
    "build_failure_notice",
    "build_guidance",
    "build_search_guidance",
    "build_server_start_notice",
]
