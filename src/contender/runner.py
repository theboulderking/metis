"""Metis Contender Engine - MatchRunner Protocol & Implementations.

Defines typed Pydantic v2 models for contender specifications and match results,
a MatchRunner Protocol for pluggable execution backends, and three concrete
implementations:

- MockMatchRunner: Deterministic seeded offline simulator for headless testing.
- ReplayDirRunner: Parses existing .aoe2record or JSON replay files from a directory.
- ExternalCommandRunner: Compiles and deploys contenders to METIS_AOE2_AI_DIR and
  invokes a user-configured METIS_AOE2_LAUNCH_CMD template.
"""

from __future__ import annotations

import os
import random
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from analyzer.metrics import AgeTiming, extract_age_timings
from analyzer.parser import load_replay
from compiler.build import compile_profile
from compiler.emitter import PerEmitter
from modules.schemas import MetisConfig, load_core_macro_config, load_personality_config


class ContenderSpec(BaseModel):
    """Specification for a single contender AI profile.

    Attributes:
        name: Human-readable name for the contender.
        profile_path: Path to the personality YAML file (e.g., configs/personalities/coach_kids.yaml).
        config: Optional pre-loaded MetisConfig. If None, will be loaded from profile_path.
    """

    name: str = Field(..., description="Contender display name")
    profile_path: str = Field(..., description="Path to personality YAML file")
    config: MetisConfig | None = Field(
        default=None,
        description="Pre-loaded MetisConfig (optional; loaded from profile_path if None)",
    )

    def resolve_config(self) -> MetisConfig:
        """Load and return the MetisConfig for this contender.

        Returns:
            MetisConfig instance.

        Raises:
            FileNotFoundError: If profile_path does not exist.
        """
        if self.config is not None:
            return self.config

        profile_path = Path(self.profile_path)
        if not profile_path.exists():
            raise FileNotFoundError(f"Profile not found: {self.profile_path}")

        core_config = load_core_macro_config("configs/core_macro.yaml")
        personality_config = load_personality_config(str(profile_path))

        return MetisConfig(
            core_macro=core_config,
            personality=personality_config,
            scouting=personality_config.scouting if personality_config else None,
            military=personality_config.military if personality_config else None,
            duc=personality_config.duc if personality_config else None,
        )


@runtime_checkable
class MatchRunner(Protocol):
    """Protocol for pluggable match execution backends."""

    def run_match(
        self,
        a: ContenderSpec,
        b: ContenderSpec,
        seed: int = 0,
    ) -> MatchResult:
        """Execute a match between two contenders.

        Args:
            a: First contender specification.
            b: Second contender specification.
            seed: Random seed for deterministic behavior (if applicable).

        Returns:
            MatchResult with scores, timings, and metadata.
        """
        ...  # pragma: no cover


class MatchResult(BaseModel):
    """Result of a completed match between two contenders.

    Attributes:
        contender_a: Name of contender A.
        contender_b: Name of contender B.
        winner: Which contender won ('a', 'b', or 'draw').
        duration_sec: Total match duration in seconds.
        age_timings_a: Age transition timings for contender A.
        age_timings_b: Age transition timings for contender B.
        score_a: Final score for contender A.
        score_b: Final score for contender B.
        replay_path: Path to the replay file (if available).
        metadata: Additional metadata about the match.
    """

    contender_a: str = Field(..., description="Name of contender A")
    contender_b: str = Field(..., description="Name of contender B")
    winner: Literal["a", "b", "draw"] = Field(..., description="Match winner")
    duration_sec: float = Field(..., description="Match duration in seconds")
    age_timings_a: list[AgeTiming] = Field(
        default_factory=list, description="Age timings for contender A"
    )
    age_timings_b: list[AgeTiming] = Field(
        default_factory=list, description="Age timings for contender B"
    )
    score_a: int = Field(default=0, description="Final score for contender A")
    score_b: int = Field(default=0, description="Final score for contender B")
    replay_path: str | None = Field(
        default=None, description="Path to replay file (if available)"
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict, description="Additional match metadata"
    )


