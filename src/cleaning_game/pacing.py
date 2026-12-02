"""The paced countdown, as plain Python. ``static/game.js`` implements the same rules.

Every timed page targets ~4:00, drawn from one shared budget of ``timed_pages x 4:00``.
Leaving a page subtracts ``max(spent, allotment)`` from the budget, so an overrun shrinks
later pages while finishing early does not roll time forward. The next page's clock is
``min(4:00, budget / timed pages left)``. The budget itself is never shown to the client.
Page 0 (the 10-contact test page) is untimed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from .models import PAGE_SECONDS


@dataclass
class PageBudget:
    """Shared time budget across the timed pages (pages 1..N-1)."""

    total_pages: int
    page_seconds: int = PAGE_SECONDS
    budget: float = 0.0
    history: List[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.budget = float(max(0, self.timed_pages) * self.page_seconds)

    @property
    def timed_pages(self) -> int:
        """Pages that carry a clock (all but the test page)."""
        return max(0, self.total_pages - 1)

    def allotment(self, page: int) -> float:
        """Seconds shown on ``page``'s clock. Page 0 is untimed (returns 0)."""
        if page <= 0:
            return 0.0
        left = max(1, self.total_pages - page)
        return min(float(self.page_seconds), self.budget / left)

    def leave(self, page: int, spent_seconds: float) -> float:
        """Record leaving ``page`` after ``spent_seconds`` (pauses excluded). Returns budget."""
        if page <= 0:
            return self.budget
        self.history.append(spent_seconds)
        self.budget = max(0.0, self.budget - max(spent_seconds, self.allotment(page)))
        return self.budget


def format_clock(seconds: float) -> str:
    """'3:59', or '-0:18' once the page runs over (the clock keeps counting, nothing forced)."""
    sign = "-" if seconds < 0 else ""
    s = int(abs(seconds))
    return f"{sign}{s // 60}:{s % 60:02d}"
