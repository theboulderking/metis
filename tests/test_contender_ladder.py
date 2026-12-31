"""Comprehensive unit tests for the Contender Engine ladder layer.

Covers Elo rating calculations, composite fitness scoring, TournamentRunner
with round-robin and head-to-head schedules, side-swapping verification,
and JSON/Markdown leaderboard exports.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from contender.ladder import (
    ContenderStanding,
    TournamentReport,
    TournamentRunner,
    calculate_composite_score,
    expected_score,
    export_json,
    export_markdown,
    update_elo,
)
from contender.runner import ContenderSpec, MatchResult
from modules.schemas import MetisConfig, PersonalityConfig

# --- Mock MatchRunner for Testing ---


class MockDeterministicRunner:
    """Deterministic mock runner for testing ladder logic."""

    def __init__(self, results: list[MatchResult] | None = None) -> None:
        self._results = results or []
        self._call_count = 0
        self._match_calls: list[tuple[str, str, int]] = []

    def run_match(
        self,
        a: ContenderSpec,
        b: ContenderSpec,
        seed: int = 0,
    ) -> MatchResult:
        """Return pre-determined results or generate deterministic results."""
        self._match_calls.append((a.name, b.name, seed))

        if self._results and self._call_count < len(self._results):
            result = self._results[self._call_count]
            self._call_count += 1
            return result

        # Default: A wins with score 100-50
        return MatchResult(
            contender_a=a.name,
            contender_b=b.name,
            winner="a",
            duration_sec=1200.0,
            score_a=100,
            score_b=50,
        )

    def get_match_calls(self) -> list[tuple[str, str, int]]:
        """Return list of (contender_a, contender_b, seed) tuples for verification."""
        return self._match_calls


# --- Fixtures ---


@pytest.fixture
def contender_a() -> ContenderSpec:
    """Create a sample ContenderSpec for contender A."""
    return ContenderSpec(
        name="coach_kids",
        profile_path="configs/personalities/coach_kids.yaml",
        config=MetisConfig(
            personality=PersonalityConfig(
                name="coach_kids",
                description="Simple coaching for kids",
                tone="friendly",
            ),
        ),
    )


@pytest.fixture
def contender_b() -> ContenderSpec:
    """Create a sample ContenderSpec for contender B."""
    return ContenderSpec(
        name="coach_adult",
        profile_path="configs/personalities/coach_adult.yaml",
        config=MetisConfig(
            personality=PersonalityConfig(
                name="coach_adult",
                description="Advanced coaching for adults",
                tone="professional",
            ),
        ),
    )


@pytest.fixture
def contender_c() -> ContenderSpec:
    """Create a sample ContenderSpec for contender C."""
    return ContenderSpec(
        name="hannibal",
        profile_path="configs/personalities/hannibal.yaml",
        config=MetisConfig(
            personality=PersonalityConfig(
                name="hannibal",
                description="Aggressive cavalry doctrine",
                tone="aggressive",
            ),
        ),
    )


@pytest.fixture
def contender_d() -> ContenderSpec:
    """Create a sample ContenderSpec for contender D."""
    return ContenderSpec(
        name="caesar",
        profile_path="configs/personalities/caesar.yaml",
        config=MetisConfig(
            personality=PersonalityConfig(
                name="caesar",
                description="Disciplined infantry doctrine",
                tone="disciplined",
            ),
        ),
    )


# --- Elo Rating Tests ---


class TestEloRating:
    """Tests for Elo rating calculation functions."""

    def test_expected_score_equal_ratings(self) -> None:
        """Test that equal ratings produce 0.5 expected score."""
        assert expected_score(1200.0, 1200.0) == pytest.approx(0.5)

    def test_expected_score_higher_rating(self) -> None:
        """Test that higher rating produces expected score > 0.5."""
        exp = expected_score(1400.0, 1200.0)
        assert exp > 0.5
        assert exp == pytest.approx(0.7597, rel=0.001)

    def test_expected_score_lower_rating(self) -> None:
        """Test that lower rating produces expected score < 0.5."""
        exp = expected_score(1200.0, 1400.0)
        assert exp < 0.5
        assert exp == pytest.approx(0.2403, rel=0.001)

    def test_expected_score_symmetry(self) -> None:
        """Test that expected scores sum to 1.0."""
        exp_a = expected_score(1300.0, 1100.0)
        exp_b = expected_score(1100.0, 1300.0)
        assert exp_a + exp_b == pytest.approx(1.0)

    def test_update_elo_win(self) -> None:
        """Test Elo update for a win."""
        new_a, new_b = update_elo(1200.0, 1200.0, 1.0, k_factor=32.0)
        assert new_a > 1200.0
        assert new_b < 1200.0
        assert new_a == pytest.approx(1216.0)
        assert new_b == pytest.approx(1184.0)

    def test_update_elo_loss(self) -> None:
        """Test Elo update for a loss."""
        new_a, new_b = update_elo(1200.0, 1200.0, 0.0, k_factor=32.0)
        assert new_a < 1200.0
        assert new_b > 1200.0
        assert new_a == pytest.approx(1184.0)
        assert new_b == pytest.approx(1216.0)

    def test_update_elo_draw(self) -> None:
        """Test Elo update for a draw."""
        new_a, new_b = update_elo(1200.0, 1200.0, 0.5, k_factor=32.0)
        assert new_a == pytest.approx(1200.0)
        assert new_b == pytest.approx(1200.0)

    def test_update_elo_upset(self) -> None:
        """Test Elo update when lower-rated player wins (upset)."""
        # Lower-rated player wins against higher-rated player
        new_a, new_b = update_elo(1100.0, 1400.0, 1.0, k_factor=32.0)
        # Lower-rated player should gain more than higher-rated loses
        gain_a = new_a - 1100.0
        loss_b = 1400.0 - new_b
        assert gain_a > 0
        assert loss_b > 0
        assert gain_a == pytest.approx(loss_b)

    def test_update_elo_custom_k_factor(self) -> None:
        """Test Elo update with custom k_factor."""
        new_a, _ = update_elo(1200.0, 1200.0, 1.0, k_factor=16.0)
        assert new_a == pytest.approx(1208.0)


# --- Composite Score Tests ---


class TestCompositeScore:
    """Tests for composite fitness score calculation."""

    def test_composite_score_basic(self) -> None:
        """Test basic composite score calculation."""
        score = calculate_composite_score(
            elo=1200.0,
            win_rate=50.0,
            avg_duration_sec=1200.0,
        )
        assert score > 0
        assert score < 1000

    def test_composite_score_high_elo(self) -> None:
        """Test composite score with high Elo."""
        score_high = calculate_composite_score(
            elo=1500.0,
            win_rate=70.0,
            avg_duration_sec=1000.0,
        )
        score_low = calculate_composite_score(
            elo=1000.0,
            win_rate=30.0,
            avg_duration_sec=1500.0,
        )
        assert score_high > score_low

    def test_composite_score_eco_bonus(self) -> None:
        """Test composite score with eco bonus."""
        score_with_bonus = calculate_composite_score(
            elo=1200.0,
            win_rate=50.0,
            avg_duration_sec=1200.0,
            eco_bonus=50.0,
        )
        score_without = calculate_composite_score(
            elo=1200.0,
            win_rate=50.0,
            avg_duration_sec=1200.0,
        )
        assert score_with_bonus > score_without

    def test_composite_score_duration_penalty(self) -> None:
        """Test that longer matches reduce composite score."""
        score_short = calculate_composite_score(
            elo=1200.0,
            win_rate=50.0,
            avg_duration_sec=900.0,
        )
        score_long = calculate_composite_score(
            elo=1200.0,
            win_rate=50.0,
            avg_duration_sec=1800.0,
        )
        assert score_short > score_long


# --- TournamentRunner Tests ---


class TestTournamentRunner:
    """Tests for TournamentRunner with round-robin and head-to-head schedules."""

    def test_round_robin_two_contenders(self, contender_a: ContenderSpec, contender_b: ContenderSpec) -> None:
        """Test round-robin with 2 contenders (1 match)."""
        runner = MockDeterministicRunner()
        tournament = TournamentRunner(runner)

        report = tournament.run_round_robin([contender_a, contender_b], seed=42)

        assert report.rounds == 1
        assert len(report.matches) == 1
        assert len(report.standings) == 2

    def test_round_robin_four_contenders(self, contender_a: ContenderSpec, contender_b: ContenderSpec,
                                        contender_c: ContenderSpec, contender_d: ContenderSpec) -> None:
        """Test round-robin with 4 contenders (3 rounds, 6 matches)."""
        runner = MockDeterministicRunner()
        tournament = TournamentRunner(runner)

        report = tournament.run_round_robin(
            [contender_a, contender_b, contender_c, contender_d],
            seed=42,
        )

        assert report.rounds == 3
        assert len(report.matches) == 6
        assert len(report.standings) == 4

    def test_round_robin_side_swapping(self, contender_a: ContenderSpec, contender_b: ContenderSpec,
                                      contender_c: ContenderSpec, contender_d: ContenderSpec) -> None:
        """Test that side-swapping occurs across rounds."""
        runner = MockDeterministicRunner()
        tournament = TournamentRunner(runner)

        tournament.run_round_robin(
            [contender_a, contender_b, contender_c, contender_d],
            seed=42,
        )

        # Verify that matches alternate sides
        calls = runner.get_match_calls()
        # Check that not all matches have the same contender as P1
        p1_names = [call[0] for call in calls]
        assert len(set(p1_names)) > 1, "Side-swapping should alternate P1/P2"

    def test_head_to_head_single_match(self, contender_a: ContenderSpec, contender_b: ContenderSpec) -> None:
        """Test head-to-head with single match."""
        runner = MockDeterministicRunner()
        tournament = TournamentRunner(runner)

        report = tournament.run_head_to_head(contender_a, contender_b, num_matches=1, seed=42)

        assert report.rounds == 1
        assert len(report.matches) == 1
        assert len(report.standings) == 2

    def test_head_to_head_multiple_matches_side_swapping(self, contender_a: ContenderSpec, contender_b: ContenderSpec) -> None:
        """Test head-to-head with multiple matches and side-swapping."""
        runner = MockDeterministicRunner()
        tournament = TournamentRunner(runner)

        report = tournament.run_head_to_head(contender_a, contender_b, num_matches=3, seed=42)

        assert report.rounds == 3
        assert len(report.matches) == 3

        # Verify side-swapping: odd matches have A as P1, even matches have B as P1
        calls = runner.get_match_calls()
        assert calls[0][0] == "coach_kids"  # Match 1: A is P1
        assert calls[1][0] == "coach_adult"  # Match 2: B is P1 (swapped)
        assert calls[2][0] == "coach_kids"  # Match 3: A is P1 (swapped back)

    def test_round_robin_standing_updates(self, contender_a: ContenderSpec, contender_b: ContenderSpec,
                                         contender_c: ContenderSpec, contender_d: ContenderSpec) -> None:
        """Test that standings are updated correctly after matches."""
        # Create specific results: A wins first, B wins second
        results = [
            MatchResult(
                contender_a="coach_kids",
                contender_b="coach_adult",
                winner="a",
                duration_sec=1000.0,
                score_a=100,
                score_b=50,
            ),
            MatchResult(
                contender_a="coach_adult",
                contender_b="coach_kids",
                winner="a",
                duration_sec=1200.0,
                score_a=100,
                score_b=50,
            ),
        ]
        runner = MockDeterministicRunner(results=results)
        tournament = TournamentRunner(runner)

        report = tournament.run_round_robin(
            [contender_a, contender_b, contender_c, contender_d],
            seed=42,
        )

        # Verify standings are updated (A should have at least 1 win)
        standings = {s.name: s for s in report.standings}
        assert standings["coach_kids"].wins >= 1
        assert standings["coach_adult"].wins >= 1

    def test_round_robin_draw_handling(self, contender_a: ContenderSpec, contender_b: ContenderSpec) -> None:
        """Test that draws are handled correctly."""
        results = [
            MatchResult(
                contender_a="coach_kids",
                contender_b="coach_adult",
                winner="draw",
                duration_sec=1500.0,
                score_a=50,
                score_b=50,
            ),
        ]
        runner = MockDeterministicRunner(results=results)
        tournament = TournamentRunner(runner)

        report = tournament.run_round_robin([contender_a, contender_b], seed=42)

        standings = {s.name: s for s in report.standings}
        assert standings["coach_kids"].draws == 1
        assert standings["coach_adult"].draws == 1
        assert standings["coach_kids"].wins == 0
        assert standings["coach_adult"].wins == 0

    def test_round_robin_insufficient_contenders(self) -> None:
        """Test that round-robin raises error with insufficient contenders."""
        runner = MockDeterministicRunner()
        tournament = TournamentRunner(runner)

        with pytest.raises(ValueError, match="at least 2 contenders"):
            tournament.run_round_robin([], seed=42)

    def test_head_to_head_insufficient_matches(self, contender_a: ContenderSpec, contender_b: ContenderSpec) -> None:
        """Test that head-to-head raises error with insufficient matches."""
        runner = MockDeterministicRunner()
        tournament = TournamentRunner(runner)

        with pytest.raises(ValueError, match="at least 1 match"):
            tournament.run_head_to_head(contender_a, contender_b, num_matches=0, seed=42)

    def test_round_robin_sorting_by_composite_score(self, contender_a: ContenderSpec, contender_b: ContenderSpec,
                                                   contender_c: ContenderSpec, contender_d: ContenderSpec) -> None:
        """Test that standings are sorted by composite score descending."""
        runner = MockDeterministicRunner()
        tournament = TournamentRunner(runner)

        report = tournament.run_round_robin(
            [contender_a, contender_b, contender_c, contender_d],
            seed=42,
        )

        # Verify standings are sorted by composite score descending
        scores = [s.composite_score for s in report.standings]
        assert scores == sorted(scores, reverse=True)


# --- Export Tests ---


class TestExports:
    """Tests for JSON and Markdown leaderboard exports."""

    def test_export_json(self, tmp_path: Path) -> None:
        """Test JSON export returns valid JSON string."""
        report = TournamentReport(
            standings=[
                ContenderStanding(
                    name="coach_kids",
                    elo=1216.0,
                    wins=1,
                    losses=0,
                    draws=0,
                    win_rate=100.0,
                    avg_duration_sec=1200.0,
                    composite_score=500.0,
                ),
            ],
            matches=[
                MatchResult(
                    contender_a="coach_kids",
                    contender_b="coach_adult",
                    winner="a",
                    duration_sec=1200.0,
                    score_a=100,
                    score_b=50,
                ),
            ],
            seed=42,
            rounds=1,
        )

        json_str = export_json(report)
        data = json.loads(json_str)

        assert data["seed"] == 42
        assert data["rounds"] == 1
        assert len(data["standings"]) == 1
        assert data["standings"][0]["name"] == "coach_kids"
        assert data["standings"][0]["elo"] == 1216.0

    def test_export_json_to_file(self, tmp_path: Path) -> None:
        """Test JSON export writes to file."""
        report = TournamentReport(
            standings=[
                ContenderStanding(
                    name="coach_kids",
                    elo=1200.0,
                    wins=0,
                    losses=0,
                    draws=0,
                    win_rate=0.0,
                    avg_duration_sec=0.0,
                    composite_score=0.0,
                ),
            ],
            matches=[],
            seed=0,
            rounds=0,
        )

        output_path = tmp_path / "leaderboard.json"
        export_json(report, str(output_path))

        assert output_path.exists()
        data = json.loads(output_path.read_text())
        assert data["seed"] == 0

    def test_export_markdown(self) -> None:
        """Test Markdown export returns valid Markdown string."""
        report = TournamentReport(
            standings=[
                ContenderStanding(
                    name="coach_kids",
                    elo=1216.0,
                    wins=1,
                    losses=0,
                    draws=0,
                    win_rate=100.0,
                    avg_duration_sec=1200.0,
                    composite_score=500.0,
                ),
                ContenderStanding(
                    name="coach_adult",
                    elo=1184.0,
                    wins=0,
                    losses=1,
                    draws=0,
                    win_rate=0.0,
                    avg_duration_sec=1200.0,
                    composite_score=400.0,
                ),
            ],
            matches=[
                MatchResult(
                    contender_a="coach_kids",
                    contender_b="coach_adult",
                    winner="a",
                    duration_sec=1200.0,
                    score_a=100,
                    score_b=50,
                ),
            ],
            seed=42,
            rounds=1,
        )

        markdown = export_markdown(report)

        assert "# Tournament Leaderboard" in markdown
        assert "**Seed:** 42" in markdown
        assert "**Rounds:** 1" in markdown
        assert "| Rank | Name | Elo |" in markdown
        assert "| 1 | coach_kids | 1216.00 |" in markdown
        assert "| 2 | coach_adult | 1184.00 |" in markdown
        assert "## Match History" in markdown

    def test_export_markdown_to_file(self, tmp_path: Path) -> None:
        """Test Markdown export writes to file."""
        report = TournamentReport(
            standings=[
                ContenderStanding(
                    name="coach_kids",
                    elo=1200.0,
                    wins=0,
                    losses=0,
                    draws=0,
                    win_rate=0.0,
                    avg_duration_sec=0.0,
                    composite_score=0.0,
                ),
            ],
            matches=[],
            seed=0,
            rounds=0,
        )

        output_path = tmp_path / "leaderboard.md"
        export_markdown(report, str(output_path))

        assert output_path.exists()
        content = output_path.read_text()
        assert "# Tournament Leaderboard" in content

    def test_export_markdown_draw_handling(self) -> None:
        """Test Markdown export handles draws correctly."""
        report = TournamentReport(
            standings=[],
            matches=[
                MatchResult(
                    contender_a="coach_kids",
                    contender_b="coach_adult",
                    winner="draw",
                    duration_sec=1500.0,
                    score_a=50,
                    score_b=50,
                ),
            ],
            seed=42,
            rounds=1,
        )

        markdown = export_markdown(report)

        assert "Winner: **Draw**" in markdown


# --- Integration Tests ---


class TestIntegration:
    """Integration tests combining ladder components."""

    def test_full_round_robin_workflow(self, contender_a: ContenderSpec, contender_b: ContenderSpec,
                                      contender_c: ContenderSpec, contender_d: ContenderSpec) -> None:
        """Test full round-robin workflow with exports."""
        runner = MockDeterministicRunner()
        tournament = TournamentRunner(runner, k_factor=32.0, initial_elo=1200.0)

        report = tournament.run_round_robin(
            [contender_a, contender_b, contender_c, contender_d],
            seed=42,
        )

        # Verify report structure
        assert report.seed == 42
        assert report.rounds == 3
        assert len(report.matches) == 6
        assert len(report.standings) == 4

        # Verify all contenders have updated Elo
        for standing in report.standings:
            assert standing.elo != 1200.0 or standing.wins == 0 and standing.losses == 0

        # Export to JSON
        json_str = export_json(report)
        data = json.loads(json_str)
        assert len(data["standings"]) == 4

        # Export to Markdown
        markdown = export_markdown(report)
        assert "# Tournament Leaderboard" in markdown
        assert len(report.standings) == 4

    def test_full_head_to_head_workflow(self, contender_a: ContenderSpec, contender_b: ContenderSpec) -> None:
        """Test full head-to-head workflow with exports."""
        runner = MockDeterministicRunner()
        tournament = TournamentRunner(runner, k_factor=32.0, initial_elo=1200.0)

        report = tournament.run_head_to_head(
            contender_a,
            contender_b,
            num_matches=5,
            seed=42,
        )

        # Verify report structure
        assert report.seed == 42
        assert report.rounds == 5
        assert len(report.matches) == 5
        assert len(report.standings) == 2

        # Verify side-swapping occurred
        calls = runner.get_match_calls()
        p1_names = [call[0] for call in calls]
        assert p1_names[0] == "coach_kids"  # Match 1: A is P1
        assert p1_names[1] == "coach_adult"  # Match 2: B is P1
        assert p1_names[2] == "coach_kids"  # Match 3: A is P1
        assert p1_names[3] == "coach_adult"  # Match 4: B is P1
        assert p1_names[4] == "coach_kids"  # Match 5: A is P1