class MockMatchRunner:
    """Deterministic seeded offline simulator for headless testing.

    Scores contenders based on their compiled MetisConfig macro/military/duc
    attributes using a seeded random number generator for reproducibility.
    """

    def run_match(
        self,
        a: ContenderSpec,
        b: ContenderSpec,
        seed: int = 0,
    ) -> MatchResult:
        """Simulate a match between two contenders.

        Scoring is based on:
        - Macro efficiency (villager caps, gatherer percentages)
        - Military strength (unit counts, attack thresholds)
        - DUC effectiveness (attack group sizes, retreat thresholds)
        - Seeded randomness for tie-breaking and variance

        Args:
            a: First contender specification.
            b: Second contender specification.
            seed: Random seed for deterministic results.

        Returns:
            MatchResult with simulated scores and timings.
        """
        rng = random.Random(seed)

        # Load configs
        config_a = a.resolve_config()
        config_b = b.resolve_config()

        # Calculate scores based on config attributes
        score_a = self._calculate_score(config_a, rng)
        score_b = self._calculate_score(config_b, rng)

        # Determine winner
        if score_a > score_b:
            winner = "a"
        elif score_b > score_a:
            winner = "b"
        else:
            winner = "draw"

        # Simulate duration based on score difference
        base_duration = 1200.0  # 20 minutes base
        score_diff = abs(score_a - score_b)
        duration = base_duration + rng.uniform(-300, 300) + score_diff * 10

        # Generate age timings
        age_timings_a = self._generate_age_timings(config_a, rng)
        age_timings_b = self._generate_age_timings(config_b, rng)

        return MatchResult(
            contender_a=a.name,
            contender_b=b.name,
            winner=winner,
            duration_sec=duration,
            age_timings_a=age_timings_a,
            age_timings_b=age_timings_b,
            score_a=score_a,
            score_b=score_b,
            replay_path=None,
            metadata={
                "runner": "mock",
                "seed": seed,
                "score_diff": score_diff,
            },
        )

    def _calculate_score(self, config: MetisConfig, rng: random.Random) -> int:
        """Calculate a score for a contender based on config attributes.

        Args:
            config: The MetisConfig to score.
            rng: Seeded random number generator.

        Returns:
            Integer score (0-1000).
        """
        score = 0

        # Macro efficiency (0-400)
        villager_cap = config.core_macro.villagers.adaptive_caps.max_villager_cap
        score += min(villager_cap * 8, 400)

        gatherer_pct = config.core_macro.villagers.gatherer_percentages.sn1
        score += int(gatherer_pct * 100)

        # Military strength (0-300)
        if config.military:
            military_score = 0
            military_score += len(config.military.feudal_units) * 30
            military_score += len(config.military.castle_units) * 40
            military_score += len(config.military.imperial_units) * 50
            score += min(military_score, 300)

            # Attack threshold bonus (aggressive = higher score)
            score += config.military.attack_threshold * 2
        else:
            score += 100  # Default military score

        # DUC effectiveness (0-200)
        if config.duc:
            duc_score = 0
            duc_score += config.duc.attack_group_size * 10
            duc_score += (100 - config.duc.retreat_threshold) * 2
            score += min(duc_score, 200)
        else:
            score += 100  # Default DUC score

        # Seeded randomness for variance (0-100)
        score += rng.randint(0, 100)

        return score

    def _generate_age_timings(
        self, config: MetisConfig, rng: random.Random
    ) -> list[AgeTiming]:
        """Generate simulated age transition timings.

        Args:
            config: The MetisConfig to simulate.
            rng: Seeded random number generator.

        Returns:
            List of AgeTiming objects.
        """
        from analyzer.metrics import Age

        # Base timings with some variance based on config
        base_feudal = 480.0 + rng.uniform(-60, 60)
        base_castle = 900.0 + rng.uniform(-120, 120)
        base_imperial = 1680.0 + rng.uniform(-180, 180)

        # Apply config-based adjustments
        if config.core_macro.ages.feudal_age.min_food > 500:
            base_feudal += 30  # Slower age-up if higher requirements

        return [
            AgeTiming(
                age=Age.FEUDAL,
                click_time=base_feudal,
                arrival_time=base_feudal + 130,
                delta_seconds=130,
                benchmark_click_time=480.0,
                benchmark_arrival_time=610.0,
                delta_vs_benchmark_click=base_feudal - 480.0,
                delta_vs_benchmark_arrival=(base_feudal + 130) - 610.0,
            ),
            AgeTiming(
                age=Age.CASTLE,
                click_time=base_castle,
                arrival_time=base_castle + 160,
                delta_seconds=160,
                benchmark_click_time=900.0,
                benchmark_arrival_time=1060.0,
                delta_vs_benchmark_click=base_castle - 900.0,
                delta_vs_benchmark_arrival=(base_castle + 160) - 1060.0,
            ),
            AgeTiming(
                age=Age.IMPERIAL,
                click_time=base_imperial,
                arrival_time=base_imperial + 190,
                delta_seconds=190,
                benchmark_click_time=1680.0,
                benchmark_arrival_time=1870.0,
                delta_vs_benchmark_click=base_imperial - 1680.0,
                delta_vs_benchmark_arrival=(base_imperial + 190) - 1870.0,
            ),
        ]


