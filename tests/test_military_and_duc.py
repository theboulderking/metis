"""Unit tests for Metis Military and DUC Modules.

Tests cover:
- MilitaryConfig validation
- DUCConfig validation
- Compile-time rule generation (emit_military_rules, emit_duc_rules)
- Military production building rules
- Age-gated unit training
- Counter-unit reaction rules
- Town-size / attack-now rules
- Attack-group formation
- Target focus management
- Retreat/regroup rules
- Goal initialization with (true) + (disable-self)
- PerLinter compliance
"""

import pytest

from compiler.allocator import IDAllocator
from compiler.emitter import PerEmitter
from compiler.ir import DefRule, Script
from modules.duc import DUCConfig, emit_duc_rules
from modules.military import MilitaryConfig, emit_military_rules
from modules.schemas import CoreMacroConfig, MetisConfig


# =============================================================================
# MilitaryConfig Tests
# =============================================================================


class TestMilitaryConfig:
    """Tests for MilitaryConfig validation."""

    def test_defaults(self) -> None:
        """MilitaryConfig should have sensible defaults."""
        config = MilitaryConfig()
        assert config.barracks_count == 1
        assert config.archery_range_count == 1
        assert config.stable_count == 1
        assert config.siege_workshop_count == 1
        assert config.feudal_units == ("man-at-arms",)
        assert config.castle_units == ("longbowman", "knight")
        assert config.imperial_units == ("crossbowman", "paladin")
        assert config.min_army_cap == 5
        assert config.max_army_cap == 30
        assert config.attack_threshold == 70
        assert config.town_size_threshold == 10

    def test_custom_values(self) -> None:
        """MilitaryConfig should accept custom values."""
        config = MilitaryConfig(
            barracks_count=2,
            archery_range_count=2,
            stable_count=1,
            siege_workshop_count=1,
            feudal_units=("man-at-arms", "archer"),
            castle_units=("longbowman", "knight", "spearman"),
            imperial_units=("crossbowman", "paladin", "halberdier"),
            min_army_cap=10,
            max_army_cap=50,
            attack_threshold=80,
            town_size_threshold=15,
        )
        assert config.barracks_count == 2
        assert config.archery_range_count == 2
        assert config.stable_count == 1
        assert config.siege_workshop_count == 1
        assert config.feudal_units == ("man-at-arms", "archer")
        assert config.castle_units == ("longbowman", "knight", "spearman")
        assert config.imperial_units == ("crossbowman", "paladin", "halberdier")
        assert config.min_army_cap == 10
        assert config.max_army_cap == 50
        assert config.attack_threshold == 80
        assert config.town_size_threshold == 15

    def test_invalid_negative_building_counts(self) -> None:
        """MilitaryConfig should reject negative building counts."""
        with pytest.raises(ValueError):
            MilitaryConfig(barracks_count=-1)
        with pytest.raises(ValueError):
            MilitaryConfig(archery_range_count=-1)
        with pytest.raises(ValueError):
            MilitaryConfig(stable_count=-1)
        with pytest.raises(ValueError):
            MilitaryConfig(siege_workshop_count=-1)

    def test_invalid_army_caps(self) -> None:
        """MilitaryConfig should reject invalid army caps."""
        with pytest.raises(ValueError):
            MilitaryConfig(min_army_cap=-1)
        with pytest.raises(ValueError):
            MilitaryConfig(min_army_cap=10, max_army_cap=5)

    def test_invalid_attack_threshold(self) -> None:
        """MilitaryConfig should reject attack_threshold outside 0-100."""
        with pytest.raises(ValueError):
            MilitaryConfig(attack_threshold=101)
        with pytest.raises(ValueError):
            MilitaryConfig(attack_threshold=-1)

    def test_invalid_town_size_threshold(self) -> None:
        """MilitaryConfig should reject negative town_size_threshold."""
        with pytest.raises(ValueError):
            MilitaryConfig(town_size_threshold=-1)


# =============================================================================
# DUCConfig Tests
# =============================================================================


