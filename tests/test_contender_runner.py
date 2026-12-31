"""Comprehensive unit tests for the Contender Engine runner layer.

Covers all three MatchRunner implementations (MockMatchRunner, ReplayDirRunner,
ExternalCommandRunner) and error handling.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from contender.runner import (
    ContenderSpec,
    ExternalCommandRunner,
    MatchResult,
    MatchRunner,
    MockMatchRunner,
    ReplayDirRunner,
)
from modules.schemas import MetisConfig, PersonalityConfig

# --- Fixtures ---

@pytest.fixture
def sample_config_a() -> MetisConfig:
    """Create a sample MetisConfig for contender A."""
    return MetisConfig(
        personality=PersonalityConfig(
            name="coach_kids",
            description="Simple coaching for kids",
            tone="friendly",
        ),
    )


@pytest.fixture
def sample_config_b() -> MetisConfig:
    """Create a sample MetisConfig for contender B."""
    return MetisConfig(
        personality=PersonalityConfig(
            name="coach_adult",
            description="Advanced coaching for adults",
            tone="professional",
        ),
    )


@pytest.fixture
def contender_a(sample_config_a: MetisConfig) -> ContenderSpec:
    """Create a sample ContenderSpec for contender A."""
    return ContenderSpec(
        name="coach_kids",
        profile_path="configs/personalities/coach_kids.yaml",
        config=sample_config_a,
    )


@pytest.fixture
def contender_b(sample_config_b: MetisConfig) -> ContenderSpec:
    """Create a sample ContenderSpec for contender B."""
    return ContenderSpec(
        name="coach_adult",
        profile_path="configs/personalities/coach_adult.yaml",
        config=sample_config_b,
    )


@pytest.fixture
def sample_replay_data() -> dict:
    """Create sample replay data for testing."""
    return {
        "duration_seconds": 1800.0,
        "players": [
            {
                "player_id": 0,
                "player_name": "coach_kids",
                "civilization": "britons",
                "color": "red",
                "score": 1500,
                "won": True,
            },
            {
                "player_id": 1,
                "player_name": "coach_adult",
                "civilization": "franks",
                "color": "blue",
                "score": 1200,
                "won": False,
            },
        ],
        "age_events": [
            {
                "timestamp": 480.0,
                "player_id": 0,
                "target_age": "feudal_age",
                "event_type": "age_research",
            },
            {
                "timestamp": 610.0,
                "player_id": 0,
                "target_age": "feudal_age",
                "event_type": "age_arrival",
            },
            {
                "timestamp": 900.0,
                "player_id": 0,
                "target_age": "castle_age",
                "event_type": "age_research",
            },
            {
                "timestamp": 1060.0,
                "player_id": 0,
                "target_age": "castle_age",
                "event_type": "age_arrival",
            },
            {
                "timestamp": 490.0,
                "player_id": 1,
                "target_age": "feudal_age",
                "event_type": "age_research",
            },
            {
                "timestamp": 620.0,
                "player_id": 1,
                "target_age": "feudal_age",
                "event_type": "age_arrival",
            },
        ],
        "queue_commands": [],
        "resource_samples": [],
    }


# --- Test ContenderSpec ---

class TestContenderSpec:
    """Tests for ContenderSpec model."""

    def test_create_with_config(self, sample_config_a: MetisConfig) -> None:
        """Test creating ContenderSpec with pre-loaded config."""
        spec = ContenderSpec(
            name="test",
            profile_path="configs/personalities/test.yaml",
            config=sample_config_a,
        )
        assert spec.name == "test"
        assert spec.config is not None
        assert spec.config.personality is not None
        assert spec.config.personality.name == "coach_kids"

    def test_resolve_config_with_preloaded(self, sample_config_a: MetisConfig) -> None:
        """Test resolve_config returns pre-loaded config."""
        spec = ContenderSpec(
            name="test",
            profile_path="configs/personalities/test.yaml",
            config=sample_config_a,
        )
        config = spec.resolve_config()
        assert config is sample_config_a

    def test_resolve_config_file_not_found(self) -> None:
        """Test resolve_config raises FileNotFoundError for missing file."""
        spec = ContenderSpec(
            name="test",
            profile_path="configs/personalities/nonexistent.yaml",
        )
        with pytest.raises(FileNotFoundError):
            spec.resolve_config()


# --- Test MatchResult ---

class TestMatchResult:
    """Tests for MatchResult model."""

    def test_create_match_result(self) -> None:
        """Test creating a MatchResult."""
        result = MatchResult(
            contender_a="a",
            contender_b="b",
            winner="a",
            duration_sec=1200.0,
            score_a=1000,
            score_b=800,
        )
        assert result.contender_a == "a"
        assert result.contender_b == "b"
        assert result.winner == "a"
        assert result.duration_sec == 1200.0
        assert result.score_a == 1000
        assert result.score_b == 800

    def test_match_result_winner_literal(self) -> None:
        """Test that winner is constrained to Literal['a', 'b', 'draw']."""
        with pytest.raises(ValueError):
            MatchResult(
                contender_a="a",
                contender_b="b",
                winner="invalid",
                duration_sec=1200.0,
            )


# --- Test MockMatchRunner ---

class TestMockMatchRunner:
    """Tests for MockMatchRunner."""

    def test_run_match_deterministic(self, contender_a: ContenderSpec, contender_b: ContenderSpec) -> None:
        """Test that MockMatchRunner produces deterministic results with same seed."""
        runner = MockMatchRunner()

        result1 = runner.run_match(contender_a, contender_b, seed=42)
        result2 = runner.run_match(contender_a, contender_b, seed=42)

        assert result1.score_a == result2.score_a
        assert result1.score_b == result2.score_b
        assert result1.winner == result2.winner
        assert result1.duration_sec == result2.duration_sec

    def test_run_match_different_seeds(self, contender_a: ContenderSpec, contender_b: ContenderSpec) -> None:
        """Test that different seeds produce different results."""
        runner = MockMatchRunner()

        result1 = runner.run_match(contender_a, contender_b, seed=42)
        result2 = runner.run_match(contender_a, contender_b, seed=43)

        # Scores should differ due to randomness component
        assert result1.score_a != result2.score_a or result1.score_b != result2.score_b

    def test_run_match_returns_valid_result(self, contender_a: ContenderSpec, contender_b: ContenderSpec) -> None:
        """Test that run_match returns a valid MatchResult."""
        runner = MockMatchRunner()
        result = runner.run_match(contender_a, contender_b, seed=0)

        assert isinstance(result, MatchResult)
        assert result.contender_a == "coach_kids"
        assert result.contender_b == "coach_adult"
        assert result.winner in ["a", "b", "draw"]
        assert result.duration_sec > 0
        assert len(result.age_timings_a) == 3
        assert len(result.age_timings_b) == 3
        assert result.metadata["runner"] == "mock"
        assert result.metadata["seed"] == 0

    def test_run_match_score_calculation(self) -> None:
        """Test that score calculation uses config attributes."""
        from modules.schemas import PersonalityMilitary

        # Create configs with different military settings
        config_a = MetisConfig(
            personality=PersonalityConfig(
                name="aggressive",
                military=PersonalityMilitary(
                    feudal_units=["men_at_arms", "militia"],
                    castle_units=["longbowman", "knight", "crossbowman"],
                    imperial_units=["paladin", "crossbowman"],
                    attack_threshold=80,
                ),
            ),
        )
        config_b = MetisConfig(
            personality=PersonalityConfig(
                name="defensive",
                military=PersonalityMilitary(
                    feudal_units=["men_at_arms"],
                    castle_units=["longbowman"],
                    imperial_units=["crossbowman"],
                    attack_threshold=30,
                ),
            ),
        )

        spec_a = ContenderSpec(name="aggressive", profile_path="test.yaml", config=config_a)
        spec_b = ContenderSpec(name="defensive", profile_path="test.yaml", config=config_b)

        runner = MockMatchRunner()
        result = runner.run_match(spec_a, spec_b, seed=42)

        # Aggressive should score higher due to more units and higher attack threshold
        assert result.score_a > result.score_b


# --- Test ReplayDirRunner ---

class TestReplayDirRunner:
    """Tests for ReplayDirRunner."""

    def test_init_valid_directory(self, tmp_path: Path) -> None:
        """Test initialization with valid directory."""
        runner = ReplayDirRunner(tmp_path)
        assert runner.replay_dir == tmp_path

    def test_init_invalid_directory(self) -> None:
        """Test initialization with invalid directory raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            ReplayDirRunner("/nonexistent/path")

    def test_run_match_finds_replay(self, tmp_path: Path, sample_replay_data: dict) -> None:
        """Test that run_match finds and parses a replay file."""
        # Create replay file
        replay_file = tmp_path / "coach_kids_vs_coach_adult.json"
        replay_file.write_text(json.dumps(sample_replay_data))

        runner = ReplayDirRunner(tmp_path)
        spec_a = ContenderSpec(name="coach_kids", profile_path="test.yaml")
        spec_b = ContenderSpec(name="coach_adult", profile_path="test.yaml")

        result = runner.run_match(spec_a, spec_b)

        assert result.contender_a == "coach_kids"
        assert result.contender_b == "coach_adult"
        assert result.winner == "a"
        assert result.duration_sec == 1800.0
        assert result.score_a == 1500
        assert result.score_b == 1200
        assert result.replay_path == str(replay_file)
        assert result.metadata["runner"] == "replay_dir"

    def test_run_match_replay_not_found(self, tmp_path: Path) -> None:
        """Test that run_match raises FileNotFoundError when replay not found."""
        runner = ReplayDirRunner(tmp_path)
        spec_a = ContenderSpec(name="player1", profile_path="test.yaml")
        spec_b = ContenderSpec(name="player2", profile_path="test.yaml")

        with pytest.raises(FileNotFoundError):
            runner.run_match(spec_a, spec_b)

    def test_run_match_alternate_naming(self, tmp_path: Path, sample_replay_data: dict) -> None:
        """Test that run_match finds replays with alternate naming conventions."""
        # Create replay file with dash naming
        replay_file = tmp_path / "coach_kids-coach_adult.json"
        replay_file.write_text(json.dumps(sample_replay_data))

        runner = ReplayDirRunner(tmp_path)
        spec_a = ContenderSpec(name="coach_kids", profile_path="test.yaml")
        spec_b = ContenderSpec(name="coach_adult", profile_path="test.yaml")

        result = runner.run_match(spec_a, spec_b)
        assert result.replay_path == str(replay_file)

    def test_run_match_underscore_naming(self, tmp_path: Path, sample_replay_data: dict) -> None:
        """Test that run_match finds replays with underscore naming."""
        replay_file = tmp_path / "coach_kids_coach_adult.json"
        replay_file.write_text(json.dumps(sample_replay_data))

        runner = ReplayDirRunner(tmp_path)
        spec_a = ContenderSpec(name="coach_kids", profile_path="test.yaml")
        spec_b = ContenderSpec(name="coach_adult", profile_path="test.yaml")

        result = runner.run_match(spec_a, spec_b)
        assert result.replay_path == str(replay_file)


