"""Metis Contender Engine - Deterministic Hyperparameter Tuner.

Implements a seeded hill-climb / evolutionary mutator that mutates a base
MetisConfig within bounded numeric ranges, compiles and strictly lints every
candidate via compile_profile + PerEmitter(strict=True), evaluates each
generation via TournamentRunner, and exports the winning tuned profile YAML.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator

from compiler.build import compile_profile
from compiler.emitter import LintError, PerEmitter, SyntaxError_
from contender.ladder import TournamentRunner
from contender.runner import ContenderSpec, MatchRunner, MockMatchRunner
from modules.schemas import MetisConfig


class ParameterBounds(BaseModel):
    """Bounded numeric range for a single hyperparameter.

    Attributes:
        min: Minimum allowed value.
        max: Maximum allowed value.
        step: Step size for discrete mutations (default 1).
    """

    min: float = Field(..., description="Minimum allowed value")
    max: float = Field(..., description="Maximum allowed value")
    step: float = Field(default=1, description="Step size for mutations")

    @field_validator("max")
    @classmethod
    def validate_max_ge_min(cls, v: float, info: Any) -> float:
        """Ensure max >= min."""
        min_val = info.data.get("min", 0)
        if v < min_val:
            raise ValueError(f"max ({v}) must be >= min ({min_val})")
        return v

    def sample(self, rng: random.Random) -> float:
        """Sample a random value within bounds using step size.

        Args:
            rng: Seeded random number generator.

        Returns:
            A value within [min, max] aligned to step boundaries.
        """
        if self.step == 0:
            return rng.uniform(self.min, self.max)
        steps = int((self.max - self.min) / self.step)
        result = self.min + rng.randint(0, steps) * self.step
        # Round to avoid floating point precision issues
        return round(result, 10)

    def clamp(self, value: float) -> float:
        """Clamp a value to the nearest valid step within bounds.

        Args:
            value: The value to clamp.

        Returns:
            The clamped value aligned to step boundaries.
        """
        if self.step == 0:
            return max(self.min, min(self.max, value))
        # Clamp to bounds first
        clamped = max(self.min, min(self.max, value))
        # Align to step boundaries
        steps = int((clamped - self.min) / self.step)
        result = self.min + steps * self.step
        # Round to avoid floating point precision issues
        return round(result, 10)


class ParameterSpace(BaseModel):
    """Complete tuning space definition loaded from YAML.

    Attributes:
        core_macro: Bounds for core macro parameters.
        scouting: Bounds for scouting parameters.
        military: Bounds for military parameters.
        duc: Bounds for DUC parameters.
    """

    core_macro: dict[str, ParameterBounds] = Field(
        default_factory=dict, description="Core macro parameter bounds"
    )
    scouting: dict[str, ParameterBounds] = Field(
        default_factory=dict, description="Scouting parameter bounds"
    )
    military: dict[str, ParameterBounds] = Field(
        default_factory=dict, description="Military parameter bounds"
    )
    duc: dict[str, ParameterBounds] = Field(
        default_factory=dict, description="DUC parameter bounds"
    )

    @classmethod
    def from_yaml(cls, path: str | Path) -> ParameterSpace:
        """Load a ParameterSpace from a YAML file.

        Args:
            path: Path to the YAML configuration file.

        Returns:
            ParameterSpace instance.

        Raises:
            FileNotFoundError: If the file does not exist.
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Tuning space file not found: {path}")

        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        return cls.model_validate(data)


class TuningResult(BaseModel):
    """Result of a tuning run.

    Attributes:
        best_config: The best MetisConfig found.
        best_score: The composite score of the best config.
        generations: Number of generations evaluated.
        seed: The random seed used.
        history: List of best scores per generation.
    """

    best_config: MetisConfig = Field(..., description="Best configuration found")
    best_score: float = Field(..., description="Composite score of best config")
    generations: int = Field(..., description="Number of generations evaluated")
    seed: int = Field(..., description="Random seed used")
    history: list[float] = Field(
        default_factory=list, description="Best score per generation"
    )