class TestDUCConfig:
    """Tests for DUCConfig validation."""

    def test_defaults(self) -> None:
        """DUCConfig should have sensible defaults."""
        config = DUCConfig()
        assert config.attack_group_size == 5
        assert config.target_focus_distance == 100
        assert config.retreat_threshold == 30
        assert config.regroup_time == 60
        assert config.attack_timer == 30

    def test_custom_values(self) -> None:
        """DUCConfig should accept custom values."""
        config = DUCConfig(
            attack_group_size=10,
            target_focus_distance=150,
            retreat_threshold=20,
            regroup_time=90,
            attack_timer=45,
        )
        assert config.attack_group_size == 10
        assert config.target_focus_distance == 150
        assert config.retreat_threshold == 20
        assert config.regroup_time == 90
        assert config.attack_timer == 45

    def test_invalid_attack_group_size(self) -> None:
        """DUCConfig should reject attack_group_size < 1."""
        with pytest.raises(ValueError):
            DUCConfig(attack_group_size=0)
        with pytest.raises(ValueError):
            DUCConfig(attack_group_size=-1)

    def test_invalid_target_focus_distance(self) -> None:
        """DUCConfig should reject negative target_focus_distance."""
        with pytest.raises(ValueError):
            DUCConfig(target_focus_distance=-1)

    def test_invalid_retreat_threshold(self) -> None:
        """DUCConfig should reject retreat_threshold outside 0-100."""
        with pytest.raises(ValueError):
            DUCConfig(retreat_threshold=101)
        with pytest.raises(ValueError):
            DUCConfig(retreat_threshold=-1)

    def test_invalid_regroup_time(self) -> None:
        """DUCConfig should reject negative regroup_time."""
        with pytest.raises(ValueError):
            DUCConfig(regroup_time=-1)

    def test_invalid_attack_timer(self) -> None:
        """DUCConfig should reject negative attack_timer."""
        with pytest.raises(ValueError):
            DUCConfig(attack_timer=-1)


# =============================================================================
# emit_military_rules Tests
# =============================================================================


