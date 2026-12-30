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

from analyzer.report import (
    Leak,
    MatchHeader,
    ReplayMetrics,
    ResourceFloat,
    TCCadence,
    UptimeMetric,
    format_duration,
    render_coaching_card,
)
from compiler.build import cli


@pytest.fixture
def sample_metrics() -> ReplayMetrics:
    """Create sample replay metrics for testing."""
    return ReplayMetrics(
        header=MatchHeader(
            player_name="TestPlayer",
            opponent_name="Opponent",
            map_name="Test Map",
            game_mode="1v1",
            duration_seconds=900,
            result="victory",
        ),
        uptime_metrics=[
            UptimeMetric(unit_type="Villager", uptime_percent=85.0, benchmark_percent=80.0),
            UptimeMetric(unit_type="Archer", uptime_percent=70.0, benchmark_percent=75.0),
        ],
        tc_cadence=TCCadence(
            tc_count=4,
            avg_build_time_seconds=120.0,
            benchmark_build_time_seconds=100.0,
            efficiency_percent=83.3,
        ),
        resource_float=ResourceFloat(
            food_avg=500.0,
            wood_avg=300.0,
            gold_avg=200.0,
            stone_avg=100.0,
            storage_limits={"food": 1000, "wood": 1000, "gold": 1000, "stone": 1000},
        ),
        leaks=[
            Leak(resource_type="Wood", leak_amount=500.0, severity="critical"),
            Leak(resource_type="Gold", leak_amount=200.0, severity="warning"),
            Leak(resource_type="Food", leak_amount=100.0, severity="info"),
        ],
    )


class TestRenderCoachingCard:
    """Tests for render_coaching_card function."""

    def test_renders_match_header(self, sample_metrics: ReplayMetrics) -> None:
        """Test that match header is rendered correctly."""
        card = render_coaching_card(sample_metrics)

        assert "# Coaching Card: TestPlayer" in card
        assert "**Map:** Test Map" in card
        assert "**Mode:** 1v1" in card
        assert "**Duration:** 15m" in card
        assert "**Result:** victory" in card

    def test_renders_uptime_table(self, sample_metrics: ReplayMetrics) -> None:
        """Test that uptime table is rendered with benchmarks."""
        card = render_coaching_card(sample_metrics)

        assert "## Uptime vs. Benchmarks" in card
        assert "| Unit Type | Uptime | Benchmark | Status |" in card
        assert "| Villager | 85.0% | 80.0% | ✅ |" in card
        assert "| Archer | 70.0% | 75.0% | ⚠️ |" in card

    def test_renders_tc_cadence(self, sample_metrics: ReplayMetrics) -> None:
        """Test that TC cadence section is rendered."""
        card = render_coaching_card(sample_metrics)

        assert "## Town Center Cadence" in card
        assert "**TC Count:** 4" in card
        assert "**Avg Build Time:** 120.0s" in card
        assert "**Efficiency:** 83.3%" in card

    def test_renders_resource_floats(self, sample_metrics: ReplayMetrics) -> None:
        """Test that resource floats section is rendered."""
        card = render_coaching_card(sample_metrics)

        assert "## Resource Floats" in card
        assert "| Resource | Avg Float | Storage Limit |" in card
        assert "| Food | 500 | 1000 |" in card
        assert "| Wood | 300 | 1000 |" in card

    def test_renders_top_2_leaks(self, sample_metrics: ReplayMetrics) -> None:
        """Test that only top 2 leaks are shown."""
        card = render_coaching_card(sample_metrics)

        assert "## Top 2 Leaks" in card
        assert "1. 🔴 **Wood**: 500 leaked" in card
        assert "2. 🟡 **Gold**: 200 leaked" in card
        # Food leak (100) should not be shown as it's not in top 2
        assert "Food" not in card.split("## Top 2 Leaks")[1]

    def test_handles_empty_metrics(self) -> None:
        """Test rendering with minimal metrics."""
        metrics = ReplayMetrics(
            header=MatchHeader(
                player_name="Minimal",
                opponent_name="Opp",
                map_name="Map",
                game_mode="1v1",
                duration_seconds=60,
                result="defeat",
            ),
        )
        card = render_coaching_card(metrics)

        assert "# Coaching Card: Minimal" in card
        assert "**Result:** defeat" in card
        # Should not have TC cadence or resource sections
        assert "## Town Center Cadence" not in card
        assert "## Resource Floats" not in card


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
        """Test that analyze generates valid markdown output."""
        # Create a dummy replay file
        replay_file = tmp_path / "test.aoe2record"
        replay_file.write_text("dummy")

        runner = CliRunner()
        result = runner.invoke(cli, ["analyze", str(replay_file)])

        assert result.exit_code == 0
        # Should contain markdown headers
        assert "# Coaching Card" in result.output
        assert "## Uptime vs. Benchmarks" in result.output

    def test_analyze_with_player_option(self, tmp_path: Path) -> None:
        """Test that analyze respects --player option."""
        replay_file = tmp_path / "test.aoe2record"
        replay_file.write_text("dummy")

        runner = CliRunner()
        result = runner.invoke(cli, ["analyze", str(replay_file), "--player", "CustomPlayer"])

        assert result.exit_code == 0
        assert "CustomPlayer" in result.output

    def test_analyze_with_output_file(self, tmp_path: Path) -> None:
        """Test that analyze writes to output file when specified."""
        replay_file = tmp_path / "test.aoe2record"
        replay_file.write_text("dummy")
        output_file = tmp_path / "coaching.md"

        runner = CliRunner()
        result = runner.invoke(
            cli, ["analyze", str(replay_file), "--output", str(output_file)]
        )

        assert result.exit_code == 0
        assert output_file.exists()
        content = output_file.read_text()
        assert "# Coaching Card" in content
        assert "Coaching card written to" in result.output

    def test_analyze_output_to_stdout(self, tmp_path: Path) -> None:
        """Test that analyze outputs to stdout by default."""
        replay_file = tmp_path / "test.aoe2record"
        replay_file.write_text("dummy")

        runner = CliRunner()
        result = runner.invoke(cli, ["analyze", str(replay_file)])

        assert result.exit_code == 0
        # Output should be in stdout, not a file
        assert "# Coaching Card" in result.output


class TestMarkdownStructure:
    """Tests for markdown structure and readability."""

    def test_card_is_concise(self, sample_metrics: ReplayMetrics) -> None:
        """Test that coaching card is concise (15-second readable)."""
        card = render_coaching_card(sample_metrics)
        lines = card.strip().split("\n")

        # Should be readable in 15 seconds - roughly 50 lines max
        assert len(lines) < 50

    def test_card_has_required_sections(self, sample_metrics: ReplayMetrics) -> None:
        """Test that card has all required sections."""
        card = render_coaching_card(sample_metrics)

        # Required sections
        assert "# Coaching Card" in card  # Header
        assert "## Uptime vs. Benchmarks" in card  # Uptime table
        assert "## Town Center Cadence" in card  # TC cadence
        assert "## Resource Floats" in card  # Resource floats
        assert "## Top 2 Leaks" in card  # Top leaks

    def test_card_uses_markdown_tables(self, sample_metrics: ReplayMetrics) -> None:
        """Test that card uses markdown tables for data."""
        card = render_coaching_card(sample_metrics)

        # Check for markdown table syntax
        assert "|" in card
        assert "---" in card or "|---" in card
