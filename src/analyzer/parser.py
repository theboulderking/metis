"""Metis Replay Parser - Timeline Models & Binary Adapter.

Pydantic v2 models for structured replay data and ingestion from
JSON dumps or .aoe2record binary files (via mgz-fast or mgz).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator


class AgeEvent(BaseModel):
    """Age transition event in the match timeline."""

    timestamp: float = Field(..., description="Seconds since game start")
    player_id: int = Field(..., description="Player identifier")
    target_age: str = Field(..., description="Target age (e.g., 'feudal_age')")
    event_type: str = Field(..., description="'age_research' or 'age_arrival'")


class QueueCommand(BaseModel):
    """Villager queue command event."""

    timestamp: float = Field(..., description="Seconds since game start")
    player_id: int = Field(..., description="Player identifier")
    building_id: int = Field(..., description="Town Center or stable ID")
    unit_type: str = Field(..., description="Unit type (e.g., 'villager')")


class ResourceSample(BaseModel):
    """Resource float sample at a point in time."""

    timestamp: float = Field(..., description="Seconds since game start")
    player_id: int = Field(..., description="Player identifier")
    resource_type: str = Field(..., description="'food', 'wood', 'gold', or 'stone'")
    amount: float = Field(..., description="Current resource amount")


class PlayerSummary(BaseModel):
    """Summary of a player's performance in the match."""

    player_id: int = Field(..., description="Player identifier")
    player_name: str = Field(..., description="Display name")
    civilization: str = Field(..., description="Civilization (e.g., 'britons')")
    color: str = Field(..., description="Player color (e.g., 'red')")
    score: int = Field(default=0, description="Final score")
    won: bool = Field(default=False, description="Whether player won")


class MatchTimeline(BaseModel):
    """Complete match timeline with all events and metadata."""

    duration_seconds: float = Field(..., description="Total match duration")
    players: list[PlayerSummary] = Field(default_factory=list, description="Player summaries")
    age_events: list[AgeEvent] = Field(default_factory=list, description="Age transition events")
    queue_commands: list[QueueCommand] = Field(default_factory=list, description="Villager queue events")
    resource_samples: list[ResourceSample] = Field(default_factory=list, description="Resource samples")

    @field_validator("duration_seconds")
    @classmethod
    def validate_duration(cls, v: float) -> float:
        """Ensure duration is non-negative."""
        if v < 0:
            raise ValueError("duration_seconds must be non-negative")
        return v

    def get_events_for_player(self, player_id: int) -> dict[str, list[Any]]:
        """Get all events for a specific player, grouped by type."""
        return {
            "age_events": [e for e in self.age_events if e.player_id == player_id],
            "queue_commands": [e for e in self.queue_commands if e.player_id == player_id],
            "resource_samples": [e for e in self.resource_samples if e.player_id == player_id],
        }

    def get_player(self, player_id: int) -> PlayerSummary | None:
        """Get player summary by ID."""
        for p in self.players:
            if p.player_id == player_id:
                return p
        return None


def _load_json_replay(path: Path) -> MatchTimeline:
    """Load a structured JSON replay dump."""
    if not path.exists():
        raise FileNotFoundError(f"Replay file not found: {path}")

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON in replay file {path}: {e}") from e

    return MatchTimeline.model_validate(data)


def _load_mgz_fast(path: Path) -> MatchTimeline:
    """Load .aoe2record via mgz-fast CLI."""
    if not shutil.which("mgz-fast"):
        raise RuntimeError(
            "mgz-fast CLI not found on PATH. "
            "Install it with: pip install mgz-fast"
        )

    try:
        result = subprocess.run(
            ["mgz-fast", "-o", "json", str(path)],
            capture_output=True,
            text=True,
            check=True,
        )
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"mgz-fast failed to parse {path}: {e.stderr}") from e

    data = json.loads(result.stdout)
    return MatchTimeline.model_validate(data)


def _load_mgz_python(path: Path) -> MatchTimeline:
    """Load .aoe2record via Python mgz library."""
    try:
        import mgz  # type: ignore[import-untyped]
    except ImportError:
        raise RuntimeError(
            "Python mgz library not installed. "
            "Install it with: pip install mgz"
        ) from None

    try:
        with mgz.open(path) as game:
            # Extract basic metadata and events
            data = {
                "duration_seconds": game.duration,
                "players": [],
                "age_events": [],
                "queue_commands": [],
                "resource_samples": [],
            }

            # Extract player info
            for player in game.players:
                data["players"].append({
                    "player_id": player.id,
                    "player_name": player.name,
                    "civilization": player.civilization,
                    "color": player.color,
                    "score": player.score,
                    "won": player.won,
                })

            # Note: Full event extraction from mgz requires iterating through
            # game events, which is complex and depends on mgz version.
            # This is a minimal implementation for basic compatibility.

            return MatchTimeline.model_validate(data)

    except Exception as e:
        raise RuntimeError(f"Failed to parse {path} with mgz: {e}") from e


def load_replay(path: Path) -> MatchTimeline:
    """Load a replay file and return a MatchTimeline.

    Supports:
    - .json files: Structured JSON replay dumps (for deterministic testing)
    - .aoe2record files: Binary AoE2: DE replay files (requires mgz-fast or mgz)

    Args:
        path: Path to the replay file

    Returns:
        MatchTimeline with all events and metadata

    Raises:
        FileNotFoundError: If the file does not exist
        ValueError: If the JSON is invalid or Pydantic validation fails
        RuntimeError: If binary parsing tools are not available or parsing fails
    """
    if not path.exists():
        raise FileNotFoundError(f"Replay file not found: {path}")

    suffix = path.suffix.lower()

    if suffix == ".json":
        return _load_json_replay(path)
    elif suffix == ".aoe2record":
        # Try mgz-fast CLI first, then Python mgz library
        try:
            return _load_mgz_fast(path)
        except RuntimeError as e:
            if "mgz-fast CLI not found" in str(e):
                return _load_mgz_python(path)
            raise
    else:
        raise ValueError(
            f"Unsupported replay format: {suffix}. "
            f"Supported formats: .json, .aoe2record"
        )