class ReplayDirRunner:
    """Parses existing replay files from a directory to produce MatchResult.

    Uses src/analyzer/parser.py + metrics.py to extract match data from
    .aoe2record or JSON replay files.
    """

    def __init__(self, replay_dir: str | Path) -> None:
        """Initialize with a directory containing replay files.

        Args:
            replay_dir: Path to directory containing replay files.
        """
        self.replay_dir = Path(replay_dir)
        if not self.replay_dir.exists():
            raise FileNotFoundError(f"Replay directory not found: {replay_dir}")

    def run_match(
        self,
        a: ContenderSpec,
        b: ContenderSpec,
        seed: int = 0,
    ) -> MatchResult:
        """Find and parse a replay file matching the contenders.

        Looks for replay files named with the contender names (e.g.,
        'coach_kids_vs_coach_adult.json' or 'coach_kids_vs_coach_adult.aoe2record').

        Args:
            a: First contender specification.
            b: Second contender specification.
            seed: Ignored (replay files are deterministic).

        Returns:
            MatchResult parsed from the replay file.

        Raises:
            FileNotFoundError: If no matching replay file is found.
        """
        # Try to find replay file with various naming conventions
        replay_path = self._find_replay_file(a.name, b.name)

        if replay_path is None:
            raise FileNotFoundError(
                f"No replay file found for {a.name} vs {b.name} in {self.replay_dir}"
            )

        # Load the replay
        timeline = load_replay(replay_path)

        # Extract metrics for both players
        # Assume player 0 is contender A and player 1 is contender B
        player_a_id = 0
        player_b_id = 1

        age_timings_a = extract_age_timings(timeline, player_a_id)
        age_timings_b = extract_age_timings(timeline, player_b_id)

        # Get scores from player summaries
        player_a = timeline.get_player(player_a_id)
        player_b = timeline.get_player(player_b_id)

        score_a = player_a.score if player_a else 0
        score_b = player_b.score if player_b else 0

        # Determine winner
        if player_a and player_a.won:
            winner = "a"
        elif player_b and player_b.won:
            winner = "b"
        else:
            winner = "draw"

        return MatchResult(
            contender_a=a.name,
            contender_b=b.name,
            winner=winner,
            duration_sec=timeline.duration_seconds,
            age_timings_a=age_timings_a,
            age_timings_b=age_timings_b,
            score_a=score_a,
            score_b=score_b,
            replay_path=str(replay_path),
            metadata={
                "runner": "replay_dir",
                "replay_file": replay_path.name,
            },
        )

    def _find_replay_file(self, name_a: str, name_b: str) -> Path | None:
        """Find a replay file matching the two contender names.

        Args:
            name_a: Name of contender A.
            name_b: Name of contender B.

        Returns:
            Path to the replay file or None if not found.
        """
        # Try various naming conventions
        patterns = [
            f"{name_a}_vs_{name_b}.json",
            f"{name_a}_vs_{name_b}.aoe2record",
            f"{name_a}-{name_b}.json",
            f"{name_a}-{name_b}.aoe2record",
            f"{name_a}_{name_b}.json",
            f"{name_a}_{name_b}.aoe2record",
        ]

        for pattern in patterns:
            path = self.replay_dir / pattern
            if path.exists():
                return path

        # Try to find any file containing both names
        for ext in [".json", ".aoe2record"]:
            for path in self.replay_dir.glob(f"*{ext}"):
                if name_a in path.name and name_b in path.name:
                    return path

        return None


