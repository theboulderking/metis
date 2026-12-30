"""Unit tests for Metis Replay Parser.

Tests JSON parsing, player filtering, missing/corrupt files,
and mocked binary adapter dispatch.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from analyzer.parser import (
    AgeEvent,
    MatchTimeline,
    PlayerSummary,
    QueueCommand,
    ResourceSample,
    load_replay,
)


@pytest.fixture
def sample_json_data() -> dict:
    """Create sample JSON data for a match timeline."""
    return {
        "duration_seconds": 1800.0,
        "players": [
            {
                "player_id": 0,
                "player_name": "Player1",
                "civilization": "britons",
                "color": "red",
                "score": 1000,
                "won": True,
            },
            {
                "player_id": 1,
                "player_name": "Player2",
                "civilization": "franks",
                "color": "blue",
                "score": 800,
                "won": False,
            },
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
            {
                "timestamp": 600.0,
                "player_id": 1,
                "target_age": "feudal_age",
                "event_type": "age_research",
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
                "timestamp": 100.0,
                "player_id": 0,
                "resource_type": "food",
                "amount": 300.0,
            },
            {
                "timestamp": 200.0,
                "player_id": 0,
                "resource_type": "wood",
                "amount": 200.0,
            },
        ],
    }


@pytest.fixture
def sample_json_file(tmp_path: Path, sample_json_data: dict) -> Path:
    """Create a temporary JSON file with sample data."""
    file_path = tmp_path / "sample_replay.json"
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(sample_json_data, f)
    return file_path


class TestPydanticModels:
    """Tests for Pydantic v2 model definitions."""

    def test_age_event_creation(self) -> None:
        """Test AgeEvent model creation."""
        event = AgeEvent(
            timestamp=120.0,
            player_id=0,
            target_age="feudal_age",
            event_type="age_research",
        )
        assert event.timestamp == 120.0
        assert event.player_id == 0
        assert event.target_age == "feudal_age"
        assert event.event_type == "age_research"

    def test_queue_command_creation(self) -> None:
        """Test QueueCommand model creation."""
        cmd = QueueCommand(
            timestamp=60.0,
            player_id=0,
            building_id=1,
            unit_type="villager",
        )
        assert cmd.timestamp == 60.0
        assert cmd.building_id == 1
        assert cmd.unit_type == "villager"

    def test_resource_sample_creation(self) -> None:
        """Test ResourceSample model creation."""
        sample = ResourceSample(
            timestamp=100.0,
            player_id=0,
            resource_type="food",
            amount=300.0,
        )
        assert sample.resource_type == "food"
        assert sample.amount == 300.0

    def test_player_summary_creation(self) -> None:
        """Test PlayerSummary model creation."""
        player = PlayerSummary(
            player_id=0,
            player_name="Player1",
            civilization="britons",
            color="red",
            score=1000,
            won=True,
        )
        assert player.player_name == "Player1"
        assert player.won is True

    def test_match_timeline_creation(self) -> None:
        """Test MatchTimeline model creation."""
        timeline = MatchTimeline(
            duration_seconds=1800.0,
            players=[],
            age_events=[],
            queue_commands=[],
            resource_samples=[],
        )
        assert timeline.duration_seconds == 1800.0
        assert len(timeline.players) == 0

    def test_match_timeline_duration_validation(self) -> None:
        """Test that negative duration raises validation error."""
        with pytest.raises(ValueError):
            MatchTimeline(duration_seconds=-1.0)


class TestJSONParsing:
    """Tests for JSON replay parsing."""

    def test_load_json_replay_success(self, sample_json_file: Path) -> None:
        """Test successful JSON replay loading."""
        timeline = load_replay(sample_json_file)
        assert timeline.duration_seconds == 1800.0
        assert len(timeline.players) == 2
        assert len(timeline.age_events) == 3
        assert len(timeline.queue_commands) == 2
        assert len(timeline.resource_samples) == 2

    def test_load_json_replay_player_data(self, sample_json_file: Path) -> None:
        """Test that player data is correctly parsed."""
        timeline = load_replay(sample_json_file)
        player = timeline.get_player(0)
        assert player is not None
        assert player.player_name == "Player1"
        assert player.civilization == "britons"
        assert player.won is True

    def test_load_json_replay_age_events(self, sample_json_file: Path) -> None:
        """Test that age events are correctly parsed."""
        timeline = load_replay(sample_json_file)
        assert len(timeline.age_events) == 3
        assert timeline.age_events[0].target_age == "feudal_age"
        assert timeline.age_events[0].event_type == "age_research"


class TestPlayerFiltering:
    """Tests for player event filtering."""

    def test_get_events_for_player(self, sample_json_file: Path) -> None:
        """Test filtering events by player ID."""
        timeline = load_replay(sample_json_file)
        events = timeline.get_events_for_player(0)

        assert len(events["age_events"]) == 2  # Player 0 has 2 age events
        assert len(events["queue_commands"]) == 2  # Player 0 has 2 queue commands
        assert len(events["resource_samples"]) == 2  # Player 0 has 2 resource samples

    def test_get_events_for_player_no_events(self, sample_json_file: Path) -> None:
        """Test filtering for player with no events."""
        timeline = load_replay(sample_json_file)
        events = timeline.get_events_for_player(999)

        assert len(events["age_events"]) == 0
        assert len(events["queue_commands"]) == 0
        assert len(events["resource_samples"]) == 0

    def test_get_player_returns_none_for_missing(self, sample_json_file: Path) -> None:
        """Test that get_player returns None for non-existent player."""
        timeline = load_replay(sample_json_file)
        assert timeline.get_player(999) is None


class TestErrorHandling:
    """Tests for error handling."""

    def test_load_replay_missing_file(self, tmp_path: Path) -> None:
        """Test that missing file raises FileNotFoundError."""
        missing_path = tmp_path / "nonexistent.json"
        with pytest.raises(FileNotFoundError):
            load_replay(missing_path)

    def test_load_replay_corrupt_json(self, tmp_path: Path) -> None:
        """Test that corrupt JSON raises ValueError."""
        corrupt_path = tmp_path / "corrupt.json"
        with open(corrupt_path, "w", encoding="utf-8") as f:
            f.write("{invalid json")

        with pytest.raises(ValueError, match="Invalid JSON"):
            load_replay(corrupt_path)

    def test_load_replay_invalid_schema(self, tmp_path: Path) -> None:
        """Test that invalid schema raises ValueError."""
        invalid_path = tmp_path / "invalid.json"
        with open(invalid_path, "w", encoding="utf-8") as f:
            json.dump({"wrong_field": "value"}, f)

        with pytest.raises(ValueError):
            load_replay(invalid_path)

    def test_load_replay_unsupported_format(self, tmp_path: Path) -> None:
        """Test that unsupported file format raises ValueError."""
        unsupported_path = tmp_path / "replay.txt"
        unsupported_path.write_text("test")

        with pytest.raises(ValueError, match="Unsupported replay format"):
            load_replay(unsupported_path)


class TestBinaryAdapterDispatch:
    """Tests for binary .aoe2record adapter dispatch."""

    def test_load_aoe2record_mgz_fast_available(self, tmp_path: Path) -> None:
        """Test .aoe2record loading with mgz-fast CLI available."""
        replay_path = tmp_path / "replay.aoe2record"
        replay_path.write_bytes(b"fake binary data")

        # Mock mgz-fast CLI output
        mock_output = json.dumps({
            "duration_seconds": 1200.0,
            "players": [],
            "age_events": [],
            "queue_commands": [],
            "resource_samples": [],
        })

        with patch("shutil.which", return_value="/usr/bin/mgz-fast"):
            with patch("subprocess.run") as mock_run:
                mock_run.return_value = MagicMock(
                    stdout=mock_output,
                    stderr="",
                    returncode=0,
                )
                timeline = load_replay(replay_path)
                assert timeline.duration_seconds == 1200.0
                mock_run.assert_called_once()

    def test_load_aoe2record_mgz_fast_fallback_to_python(self, tmp_path: Path) -> None:
        """Test fallback to Python mgz when mgz-fast not available."""
        replay_path = tmp_path / "replay.aoe2record"
        replay_path.write_bytes(b"fake binary data")

        with patch("shutil.which", return_value=None):
            with patch("analyzer.parser._load_mgz_python") as mock_python:
                mock_python.return_value = MatchTimeline(
                    duration_seconds=1200.0,
                    players=[],
                    age_events=[],
                    queue_commands=[],
                    resource_samples=[],
                )
                timeline = load_replay(replay_path)
                assert timeline.duration_seconds == 1200.0
                mock_python.assert_called_once()

    def test_load_aoe2record_no_adapter_available(self, tmp_path: Path) -> None:
        """Test RuntimeError when no binary adapter is available."""
        replay_path = tmp_path / "replay.aoe2record"
        replay_path.write_bytes(b"fake binary data")

        with patch("shutil.which", return_value=None):
            with patch("analyzer.parser._load_mgz_python") as mock_python:
                mock_python.side_effect = RuntimeError(
                    "Python mgz library not installed. Install it with: pip install mgz"
                )
                with pytest.raises(RuntimeError, match="mgz"):
                    load_replay(replay_path)

    def test_load_aoe2record_mgz_fast_error(self, tmp_path: Path) -> None:
        """Test RuntimeError when mgz-fast fails."""
        replay_path = tmp_path / "replay.aoe2record"
        replay_path.write_bytes(b"fake binary data")

        with patch("shutil.which", return_value="/usr/bin/mgz-fast"):
            with patch("subprocess.run") as mock_run:
                mock_run.side_effect = subprocess.CalledProcessError(
                    returncode=1,
                    cmd=["mgz-fast"],
                    stderr="Parse error",
                )
                with pytest.raises(RuntimeError, match="mgz-fast failed"):
                    load_replay(replay_path)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
