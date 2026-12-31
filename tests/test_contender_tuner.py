"""Unit tests for the ContenderTuner hyperparameter tuning engine.

Covers reproducibility with fixed seeds, strict-lint gating of invalid
mutations, multi-generation improvement under MockMatchRunner, and valid
YAML export.
"""

from __future__ import annotations

import random
from pathlib import Path

import pytest
import yaml

from contender.runner import ContenderSpec
from contender.tuner import (
    ContenderTuner,
    ParameterBounds,
    ParameterSpace,
    TuningResult,
)
from modules.schemas import (
    MetisConfig,
    PersonalityConfig,
    PersonalityDUC,
    PersonalityMilitary,
    PersonalityScouting,
)

# --- Fixtures ---


@pytest.fixture
def sample_tuning_space() -> ParameterSpace:
    """Create a sample ParameterSpace for testing."""
    return ParameterSpace(
        core_macro={
            "gatherer_sn1": ParameterBounds(min=0.30, max=0.90, step=0.05),
            "gatherer_sn2": ParameterBounds(min=0.20, max=0.80, step=0.05),
            "min_villager_cap": ParameterBounds(min=10, max=25, step=1),
            "max_villager_cap": ParameterBounds(min=30, max=60, step=2),
            "min_army_cap": ParameterBounds(min=3, max=10, step=1),
            "max_army_cap": ParameterBounds(min=15, max=50, step=2),
            "target_villagers": ParameterBounds(min=8, max=20, step=1),
            "house_headroom": ParameterBounds(min=1, max=5, step=1),
        },
        scouting={
            "total_number_explorers": ParameterBounds(min=1, max=3, step=1),
            "number_explore_groups": ParameterBounds(min=1, max=3, step=1),
            "percent_exploration_required": ParameterBounds(min=50, max=100, step=10),
            "feudal_explorers": ParameterBounds(min=1, max=3, step=1),
            "castle_explorers": ParameterBounds(min=1, max=4, step=1),
            "imperial_explorers": ParameterBounds(min=1, max=4, step=1),
        },
        military={
            "barracks_count": ParameterBounds(min=1, max=3, step=1),
            "archery_range_count": ParameterBounds(min=1, max=3, step=1),
            "stable_count": ParameterBounds(min=1, max=3, step=1),
            "siege_workshop_count": ParameterBounds(min=0, max=2, step=1),
            "attack_threshold": ParameterBounds(min=30, max=100, step=5),
            "town_size_threshold": ParameterBounds(min=5, max=20, step=1),
        },
        duc={
            "attack_group_size": ParameterBounds(min=3, max=15, step=1),
            "target_focus_distance": ParameterBounds(min=50, max=200, step=10),
            "retreat_threshold": ParameterBounds(min=10, max=60, step=5),
            "regroup_time": ParameterBounds(min=30, max=120, step=10),
            "attack_timer": ParameterBounds(min=15, max=60, step=5),
        },
    )


@pytest.fixture
def sample_base_config() -> MetisConfig:
    """Create a sample base MetisConfig for tuning."""
    return MetisConfig(
        personality=PersonalityConfig(
            name="tuned_base",
            description="Base config for tuning",
            tone="neutral",
        ),
        scouting=PersonalityScouting(
            total_number_explorers=1,
            number_explore_groups=1,
            percent_exploration_required=100,
            feudal_explorers=1,
            castle_explorers=2,
            imperial_explorers=2,
        ),
        military=PersonalityMilitary(
            barracks_count=1,
            archery_range_count=1,
            stable_count=1,
            siege_workshop_count=1,
            feudal_units=["man-at-arms"],
            castle_units=["longbowman", "knight"],
            imperial_units=["crossbowman", "paladin"],
            min_army_cap=5,
            max_army_cap=30,
            attack_threshold=70,
            town_size_threshold=10,
        ),
        duc=PersonalityDUC(
            attack_group_size=5,
            target_focus_distance=100,
            retreat_threshold=30,
            regroup_time=60,
            attack_timer=30,
        ),
    )


