"""Core domain logic for {{PROJECT_NAME}}."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SummaryResult:
    """Deterministic summary produced from integer measurements."""

    project: str
    status: str
    count: int
    total: int


def summarize_values(values: list[int], *, project: str = "{{PROJECT_NAME}}") -> SummaryResult:
    """Compute a deterministic summary for a non-empty list of non-negative integers."""
    if not values:
        raise ValueError("values must not be empty")
    if any(item < 0 for item in values):
        raise ValueError("values must be non-negative")
    total = sum(values)
    return SummaryResult(
        project=project,
        status="ok",
        count=len(values),
        total=total,
    )
