"""Metis Compiler Deterministic ID Allocator.

Provides deterministic allocation of goal and timer IDs for AoE2: DE AI scripts.
AoE2: DE safe ranges:
- Goals: 1..512
- Timers: 1..50
"""

from __future__ import annotations

from dataclasses import dataclass


class AllocationError(Exception):
    """Base exception for ID allocation errors."""


class CollisionError(AllocationError):
    """Raised when a name has already been allocated."""

    def __init__(self, name: str, existing_id: int, kind: str) -> None:
        self.name = name
        self.existing_id = existing_id
        self.kind = kind
        super().__init__(
            f"{kind} ID collision: name '{name}' already allocated to ID {existing_id}"
        )


class OverflowError(AllocationError):
    """Raised when the ID range is exhausted."""

    def __init__(self, kind: str, max_id: int) -> None:
        self.kind = kind
        self.max_id = max_id
        super().__init__(f"{kind} ID overflow: exceeded maximum ID {max_id}")


@dataclass(frozen=True)

class Allocation:
    """Represents a single ID allocation."""

    name: str
    id: int
    kind: str


class IDAllocator:
    """Deterministic ID allocator for AoE2: DE AI scripts.

    Allocates unique integer IDs for named goals and timers within
    AoE2: DE safe ranges. Raises CollisionError on duplicate names
    and OverflowError when the range is exhausted.
    """

    GOAL_MIN = 1
    GOAL_MAX = 512
    TIMER_MIN = 1
    TIMER_MAX = 50

    def __init__(self) -> None:
        self._goals: dict[str, int] = {}
        self._timers: dict[str, int] = {}
        self._next_goal_id = self.GOAL_MIN
        self._next_timer_id = self.TIMER_MIN

    def goal(self, name: str) -> int:
        """Allocate a goal ID for the given name.

        Args:
            name: The unique name for this goal.

        Returns:
            The allocated integer ID (1..512).

        Raises:
            CollisionError: If the name has already been allocated.
            OverflowError: If the goal ID range (1..512) is exhausted.
        """
        if name in self._goals:
            raise CollisionError(name, self._goals[name], "Goal")

        if self._next_goal_id > self.GOAL_MAX:
            raise OverflowError("Goal", self.GOAL_MAX)

        self._goals[name] = self._next_goal_id
        self._next_goal_id += 1
        return self._goals[name]

    def timer(self, name: str) -> int:
        """Allocate a timer ID for the given name.

        Args:
            name: The unique name for this timer.

        Returns:
            The allocated integer ID (1..50).

        Raises:
            CollisionError: If the name has already been allocated.
            OverflowError: If the timer ID range (1..50) is exhausted.
        """
        if name in self._timers:
            raise CollisionError(name, self._timers[name], "Timer")

        if self._next_timer_id > self.TIMER_MAX:
            raise OverflowError("Timer", self.TIMER_MAX)

        self._timers[name] = self._next_timer_id
        self._next_timer_id += 1
        return self._timers[name]

    def get_goal_id(self, name: str) -> int:
        """Retrieve an already-allocated goal ID.

        Args:
            name: The name of the goal.

        Returns:
            The allocated integer ID.

        Raises:
            KeyError: If the name has not been allocated.
        """
        return self._goals[name]

    def get_timer_id(self, name: str) -> int:
        """Retrieve an already-allocated timer ID.

        Args:
            name: The name of the timer.

        Returns:
            The allocated integer ID.

        Raises:
            KeyError: If the name has not been allocated.
        """
        return self._timers[name]

    def allocations(self) -> list[Allocation]:
        """Return all allocations made by this allocator.

        Returns:
            A list of Allocation objects for all goals and timers.
        """
        result = [
            Allocation(name=name, id=id, kind="goal")
            for name, id in self._goals.items()
        ]
        result.extend(
            Allocation(name=name, id=id, kind="timer")
            for name, id in self._timers.items()
        )
        return result

    def reset(self) -> None:
        """Reset the allocator to its initial state."""
        self._goals.clear()
        self._timers.clear()
        self._next_goal_id = self.GOAL_MIN
        self._next_timer_id = self.TIMER_MIN