# --- Test ExternalCommandRunner ---

class TestExternalCommandRunner:
    """Tests for ExternalCommandRunner."""

    def test_init_missing_launch_cmd(self) -> None:
        """Test that init raises ValueError when launch_cmd_template is missing."""
        with patch.dict(os.environ, {}, clear=True), pytest.raises(ValueError, match="launch_cmd_template"):
            ExternalCommandRunner(deploy_dir="/tmp")

    def test_init_missing_deploy_dir(self) -> None:
        """Test that init raises ValueError when deploy_dir is missing."""
        with patch.dict(os.environ, {}, clear=True), pytest.raises(ValueError, match="deploy_dir"):
            ExternalCommandRunner(launch_cmd_template="echo test")

    def test_init_with_env_vars(self) -> None:
        """Test initialization with environment variables."""
        with patch.dict(os.environ, {
            "METIS_AOE2_LAUNCH_CMD": "echo test",
            "METIS_AOE2_AI_DIR": "/tmp/aoe2",
        }):
            runner = ExternalCommandRunner()
            assert runner.launch_cmd_template == "echo test"
            assert runner.deploy_dir == "/tmp/aoe2"

    def test_build_launch_command(self) -> None:
        """Test that _build_launch_command replaces template variables."""
        runner = ExternalCommandRunner(
            launch_cmd_template="game.exe --player-a {PLAYER_A} --player-b {PLAYER_B} --replay {REPLAY_PATH} --seed {SEED}",
            deploy_dir="/tmp",
        )

        cmd = runner._build_launch_command(
            "player1", "player2", Path("/tmp/replay.aoe2record"), 42
        )

        assert cmd[0] == "game.exe"
        assert "--player-a" in cmd
        assert "player1" in cmd
        assert "--player-b" in cmd
        assert "player2" in cmd
        assert "--replay" in cmd
        assert "/tmp/replay.aoe2record" in cmd
        assert "--seed" in cmd
        assert "42" in cmd

    def test_compile_contender(self, tmp_path: Path, contender_a: ContenderSpec) -> None:
        """Test that _compile_contender creates .per and .ai files."""
        runner = ExternalCommandRunner(
            launch_cmd_template="echo test",
            deploy_dir="/tmp",
        )

        per_file = runner._compile_contender(contender_a, tmp_path)

        assert per_file.exists()
        assert per_file.suffix == ".per"
        ai_file = per_file.with_suffix(".ai")
        assert ai_file.exists()
        assert ai_file.stat().st_size == 0  # .ai stub should be empty

    def test_deploy(self, tmp_path: Path) -> None:
        """Test that _deploy copies files to deploy directory."""
        # Create source files
        src_per = tmp_path / "test.per"
        src_per.write_text("; test script")
        src_ai = tmp_path / "test.ai"
        src_ai.write_text("")

        # Create deploy directory
        deploy_dir = tmp_path / "deploy"
        deploy_dir.mkdir()

        runner = ExternalCommandRunner(
            launch_cmd_template="echo test",
            deploy_dir=str(deploy_dir),
        )

        runner._deploy(src_per, deploy_dir)

        assert (deploy_dir / "test.per").exists()
        assert (deploy_dir / "test.ai").exists()

    def test_run_match_full_flow(self, tmp_path: Path, sample_replay_data: dict) -> None:
        """Test full run_match flow with mocked subprocess."""
        # Setup deploy directory
        deploy_dir = tmp_path / "deploy"
        deploy_dir.mkdir()

        # Setup replay output directory
        replay_dir = tmp_path / "replays"
        replay_dir.mkdir()

        # Create a mock replay file that will be "created" by the external command
        replay_file = replay_dir / "coach_kids_vs_coach_adult.json"

        # Mock subprocess.run to create the replay file
        def mock_run(cmd, **kwargs):
            replay_file.write_text(json.dumps(sample_replay_data))
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

        # Create configs with pre-loaded data to avoid file loading
        config_a = MetisConfig(
            personality=PersonalityConfig(name="coach_kids", description="Test"),
        )
        config_b = MetisConfig(
            personality=PersonalityConfig(name="coach_adult", description="Test"),
        )

        with patch("subprocess.run", side_effect=mock_run):
            runner = ExternalCommandRunner(
                launch_cmd_template="game.exe --player-a {PLAYER_A} --player-b {PLAYER_B} --replay {REPLAY_PATH}",
                deploy_dir=str(deploy_dir),
                replay_output_dir=str(replay_dir),
            )

            spec_a = ContenderSpec(name="coach_kids", profile_path="test.yaml", config=config_a)
            spec_b = ContenderSpec(name="coach_adult", profile_path="test.yaml", config=config_b)

            result = runner.run_match(spec_a, spec_b, seed=42)

            assert result.contender_a == "coach_kids"
            assert result.contender_b == "coach_adult"
            assert result.winner == "a"
            assert result.duration_sec == 1800.0
            assert result.replay_path == str(replay_file)
            assert result.metadata["runner"] == "external_command"

    def test_run_match_subprocess_failure(self, tmp_path: Path) -> None:
        """Test that run_match raises RuntimeError when subprocess fails."""
        deploy_dir = tmp_path / "deploy"
        deploy_dir.mkdir()

        def mock_run(cmd, **kwargs):
            raise subprocess.CalledProcessError(
                returncode=1, cmd=cmd, stderr="Game crashed"
            )

        config_a = MetisConfig(
            personality=PersonalityConfig(name="coach_kids", description="Test"),
        )
        config_b = MetisConfig(
            personality=PersonalityConfig(name="coach_adult", description="Test"),
        )

        with patch("subprocess.run", side_effect=mock_run):
            runner = ExternalCommandRunner(
                launch_cmd_template="game.exe",
                deploy_dir=str(deploy_dir),
            )

            spec_a = ContenderSpec(name="coach_kids", profile_path="test.yaml", config=config_a)
            spec_b = ContenderSpec(name="coach_adult", profile_path="test.yaml", config=config_b)

            with pytest.raises(RuntimeError, match="Launch command failed"):
                runner.run_match(spec_a, spec_b)

    def test_run_match_replay_not_created(self, tmp_path: Path) -> None:
        """Test that run_match raises FileNotFoundError when replay not created."""
        deploy_dir = tmp_path / "deploy"
        deploy_dir.mkdir()

        def mock_run(cmd, **kwargs):
            # Don't create the replay file
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

        config_a = MetisConfig(
            personality=PersonalityConfig(name="coach_kids", description="Test"),
        )
        config_b = MetisConfig(
            personality=PersonalityConfig(name="coach_adult", description="Test"),
        )

        with patch("subprocess.run", side_effect=mock_run):
            runner = ExternalCommandRunner(
                launch_cmd_template="game.exe",
                deploy_dir=str(deploy_dir),
            )

            spec_a = ContenderSpec(name="coach_kids", profile_path="test.yaml", config=config_a)
            spec_b = ContenderSpec(name="coach_adult", profile_path="test.yaml", config=config_b)

            with pytest.raises(FileNotFoundError, match="Replay file not found"):
                runner.run_match(spec_a, spec_b)


