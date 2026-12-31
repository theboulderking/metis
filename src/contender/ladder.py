"""Metis Contender Engine - Tournament Scheduler, Elo Ladder, and Leaderboard Export.

Provides Pydantic v2 models for contender standings and tournament reports,
standard Elo rating calculations, composite fitness scoring, and a
TournamentRunner supporting round-robin and head-to-head schedules with
P1/P2 side-swapping across rounds.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass

from pydantic import BaseModel, Field

from contender.runner import ContenderSpec, MatchResult, MatchRunner

# --- Pydantic v2 Models ---


class ContenderStanding(BaseModel):
    """Standing for a single contender in the tournament ladder.

    Attributes:
        name: Contender display name.
        elo: Current Elo rating.
        wins: Number of wins.
        losses: Number of losses.
        draws: Number of draws.
        win_rate: Win rate as a percentage (0.0-100.0).
        avg_duration_sec: Average match duration in seconds.
        composite_score: Composite fitness score combining Elo and eco/timing metrics.
    """

    name: str = Field(..., description="Contender display name")
    elo: float = Field(default=1200.0, description="Current Elo rating")
    wins: int = Field(default=0, description="Number of wins")
    losses: int = Field(default=0, description="Number of losses")
    draws: int = Field(default=0, description="Number of draws")
    win_rate: float = Field(default=0.0, description="Win rate percentage (0.0-100.0)")
    avg_duration_sec: float = Field(default=0.0, description="Average match duration in seconds")
    composite_score: float = Field(default=0.0, description="Composite fitness score")


class TournamentReport(BaseModel):
    """Complete tournament report with standings and match history.

    Attributes:
        standings: List of contender standings sorted by composite score.
        matches: List of match results.
        seed: Random seed used for the tournament.
        rounds: Number of rounds played.
    """

    standings: list[ContenderStanding] = Field(
        default_factory=list, description="Contender standings sorted by composite score"
    )
    matches: list[MatchResult] = Field(
        default_factory=list, description="List of match results"
    )
    seed: int = Field(default=0, description="Random seed used for the tournament")
    rounds: int = Field(default=0, description="Number of rounds played")


# --- Elo Rating System ---


def expected_score(rating_a: float, rating_b: float) -> float:
    """Calculate expected score for player A against player B.

    Args:
        rating_a: Elo rating of player A.
        rating_b: Elo rating of player B.

    Returns:
        Expected score between 0.0 and 1.0.
    """
    return 1.0 / (1.0 + math.pow(10.0, (rating_b - rating_a) / 400.0))


def update_elo(
    rating_a: float,
    rating_b: float,
    score_a: float,
    k_factor: float = 32.0,
) -> tuple[float, float]:
    """Update Elo ratings after a match.

    Args:
        rating_a: Current Elo rating of player A.
        rating_b: Current Elo rating of player B.
        score_a: Score for player A (1.0 for win, 0.5 for draw, 0.0 for loss).
        k_factor: K-factor for rating volatility (default 32.0).

    Returns:
        Tuple of (new_rating_a, new_rating_b).
    """
    exp_a = expected_score(rating_a, rating_b)
    exp_b = expected_score(rating_b, rating_a)

    new_rating_a = rating_a + k_factor * (score_a - exp_a)
    new_rating_b = rating_b + k_factor * ((1.0 - score_a) - exp_b)

    return new_rating_a, new_rating_b


def calculate_composite_score(
    elo: float,
    win_rate: float,
    avg_duration_sec: float,
    eco_bonus: float = 0.0,
) -> float:
    """Calculate composite fitness score combining Elo, win rate, and eco/timing metrics.

    The composite score is a weighted combination of:
    - Elo rating (normalized to 0-1000 scale)
    - Win rate (0-100%)
    - Eco/timing bonus (lower duration is better, up to 100 bonus points)

    Args:
        elo: Current Elo rating.
        win_rate: Win rate percentage (0.0-100.0).
        avg_duration_sec: Average match duration in seconds.
        eco_bonus: Additional eco bonus points (default 0.0).

    Returns:
        Composite fitness score.
    """
    # Normalize Elo to 0-1000 scale (assuming 400-2000 range)
    elo_normalized = max(0.0, min(1000.0, (elo - 400.0) / 1.6))

    # Eco bonus: shorter matches are better (up to 100 points)
    # Assuming 1800s (30 min) is a good match duration
    eco_score = max(0.0, min(100.0, (1800.0 - avg_duration_sec) / 18.0))

    # Weighted combination
    composite = (
        elo_normalized * 0.5
        + win_rate * 0.3
        + eco_score * 0.2
        + eco_bonus
    )

    return round(composite, 2)


# --- Tournament Runner ---


@dataclass
class _Matchup:
    """Internal representation of a match pairing."""

    contender_a: ContenderSpec
    contender_b: ContenderSpec
    round_num: int
    side_swapped: bool = False


class TournamentRunner:
    """Tournament scheduler supporting round-robin and head-to-head schedules.

    Implements P1/P2 side-swapping across rounds to eliminate side bias.
    """

    def __init__(
        self,
        runner: MatchRunner,
        k_factor: float = 32.0,
        initial_elo: float = 1200.0,
    ) -> None:
        """Initialize the TournamentRunner.

        Args:
            runner: MatchRunner instance for executing matches.
            k_factor: K-factor for Elo rating updates (default 32.0).
            initial_elo: Initial Elo rating for all contenders (default 1200.0).
        """
        self._runner = runner
        self._k_factor = k_factor
        self._initial_elo = initial_elo
        self._standings: dict[str, ContenderStanding] = {}
        self._matches: list[MatchResult] = []
        self._seed: int = 0

    def _init_standings(self, contenders: list[ContenderSpec]) -> None:
        """Initialize standings for all contenders."""
        self._standings = {
            c.name: ContenderStanding(
                name=c.name,
                elo=self._initial_elo,
                wins=0,
                losses=0,
                draws=0,
                win_rate=0.0,
                avg_duration_sec=0.0,
                composite_score=0.0,
            )
            for c in contenders
        }

    def _update_standings(self, result: MatchResult) -> None:
        """Update standings based on match result."""
        name_a = result.contender_a
        name_b = result.contender_b

        if name_a not in self._standings or name_b not in self._standings:
            return

        standing_a = self._standings[name_a]
        standing_b = self._standings[name_b]

        # Determine scores
        if result.winner == "a":
            score_a = 1.0
        elif result.winner == "b":
            score_a = 0.0
        else:
            score_a = 0.5

        # Update Elo ratings
        new_elo_a, new_elo_b = update_elo(
            standing_a.elo,
            standing_b.elo,
            score_a,
            self._k_factor,
        )

        # Update win/loss/draw counts
        if result.winner == "a":
            standing_a.wins += 1
            standing_b.losses += 1
        elif result.winner == "b":
            standing_b.wins += 1
            standing_a.losses += 1
        else:
            standing_a.draws += 1
            standing_b.draws += 1

        # Update Elo
        standing_a.elo = round(new_elo_a, 2)
        standing_b.elo = round(new_elo_b, 2)

        # Update win rates
        total_a = standing_a.wins + standing_a.losses + standing_a.draws
        total_b = standing_b.wins + standing_b.losses + standing_b.draws
        standing_a.win_rate = round((standing_a.wins / total_a) * 100.0, 2) if total_a > 0 else 0.0
        standing_b.win_rate = round((standing_b.wins / total_b) * 100.0, 2) if total_b > 0 else 0.0

        # Update average durations
        standing_a.avg_duration_sec = round(
            (standing_a.avg_duration_sec * (total_a - 1) + result.duration_sec) / total_a,
            2,
        ) if total_a > 0 else result.duration_sec
        standing_b.avg_duration_sec = round(
            (standing_b.avg_duration_sec * (total_b - 1) + result.duration_sec) / total_b,
            2,
        ) if total_b > 0 else result.duration_sec

        # Update composite scores
        standing_a.composite_score = calculate_composite_score(
            standing_a.elo,
            standing_a.win_rate,
            standing_a.avg_duration_sec,
        )
        standing_b.composite_score = calculate_composite_score(
            standing_b.elo,
            standing_b.win_rate,
            standing_b.avg_duration_sec,
        )

    def run_round_robin(
        self,
        contenders: list[ContenderSpec],
        seed: int = 0,
    ) -> TournamentReport:
        """Run a round-robin tournament where every contender plays every other.

        Implements P1/P2 side-swapping across rounds to eliminate side bias.

        Args:
            contenders: List of contenders to include in the tournament.
            seed: Random seed for deterministic behavior.

        Returns:
            TournamentReport with standings and match history.
        """
        if len(contenders) < 2:
            raise ValueError("Round-robin requires at least 2 contenders")

        self._seed = seed
        self._init_standings(contenders)
        self._matches = []

        n = len(contenders)
        rounds = n - 1
        matches_per_round = n // 2

        # Generate round-robin schedule using circle method
        schedule: list[list[tuple[int, int]]] = []
        contenders_list = list(range(n))

        for r in range(rounds):
            round_matches = []
            for i in range(matches_per_round):
                a_idx = contenders_list[i]
                b_idx = contenders_list[n - 1 - i]
                round_matches.append((a_idx, b_idx))
            schedule.append(round_matches)

            # Rotate (keep first element fixed)
            contenders_list = [contenders_list[0]] + contenders_list[-1:] + contenders_list[1:-1]

        # Execute matches with side-swapping
        for round_num, round_matches in enumerate(schedule, start=1):
            for match_idx, (a_idx, b_idx) in enumerate(round_matches):
                # Side-swap: alternate which contender is P1/P2 based on round and match index
                side_swapped = (round_num + match_idx) % 2 == 1

                if side_swapped:
                    contender_a = contenders[b_idx]
                    contender_b = contenders[a_idx]
                else:
                    contender_a = contenders[a_idx]
                    contender_b = contenders[b_idx]

                # Run match
                result = self._runner.run_match(
                    contender_a,
                    contender_b,
                    seed=seed + round_num * 100 + match_idx,
                )

                self._matches.append(result)
                self._update_standings(result)

        # Sort standings by composite score descending
        sorted_standings = sorted(
            self._standings.values(),
            key=lambda s: s.composite_score,
            reverse=True,
        )

        return TournamentReport(
            standings=sorted_standings,
            matches=self._matches,
            seed=seed,
            rounds=rounds,
        )

    def run_head_to_head(
        self,
        contender_a: ContenderSpec,
        contender_b: ContenderSpec,
        num_matches: int = 1,
        seed: int = 0,
    ) -> TournamentReport:
        """Run head-to-head matches between two contenders.

        Implements P1/P2 side-swapping across matches to eliminate side bias.

        Args:
            contender_a: First contender.
            contender_b: Second contender.
            num_matches: Number of matches to play (default 1).
            seed: Random seed for deterministic behavior.

        Returns:
            TournamentReport with standings and match history.
        """
        if num_matches < 1:
            raise ValueError("Head-to-head requires at least 1 match")

        self._seed = seed
        self._init_standings([contender_a, contender_b])
        self._matches = []

        for match_num in range(1, num_matches + 1):
            # Side-swap: alternate which contender is P1/P2 based on match number
            side_swapped = match_num % 2 == 0

            if side_swapped:
                a, b = contender_b, contender_a
            else:
                a, b = contender_a, contender_b

            # Run match
            result = self._runner.run_match(
                a,
                b,
                seed=seed + match_num,
            )

            self._matches.append(result)
            self._update_standings(result)

        # Sort standings by composite score descending
        sorted_standings = sorted(
            self._standings.values(),
            key=lambda s: s.composite_score,
            reverse=True,
        )

        return TournamentReport(
            standings=sorted_standings,
            matches=self._matches,
            seed=seed,
            rounds=num_matches,
        )


# --- Leaderboard Exporters ---


def export_json(report: TournamentReport, path: str | None = None) -> str:
    """Export tournament report to JSON format.

    Args:
        report: TournamentReport to export.
        path: Optional file path to write JSON. If None, returns JSON string.

    Returns:
        JSON string representation of the report.
    """
    data = {
        "seed": report.seed,
        "rounds": report.rounds,
        "standings": [
            {
                "name": s.name,
                "elo": s.elo,
                "wins": s.wins,
                "losses": s.losses,
                "draws": s.draws,
                "win_rate": s.win_rate,
                "avg_duration_sec": s.avg_duration_sec,
                "composite_score": s.composite_score,
            }
            for s in report.standings
        ],
        "matches": [
            {
                "contender_a": m.contender_a,
                "contender_b": m.contender_b,
                "winner": m.winner,
                "duration_sec": m.duration_sec,
                "score_a": m.score_a,
                "score_b": m.score_b,
            }
            for m in report.matches
        ],
    }

    json_str = json.dumps(data, indent=2)

    if path:
        with open(path, "w", encoding="utf-8") as f:
            f.write(json_str)

    return json_str


def export_markdown(report: TournamentReport, path: str | None = None) -> str:
    """Export tournament report to Markdown format.

    Args:
        report: TournamentReport to export.
        path: Optional file path to write Markdown. If None, returns Markdown string.

    Returns:
        Markdown string representation of the report.
    """
    lines = [
        "# Tournament Leaderboard",
        "",
        f"**Seed:** {report.seed}  ",
        f"**Rounds:** {report.rounds}",
        "",
        "## Standings",
        "",
        "| Rank | Name | Elo | W | L | D | Win Rate | Avg Duration | Composite Score |",
        "|------|------|-----|---|---|---|----------|--------------|-----------------|",
    ]

    for rank, standing in enumerate(report.standings, start=1):
        lines.append(
            f"| {rank} | {standing.name} | {standing.elo:.2f} | {standing.wins} | "
            f"{standing.losses} | {standing.draws} | {standing.win_rate:.1f}% | "
            f"{standing.avg_duration_sec:.1f}s | {standing.composite_score:.2f} |"
        )

    lines.extend(["", "## Match History", ""])

    for i, match in enumerate(report.matches, start=1):
        winner_name = (
            match.contender_a
            if match.winner == "a"
            else match.contender_b
            if match.winner == "b"
            else "Draw"
        )
        lines.append(
            f"{i}. **{match.contender_a}** vs **{match.contender_b}** — "
            f"Winner: **{winner_name}** ({match.duration_sec:.1f}s)"
        )

    markdown_str = "\n".join(lines)

    if path:
        with open(path, "w", encoding="utf-8") as f:
            f.write(markdown_str)

    return markdown_str


__all__ = [
    "ContenderStanding",
    "TournamentReport",
    "TournamentRunner",
    "calculate_composite_score",
    "expected_score",
    "export_json",
    "export_markdown",
    "update_elo",
]