class ExternalCommandRunner:
    """Compiles and deploys contenders to METIS_AOE2_AI_DIR and invokes external command.

    Uses PerEmitter(strict=True) to compile profiles, deploys to the configured
    AoE2: DE AI directory, and invokes a user-configured METIS_AOE2_LAUNCH_CMD
    template to run the match. Parses the resulting replay file.
    """

    def __init__(
        self,
        launch_cmd_template: str | None = None,
        deploy_dir: str | None = None,
        replay_output_dir: str | Path | None = None,
    ) -> None:
        """Initialize the ExternalCommandRunner.

        Args:
            launch_cmd_template: Template for the launch command. If None, reads
                from METIS_AOE2_LAUNCH_CMD environment variable.
            deploy_dir: Directory to deploy compiled AI scripts. If None, reads
                from METIS_AOE2_AI_DIR environment variable.
            replay_output_dir: Directory where replay files will be saved. If None,
                uses a temporary directory.
        """
        self.launch_cmd_template = launch_cmd_template or os.environ.get("METIS_AOE2_LAUNCH_CMD")
        self.deploy_dir = deploy_dir or os.environ.get("METIS_AOE2_AI_DIR")
        self.replay_output_dir = Path(replay_output_dir) if replay_output_dir else None

        if not self.launch_cmd_template:
            raise ValueError(
                "launch_cmd_template or METIS_AOE2_LAUNCH_CMD environment variable required"
            )
        if not self.deploy_dir:
            raise ValueError(
                "deploy_dir or METIS_AOE2_AI_DIR environment variable required"
            )

    def run_match(
        self,
        a: ContenderSpec,
        b: ContenderSpec,
        seed: int = 0,
    ) -> MatchResult:
        """Compile, deploy, and run a match via external command.

        Args:
            a: First contender specification.
            b: Second contender specification.
            seed: Random seed (passed to external command if supported).

        Returns:
            MatchResult parsed from the replay file.

        Raises:
            RuntimeError: If compilation, deployment, or match execution fails.
            FileNotFoundError: If replay file is not found after match.
        """
        assert self.deploy_dir is not None, "deploy_dir must be set"
        deploy_path = Path(self.deploy_dir)
        if not deploy_path.exists():
            raise FileNotFoundError(f"Deploy directory does not exist: {self.deploy_dir}")

        # Create temporary directory for compiled artifacts
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)

            # Compile both contenders
            per_file_a = self._compile_contender(a, tmp_path)
            per_file_b = self._compile_contender(b, tmp_path)

            # Deploy to AoE2: DE AI directory
            self._deploy(per_file_a, deploy_path)
            self._deploy(per_file_b, deploy_path)

            # Determine replay output path
            if self.replay_output_dir:
                replay_dir = self.replay_output_dir
                replay_dir.mkdir(parents=True, exist_ok=True)
            else:
                replay_dir = tmp_path / "replays"
                replay_dir.mkdir(exist_ok=True)

            replay_path = replay_dir / f"{a.name}_vs_{b.name}.json"

            # Build and execute launch command
            cmd = self._build_launch_command(a.name, b.name, replay_path, seed)

            try:
                subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    check=True,
                )
            except subprocess.CalledProcessError as e:
                raise RuntimeError(
                    f"Launch command failed: {e.stderr}\nCommand: {cmd}"
                ) from e

            # Verify replay file exists
            if not replay_path.exists():
                raise FileNotFoundError(
                    f"Replay file not found after match: {replay_path}"
                )

            # Parse the replay
            timeline = load_replay(replay_path)

            # Extract metrics
            player_a_id = 0
            player_b_id = 1

            age_timings_a = extract_age_timings(timeline, player_a_id)
            age_timings_b = extract_age_timings(timeline, player_b_id)

            player_a = timeline.get_player(player_a_id)
            player_b = timeline.get_player(player_b_id)

            score_a = player_a.score if player_a else 0
            score_b = player_b.score if player_b else 0

            if player_a and player_a.won:
                winner = "a"
            elif player_b and player_b.won:
                winner = "b"
            else:
                winner = "draw"

            return MatchResult(
                contender_a=a.name,
                contender_b=b.name,
                winner=winner,
                duration_sec=timeline.duration_seconds,
                age_timings_a=age_timings_a,
                age_timings_b=age_timings_b,
                score_a=score_a,
                score_b=score_b,
                replay_path=str(replay_path),
                metadata={
                    "runner": "external_command",
                    "launch_cmd": cmd,
                    "seed": seed,
                },
            )

    def _compile_contender(self, spec: ContenderSpec, output_dir: Path) -> Path:
        """Compile a contender profile to .per/.ai scripts.

        Args:
            spec: The contender specification.
            output_dir: Directory to write compiled artifacts.

        Returns:
            Path to the compiled .per file.

        Raises:
            RuntimeError: If compilation fails.
        """
        try:
            config = spec.resolve_config()
            script = compile_profile(config, spec.name)

            emitter = PerEmitter(strict=True)
            per_path = output_dir / f"{spec.name}.per"
            ai_path = output_dir / f"{spec.name}.ai"

            emitter.write_per(script, per_path)
            emitter.write_ai_stub(script, ai_path, per_path.name)

            return per_path

        except Exception as e:
            raise RuntimeError(f"Failed to compile contender {spec.name}: {e}") from e

    def _deploy(self, per_file: Path, deploy_dir: Path) -> None:
        """Deploy compiled .per and .ai files to the AoE2: DE AI directory.

        Args:
            per_file: Path to the compiled .per file.
            deploy_dir: Target deployment directory.

        Raises:
            RuntimeError: If deployment fails.
        """
        try:
            import shutil

            ai_file = per_file.with_suffix(".ai")
            shutil.copy2(per_file, deploy_dir / per_file.name)
            shutil.copy2(ai_file, deploy_dir / ai_file.name)
        except Exception as e:
            raise RuntimeError(f"Failed to deploy {per_file.name}: {e}") from e

    def _build_launch_command(
        self,
        name_a: str,
        name_b: str,
        replay_path: Path,
        seed: int,
    ) -> list[str]:
        """Build the launch command from the template.

        Args:
            name_a: Name of contender A.
            name_b: Name of contender B.
            replay_path: Expected path for the replay file.
            seed: Random seed.

        Returns:
            List of command arguments.
        """
        # Replace template variables
        assert self.launch_cmd_template is not None, "launch_cmd_template must be set"
        cmd_str = self.launch_cmd_template
        cmd_str = cmd_str.replace("{PLAYER_A}", name_a)
        cmd_str = cmd_str.replace("{PLAYER_B}", name_b)
        cmd_str = cmd_str.replace("{REPLAY_PATH}", str(replay_path))
        cmd_str = cmd_str.replace("{SEED}", str(seed))

        # Split into arguments (simple whitespace splitting)
        return cmd_str.split()