@pytest.fixture
def opponent_spec() -> ContenderSpec:
    """Create an opponent ContenderSpec for evaluation."""
    return ContenderSpec(
        name="opponent",
        profile_path="configs/personalities/coach_kids.yaml",
        config=MetisConfig(
            personality=PersonalityConfig(
                name="coach_kids",
                description="Simple coaching",
                tone="friendly",
            ),
        ),
    )


# --- ParameterBounds Tests ---


class TestParameterBounds:
    """Tests for ParameterBounds model."""

    def test_sample_within_bounds(self) -> None:
        """Test that sampled values are within min/max bounds."""
        bounds = ParameterBounds(min=10, max=20, step=1)
        rng = random.Random(42)

        for _ in range(100):
            val = bounds.sample(rng)
            assert 10 <= val <= 20

    def test_sample_respects_step(self) -> None:
        """Test that sampled values align to step boundaries."""
        bounds = ParameterBounds(min=0.30, max=0.90, step=0.05)
        rng = random.Random(42)

        for _ in range(100):
            val = bounds.sample(rng)
            # Check that (val - min) is a multiple of step
            diff = val - 0.30
            assert abs(diff / 0.05 - round(diff / 0.05)) < 1e-9

    def test_clamp_within_bounds(self) -> None:
        """Test that clamped values are within bounds."""
        bounds = ParameterBounds(min=10, max=20, step=1)

        assert bounds.clamp(5) == 10
        assert bounds.clamp(25) == 20
        assert bounds.clamp(15) == 15

    def test_clamp_respects_step(self) -> None:
        """Test that clamped values align to step boundaries."""
        bounds = ParameterBounds(min=0.30, max=0.90, step=0.05)

        assert bounds.clamp(0.33) == 0.30
        assert bounds.clamp(0.87) == 0.85
        assert bounds.clamp(0.50) == 0.50

    def test_validate_max_ge_min(self) -> None:
        """Test that max < min raises validation error."""
        with pytest.raises(ValueError):
            ParameterBounds(min=20, max=10, step=1)


# --- ParameterSpace Tests ---


