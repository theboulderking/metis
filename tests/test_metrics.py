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
    DEFAULT_AGE_BENCHMARKS,
    TCCadenceMetrics,
    extract_age_timings,
    extract_coaching_metrics,
    extract_resource_float_spikes,
    extract_tc_cadence,
    rank_top_leaks,
)
from analyzer.parser import (
    AgeEvent,
    MatchTimeline,
    PlayerSummary,
    QueueCommand,
    ResourceSample,
)


@pytest.fixture
def sample_timeline() -> MatchTimeline:
    """Create a sample match timeline with various events."""
    return MatchTimeline(
        duration_seconds=1800.0,
        players=[
            PlayerSummary(
                player_id=0,
                player_name="TestPlayer",
                civilization="britons",
                color="red",
                score=100,
                won=True,
            )
        ],
        age_events=[
            # Player 0 events - using realistic AoE2: DE timings
            AgeEvent(
                timestamp=480.0,
                player_id=0,
                target_age="feudal_age",
                event_type="age_research",
            ),
            AgeEvent(
                timestamp=610.0,
                player_id=0,
                target_age="feudal_age",
                event_type="age_arrival",
            ),
            AgeEvent(
                timestamp=900.0,
                player_id=0,
                target_age="castle_age",
                event_type="age_research",
            ),
            AgeEvent(
                timestamp=1060.0,
                player_id=0,
                target_age="castle_age",
                event_type="age_arrival",
            ),
        ],
        queue_commands=[
            # Villager queue events (first 15 minutes)
            QueueCommand(
                timestamp=t,
                player_id=0,
                building_id=1,
                unit_type="villager",
            )
            for t in [60.0, 90.0, 120.0, 150.0, 200.0, 250.0, 300.0, 400.0, 500.0, 600.0]
        ],
        resource_samples=[
            # Resource change events
            ResourceSample(
                timestamp=100.0,
                player_id=0,
                resource_type="food",
                amount=300.0,
            ),
            ResourceSample(
                timestamp=200.0,
                player_id=0,
                resource_type="food",
                amount=600.0,  # Spike above 500
            ),
            ResourceSample(
                timestamp=300.0,
                player_id=0,
                resource_type="food",
                amount=400.0,  # Back below threshold
            ),
            ResourceSample(
                timestamp=400.0,
                player_id=0,
                resource_type="wood",
                amount=200.0,
            ),
            ResourceSample(
                timestamp=500.0,
                player_id=0,
                resource_type="wood",
                amount=700.0,  # Spike above 500
            ),
            ResourceSample(
                timestamp=600.0,
                player_id=0,
                resource_type="wood",
                amount=300.0,  # Back below threshold
            ),
        ],
    )


class TestExtractAgeTimings:
    """Tests for extract_age_timings function."""

    def test_default_age_benchmarks_values(self) -> None:
        """Test that DEFAULT_AGE_BENCHMARKS has realistic AoE2: DE values."""
        assert DEFAULT_AGE_BENCHMARKS[Age.FEUDAL] == (480.0, 610.0)
        assert DEFAULT_AGE_BENCHMARKS[Age.CASTLE] == (900.0, 1060.0)
        assert DEFAULT_AGE_BENCHMARKS[Age.IMPERIAL] == (1680.0, 1870.0)

    def test_extracts_feudal_timing(self, sample_timeline: MatchTimeline) -> None:
        """Test that feudal age timing is extracted correctly."""
        timings = extract_age_timings(sample_timeline, player_id=0)

        feudal = next(t for t in timings if t.age == Age.FEUDAL)
        assert feudal.click_time == 480.0
        assert feudal.arrival_time == 610.0
        assert feudal.delta_seconds == 130.0

    def test_extracts_castle_timing(self, sample_timeline: MatchTimeline) -> None:
        """Test that castle age timing is extracted correctly."""
        timings = extract_age_timings(sample_timeline, player_id=0)

        castle = next(t for t in timings if t.age == Age.CASTLE)
        assert castle.click_time == 900.0
        assert castle.arrival_time == 1060.0
        assert castle.delta_seconds == 160.0

    def test_calculates_benchmark_deltas(self, sample_timeline: MatchTimeline) -> None:
        """Test that benchmark deltas are calculated correctly."""
        timings = extract_age_timings(sample_timeline, player_id=0)

        feudal = next(t for t in timings if t.age == Age.FEUDAL)
        # Default benchmark: click at 480, arrive at 610
        assert feudal.delta_vs_benchmark_click == 0.0
        assert feudal.delta_vs_benchmark_arrival == 0.0

    def test_handles_missing_events(self) -> None:
        """Test that missing events are handled gracefully."""
        timeline = MatchTimeline(
            duration_seconds=600.0,
            players=[
                PlayerSummary(
                    player_id=0,
                    player_name="TestPlayer",
                    civilization="britons",
                    color="red",
                )
            ],
        )
        timings = extract_age_timings(timeline, player_id=0)

        # All timings should have None values
        for timing in timings:
            assert timing.click_time is None
            assert timing.arrival_time is None
            assert timing.delta_seconds is None

    def test_custom_benchmarks(self, sample_timeline: MatchTimeline) -> None:
        """Test that custom benchmarks are used when provided."""
        benchmarks = {
            Age.FEUDAL: (400.0, 500.0),
            Age.CASTLE: (800.0, 900.0),
            Age.IMPERIAL: (1500.0, 1600.0),
        }
        timings = extract_age_timings(sample_timeline, player_id=0, benchmarks=benchmarks)

        feudal = next(t for t in timings if t.age == Age.FEUDAL)
        assert feudal.delta_vs_benchmark_click == 80.0  # 480 - 400
        assert feudal.delta_vs_benchmark_arrival == 110.0  # 610 - 500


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

    def test_returns_none_when_no_queue_events(self) -> None:
        """Test that None is returned when no queue events exist."""
        timeline = MatchTimeline(
            duration_seconds=600.0,
            players=[
                PlayerSummary(
                    player_id=0,
                    player_name="TestPlayer",
                    civilization="britons",
                    color="red",
                )
            ],
        )
        cadence = extract_tc_cadence(timeline, player_id=0)

        assert cadence is None