class TestEmitMilitaryRules:
    """Tests for compile-time military rule generation."""

    def setup_method(self) -> None:
        """Set up test fixtures."""
        self.config = MetisConfig(core_macro=CoreMacroConfig())
        self.allocator = IDAllocator()
        self.military_config = MilitaryConfig()

    def test_emit_military_rules_returns_list(self) -> None:
        """emit_military_rules should return a list of DefRule."""
        rules = emit_military_rules(
            self.config, self.allocator, self.military_config
        )
        assert isinstance(rules, list)
        assert len(rules) > 0
        assert all(isinstance(r, DefRule) for r in rules)

    def test_emit_military_rules_contains_building_rules(self) -> None:
        """Should emit rules for all military production buildings."""
        rules = emit_military_rules(
            self.config, self.allocator, self.military_config
        )
        rule_names = [r.name for r in rules]
        assert "build_barracks" in rule_names
        assert "build_archery_range" in rule_names
        assert "build_stable" in rule_names
        assert "build_siege_workshop" in rule_names

    def test_emit_military_rules_contains_training_rules(self) -> None:
        """Should emit age-gated unit training rules."""
        rules = emit_military_rules(
            self.config, self.allocator, self.military_config
        )
        rule_names = [r.name for r in rules]
        # Check for feudal units
        assert "train_feudal_man-at-arms" in rule_names
        # Check for castle units
        assert "train_castle_longbowman" in rule_names
        assert "train_castle_knight" in rule_names
        # Check for imperial units
        assert "train_imperial_crossbowman" in rule_names
        assert "train_imperial_paladin" in rule_names

    def test_emit_military_rules_contains_counter_rules(self) -> None:
        """Should emit counter-unit reaction rules."""
        rules = emit_military_rules(
            self.config, self.allocator, self.military_config
        )
        rule_names = [r.name for r in rules]
        assert "counter_knight" in rule_names
        assert "counter_longbowman" in rule_names
        assert "counter_man_at_arms" in rule_names
        assert "counter_crossbowman" in rule_names

    def test_emit_military_rules_contains_attack_rules(self) -> None:
        """Should emit town-size / attack-now rules."""
        rules = emit_military_rules(
            self.config, self.allocator, self.military_config
        )
        rule_names = [r.name for r in rules]
        assert "attack_now_high_score" in rule_names
        assert "attack_now_town_size" in rule_names

    def test_emit_military_rules_building_uses_can_build(self) -> None:
        """Building rules should use can-build fact."""
        rules = emit_military_rules(
            self.config, self.allocator, self.military_config
        )
        building_rules = [
            r for r in rules if r.name.startswith("build_")
        ]

        for rule in building_rules:
            cond_names = [c.name for c in rule.conditions]
            assert "can-build" in cond_names, (
                f"Rule {rule.name} missing can-build condition"
            )

    def test_emit_military_rules_training_uses_current_age(self) -> None:
        """Training rules should use current-age fact."""
        rules = emit_military_rules(
            self.config, self.allocator, self.military_config
        )
        training_rules = [
            r for r in rules if r.name.startswith("train_")
        ]

        for rule in training_rules:
            cond_names = [c.name for c in rule.conditions]
            assert "current-age" in cond_names, (
                f"Rule {rule.name} missing current-age condition"
            )

    def test_emit_military_rules_training_uses_can_train(self) -> None:
        """Training rules should use can-train fact."""
        rules = emit_military_rules(
            self.config, self.allocator, self.military_config
        )
        training_rules = [
            r for r in rules if r.name.startswith("train_")
        ]

        for rule in training_rules:
            cond_names = [c.name for c in rule.conditions]
            assert "can-train" in cond_names, (
                f"Rule {rule.name} missing can-train condition"
            )

    def test_emit_military_rules_counter_uses_players_unit_type_count(self) -> None:
        """Counter rules should use players-unit-type-count fact."""
        rules = emit_military_rules(
            self.config, self.allocator, self.military_config
        )
        counter_rules = [
            r for r in rules if r.name.startswith("counter_")
        ]

        for rule in counter_rules:
            cond_names = [c.name for c in rule.conditions]
            assert "players-unit-type-count" in cond_names, (
                f"Rule {rule.name} missing players-unit-type-count condition"
            )

    def test_emit_military_rules_passes_per_linter(self) -> None:
        """All emitted military rules should pass PerLinter."""
        rules = emit_military_rules(
            self.config, self.allocator, self.military_config
        )
        script = Script(name="test_military", rules=tuple(rules))
        emitter = PerEmitter()
        lint_result = emitter.lint(script)
        assert lint_result.valid, f"Lint errors: {lint_result.errors}"

    def test_emit_military_rules_contains_aoe2_tokens(self) -> None:
        """Emitted rules should contain real AoE2: DE tokens."""
        rules = emit_military_rules(
            self.config, self.allocator, self.military_config
        )
        all_text = " ".join(
            f"{r.name} {c.name} {c.expression} {a.name} {' '.join(a.commands)}"
            for r in rules
            for c in r.conditions
            for a in r.actions
        )
        # Check for canonical AoE2: DE tokens
        assert "can-build" in all_text
        assert "build" in all_text
        assert "barracks" in all_text
        assert "archery-range" in all_text
        assert "stable" in all_text
        assert "siege-workshop" in all_text
        assert "current-age" in all_text
        assert "can-train" in all_text
        assert "train" in all_text
        assert "players-unit-type-count" in all_text
        assert "military-population" in all_text

    def test_emit_military_rules_custom_config(self) -> None:
        """Should use custom MilitaryConfig values when provided."""
        custom_config = MilitaryConfig(
            barracks_count=2,
            archery_range_count=3,
            stable_count=2,
            siege_workshop_count=1,
            feudal_units=("man-at-arms", "archer"),
            castle_units=("longbowman", "knight"),
            imperial_units=("crossbowman", "paladin"),
            min_army_cap=10,
            max_army_cap=50,
            attack_threshold=80,
            town_size_threshold=15,
        )
        rules = emit_military_rules(self.config, self.allocator, custom_config)

        # Check building rules use custom counts
        building_rules = {r.name: r for r in rules if r.name.startswith("build_")}

        # Barracks should check < 2
        barracks_rule = building_rules["build_barracks"]
        count_fact = next(
            c for c in barracks_rule.conditions if c.name == "building-type-count-total"
        )
        assert "2" in count_fact.expression

        # Archery range should check < 3
        archery_rule = building_rules["build_archery_range"]
        count_fact = next(
            c for c in archery_rule.conditions if c.name == "building-type-count-total"
        )
        assert "3" in count_fact.expression

        # Check training rules use custom units
        rule_names = [r.name for r in rules]
        assert "train_feudal_archer" in rule_names
        assert "train_feudal_man-at-arms" in rule_names

    def test_emit_military_rules_default_config(self) -> None:
        """Should use default MilitaryConfig when None is provided."""
        rules = emit_military_rules(self.config, self.allocator, None)

        # Check that rules are generated with defaults
        assert len(rules) > 0

        # Verify default values in building rules
        building_rules = {r.name: r for r in rules if r.name.startswith("build_")}

        # Barracks should check < 1 (default)
        barracks_rule = building_rules["build_barracks"]
        count_fact = next(
            c for c in barracks_rule.conditions if c.name == "building-type-count-total"
        )
        assert "1" in count_fact.expression


