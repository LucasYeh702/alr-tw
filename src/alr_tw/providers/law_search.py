"""Optional contextual law discovery without bypassing existing search policies."""
from __future__ import annotations

from typing import Any

from alr_tw.contracts.providers import ProviderResult


def _method_owner_rank(provider: object, name: str) -> int:
    """An instance override is more specific than any class implementation."""
    instance_members = getattr(provider, "__dict__", {})
    if name in instance_members:
        return 0
    classes = type(provider).__mro__
    for rank, cls in enumerate(classes, 1):
        if name in vars(cls):
            return rank
    return len(classes) + 1  # Dynamically provided methods have no known owner.


async def search_law_with_context(
    provider: Any, query: str, *, ranking_query: str, limit: int = 10,
) -> ProviderResult:
    """Prefer explicit context support, preserving a more-specific legacy override.

    Inheriting a newly added contextual method must not silently bypass a
    subclass or instance's existing ``search`` policy. A provider can opt in by
    implementing both methods at the same level, or a more-specific context
    method. This dispatch is only at the call boundary; ``super().search()``
    remains free to call its ordinary implementation without dispatch recursion.
    """
    contextual = getattr(provider, "search_with_context", None)
    if (callable(contextual)
            and _method_owner_rank(provider, "search_with_context") <= _method_owner_rank(provider, "search")):
        return await contextual(query, ranking_query=ranking_query, limit=limit)
    return await provider.search(query, limit=limit)