class TestExtractResourceFloatSpikes:
    """Tests for extract_resource_float_spikes function."""

    def test_detects_food_spike(self, sample_timeline: MatchTimeline) -> None:
        """Test that food spikes are detected."""
        spikes = extract_resource_float_spikes(sample_timeline, player_id=0)

        food_spikes = [s for s in spikes if s.resource_type == "food"]
        assert len(food_spikes) == 1
        assert food_spikes[0].spike_time == 200.0
        assert food_spikes[0].amount == 600.0
        assert food_spikes[0].duration_seconds == 100.0

    def test_detects_wood_spike(self, sample_timeline: MatchTimeline) -> None:
        """Test that wood spikes are detected."""
        spikes = extract_resource_float_spikes(sample_timeline, player_id=0)

        wood_spikes = [s for s in spikes if s.resource_type == "wood"]
        assert len(wood_spikes) == 1
        assert wood_spikes[0].spike_time == 500.0
        assert wood_spikes[0].amount == 700.0
        assert wood_spikes[0].duration_seconds == 100.0

    def test_custom_thresholds(self, sample_timeline: MatchTimeline) -> None:
        """Test that custom thresholds are used."""
        thresholds = {"food": 400.0, "wood": 400.0, "gold": 400.0, "stone": 400.0}
        spikes = extract_resource_float_spikes(sample_timeline, player_id=0, thresholds=thresholds)

        # With lower threshold, more spikes should be detected
        assert len(spikes) >= 2


class TestRankTopLeaks:
    """Tests for rank_top_leaks function."""

    def test_ranks_resource_spikes(self, sample_timeline: MatchTimeline) -> None:
        """Test that resource spikes are ranked as leaks."""
        spikes = extract_resource_float_spikes(sample_timeline, player_id=0)
        leaks = rank_top_leaks(spikes)

        assert len(leaks) <= 2
        assert all(hasattr(l, "observation") for l in leaks)
        assert all(hasattr(l, "next_action") for l in leaks)

    def test_includes_tc_cadence_leak(self) -> None:
        """Test that TC cadence leaks are included."""
        tc_cadence = TCCadenceMetrics(
            tc_count=5,
            estimated_idle_seconds=120.0,
            longest_gap_seconds=60.0,
            gap_count_above_threshold=2,
            gap_threshold_seconds=30.0,
            avg_gap_seconds=45.0,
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
                arrival_time=300.0,
                delta_seconds=180.0,
                benchmark_click_time=120.0,
                benchmark_arrival_time=180.0,
                delta_vs_benchmark_click=0.0,
                delta_vs_benchmark_arrival=120.0,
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
        assert len(metrics.age_timings) == 3
        assert metrics.tc_cadence is not None
        assert len(metrics.resource_float_spikes) >= 2
        assert len(metrics.top_leaks) <= 2

    def test_handles_empty_timeline(self) -> None:
        """Test that empty timeline is handled gracefully."""
        timeline = MatchTimeline(
            duration_seconds=600.0,
            players=[
                PlayerSummary(
                    player_id=0,
                    player_name="TestPlayer",
                    civilization="britons",
                    color="red",
                )
            ],
        )
        metrics = extract_coaching_metrics(timeline, player_id=0)

        assert metrics.player_id == 0
        assert len(metrics.age_timings) == 3  # Still returns 3 age timings with None values
        assert metrics.tc_cadence is None
        assert len(metrics.resource_float_spikes) == 0
        assert len(metrics.top_leaks) == 0