# =============================================================================
# emit_duc_rules Tests
# =============================================================================


class TestEmitDUCRules:
    """Tests for compile-time DUC rule generation."""

    def setup_method(self) -> None:
        """Set up test fixtures."""
        self.config = MetisConfig(core_macro=CoreMacroConfig())
        self.allocator = IDAllocator()
        self.duc_config = DUCConfig()

    def test_emit_duc_rules_returns_list(self) -> None:
        """emit_duc_rules should return a list of DefRule."""
        rules = emit_duc_rules(
            self.config, self.allocator, self.duc_config
        )
        assert isinstance(rules, list)
        assert len(rules) > 0
        assert all(isinstance(r, DefRule) for r in rules)

    def test_emit_duc_rules_contains_init_rules(self) -> None:
        """Should emit goal initialization rules."""
        rules = emit_duc_rules(
            self.config, self.allocator, self.duc_config
        )
        rule_names = [r.name for r in rules]
        assert "duc_init_attack_group" in rule_names
        assert "duc_init_target_focus" in rule_names
        assert "duc_init_retreat" in rule_names

    def test_emit_duc_rules_contains_attack_group_rules(self) -> None:
        """Should emit attack-group formation rules."""
        rules = emit_duc_rules(
            self.config, self.allocator, self.duc_config
        )
        rule_names = [r.name for r in rules]
        assert "duc_form_attack_group" in rule_names

    def test_emit_duc_rules_contains_target_focus_rules(self) -> None:
        """Should emit target focus rules."""
        rules = emit_duc_rules(
            self.config, self.allocator, self.duc_config
        )
        rule_names = [r.name for r in rules]
        assert "duc_focus_town_center" in rule_names
        assert "duc_focus_military_buildings" in rule_names

    def test_emit_duc_rules_contains_retreat_rules(self) -> None:
        """Should emit retreat/regroup rules."""
        rules = emit_duc_rules(
            self.config, self.allocator, self.duc_config
        )
        rule_names = [r.name for r in rules]
        assert "duc_retreat_when_losing" in rule_names
        assert "duc_regroup_after_retreat" in rule_names
        assert "duc_attack_on_timer" in rule_names

    def test_emit_duc_rules_init_uses_true_fact(self) -> None:
        """Initialization rules should use Fact(name='true', expression='')."""
        rules = emit_duc_rules(
            self.config, self.allocator, self.duc_config
        )
        init_rules = [r for r in rules if r.name.startswith("duc_init_")]

        for rule in init_rules:
            assert len(rule.conditions) == 1, f"Rule {rule.name} should have 1 condition"
            fact = rule.conditions[0]
            assert fact.name == "true", f"Rule {rule.name} should use 'true' fact"
            assert fact.expression == "", f"Rule {rule.name} should have empty expression"

    def test_emit_duc_rules_init_uses_disable_self(self) -> None:
        """Initialization rules should use disable-self for one-shot behavior."""
        rules = emit_duc_rules(
            self.config, self.allocator, self.duc_config
        )
        init_rules = [r for r in rules if r.name.startswith("duc_init_")]

        for rule in init_rules:
            action_names = [a.name for a in rule.actions]
            assert "disable-self" in action_names, (
                f"Rule {rule.name} missing disable-self"
            )

    def test_emit_duc_rules_init_uses_set_goal(self) -> None:
        """Initialization rules should use set-goal action."""
        rules = emit_duc_rules(
            self.config, self.allocator, self.duc_config
        )
        init_rules = [r for r in rules if r.name.startswith("duc_init_")]

        for rule in init_rules:
            action_names = [a.name for a in rule.actions]
            assert "set-goal" in action_names, (
                f"Rule {rule.name} missing set-goal"
            )

    def test_emit_duc_rules_allocates_goals_and_timers(self) -> None:
        """Should allocate goals and timers from allocator."""
        emit_duc_rules(
            self.config, self.allocator, self.duc_config
        )

        # Check that goals were allocated
        assert self.allocator.get_goal_id("duc_attack_group") > 0
        assert self.allocator.get_goal_id("duc_target_focus") > 0
        assert self.allocator.get_goal_id("duc_retreat") > 0

        # Check that timers were allocated
        assert self.allocator.get_timer_id("duc_regroup_timer") > 0
        assert self.allocator.get_timer_id("duc_attack_timer") > 0

    def test_emit_duc_rules_init_before_dependent_rules(self) -> None:
        """Initialization rules must appear before dependent rules."""
        rules = emit_duc_rules(
            self.config, self.allocator, self.duc_config
        )
        rule_names = [r.name for r in rules]

        init_indices = [
            i for i, name in enumerate(rule_names) if name.startswith("duc_init_")
        ]
        dependent_indices = [
            i for i, name in enumerate(rule_names) if not name.startswith("duc_init_")
        ]

        assert len(init_indices) > 0, "No init_* rules found"
        assert len(dependent_indices) > 0, "No dependent rules found"

        max_init_idx = max(init_indices)
        min_dep_idx = min(dependent_indices)
        assert max_init_idx < min_dep_idx, (
            f"Init rules must come before dependent rules. "
            f"Last init at index {max_init_idx}, first dependent at index {min_dep_idx}"
        )

    def test_emit_duc_rules_passes_per_linter(self) -> None:
        """All emitted DUC rules should pass PerLinter."""
        rules = emit_duc_rules(
            self.config, self.allocator, self.duc_config
        )
        script = Script(name="test_duc", rules=tuple(rules))
        emitter = PerEmitter()
        lint_result = emitter.lint(script)
        assert lint_result.valid, f"Lint errors: {lint_result.errors}"

    def test_emit_duc_rules_contains_aoe2_tokens(self) -> None:
        """Emitted rules should contain real AoE2: DE tokens."""
        rules = emit_duc_rules(
            self.config, self.allocator, self.duc_config
        )
        all_text = " ".join(
            f"{r.name} {c.name} {c.expression} {a.name} {' '.join(a.commands)}"
            for r in rules
            for c in r.conditions
            for a in r.actions
        )
        # Check for canonical AoE2: DE tokens
        assert "set-goal" in all_text
        assert "disable-self" in all_text
        assert "military-population" in all_text
        assert "players-building-type-count" in all_text
        assert "set-strategic-number" in all_text
        assert "enable-timer" in all_text
        assert "timer-triggered" in all_text

    def test_emit_duc_rules_custom_config(self) -> None:
        """Should use custom DUCConfig values when provided."""
        custom_config = DUCConfig(
            attack_group_size=10,
            target_focus_distance=150,
            retreat_threshold=20,
            regroup_time=90,
            attack_timer=45,
        )
        rules = emit_duc_rules(self.config, self.allocator, custom_config)

        # Check attack group rule uses custom size
        attack_rule = next(
            r for r in rules if r.name == "duc_form_attack_group"
        )
        count_fact = next(
            c for c in attack_rule.conditions if c.name == "military-population"
        )
        assert "10" in count_fact.expression

        # Check retreat rule uses custom threshold
        retreat_rule = next(
            r for r in rules if r.name == "duc_retreat_when_losing"
        )
        count_fact = next(
            c for c in retreat_rule.conditions if c.name == "military-population"
        )
        assert "20" in count_fact.expression

    def test_emit_duc_rules_default_config(self) -> None:
        """Should use default DUCConfig when None is provided."""
        rules = emit_duc_rules(self.config, self.allocator, None)

        # Check that rules are generated with defaults
        assert len(rules) > 0

        # Verify default values in attack group rule
        attack_rule = next(
            r for r in rules if r.name == "duc_form_attack_group"
        )
        count_fact = next(
            c for c in attack_rule.conditions if c.name == "military-population"
        )
        assert "5" in count_fact.expression  # Default attack_group_size


if __name__ == "__main__":
    pytest.main([__file__, "-v"])