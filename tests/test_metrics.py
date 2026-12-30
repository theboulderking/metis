"""Unit tests for Metis Replay Analyzer Coaching Metrics Engine.

Tests metric extractors over MatchTimeline.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from analyzer.metrics import (
    Age,
    AgeTiming,
    EventType,
    MatchTimeline,
    ResourceFloatSpike,
    TCCadenceMetrics,
    TimelineEvent,
    extract_age_timings,
    extract_coaching_metrics,
    extract_resource_float_spikes,
    extract_tc_cadence,
    rank_top_leaks,
)


@pytest.fixture
def sample_timeline() -> MatchTimeline:
    """Create a sample match timeline with various events."""
    timeline = MatchTimeline(duration_seconds=1800.0)

    # Player 0 events
    # Age research and arrival
    timeline.add_event(
        TimelineEvent(
            timestamp=120.0,
            event_type=EventType.AGE_RESEARCH,
            player_id=0,
            data={"target_age": Age.FEUDAL.value},
        )
    )
    timeline.add_event(
        TimelineEvent(
            timestamp=180.0,
            event_type=EventType.AGE_ARRIVAL,
            player_id=0,
            data={"age": Age.FEUDAL.value},
        )
    )
    timeline.add_event(
        TimelineEvent(
            timestamp=600.0,
            event_type=EventType.AGE_RESEARCH,
            player_id=0,
            data={"target_age": Age.CASTLE.value},
        )
    )
    timeline.add_event(
        TimelineEvent(
            timestamp=720.0,
            event_type=EventType.AGE_ARRIVAL,
            player_id=0,
            data={"age": Age.CASTLE.value},
        )
    )

    # Villager queue events (first 15 minutes)
    queue_times = [60.0, 90.0, 120.0, 150.0, 200.0, 250.0, 300.0, 400.0, 500.0, 600.0]
    for t in queue_times:
        timeline.add_event(
            TimelineEvent(
                timestamp=t,
                event_type=EventType.VILLAGER_QUEUE,
                player_id=0,
                data={},
            )
        )

    # Resource change events
    resource_events = [
        (100.0, "food", 300.0),
        (200.0, "food", 600.0),  # Spike above 500
        (300.0, "food", 400.0),  # Back below threshold
        (400.0, "wood", 200.0),
        (500.0, "wood", 700.0),  # Spike above 500
        (600.0, "wood", 300.0),  # Back below threshold
    ]
    for t, resource, amount in resource_events:
        timeline.add_event(
            TimelineEvent(
                timestamp=t,
                event_type=EventType.RESOURCE_CHANGE,
                player_id=0,
                data={"resource": resource, "amount": amount},
            )
        )

    # Build events (matching spend)
    timeline.add_event(
        TimelineEvent(
            timestamp=250.0,
            event_type=EventType.BUILD_START,
            player_id=0,
            data={"building": "lumber_camp", "cost": {"food": 50, "wood": 0}},
        )
    )

    return timeline


class TestExtractAgeTimings:
    """Tests for extract_age_timings function."""

    def test_extracts_feudal_timing(self, sample_timeline: MatchTimeline) -> None:
        """Test that feudal age timing is extracted correctly."""
        timings = extract_age_timings(sample_timeline, player_id=0)

        feudal = next(t for t in timings if t.age == Age.FEUDAL)
        assert feudal.click_time == 120.0
        assert feudal.arrival_time == 180.0
        assert feudal.delta_seconds == 60.0

    def test_extracts_castle_timing(self, sample_timeline: MatchTimeline) -> None:
        """Test that castle age timing is extracted correctly."""
        timings = extract_age_timings(sample_timeline, player_id=0)

        castle = next(t for t in timings if t.age == Age.CASTLE)
        assert castle.click_time == 600.0
        assert castle.arrival_time == 720.0
        assert castle.delta_seconds == 120.0

    def test_calculates_benchmark_deltas(self, sample_timeline: MatchTimeline) -> None:
        """Test that benchmark deltas are calculated correctly."""
        timings = extract_age_timings(sample_timeline, player_id=0)

        feudal = next(t for t in timings if t.age == Age.FEUDAL)
        # Default benchmark: click at 120, arrive at 180
        assert feudal.delta_vs_benchmark_click == 0.0
        assert feudal.delta_vs_benchmark_arrival == 0.0

    def test_handles_missing_events(self) -> None:
        """Test that missing events are handled gracefully."""
        timeline = MatchTimeline(duration_seconds=600.0)
        timings = extract_age_timings(timeline, player_id=0)

        # All timings should have None values
        for timing in timings:
            assert timing.click_time is None
            assert timing.arrival_time is None
            assert timing.delta_seconds is None

    def test_custom_benchmarks(self, sample_timeline: MatchTimeline) -> None:
        """Test that custom benchmarks are used when provided."""
        benchmarks = {
            Age.FEUDAL: (100.0, 150.0),
            Age.CASTLE: (500.0, 600.0),
            Age.IMPERIAL: (1000.0, 1100.0),
        }
        timings = extract_age_timings(sample_timeline, player_id=0, benchmarks=benchmarks)

        feudal = next(t for t in timings if t.age == Age.FEUDAL)
        assert feudal.delta_vs_benchmark_click == 20.0  # 120 - 100
        assert feudal.delta_vs_benchmark_arrival == 30.0  # 180 - 150


class TestExtractTCCadence:
    """Tests for extract_tc_cadence function."""

    def test_extracts_tc_count(self, sample_timeline: MatchTimeline) -> None:
        """Test that TC count is extracted correctly."""
        cadence = extract_tc_cadence(sample_timeline, player_id=0)

        assert cadence is not None
        assert cadence.tc_count == 10

    def test_calculates_gaps(self, sample_timeline: MatchTimeline) -> None:
        """Test that gaps between queue events are calculated."""
        cadence = extract_tc_cadence(sample_timeline, player_id=0)

        assert cadence is not None
        # Gaps: 30, 30, 30, 50, 50, 50, 100, 100, 100
        assert cadence.longest_gap_seconds == 100.0
        assert cadence.avg_gap_seconds == pytest.approx(60.0)

    def test_counts_gaps_above_threshold(self, sample_timeline: MatchTimeline) -> None:
        """Test that gaps above threshold are counted."""
        cadence = extract_tc_cadence(sample_timeline, player_id=0, gap_threshold_seconds=40.0)

        assert cadence is not None
        # Gaps > 40: 50, 50, 50, 100, 100, 100 = 6 gaps
        assert cadence.gap_count_above_threshold == 6

    def test_estimates_idle_seconds(self, sample_timeline: MatchTimeline) -> None:
        """Test that idle seconds are estimated correctly."""
        cadence = extract_tc_cadence(sample_timeline, player_id=0, gap_threshold_seconds=40.0)

        assert cadence is not None
        # Idle seconds: 50 + 50 + 50 + 100 + 100 + 100 = 450
        assert cadence.estimated_idle_seconds == 450.0

    def test_returns_none_for_no_events(self) -> None:
        """Test that None is returned when no TC events exist."""
        timeline = MatchTimeline(duration_seconds=600.0)
        cadence = extract_tc_cadence(timeline, player_id=0)

        assert cadence is None

    def test_first_15_minutes_filter(self) -> None:
        """Test that only first 15 minutes are analyzed when specified."""
        timeline = MatchTimeline(duration_seconds=1800.0)

        # Add events before and after 15 minutes
        timeline.add_event(
            TimelineEvent(
                timestamp=60.0,
                event_type=EventType.VILLAGER_QUEUE,
                player_id=0,
                data={},
            )
        )
        timeline.add_event(
            TimelineEvent(
                timestamp=1000.0,  # After 15 minutes
                event_type=EventType.VILLAGER_QUEUE,
                player_id=0,
                data={},
            )
        )

        cadence = extract_tc_cadence(timeline, player_id=0, first_15_minutes=True)

        assert cadence is not None
        assert cadence.tc_count == 1  # Only the first event


class TestExtractResourceFloatSpikes:
    """Tests for extract_resource_float_spikes function."""

    def test_detects_food_spike(self, sample_timeline: MatchTimeline) -> None:
        """Test that food spikes are detected."""
        spikes = extract_resource_float_spikes(sample_timeline, player_id=0)

        food_spikes = [s for s in spikes if s.resource_type == "food"]
        assert len(food_spikes) == 1
        assert food_spikes[0].amount == 600.0
        assert food_spikes[0].threshold == 500.0

    def test_detects_wood_spike(self, sample_timeline: MatchTimeline) -> None:
        """Test that wood spikes are detected."""
        spikes = extract_resource_float_spikes(sample_timeline, player_id=0)

        wood_spikes = [s for s in spikes if s.resource_type == "wood"]
        assert len(wood_spikes) == 1
        assert wood_spikes[0].amount == 700.0

    def test_calculates_spike_duration(self, sample_timeline: MatchTimeline) -> None:
        """Test that spike duration is calculated correctly."""
        spikes = extract_resource_float_spikes(sample_timeline, player_id=0)

        food_spikes = [s for s in spikes if s.resource_type == "food"]
        # Spike from 200 to 300 = 100 seconds
        assert food_spikes[0].duration_seconds == 100.0

    def test_checks_for_matching_spend(self, sample_timeline: MatchTimeline) -> None:
        """Test that matching spend is detected during spike period."""
        spikes = extract_resource_float_spikes(sample_timeline, player_id=0)

        # Wood spike from 500 to 600, build at 250 (within spike period)
        wood_spikes = [s for s in spikes if s.resource_type == "wood"]
        assert wood_spikes[0].had_matching_spend is False  # Build was food cost, not wood

    def test_custom_thresholds(self, sample_timeline: MatchTimeline) -> None:
        """Test that custom thresholds are used when provided."""
        thresholds = {"food": 1000.0, "wood": 1000.0, "gold": 1000.0, "stone": 1000.0}
        spikes = extract_resource_float_spikes(sample_timeline, player_id=0, thresholds=thresholds)

        # No spikes should be detected with 1000 threshold
        assert len(spikes) == 0

    def test_handles_empty_timeline(self) -> None:
        """Test that empty timeline returns empty list."""
        timeline = MatchTimeline(duration_seconds=600.0)
        spikes = extract_resource_float_spikes(timeline, player_id=0)

        assert len(spikes) == 0


class TestRankTopLeaks:
    """Tests for rank_top_leaks function."""

    def test_ranks_by_severity(self) -> None:
        """Test that leaks are ranked by severity."""
        spikes = [
            ResourceFloatSpike(
                resource_type="food",
                spike_time=100.0,
                amount=600.0,
                threshold=500.0,
                duration_seconds=100.0,
                had_matching_spend=False,
            ),
            ResourceFloatSpike(
                resource_type="wood",
                spike_time=200.0,
                amount=700.0,
                threshold=500.0,
                duration_seconds=200.0,
                had_matching_spend=False,
            ),
        ]

        leaks = rank_top_leaks(spikes)

        # Wood should be first (higher severity score: 700*200 > 600*100)
        assert len(leaks) == 2
        assert leaks[0].resource_type == "wood"
        assert leaks[1].resource_type == "food"

    def test_returns_top_2_only(self) -> None:
        """Test that only top 2 leaks are returned."""
        spikes = [
            ResourceFloatSpike(
                resource_type=resource,
                spike_time=100.0,
                amount=600.0,
                threshold=500.0,
                duration_seconds=100.0,
                had_matching_spend=False,
            )
            for resource in ["food", "wood", "gold", "stone"]
        ]

        leaks = rank_top_leaks(spikes)

        assert len(leaks) == 2

    def test_includes_coaching_cues(self) -> None:
        """Test that leaks include observation and next action cues."""
        spikes = [
            ResourceFloatSpike(
                resource_type="food",
                spike_time=100.0,
                amount=600.0,
                threshold=500.0,
                duration_seconds=100.0,
                had_matching_spend=False,
            )
        ]

        leaks = rank_top_leaks(spikes)

        assert len(leaks) == 1
        assert "[Observation]" not in leaks[0].observation  # Format is different
        assert "Food" in leaks[0].observation
        assert "600" in leaks[0].observation
        assert "Next Action" not in leaks[0].next_action  # Format is different
        assert "villagers" in leaks[0].next_action.lower()

    def test_filters_spikes_with_matching_spend(self) -> None:
        """Test that spikes with matching spend are not included as leaks."""
        spikes = [
            ResourceFloatSpike(
                resource_type="food",
                spike_time=100.0,
                amount=600.0,
                threshold=500.0,
                duration_seconds=100.0,
                had_matching_spend=True,  # Has matching spend
            )
        ]

        leaks = rank_top_leaks(spikes)

        assert len(leaks) == 0

    def test_includes_tc_cadence_leak(self) -> None:
        """Test that TC cadence leaks are included."""
        tc_cadence = TCCadenceMetrics(
            tc_count=5,
            estimated_idle_seconds=120.0,
            longest_gap_seconds=60.0,
            gap_count_above_threshold=2,
            gap_threshold_seconds=30.0,
            avg_gap_seconds=40.0,
        )

        leaks = rank_top_leaks([], tc_cadence=tc_cadence)

        assert len(leaks) == 1
        assert leaks[0].resource_type == "Villager Queue"

    def test_includes_age_timing_leak(self) -> None:
        """Test that age timing leaks are included."""
        age_timings = [
            AgeTiming(
                age=Age.FEUDAL,
                click_time=120.0,
                arrival_time=240.0,
                delta_seconds=120.0,
                benchmark_click_time=120.0,
                benchmark_arrival_time=180.0,
                delta_vs_benchmark_click=0.0,
                delta_vs_benchmark_arrival=60.0,  # 60s late
            )
        ]

        leaks = rank_top_leaks([], age_timings=age_timings)

        assert len(leaks) == 1
        assert "Feudal Age" in leaks[0].resource_type


class TestExtractCoachingMetrics:
    """Tests for extract_coaching_metrics function."""

    def test_extracts_complete_metrics(self, sample_timeline: MatchTimeline) -> None:
        """Test that complete coaching metrics are extracted."""
        metrics = extract_coaching_metrics(sample_timeline, player_id=0)

        assert metrics.player_id == 0
        assert len(metrics.age_timings) == 3  # Feudal, Castle, Imperial
        assert metrics.tc_cadence is not None
        assert len(metrics.resource_float_spikes) >= 2  # Food and wood spikes
        assert len(metrics.top_leaks) <= 2

    def test_custom_benchmarks_and_thresholds(self, sample_timeline: MatchTimeline) -> None:
        """Test that custom benchmarks and thresholds are passed through."""
        benchmarks = {
            Age.FEUDAL: (100.0, 150.0),
            Age.CASTLE: (500.0, 600.0),
            Age.IMPERIAL: (1000.0, 1100.0),
        }
        thresholds = {"food": 1000.0, "wood": 1000.0, "gold": 1000.0, "stone": 1000.0}

        metrics = extract_coaching_metrics(
            sample_timeline,
            player_id=0,
            benchmarks=benchmarks,
            resource_thresholds=thresholds,
        )

        # With high thresholds, no resource spikes should be detected
        assert len(metrics.resource_float_spikes) == 0

    def test_handles_empty_timeline(self) -> None:
        """Test that empty timeline is handled gracefully."""
        timeline = MatchTimeline(duration_seconds=600.0)
        metrics = extract_coaching_metrics(timeline, player_id=0)

        assert metrics.player_id == 0
        assert len(metrics.age_timings) == 3  # Still returns 3 age timings with None values
        assert metrics.tc_cadence is None
        assert len(metrics.resource_float_spikes) == 0
        assert len(metrics.top_leaks) == 0


class TestIntegration:
    """Integration tests for the metrics engine."""

    def test_full_pipeline(self) -> None:
        """Test the full metrics extraction pipeline."""
        # Create a realistic timeline
        timeline = MatchTimeline(duration_seconds=1800.0)

        # Age transitions
        timeline.add_event(
            TimelineEvent(
                timestamp=100.0,
                event_type=EventType.AGE_RESEARCH,
                player_id=0,
                data={"target_age": Age.FEUDAL.value},
            )
        )
        timeline.add_event(
            TimelineEvent(
                timestamp=150.0,
                event_type=EventType.AGE_ARRIVAL,
                player_id=0,
                data={"age": Age.FEUDAL.value},
            )
        )

        # Villager queue with gaps
        for t in [60.0, 90.0, 200.0, 250.0, 400.0]:  # Gaps of 30, 110, 50, 150
            timeline.add_event(
                TimelineEvent(
                    timestamp=t,
                    event_type=EventType.VILLAGER_QUEUE,
                    player_id=0,
                    data={},
                )
            )

        # Resource spikes without spend
        timeline.add_event(
            TimelineEvent(
                timestamp=300.0,
                event_type=EventType.RESOURCE_CHANGE,
                player_id=0,
                data={"resource": "food", "amount": 600.0},
            )
        )
        timeline.add_event(
            TimelineEvent(
                timestamp=400.0,
                event_type=EventType.RESOURCE_CHANGE,
                player_id=0,
                data={"resource": "food", "amount": 400.0},
            )
        )

        # Extract metrics
        metrics = extract_coaching_metrics(timeline, player_id=0)

        # Verify age timing
        feudal = next(t for t in metrics.age_timings if t.age == Age.FEUDAL)
        assert feudal.click_time == 100.0
        assert feudal.arrival_time == 150.0
        assert feudal.delta_vs_benchmark_click == -20.0  # 20s early

        # Verify TC cadence
        assert metrics.tc_cadence is not None
        assert metrics.tc_cadence.tc_count == 5
        assert metrics.tc_cadence.longest_gap_seconds == 150.0

        # Verify resource spikes
        assert len(metrics.resource_float_spikes) == 1
        assert metrics.resource_float_spikes[0].resource_type == "food"

        # Verify leaks
        assert len(metrics.top_leaks) == 2

    def test_multiple_players(self) -> None:
        """Test that metrics are extracted correctly for different players."""
        timeline = MatchTimeline(duration_seconds=600.0)

        # Player 0 events
        timeline.add_event(
            TimelineEvent(
                timestamp=100.0,
                event_type=EventType.AGE_RESEARCH,
                player_id=0,
                data={"target_age": Age.FEUDAL.value},
            )
        )

        # Player 1 events
        timeline.add_event(
            TimelineEvent(
                timestamp=200.0,
                event_type=EventType.AGE_RESEARCH,
                player_id=1,
                data={"target_age": Age.FEUDAL.value},
            )
        )

        # Extract for player 0
        metrics_0 = extract_coaching_metrics(timeline, player_id=0)
        feudal_0 = next(t for t in metrics_0.age_timings if t.age == Age.FEUDAL)
        assert feudal_0.click_time == 100.0

        # Extract for player 1
        metrics_1 = extract_coaching_metrics(timeline, player_id=1)
        feudal_1 = next(t for t in metrics_1.age_timings if t.age == Age.FEUDAL)
        assert feudal_1.click_time == 200.0