# --- Test Protocol Compliance ---

class TestProtocolCompliance:
    """Tests for MatchRunner protocol compliance."""

    def test_mock_match_runner_is_match_runner(self) -> None:
        """Test that MockMatchRunner satisfies MatchRunner protocol."""
        runner = MockMatchRunner()
        assert isinstance(runner, MatchRunner)

    def test_replay_dir_runner_is_match_runner(self, tmp_path: Path) -> None:
        """Test that ReplayDirRunner satisfies MatchRunner protocol."""
        runner = ReplayDirRunner(tmp_path)
        assert isinstance(runner, MatchRunner)

    def test_external_command_runner_is_match_runner(self) -> None:
        """Test that ExternalCommandRunner satisfies MatchRunner protocol."""
        runner = ExternalCommandRunner(
            launch_cmd_template="echo test",
            deploy_dir="/tmp",
        )
        assert isinstance(runner, MatchRunner)


# --- Test Error Handling ---

class TestErrorHandling:
    """Tests for error handling across all runners."""

    def test_contender_spec_invalid_profile_path(self) -> None:
        """Test that ContenderSpec with invalid profile path raises error on resolve."""
        spec = ContenderSpec(
            name="test",
            profile_path="/nonexistent/path.yaml",
        )
        with pytest.raises(FileNotFoundError):
            spec.resolve_config()

    def test_replay_dir_runner_invalid_json(self, tmp_path: Path) -> None:
        """Test that ReplayDirRunner raises error for invalid JSON."""
        replay_file = tmp_path / "test_vs_test2.json"
        replay_file.write_text("invalid json")

        runner = ReplayDirRunner(tmp_path)
        spec_a = ContenderSpec(name="test", profile_path="test.yaml")
        spec_b = ContenderSpec(name="test2", profile_path="test.yaml")

        with pytest.raises((ValueError, json.JSONDecodeError)):
            runner.run_match(spec_a, spec_b)

    def test_external_command_runner_compile_failure(self, tmp_path: Path) -> None:
        """Test that ExternalCommandRunner raises RuntimeError on compile failure."""
        runner = ExternalCommandRunner(
            launch_cmd_template="echo test",
            deploy_dir="/tmp",
        )

        # Create a spec with invalid config that will fail compilation
        invalid_config = MetisConfig(
            personality=PersonalityConfig(
                name="invalid",
                # This will cause issues in compilation
            ),
        )
        spec = ContenderSpec(
            name="invalid",
            profile_path="test.yaml",
            config=invalid_config,
        )

        # Mock compile_profile to raise an exception
        with (
            patch("contender.runner.compile_profile", side_effect=Exception("Compile error")),
            pytest.raises(RuntimeError, match="Failed to compile"),
        ):
            runner._compile_contender(spec, tmp_path)
