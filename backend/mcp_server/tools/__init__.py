from __future__ import annotations

from typing import Any, TypeVar

from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations


T = TypeVar("T")

READ_ONLY_TOOL_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)

WRITE_TOOL_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=False,
    openWorldHint=False,
)

REORDER_TOOL_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)

DELETE_TOOL_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=True,
    idempotentHint=False,
    openWorldHint=False,
)


def paginate_items(
    items: list[T],
    *,
    limit: int = 50,
    offset: int = 0,
    max_limit: int = 100,
) -> dict[str, Any]:
    """Slice a collection cleanly with deterministic pagination bounds."""
    if offset < 0:
        raise ToolError("Pagination offset must be >= 0.")
    if limit < 1 or limit > max_limit:
        raise ToolError(f"Pagination limit must be between 1 and {max_limit}.")
    total = len(items)
    sliced = items[offset : offset + limit]
    return {
        "items": sliced,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": (offset + len(sliced)) < total,
    }
