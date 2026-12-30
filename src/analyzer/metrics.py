"""Metis Replay Analyzer - Coaching Metrics Engine.

Pure metric extractors over MatchTimeline for a target player.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Age(Enum):
    """Age of Empires II ages."""

    DARK = "dark_age"
    FEUDAL = "feudal_age"
    CASTLE = "castle_age"
    IMPERIAL = "imperial_age"


class EventType(Enum):
    """Types of events in a match timeline."""

    AGE_RESEARCH = "age_research"
    AGE_ARRIVAL = "age_arrival"
    VILLAGER_QUEUE = "villager_queue"
    VILLAGER_COMPLETE = "villager_complete"
    RESOURCE_CHANGE = "resource_change"
    BUILD_START = "build_start"
    BUILD_COMPLETE = "build_complete"
    RESEARCH_START = "research_start"
    RESEARCH_COMPLETE = "research_complete"


@dataclass(frozen=True)
class TimelineEvent:
    """A single event in the match timeline."""

    timestamp: float  # seconds since game start
    event_type: EventType
    player_id: int
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class MatchTimeline:
    """Complete match timeline with all events."""

    events: list[TimelineEvent] = field(default_factory=list)
    duration_seconds: float = 0.0

    def add_event(self, event: TimelineEvent) -> None:
        """Add an event to the timeline."""
        self.events.append(event)

    def get_events_for_player(self, player_id: int) -> list[TimelineEvent]:
        """Get all events for a specific player."""
        return [e for e in self.events if e.player_id == player_id]

    def get_events_by_type(self, event_type: EventType) -> list[TimelineEvent]:
        """Get all events of a specific type."""
        return [e for e in self.events if e.event_type == event_type]


@dataclass
class AgeTiming:
    """Age transition timing metrics."""

    age: Age
    click_time: float | None  # When research was clicked
    arrival_time: float | None  # When age was reached
    delta_seconds: float | None  # Time from click to arrival
    benchmark_click_time: float | None  # Target benchmark for click time
    benchmark_arrival_time: float | None  # Target benchmark for arrival time
    delta_vs_benchmark_click: float | None  # Difference from benchmark click
    delta_vs_benchmark_arrival: float | None  # Difference from benchmark arrival


@dataclass
class TCCadenceMetrics:
    """Town Center villager queue cadence metrics."""

    tc_count: int
    estimated_idle_seconds: float
    longest_gap_seconds: float
    gap_count_above_threshold: int
    gap_threshold_seconds: float
    avg_gap_seconds: float


@dataclass
class ResourceFloatSpike:
    """Resource float spike detection."""

    resource_type: str
    spike_time: float
    amount: float
    threshold: float
    duration_seconds: float
    had_matching_spend: bool


@dataclass
class Leak:
    """Resource leak with coaching cue."""

    resource_type: str
    leak_amount: float
    severity: str  # "critical" | "warning" | "info"
    observation: str
    next_action: str


@dataclass
class CoachingMetrics:
    """Complete coaching metrics for a player."""

    player_id: int
    age_timings: list[AgeTiming] = field(default_factory=list)
    tc_cadence: TCCadenceMetrics | None = None
    resource_float_spikes: list[ResourceFloatSpike] = field(default_factory=list)
    top_leaks: list[Leak] = field(default_factory=list)


def extract_age_timings(
    timeline: MatchTimeline,
    player_id: int,
    benchmarks: dict[Age, tuple[float, float]] | None = None,
) -> list[AgeTiming]:
    """Extract age transition timings for a player.

    Args:
        timeline: The match timeline
        player_id: The player ID to analyze
        benchmarks: Optional dict mapping Age to (click_time, arrival_time) benchmarks

    Returns:
        List of AgeTiming objects for each age transition
    """
    if benchmarks is None:
        benchmarks = {
            Age.FEUDAL: (120.0, 180.0),  # Click at 2min, arrive at 3min
            Age.CASTLE: (600.0, 720.0),  # Click at 10min, arrive at 12min
            Age.IMPERIAL: (1200.0, 1320.0),  # Click at 20min, arrive at 22min
        }

    player_events = timeline.get_events_for_player(player_id)
    timings: list[AgeTiming] = []

    # Find age research and arrival events
    research_events = {
        e.data.get("target_age"): e
        for e in player_events
        if e.event_type == EventType.AGE_RESEARCH
    }
    arrival_events = {
        e.data.get("age"): e
        for e in player_events
        if e.event_type == EventType.AGE_ARRIVAL
    }

    for age in [Age.FEUDAL, Age.CASTLE, Age.IMPERIAL]:
        research_event = research_events.get(age.value)
        arrival_event = arrival_events.get(age.value)

        click_time = research_event.timestamp if research_event else None
        arrival_time = arrival_event.timestamp if arrival_event else None

        delta_seconds = (
            arrival_time - click_time if click_time is not None and arrival_time is not None else None
        )

        bench_click, bench_arrival = benchmarks.get(age, (None, None))
        delta_vs_bench_click = (
            click_time - bench_click if click_time is not None and bench_click is not None else None
        )
        delta_vs_bench_arrival = (
            arrival_time - bench_arrival if arrival_time is not None and bench_arrival is not None else None
        )

        timings.append(
            AgeTiming(
                age=age,
                click_time=click_time,
                arrival_time=arrival_time,
                delta_seconds=delta_seconds,
                benchmark_click_time=bench_click,
                benchmark_arrival_time=bench_arrival,
                delta_vs_benchmark_click=delta_vs_bench_click,
                delta_vs_benchmark_arrival=delta_vs_bench_arrival,
            )
        )

    return timings


def extract_tc_cadence(
    timeline: MatchTimeline,
    player_id: int,
    first_15_minutes: bool = True,
    gap_threshold_seconds: float = 30.0,
) -> TCCadenceMetrics | None:
    """Extract TC villager queue cadence metrics.

    Args:
        timeline: The match timeline
        player_id: The player ID to analyze
        first_15_minutes: If True, only analyze first 15 minutes
        gap_threshold_seconds: Threshold for counting gaps as idle

    Returns:
        TCCadenceMetrics or None if no TC events found
    """
    player_events = timeline.get_events_for_player(player_id)

    # Filter to first 15 minutes if requested
    if first_15_minutes:
        cutoff = 900.0  # 15 minutes in seconds
        player_events = [e for e in player_events if e.timestamp <= cutoff]

    # Get villager queue events
    queue_events = [
        e for e in player_events if e.event_type == EventType.VILLAGER_QUEUE
    ]

    if not queue_events:
        return None

    # Sort by timestamp
    queue_events.sort(key=lambda e: e.timestamp)

    tc_count = len(queue_events)
    gaps: list[float] = []

    # Calculate gaps between consecutive queue events
    for i in range(1, len(queue_events)):
        gap = queue_events[i].timestamp - queue_events[i - 1].timestamp
        gaps.append(gap)

    if not gaps:
        return TCCadenceMetrics(
            tc_count=tc_count,
            estimated_idle_seconds=0.0,
            longest_gap_seconds=0.0,
            gap_count_above_threshold=0,
            gap_threshold_seconds=gap_threshold_seconds,
            avg_gap_seconds=0.0,
        )

    longest_gap = max(gaps)
    avg_gap = sum(gaps) / len(gaps)
    gaps_above_threshold = sum(1 for g in gaps if g > gap_threshold_seconds)

    # Estimate idle seconds: sum of gaps above threshold
    estimated_idle = sum(g for g in gaps if g > gap_threshold_seconds)

    return TCCadenceMetrics(
        tc_count=tc_count,
        estimated_idle_seconds=estimated_idle,
        longest_gap_seconds=longest_gap,
        gap_count_above_threshold=gaps_above_threshold,
        gap_threshold_seconds=gap_threshold_seconds,
        avg_gap_seconds=avg_gap,
    )


def extract_resource_float_spikes(
    timeline: MatchTimeline,
    player_id: int,
    thresholds: dict[str, float] | None = None,
) -> list[ResourceFloatSpike]:
    """Extract resource float spikes.

    Args:
        timeline: The match timeline
        player_id: The player ID to analyze
        thresholds: Optional dict mapping resource type to threshold amount

    Returns:
        List of ResourceFloatSpike objects
    """
    if thresholds is None:
        thresholds = {
            "food": 500.0,
            "wood": 500.0,
            "gold": 500.0,
            "stone": 500.0,
        }

    player_events = timeline.get_events_for_player(player_id)
    spikes: list[ResourceFloatSpike] = []

    # Track resource levels over time
    resource_levels: dict[str, list[tuple[float, float]]] = {
        "food": [],
        "wood": [],
        "gold": [],
        "stone": [],
    }

    # Collect resource change events
    for event in player_events:
        if event.event_type == EventType.RESOURCE_CHANGE:
            resource = event.data.get("resource")
            amount = event.data.get("amount", 0.0)
            if resource in resource_levels:
                resource_levels[resource].append((event.timestamp, amount))

    # Detect spikes for each resource
    for resource, levels in resource_levels.items():
        if not levels:
            continue

        threshold = thresholds.get(resource, 500.0)
        spike_start: float | None = None
        spike_amount: float = 0.0

        for timestamp, amount in levels:
            if amount > threshold and spike_start is None:
                spike_start = timestamp
                spike_amount = amount
            elif amount <= threshold and spike_start is not None:
                # Spike ended
                duration = timestamp - spike_start
                # Check if there was matching spend during this period
                had_spend = _check_for_matching_spend(
                    timeline, player_id, resource, spike_start, timestamp
                )
                spikes.append(
                    ResourceFloatSpike(
                        resource_type=resource,
                        spike_time=spike_start,
                        amount=spike_amount,
                        threshold=threshold,
                        duration_seconds=duration,
                        had_matching_spend=had_spend,
                    )
                )
                spike_start = None
                spike_amount = 0.0

        # Handle ongoing spike at end of timeline
        if spike_start is not None:
            duration = levels[-1][0] - spike_start
            had_spend = _check_for_matching_spend(
                timeline, player_id, resource, spike_start, levels[-1][0]
            )
            spikes.append(
                ResourceFloatSpike(
                    resource_type=resource,
                    spike_time=spike_start,
                    amount=spike_amount,
                    threshold=threshold,
                    duration_seconds=duration,
                    had_matching_spend=had_spend,
                )
            )

    return spikes


def _check_for_matching_spend(
    timeline: MatchTimeline,
    player_id: int,
    resource: str,
    start_time: float,
    end_time: float,
) -> bool:
    """Check if there was matching production/upgrade spend during a spike period.

    Args:
        timeline: The match timeline
        player_id: The player ID
        resource: The resource type
        start_time: Start of spike period
        end_time: End of spike period

    Returns:
        True if matching spend was found
    """
    player_events = timeline.get_events_for_player(player_id)

    for event in player_events:
        if event.timestamp < start_time or event.timestamp > end_time:
            continue

        # Check for build or research events that consume the resource
        if event.event_type in (EventType.BUILD_START, EventType.RESEARCH_START):
            cost = event.data.get("cost", {})
            if cost.get(resource, 0) > 0:
                return True

    return False


def rank_top_leaks(
    resource_spikes: list[ResourceFloatSpike],
    tc_cadence: TCCadenceMetrics | None = None,
    age_timings: list[AgeTiming] | None = None,
) -> list[Leak]:
    """Rank top 2 leaks with coaching cues.

    Args:
        resource_spikes: List of resource float spikes
        tc_cadence: Optional TC cadence metrics
        age_timings: Optional age timing metrics

    Returns:
        List of top 2 Leak objects with observation and next action cues
    """
    leaks: list[Leak] = []

    # Score leaks based on severity
    for spike in resource_spikes:
        if spike.had_matching_spend:
            continue  # Not a leak if there was matching spend

        # Calculate severity based on amount and duration
        severity_score = spike.amount * spike.duration_seconds

        if severity_score > 100000:
            severity = "critical"
        elif severity_score > 50000:
            severity = "warning"
        else:
            severity = "info"

        # Generate coaching cue
        observation = (
            f"{spike.resource_type.capitalize()} float reached {spike.amount:.0f} "
            f"(threshold: {spike.threshold:.0f}) for {spike.duration_seconds:.0f}s without spend"
        )
        next_action = _get_resource_action(spike.resource_type)

        leaks.append(
            Leak(
                resource_type=spike.resource_type,
                leak_amount=spike.amount,
                severity=severity,
                observation=observation,
                next_action=next_action,
            )
        )

    # Add TC cadence leak if idle time is high
    if tc_cadence and tc_cadence.estimated_idle_seconds > 60:
        leaks.append(
            Leak(
                resource_type="Villager Queue",
                leak_amount=tc_cadence.estimated_idle_seconds,
                severity="warning" if tc_cadence.estimated_idle_seconds > 120 else "info",
                observation=(
                    f"Villager queue idle for {tc_cadence.estimated_idle_seconds:.0f}s "
                    f"({tc_cadence.gap_count_above_threshold} gaps above threshold)"
                ),
                next_action="Queue villagers immediately after each completion to maintain continuous production",
            )
        )

    # Add age timing leak if significantly behind benchmark
    if age_timings:
        for timing in age_timings:
            if timing.delta_vs_benchmark_arrival and timing.delta_vs_benchmark_arrival >= 60:
                leaks.append(
                    Leak(
                        resource_type=f"{timing.age.value.replace('_', ' ').title()} Timing",
                        leak_amount=timing.delta_vs_benchmark_arrival,
                        severity="warning",
                        observation=(
                            f"Reached {timing.age.value.replace('_', ' ').title()} "
                            f"{timing.delta_vs_benchmark_arrival:.0f}s later than benchmark"
                        ),
                        next_action="Focus on economy and resource gathering to reach age transitions faster",
                    )
                )

    # Sort by severity and amount, return top 2
    severity_order = {"critical": 0, "warning": 1, "info": 2}
    leaks.sort(key=lambda x: (severity_order.get(x.severity, 3), -x.leak_amount))

    return leaks[:2]


def _get_resource_action(resource: str) -> str:
    """Get coaching action for a resource leak.

    Args:
        resource: The resource type

    Returns:
        Coaching action string
    """
    actions = {
        "food": "Send more villagers to food gathering or build additional farms",
        "wood": "Send more villagers to wood gathering or build additional lumber camps",
        "gold": "Send more villagers to gold mining or build additional mining camps",
        "stone": "Send more villagers to stone gathering or build additional mining camps",
    }
    return actions.get(resource, "Optimize resource gathering and spending")


def extract_coaching_metrics(
    timeline: MatchTimeline,
    player_id: int,
    benchmarks: dict[Age, tuple[float, float]] | None = None,
    resource_thresholds: dict[str, float] | None = None,
    gap_threshold_seconds: float = 30.0,
) -> CoachingMetrics:
    """Extract complete coaching metrics for a player.

    Args:
        timeline: The match timeline
        player_id: The player ID to analyze
        benchmarks: Optional age timing benchmarks
        resource_thresholds: Optional resource float thresholds
        gap_threshold_seconds: Threshold for TC cadence gaps

    Returns:
        Complete CoachingMetrics object
    """
    age_timings = extract_age_timings(timeline, player_id, benchmarks)
    tc_cadence = extract_tc_cadence(timeline, player_id, gap_threshold_seconds=gap_threshold_seconds)
    resource_spikes = extract_resource_float_spikes(timeline, player_id, resource_thresholds)
    top_leaks = rank_top_leaks(resource_spikes, tc_cadence, age_timings)

    return CoachingMetrics(
        player_id=player_id,
        age_timings=age_timings,
        tc_cadence=tc_cadence,
        resource_float_spikes=resource_spikes,
        top_leaks=top_leaks,
    )