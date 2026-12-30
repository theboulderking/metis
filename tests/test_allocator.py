"""Unit tests for the Metis Compiler ID Allocator."""

import pytest

from compiler.allocator import (
    Allocation,
    CollisionError,
    IDAllocator,
    OverflowError,
)


class TestIDAllocatorGoal:
    """Tests for goal ID allocation."""

    def test_goal_allocation_starts_at_one(self) -> None:
        """Goal IDs should start at 1 (AoE2: DE safe range)."""
        allocator = IDAllocator()
        assert allocator.goal("first") == 1

    def test_goal_allocation_increments(self) -> None:
        """Goal IDs should increment sequentially."""
        allocator = IDAllocator()
        assert allocator.goal("a") == 1
        assert allocator.goal("b") == 2
        assert allocator.goal("c") == 3

    def test_goal_allocation_deterministic(self) -> None:
        """Same sequence of names should produce same IDs."""
        allocator1 = IDAllocator()
        allocator2 = IDAllocator()

        ids1 = [allocator1.goal(f"goal_{i}") for i in range(5)]
        ids2 = [allocator2.goal(f"goal_{i}") for i in range(5)]

        assert ids1 == ids2

    def test_goal_collision_raises_error(self) -> None:
        """Allocating same name twice should raise CollisionError."""
        allocator = IDAllocator()
        allocator.goal("test")

        with pytest.raises(CollisionError) as exc_info:
            allocator.goal("test")

        assert exc_info.value.name == "test"
        assert exc_info.value.existing_id == 1
        assert exc_info.value.kind == "Goal"

    def test_goal_overflow_raises_error(self) -> None:
        """Exceeding 512 goals should raise OverflowError."""
        allocator = IDAllocator()

        # Allocate 512 goals (the max)
        for i in range(512):
            allocator.goal(f"goal_{i}")

        # 513th should overflow
        with pytest.raises(OverflowError) as exc_info:
            allocator.goal("goal_512")

        assert exc_info.value.kind == "Goal"
        assert exc_info.value.max_id == 512

    def test_goal_get_id(self) -> None:
        """get_goal_id should return previously allocated ID."""
        allocator = IDAllocator()
        allocator.goal("test")
        assert allocator.get_goal_id("test") == 1

    def test_goal_get_id_not_allocated_raises_keyerror(self) -> None:
        """get_goal_id for unallocated name should raise KeyError."""
        allocator = IDAllocator()
        with pytest.raises(KeyError):
            allocator.get_goal_id("nonexistent")


class TestIDAllocatorTimer:
    """Tests for timer ID allocation."""

    def test_timer_allocation_starts_at_one(self) -> None:
        """Timer IDs should start at 1 (AoE2: DE safe range)."""
        allocator = IDAllocator()
        assert allocator.timer("first") == 1

    def test_timer_allocation_increments(self) -> None:
        """Timer IDs should increment sequentially."""
        allocator = IDAllocator()
        assert allocator.timer("a") == 1
        assert allocator.timer("b") == 2
        assert allocator.timer("c") == 3

    def test_timer_allocation_deterministic(self) -> None:
        """Same sequence of names should produce same IDs."""
        allocator1 = IDAllocator()
        allocator2 = IDAllocator()

        ids1 = [allocator1.timer(f"timer_{i}") for i in range(5)]
        ids2 = [allocator2.timer(f"timer_{i}") for i in range(5)]

        assert ids1 == ids2

    def test_timer_collision_raises_error(self) -> None:
        """Allocating same name twice should raise CollisionError."""
        allocator = IDAllocator()
        allocator.timer("test")

        with pytest.raises(CollisionError) as exc_info:
            allocator.timer("test")

        assert exc_info.value.name == "test"
        assert exc_info.value.existing_id == 1
        assert exc_info.value.kind == "Timer"

    def test_timer_overflow_raises_error(self) -> None:
        """Exceeding 50 timers should raise OverflowError."""
        allocator = IDAllocator()

        # Allocate 50 timers (the max)
        for i in range(50):
            allocator.timer(f"timer_{i}")

        # 51st should overflow
        with pytest.raises(OverflowError) as exc_info:
            allocator.timer("timer_50")

        assert exc_info.value.kind == "Timer"
        assert exc_info.value.max_id == 50

    def test_timer_get_id(self) -> None:
        """get_timer_id should return previously allocated ID."""
        allocator = IDAllocator()
        allocator.timer("test")
        assert allocator.get_timer_id("test") == 1

    def test_timer_get_id_not_allocated_raises_keyerror(self) -> None:
        """get_timer_id for unallocated name should raise KeyError."""
        allocator = IDAllocator()
        with pytest.raises(KeyError):
            allocator.get_timer_id("nonexistent")


class TestIDAllocatorMixed:
    """Tests for mixed goal and timer allocation."""

    def test_goal_and_timer_independent(self) -> None:
        """Goal and timer IDs should be allocated independently."""
        allocator = IDAllocator()
        assert allocator.goal("g1") == 1
        assert allocator.timer("t1") == 1
        assert allocator.goal("g2") == 2
        assert allocator.timer("t2") == 2

    def test_same_name_different_kinds_allowed(self) -> None:
        """Same name can be used for both goal and timer."""
        allocator = IDAllocator()
        assert allocator.goal("shared") == 1
        assert allocator.timer("shared") == 1

    def test_allocations_returns_all(self) -> None:
        """allocations() should return all goals and timers."""
        allocator = IDAllocator()
        allocator.goal("g1")
        allocator.timer("t1")
        allocator.goal("g2")

        allocs = allocator.allocations()
        assert len(allocs) == 3

        goal_allocs = [a for a in allocs if a.kind == "goal"]
        timer_allocs = [a for a in allocs if a.kind == "timer"]

        assert len(goal_allocs) == 2
        assert len(timer_allocs) == 1

    def test_reset_clears_allocations(self) -> None:
        """reset() should clear all allocations and counters."""
        allocator = IDAllocator()
        allocator.goal("g1")
        allocator.timer("t1")

        allocator.reset()

        assert allocator.goal("g1") == 1
        assert allocator.timer("t1") == 1


class TestAllocationDataclass:
    """Tests for the Allocation dataclass."""

    def test_allocation_frozen(self) -> None:
        """Allocation should be immutable (frozen)."""
        alloc = Allocation(name="test", id=1, kind="goal")

        with pytest.raises(AttributeError):
            alloc.name = "other"  # type: ignore[misc]

    def test_allocation_fields(self) -> None:
        """Allocation should store name, id, and kind."""
        alloc = Allocation(name="test", id=42, kind="timer")
        assert alloc.name == "test"
        assert alloc.id == 42
        assert alloc.kind == "timer"
