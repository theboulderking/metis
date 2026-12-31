"""End-to-end Click CliRunner tests for metis benchmark and metis tune CLI commands.

Covers both commands and error paths including:
- Successful benchmark runs with mock runner
- Successful tune runs with mock runner
- Error paths for missing profiles
- Error paths for invalid runner options
- Error paths for missing replay-dir when required
"""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from compiler.build import cli


@pytest.fixture
def runner() -> CliRunner:
    """Provide a Click CliRunner instance."""
    return CliRunner()


@pytest.fixture
def sample_profiles(tmp_path: Path) -> list[Path]:
    """Create sample profile YAML files for testing."""
    profiles_dir = tmp_path / "configs" / "personalities"
    profiles_dir.mkdir(parents=True)

    # Create a minimal valid profile
    profile_content = """name: test_profile
description: Test profile for CLI testing
tone: neutral
"""
    profile1 = profiles_dir / "test_profile1.yaml"
    profile1.write_text(profile_content, encoding="utf-8")

    profile2 = profiles_dir / "test_profile2.yaml"
    profile2.write_text(profile_content.replace("test_profile", "test_profile2"), encoding="utf-8")

    return [profile1, profile2]


class TestBenchmarkCommand:
    """Tests for the metis benchmark CLI command."""

    def test_benchmark_success_with_mock_runner(self, runner: CliRunner, sample_profiles: list[Path]) -> None:
        """Test successful benchmark run with mock runner."""
        result = runner.invoke(
            cli,
            [
                "benchmark",
                str(sample_profiles[0]),
                str(sample_profiles[1]),
                "--rounds",
                "1",
                "--seed",
                "42",
                "--runner",
                "mock",
                "--output-dir",
                "/tmp/test_benchmark_output",
            ],
        )
        assert result.exit_code == 0
        assert "Tournament Leaderboard" in result.output
        assert "Artifacts written to" in result.output

    def test_benchmark_error_missing_profiles(self, runner: CliRunner) -> None:
        """Test benchmark error when profiles don't exist."""
        result = runner.invoke(
            cli,
            [
                "benchmark",
                "nonexistent_profile1",
                "nonexistent_profile2",
                "--runner",
                "mock",
            ],
        )
        assert result.exit_code == 1
        assert "Error: Profile not found" in result.output

    def test_benchmark_error_replay_dir_required(self, runner: CliRunner, sample_profiles: list[Path]) -> None:
        """Test benchmark error when replay-dir runner used without --replay-dir."""
        result = runner.invoke(
            cli,
            [
                "benchmark",
                str(sample_profiles[0]),
                str(sample_profiles[1]),
                "--runner",
                "replay-dir",
            ],
        )
        assert result.exit_code == 1
        assert "--replay-dir required" in result.output

    def test_benchmark_invalid_runner_choice(self, runner: CliRunner, sample_profiles: list[Path]) -> None:
        """Test benchmark error with invalid runner choice."""
        result = runner.invoke(
            cli,
            [
                "benchmark",
                str(sample_profiles[0]),
                str(sample_profiles[1]),
                "--runner",
                "invalid_runner",
            ],
        )
        assert result.exit_code != 0
        assert "Invalid value" in result.output or "invalid_choice" in result.output.lower()

    def test_benchmark_creates_output_files(self, runner: CliRunner, sample_profiles: list[Path], tmp_path: Path) -> None:
        """Test that benchmark creates JSON and Markdown output files."""
        output_dir = tmp_path / "benchmark_output"
        result = runner.invoke(
            cli,
            [
                "benchmark",
                str(sample_profiles[0]),
                str(sample_profiles[1]),
                "--runner",
                "mock",
                "--output-dir",
                str(output_dir),
            ],
        )
        assert result.exit_code == 0
        assert (output_dir / "benchmark.json").exists()
        assert (output_dir / "benchmark.md").exists()


