"""E2E tests for Metis Replay Analyzer Coaching Card.

Tests render_coaching_card and the analyze CLI command.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from analyzer.metrics import (
    Age,
    AgeTiming,
    CoachingMetrics,
    Leak,
    ResourceFloatSpike,
    TCCadenceMetrics,
    extract_coaching_metrics,
)
from analyzer.parser import (
    AgeEvent,
    MatchTimeline,
    PlayerSummary,
    QueueCommand,
    ResourceSample,
)
from analyzer.report import format_duration, render_coaching_card
from compiler.build import cli


@pytest.fixture
def sample_timeline() -> MatchTimeline:
    """Create a sample match timeline with various events."""
    return MatchTimeline(
        duration_seconds=900.0,
        players=[
            PlayerSummary(
                player_id=0,
                player_name="TestPlayer",
                civilization="britons",
                color="red",
                score=100,
                won=True,
            ),
            PlayerSummary(
                player_id=1,
                player_name="Opponent",
                civilization="franks",
                color="blue",
                score=50,
                won=False,
            ),
        ],
        age_events=[
            AgeEvent(
                timestamp=120.0,
                player_id=0,
                target_age="feudal_age",
                event_type="age_research",
            ),
            AgeEvent(
                timestamp=180.0,
                player_id=0,
                target_age="feudal_age",
                event_type="age_arrival",
            ),
            AgeEvent(
                timestamp=600.0,
                player_id=0,
                target_age="castle_age",
                event_type="age_research",
            ),
            AgeEvent(
                timestamp=720.0,
                player_id=0,
                target_age="castle_age",
                event_type="age_arrival",
            ),
        ],
        queue_commands=[
            QueueCommand(
                timestamp=t,
                player_id=0,
                building_id=1,
                unit_type="villager",
            )
            for t in [60.0, 90.0, 120.0, 150.0, 200.0, 250.0, 300.0, 400.0, 500.0, 600.0]
        ],
        resource_samples=[
            ResourceSample(
                timestamp=200.0,
                player_id=0,
                resource_type="food",
                amount=600.0,
            ),
            ResourceSample(
                timestamp=300.0,
                player_id=0,
                resource_type="food",
                amount=400.0,
            ),
            ResourceSample(
                timestamp=500.0,
                player_id=0,
                resource_type="wood",
                amount=700.0,
            ),
            ResourceSample(
                timestamp=600.0,
                player_id=0,
                resource_type="wood",
                amount=300.0,
            ),
        ],
    )


@pytest.fixture
def sample_metrics(sample_timeline: MatchTimeline) -> CoachingMetrics:
    """Create sample coaching metrics for testing."""
    return extract_coaching_metrics(sample_timeline, player_id=0)


@pytest.fixture
def sample_player_summary(sample_timeline: MatchTimeline) -> PlayerSummary:
    """Get player summary for testing."""
    player = sample_timeline.get_player(0)
    assert player is not None
    return player


class TestRenderCoachingCard:
    """Tests for render_coaching_card function."""

    def test_renders_match_header(
        self, sample_metrics: CoachingMetrics, sample_timeline: MatchTimeline, sample_player_summary: PlayerSummary
    ) -> None:
        """Test that match header is rendered correctly."""
        card = render_coaching_card(sample_metrics, sample_timeline, sample_player_summary)

        assert "# Coaching Card: TestPlayer" in card
        assert "**Civilization:** britons" in card
        assert "**Color:** red" in card
        assert "**Duration:** 15m" in card
        assert "**Result:** victory" in card

    def test_renders_age_timings_table(
        self, sample_metrics: CoachingMetrics, sample_timeline: MatchTimeline, sample_player_summary: PlayerSummary
    ) -> None:
        """Test that age timings table is rendered with benchmarks."""
        card = render_coaching_card(sample_metrics, sample_timeline, sample_player_summary)

        assert "## Age Timings vs. Benchmarks" in card
        assert "| Age | Click Time | Arrival Time | Benchmark Click | Benchmark Arrival | Delta vs. Benchmark |" in card
        assert "| Feudal Age | 120s | 180s | 120s | 180s | +0s |" in card
        assert "| Castle Age | 600s | 720s | 600s | 720s | +0s |" in card

    def test_renders_tc_cadence(
        self, sample_metrics: CoachingMetrics, sample_timeline: MatchTimeline, sample_player_summary: PlayerSummary
    ) -> None:
        """Test that TC cadence section is rendered."""
        card = render_coaching_card(sample_metrics, sample_timeline, sample_player_summary)

        assert "## Town Center Cadence" in card
        assert "**Villager Queue Count:** 10" in card
        assert "**Avg Gap:**" in card
        assert "**Longest Gap:**" in card
        assert "**Estimated Idle Time:**" in card

    def test_renders_resource_float_spikes(
        self, sample_metrics: CoachingMetrics, sample_timeline: MatchTimeline, sample_player_summary: PlayerSummary
    ) -> None:
        """Test that resource float spikes section is rendered."""
        card = render_coaching_card(sample_metrics, sample_timeline, sample_player_summary)

        assert "## Resource Float Spikes" in card
        assert "| Resource | Spike Time | Amount | Duration | Had Matching Spend |" in card
        assert "| Food | 200s | 600 | 100s | No |" in card
        assert "| Wood | 500s | 700 | 100s | No |" in card

    def test_renders_top_2_leaks(
        self, sample_metrics: CoachingMetrics, sample_timeline: MatchTimeline, sample_player_summary: PlayerSummary
    ) -> None:
        """Test that top 2 leaks are shown with observation and next action."""
        card = render_coaching_card(sample_metrics, sample_timeline, sample_player_summary)

        assert "## Top 2 Leaks" in card
        assert "**Observation:**" in card
        assert "**Next Action:**" in card

    def test_handles_empty_metrics(self) -> None:
        """Test rendering with minimal metrics."""
        timeline = MatchTimeline(
            duration_seconds=60.0,
            players=[
                PlayerSummary(
                    player_id=0,
                    player_name="Minimal",
                    civilization="britons",
                    color="red",
                    won=False,
                )
            ],
        )
        metrics = CoachingMetrics(player_id=0)
        player_summary = timeline.get_player(0)
        assert player_summary is not None

        card = render_coaching_card(metrics, timeline, player_summary)

        assert "# Coaching Card: Minimal" in card
        assert "**Result:** defeat" in card
        # Should not have TC cadence or resource sections
        assert "## Town Center Cadence" not in card
        assert "## Resource Float Spikes" not in card


class TestFormatDuration:
    """Tests for format_duration helper."""

    def test_seconds_only(self) -> None:
        """Test formatting seconds only."""
        assert format_duration(30) == "30s"

    def test_minutes_only(self) -> None:
        """Test formatting minutes only."""
        assert format_duration(120) == "2m"

    def test_minutes_and_seconds(self) -> None:
        """Test formatting minutes and seconds."""
        assert format_duration(90) == "1m 30s"

    def test_hours_only(self) -> None:
        """Test formatting hours only."""
        assert format_duration(3600) == "1h"

    def test_hours_and_minutes(self) -> None:
        """Test formatting hours and minutes."""
        assert format_duration(3900) == "1h 5m"


class TestAnalyzeCLI:
    """E2E tests for the analyze CLI command."""

    def test_analyze_command_exists(self) -> None:
        """Test that analyze command is registered in CLI."""
        runner = CliRunner()
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0
        assert "analyze" in result.output

    def test_analyze_requires_replay_path(self) -> None:
        """Test that analyze requires a replay path argument."""
        runner = CliRunner()
        result = runner.invoke(cli, ["analyze"])

        assert result.exit_code != 0
        assert "Missing argument" in result.output or "Usage" in result.output

    def test_analyze_with_nonexistent_file(self) -> None:
        """Test that analyze fails with nonexistent replay file."""
        runner = CliRunner()
        result = runner.invoke(cli, ["analyze", "/nonexistent/file.aoe2record"])

        assert result.exit_code != 0
        assert "does not exist" in result.output.lower() or "Error" in result.output

    def test_analyze_generates_markdown(self, tmp_path: Path) -> None:
        """Test that analyze generates valid markdown output with real data."""
        # Create a deterministic JSON replay fixture
        replay_data = {
            "duration_seconds": 900.0,
            "players": [
                {
                    "player_id": 0,
                    "player_name": "TestPlayer",
                    "civilization": "britons",
                    "color": "red",
                    "score": 100,
                    "won": True,
                }
            ],
            "age_events": [
                {
                    "timestamp": 120.0,
                    "player_id": 0,
                    "target_age": "feudal_age",
                    "event_type": "age_research",
                },
                {
                    "timestamp": 180.0,
                    "player_id": 0,
                    "target_age": "feudal_age",
                    "event_type": "age_arrival",
                },
            ],
            "queue_commands": [
                {
                    "timestamp": 60.0,
                    "player_id": 0,
                    "building_id": 1,
                    "unit_type": "villager",
                },
                {
                    "timestamp": 90.0,
                    "player_id": 0,
                    "building_id": 1,
                    "unit_type": "villager",
                },
            ],
            "resource_samples": [
                {
                    "timestamp": 200.0,
                    "player_id": 0,
                    "resource_type": "food",
                    "amount": 600.0,
                },
                {
                    "timestamp": 300.0,
                    "player_id": 0,
                    "resource_type": "food",
                    "amount": 400.0,
                },
            ],
        }
        
        import json
        replay_file = tmp_path / "test.json"
        replay_file.write_text(json.dumps(replay_data))

        runner = CliRunner()
        result = runner.invoke(cli, ["analyze", str(replay_file)])

        assert result.exit_code == 0
        # Should contain markdown headers and real parsed metrics
        assert "# Coaching Card: TestPlayer" in result.output
        assert "## Age Timings vs. Benchmarks" in result.output
        assert "Feudal Age" in result.output
        assert "## Town Center Cadence" in result.output
        assert "## Resource Float Spikes" in result.output