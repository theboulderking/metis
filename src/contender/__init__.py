"""Metis Contender Engine - Pluggable MatchRunner implementations.

Provides typed models and runner protocols for automated AI-vs-AI benchmark
matches and hyperparameter tuning (Phase 4).
"""

from .ladder import (
    ContenderStanding,
    TournamentReport,
    TournamentRunner,
    calculate_composite_score,
    expected_score,
    export_json,
    export_markdown,
    update_elo,
)
from .runner import (
    ContenderSpec,
    ExternalCommandRunner,
    MatchResult,
    MatchRunner,
    MockMatchRunner,
    ReplayDirRunner,
)

__all__ = [
    "ContenderSpec",
    "ContenderStanding",
    "ExternalCommandRunner",
    "MatchResult",
    "MatchRunner",
    "MockMatchRunner",
    "ReplayDirRunner",
    "TournamentReport",
    "TournamentRunner",
    "calculate_composite_score",
    "expected_score",
    "export_json",
    "export_markdown",
    "update_elo",
]