class TestTuneCommand:
    """Tests for the metis tune CLI command."""

    def test_tune_success_with_mock_runner(self, runner: CliRunner, sample_profiles: list[Path], tmp_path: Path) -> None:
        """Test successful tune run with mock runner."""
        # Create a minimal tuning space file
        tuning_space = tmp_path / "tuning_space.yaml"
        tuning_space.write_text(
            """core_macro:
  gatherer_sn1:
    min: 0.30
    max: 0.90
    step: 0.05
""",
            encoding="utf-8",
        )

        result = runner.invoke(
            cli,
            [
                "tune",
                str(sample_profiles[0]),
                "--generations",
                "1",
                "--population",
                "2",
                "--seed",
                "42",
                "--space",
                str(tuning_space),
                "--runner",
                "mock",
                "--output-dir",
                str(tmp_path / "tune_output"),
            ],
        )
        assert result.exit_code == 0
        assert "Tuning complete" in result.output
        assert "Best score" in result.output

    def test_tune_error_missing_profile(self, runner: CliRunner) -> None:
        """Test tune error when base profile doesn't exist."""
        result = runner.invoke(
            cli,
            [
                "tune",
                "nonexistent_profile",
                "--runner",
                "mock",
            ],
        )
        assert result.exit_code == 1
        assert "Error: Profile not found" in result.output

    def test_tune_error_missing_tuning_space(self, runner: CliRunner, sample_profiles: list[Path]) -> None:
        """Test tune error when tuning space file doesn't exist."""
        result = runner.invoke(
            cli,
            [
                "tune",
                str(sample_profiles[0]),
                "--space",
                "/nonexistent/tuning_space.yaml",
                "--runner",
                "mock",
            ],
        )
        assert result.exit_code == 1
        assert "Error loading tuning space" in result.output

    def test_tune_error_replay_dir_required(self, runner: CliRunner, sample_profiles: list[Path]) -> None:
        """Test tune error when replay-dir runner used without --replay-dir."""
        result = runner.invoke(
            cli,
            [
                "tune",
                str(sample_profiles[0]),
                "--runner",
                "replay-dir",
            ],
        )
        assert result.exit_code == 1
        assert "--replay-dir required" in result.output

    def test_tune_creates_output_files(self, runner: CliRunner, sample_profiles: list[Path], tmp_path: Path) -> None:
        """Test that tune creates YAML and Markdown output files."""
        tuning_space = tmp_path / "tuning_space.yaml"
        tuning_space.write_text(
            """core_macro:
  gatherer_sn1:
    min: 0.30
    max: 0.90
    step: 0.05
""",
            encoding="utf-8",
        )

        output_dir = tmp_path / "tune_output"
        result = runner.invoke(
            cli,
            [
                "tune",
                str(sample_profiles[0]),
                "--generations",
                "1",
                "--population",
                "2",
                "--space",
                str(tuning_space),
                "--runner",
                "mock",
                "--output-dir",
                str(output_dir),
            ],
        )
        assert result.exit_code == 0
        assert (output_dir / "test_profile1_tuned.yaml").exists()
        assert (output_dir / "tuning_summary.md").exists()

    def test_tune_invalid_runner_choice(self, runner: CliRunner, sample_profiles: list[Path]) -> None:
        """Test tune error with invalid runner choice."""
        result = runner.invoke(
            cli,
            [
                "tune",
                str(sample_profiles[0]),
                "--runner",
                "invalid_runner",
            ],
        )
        assert result.exit_code != 0
        assert "Invalid value" in result.output or "invalid_choice" in result.output.lower()


class TestCLIIntegration:
    """Integration tests for CLI command registration and help output."""

    def test_cli_help_shows_benchmark(self, runner: CliRunner) -> None:
        """Test that CLI help shows benchmark command."""
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "benchmark" in result.output

    def test_cli_help_shows_tune(self, runner: CliRunner) -> None:
        """Test that CLI help shows tune command."""
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "tune" in result.output

    def test_benchmark_help(self, runner: CliRunner) -> None:
        """Test benchmark command help output."""
        result = runner.invoke(cli, ["benchmark", "--help"])
        assert result.exit_code == 0
        assert "--rounds" in result.output
        assert "--seed" in result.output
        assert "--runner" in result.output

    def test_tune_help(self, runner: CliRunner) -> None:
        """Test tune command help output."""
        result = runner.invoke(cli, ["tune", "--help"])
        assert result.exit_code == 0
        assert "--generations" in result.output
        assert "--population" in result.output
        assert "--space" in result.output