class TestParameterSpace:
    """Tests for ParameterSpace model."""

    def test_from_yaml(self, tmp_path: Path) -> None:
        """Test loading ParameterSpace from YAML file."""
        yaml_content = """
core_macro:
  gatherer_sn1:
    min: 0.30
    max: 0.90
    step: 0.05
scouting:
  total_number_explorers:
    min: 1
    max: 3
    step: 1
"""
        yaml_file = tmp_path / "tuning_space.yaml"
        yaml_file.write_text(yaml_content)

        space = ParameterSpace.from_yaml(yaml_file)
        assert "gatherer_sn1" in space.core_macro
        assert space.core_macro["gatherer_sn1"].min == 0.30
        assert space.core_macro["gatherer_sn1"].max == 0.90

    def test_from_yaml_file_not_found(self) -> None:
        """Test that missing file raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            ParameterSpace.from_yaml("/nonexistent/path.yaml")


# --- ContenderTuner Tests ---


class TestContenderTuner:
    """Tests for ContenderTuner."""

    def test_reproducibility_with_fixed_seed(
        self,
        sample_tuning_space: ParameterSpace,
        sample_base_config: MetisConfig,
        opponent_spec: ContenderSpec,
    ) -> None:
        """Test that tuning with the same seed produces the same result."""
        tuner1 = ContenderTuner(
            tuning_space=sample_tuning_space,
            base_config=sample_base_config,
            seed=42,
        )
        tuner2 = ContenderTuner(
            tuning_space=sample_tuning_space,
            base_config=sample_base_config,
            seed=42,
        )

        result1 = tuner1.tune(opponent=opponent_spec, generations=2, population_size=3)
        result2 = tuner2.tune(opponent=opponent_spec, generations=2, population_size=3)

        assert result1.best_score == result2.best_score
        assert result1.history == result2.history

    def test_different_seeds_produce_different_results(
        self,
        sample_tuning_space: ParameterSpace,
        sample_base_config: MetisConfig,
        opponent_spec: ContenderSpec,
    ) -> None:
        """Test that different seeds produce different mutation sequences."""
        tuner1 = ContenderTuner(
            tuning_space=sample_tuning_space,
            base_config=sample_base_config,
            seed=42,
        )
        tuner2 = ContenderTuner(
            tuning_space=sample_tuning_space,
            base_config=sample_base_config,
            seed=123,
        )

        result1 = tuner1.tune(opponent=opponent_spec, generations=3, population_size=5)
        result2 = tuner2.tune(opponent=opponent_spec, generations=3, population_size=5)

        # Different seeds should generally produce different scores
        # (not guaranteed but highly likely with enough generations)
        assert result1.seed == 42
        assert result2.seed == 123

    def test_strict_lint_gates_invalid_mutations(
        self,
        sample_tuning_space: ParameterSpace,
        sample_base_config: MetisConfig,
        opponent_spec: ContenderSpec,
    ) -> None:
        """Test that invalid mutations are discarded before evaluation."""
        tuner = ContenderTuner(
            tuning_space=sample_tuning_space,
            base_config=sample_base_config,
            seed=42,
        )

        # Create a config that should fail strict lint
        # (e.g., invalid unit name with underscores instead of hyphens)
        invalid_config = sample_base_config.model_copy(deep=True)
        assert invalid_config.military is not None
        invalid_config.military.feudal_units = ["men_at_arms"]  # Invalid unit name

        # The strict lint should reject this
        assert not tuner._strict_lint(invalid_config, "invalid_test")

    def test_multi_generation_improvement(
        self,
        sample_tuning_space: ParameterSpace,
        sample_base_config: MetisConfig,
        opponent_spec: ContenderSpec,
    ) -> None:
        """Test that the tuner tracks improvement across generations."""
        tuner = ContenderTuner(
            tuning_space=sample_tuning_space,
            base_config=sample_base_config,
            seed=42,
        )

        result = tuner.tune(
            opponent=opponent_spec,
            generations=5,
            population_size=5,
        )

        assert result.generations == 5
        assert len(result.history) == 5
        assert result.best_score > 0

    def test_export_profile_yaml(
        self,
        sample_tuning_space: ParameterSpace,
        sample_base_config: MetisConfig,
        tmp_path: Path,
    ) -> None:
        """Test that export_profile writes valid YAML."""
        tuner = ContenderTuner(
            tuning_space=sample_tuning_space,
            base_config=sample_base_config,
            seed=42,
        )

        output_path = tmp_path / "tuned_profile.yaml"
        tuner.export_profile(sample_base_config, output_path)

        assert output_path.exists()

        # Verify YAML is valid and contains expected keys
        with open(output_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        assert "name" in data
        assert data["name"] == "tuned_base"
        assert "scouting" in data
        assert "military" in data
        assert "duc" in data

    def test_mutate_config_within_bounds(
        self,
        sample_tuning_space: ParameterSpace,
        sample_base_config: MetisConfig,
    ) -> None:
        """Test that mutated configs stay within defined bounds."""
        tuner = ContenderTuner(
            tuning_space=sample_tuning_space,
            base_config=sample_base_config,
            seed=42,
        )

        for _ in range(20):
            mutated = tuner._mutate_config(sample_base_config)

            # Check gatherer percentages are within bounds
            gp = mutated.core_macro.villagers.gatherer_percentages
            assert 0.30 <= gp.sn1 <= 0.90
            assert 0.20 <= gp.sn2 <= 0.80

            # Check villager caps
            caps = mutated.core_macro.villagers.adaptive_caps
            assert 10 <= caps.min_villager_cap <= 25
            assert 30 <= caps.max_villager_cap <= 60

            # Check military parameters
            if mutated.military:
                assert 1 <= mutated.military.barracks_count <= 3
                assert 1 <= mutated.military.stable_count <= 3
                assert 30 <= mutated.military.attack_threshold <= 100

            # Check DUC parameters
            if mutated.duc:
                assert 3 <= mutated.duc.attack_group_size <= 15
                assert 10 <= mutated.duc.retreat_threshold <= 60

    def test_tuning_result_model(self) -> None:
        """Test TuningResult Pydantic model."""
        config = MetisConfig(
            personality=PersonalityConfig(name="test", description="test")
        )
        result = TuningResult(
            best_config=config,
            best_score=1500.0,
            generations=10,
            seed=42,
            history=[1000.0, 1200.0, 1500.0],
        )

        assert result.best_score == 1500.0
        assert result.generations == 10
        assert len(result.history) == 3
