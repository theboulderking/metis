"""Metis Contender Engine - Pluggable MatchRunner implementations.

Provides typed models and runner protocols for automated AI-vs-AI benchmark
matches and hyperparameter tuning (Phase 4).
"""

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
    "ExternalCommandRunner",
    "MatchResult",
    "MatchRunner",
    "MockMatchRunner",
    "ReplayDirRunner",
]