class ContenderTuner:
    """Deterministic seeded hill-climb / evolutionary hyperparameter tuner.

    Mutates a base MetisConfig within bounded numeric ranges, compiles and
    strictly lints every candidate, evaluates via TournamentRunner, and
    exports the winning tuned profile YAML.
    """

    def __init__(
        self,
        tuning_space: ParameterSpace,
        base_config: MetisConfig,
        runner: MatchRunner | None = None,
        seed: int = 42,
    ) -> None:
        """Initialize the ContenderTuner.

        Args:
            tuning_space: The ParameterSpace defining bounds.
            base_config: The base MetisConfig to mutate from.
            runner: MatchRunner instance (defaults to MockMatchRunner).
            seed: Random seed for deterministic behavior.
        """
        self._tuning_space = tuning_space
        self._base_config = base_config
        self._runner = runner or MockMatchRunner()
        self._seed = seed
        self._rng = random.Random(seed)

    def _mutate_config(self, config: MetisConfig) -> MetisConfig:
        """Create a mutated copy of the config within bounds.

        Args:
            config: The base config to mutate.

        Returns:
            A new MetisConfig with mutated parameters.
        """
        # Deep copy via model_copy
        new_config = config.model_copy(deep=True)

        # Mutate core_macro parameters
        if new_config.core_macro:
            self._mutate_core_macro(new_config)

        # Mutate scouting parameters
        if new_config.scouting:
            self._mutate_scouting(new_config)

        # Mutate military parameters
        if new_config.military:
            self._mutate_military(new_config)

        # Mutate DUC parameters
        if new_config.duc:
            self._mutate_duc(new_config)

        return new_config

    def _mutate_core_macro(self, config: MetisConfig) -> None:
        """Mutate core macro parameters within bounds."""
        bounds = self._tuning_space.core_macro

        # Gatherer percentages
        gp = config.core_macro.villagers.gatherer_percentages
        if "gatherer_sn1" in bounds:
            gp.sn1 = bounds["gatherer_sn1"].sample(self._rng)
        if "gatherer_sn2" in bounds:
            gp.sn2 = bounds["gatherer_sn2"].sample(self._rng)
        if "gatherer_sn3" in bounds:
            gp.sn3 = bounds["gatherer_sn3"].sample(self._rng)
        if "gatherer_sn4" in bounds:
            gp.sn4 = bounds["gatherer_sn4"].sample(self._rng)

        # Villager caps
        caps = config.core_macro.villagers.adaptive_caps
        if "min_villager_cap" in bounds:
            caps.min_villager_cap = int(bounds["min_villager_cap"].sample(self._rng))
        if "max_villager_cap" in bounds:
            caps.max_villager_cap = int(bounds["max_villager_cap"].sample(self._rng))

        # Army caps
        if "min_army_cap" in bounds:
            caps.min_army_cap = int(bounds["min_army_cap"].sample(self._rng))
        if "max_army_cap" in bounds:
            caps.max_army_cap = int(bounds["max_army_cap"].sample(self._rng))

        # Dark Age settings
        dark_age = config.core_macro.dark_age
        if "target_villagers" in bounds:
            dark_age.target_villagers = int(bounds["target_villagers"].sample(self._rng))
        if "house_headroom" in bounds:
            dark_age.house_headroom = int(bounds["house_headroom"].sample(self._rng))

    def _mutate_scouting(self, config: MetisConfig) -> None:
        """Mutate scouting parameters within bounds."""
        bounds = self._tuning_space.scouting
        if not config.scouting:
            return

        if "total_number_explorers" in bounds:
            config.scouting.total_number_explorers = int(
                bounds["total_number_explorers"].sample(self._rng)
            )
        if "number_explore_groups" in bounds:
            config.scouting.number_explore_groups = int(
                bounds["number_explore_groups"].sample(self._rng)
            )
        if "percent_exploration_required" in bounds:
            config.scouting.percent_exploration_required = int(
                bounds["percent_exploration_required"].sample(self._rng)
            )
        if "feudal_explorers" in bounds:
            config.scouting.feudal_explorers = int(
                bounds["feudal_explorers"].sample(self._rng)
            )
        if "castle_explorers" in bounds:
            config.scouting.castle_explorers = int(
                bounds["castle_explorers"].sample(self._rng)
            )
        if "imperial_explorers" in bounds:
            config.scouting.imperial_explorers = int(
                bounds["imperial_explorers"].sample(self._rng)
            )

    def _mutate_military(self, config: MetisConfig) -> None:
        """Mutate military parameters within bounds."""
        bounds = self._tuning_space.military
        if not config.military:
            return

        if "barracks_count" in bounds:
            config.military.barracks_count = int(
                bounds["barracks_count"].sample(self._rng)
            )
        if "archery_range_count" in bounds:
            config.military.archery_range_count = int(
                bounds["archery_range_count"].sample(self._rng)
            )
        if "stable_count" in bounds:
            config.military.stable_count = int(
                bounds["stable_count"].sample(self._rng)
            )
        if "siege_workshop_count" in bounds:
            config.military.siege_workshop_count = int(
                bounds["siege_workshop_count"].sample(self._rng)
            )
        if "attack_threshold" in bounds:
            config.military.attack_threshold = int(
                bounds["attack_threshold"].sample(self._rng)
            )
        if "town_size_threshold" in bounds:
            config.military.town_size_threshold = int(
                bounds["town_size_threshold"].sample(self._rng)
            )

    def _mutate_duc(self, config: MetisConfig) -> None:
        """Mutate DUC parameters within bounds."""
        bounds = self._tuning_space.duc
        if not config.duc:
            return

        if "attack_group_size" in bounds:
            config.duc.attack_group_size = int(
                bounds["attack_group_size"].sample(self._rng)
            )
        if "target_focus_distance" in bounds:
            config.duc.target_focus_distance = int(
                bounds["target_focus_distance"].sample(self._rng)
            )
        if "retreat_threshold" in bounds:
            config.duc.retreat_threshold = int(
                bounds["retreat_threshold"].sample(self._rng)
            )
        if "regroup_time" in bounds:
            config.duc.regroup_time = int(
                bounds["regroup_time"].sample(self._rng)
            )
        if "attack_timer" in bounds:
            config.duc.attack_timer = int(
                bounds["attack_timer"].sample(self._rng)
            )

    def _strict_lint(self, config: MetisConfig, name: str) -> bool:
        """Compile and strictly lint a config. Returns True if valid.

        Args:
            config: The MetisConfig to validate.
            name: The profile name for compilation.

        Returns:
            True if the config compiles and passes strict lint, False otherwise.
        """
        try:
            script = compile_profile(config, name)
            emitter = PerEmitter(strict=True)
            emitter.emit_per(script)
            return True
        except (LintError, SyntaxError_):
            return False

    def _evaluate_config(
        self, config: MetisConfig, opponent: ContenderSpec, seed: int
    ) -> float:
        """Evaluate a config against an opponent using TournamentRunner.

        Args:
            config: The MetisConfig to evaluate.
            opponent: The opponent ContenderSpec.
            seed: Random seed for the match.

        Returns:
            Composite score (higher is better).
        """
        contender = ContenderSpec(
            name="tuned_candidate",
            profile_path="configs/personalities/coach_kids.yaml",
            config=config,
        )

        tournament = TournamentRunner(runner=self._runner)
        report = tournament.run_head_to_head(
            contender_a=contender,
            contender_b=opponent,
            num_matches=1,
            seed=seed,
        )

        # Get the composite score for the tuned candidate
        for standing in report.standings:
            if standing.name == "tuned_candidate":
                return standing.composite_score

        return 0.0

    def tune(
        self,
        opponent: ContenderSpec,
        generations: int = 10,
        population_size: int = 5,
    ) -> TuningResult:
        """Run the evolutionary tuning loop.

        Args:
            opponent: The opponent ContenderSpec to evaluate against.
            generations: Number of generations to run.
            population_size: Number of candidates per generation.

        Returns:
            TuningResult with the best config found.
        """
        best_config = self._base_config
        best_score = -float("inf")
        history: list[float] = []

        for gen in range(generations):
            gen_seed = self._seed + gen * 1000

            # Generate population
            population: list[tuple[MetisConfig, float]] = []

            for i in range(population_size):
                candidate = self._mutate_config(self._base_config)
                candidate_name = f"gen{gen}_cand{i}"

                # Strict lint gate
                if not self._strict_lint(candidate, candidate_name):
                    continue

                # Evaluate
                score = self._evaluate_config(
                    candidate, opponent, seed=gen_seed + i
                )
                population.append((candidate, score))

            if not population:
                # No valid candidates this generation, keep best so far
                history.append(best_score)
                continue

            # Find best in generation
            gen_best_config, gen_best_score = max(population, key=lambda x: x[1])

            if gen_best_score > best_score:
                best_score = gen_best_score
                best_config = gen_best_config

            history.append(gen_best_score)

        return TuningResult(
            best_config=best_config,
            best_score=best_score,
            generations=generations,
            seed=self._seed,
            history=history,
        )

    def export_profile(self, config: MetisConfig, output_path: str | Path) -> None:
        """Export a tuned config to a YAML profile file.

        Args:
            config: The MetisConfig to export.
            output_path: Path to write the YAML file.
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Build the YAML structure
        data: dict[str, Any] = {}

        if config.personality:
            data["name"] = config.personality.name
            data["description"] = config.personality.description
            data["tone"] = config.personality.tone

        if config.scouting:
            data["scouting"] = config.scouting.model_dump()

        if config.military:
            data["military"] = config.military.model_dump()

        if config.duc:
            data["duc"] = config.duc.model_dump()

        with open(output_path, "w", encoding="utf-8") as f:
            yaml.dump(data, f, default_flow_style=False, sort_keys=False)
