"""Unit tests for Metis Scouting Module.

Tests cover:
- ScoutingConfig validation
- Compile-time rule generation (emit_scouting_rules)
- Initialization rules with (true) + (disable-self)
- Age-aware exploration adjustments
- PerLinter compliance
"""

import pytest

from compiler.allocator import IDAllocator
from compiler.emitter import PerEmitter
from compiler.ir import DefRule, Script
from modules.schemas import CoreMacroConfig, MetisConfig
from modules.scouting import ScoutingConfig, emit_scouting_rules


# =============================================================================
# ScoutingConfig Tests
# =============================================================================


class TestScoutingConfig:
    """Tests for ScoutingConfig validation."""

    def test_defaults(self) -> None:
        """ScoutingConfig should have sensible defaults."""
        config = ScoutingConfig()
        assert config.total_number_explorers == 1
        assert config.number_explore_groups == 1
        assert config.percent_exploration_required == 100
        assert config.cap_civilian_explorers == 0
        assert config.feudal_explorers == 1
        assert config.castle_explorers == 2
        assert config.imperial_explorers == 2

    def test_custom_values(self) -> None:
        """ScoutingConfig should accept custom values."""
        config = ScoutingConfig(
            total_number_explorers=2,
            number_explore_groups=2,
            percent_exploration_required=50,
            cap_civilian_explorers=1,
            feudal_explorers=1,
            castle_explorers=3,
            imperial_explorers=3,
        )
        assert config.total_number_explorers == 2
        assert config.number_explore_groups == 2
        assert config.percent_exploration_required == 50
        assert config.cap_civilian_explorers == 1
        assert config.feudal_explorers == 1
        assert config.castle_explorers == 3
        assert config.imperial_explorers == 3

    def test_invalid_percent_exploration_required(self) -> None:
        """ScoutingConfig should reject percent_exploration_required outside 0-100."""
        with pytest.raises(ValueError):
            ScoutingConfig(percent_exploration_required=101)
        with pytest.raises(ValueError):
            ScoutingConfig(percent_exploration_required=-1)

    def test_invalid_negative_explorers(self) -> None:
        """ScoutingConfig should reject negative explorer counts."""
        with pytest.raises(ValueError):
            ScoutingConfig(total_number_explorers=-1)
        with pytest.raises(ValueError):
            ScoutingConfig(feudal_explorers=-1)
        with pytest.raises(ValueError):
            ScoutingConfig(castle_explorers=-1)
        with pytest.raises(ValueError):
            ScoutingConfig(imperial_explorers=-1)

    def test_invalid_negative_explore_groups(self) -> None:
        """ScoutingConfig should reject negative explore groups."""
        with pytest.raises(ValueError):
            ScoutingConfig(number_explore_groups=-1)

    def test_invalid_negative_civilian_cap(self) -> None:
        """ScoutingConfig should reject negative civilian explorer cap."""
        with pytest.raises(ValueError):
            ScoutingConfig(cap_civilian_explorers=-1)


# =============================================================================
# emit_scouting_rules Tests
# =============================================================================


class TestEmitScoutingRules:
    """Tests for compile-time scouting rule generation."""

    def setup_method(self) -> None:
        """Set up test fixtures."""
        self.config = MetisConfig(core_macro=CoreMacroConfig())
        self.allocator = IDAllocator()
        self.scouting_config = ScoutingConfig()

    def test_emit_scouting_rules_returns_list(self) -> None:
        """emit_scouting_rules should return a list of DefRule."""
        rules = emit_scouting_rules(
            self.config, self.allocator, self.scouting_config
        )
        assert isinstance(rules, list)
        assert len(rules) > 0
        assert all(isinstance(r, DefRule) for r in rules)

    def test_emit_scouting_rules_contains_init_rules(self) -> None:
        """Should emit initialization rules for all scouting strategic numbers."""
        rules = emit_scouting_rules(
            self.config, self.allocator, self.scouting_config
        )
        rule_names = [r.name for r in rules]
        assert "init_sn_total_number_explorers" in rule_names
        assert "init_sn_number_explore_groups" in rule_names
        assert "init_sn_percent_exploration_required" in rule_names
        assert "init_sn_cap_civilian_explorers" in rule_names

    def test_emit_scouting_rules_contains_age_rules(self) -> None:
        """Should emit age-aware exploration adjustment rules."""
        rules = emit_scouting_rules(
            self.config, self.allocator, self.scouting_config
        )
        rule_names = [r.name for r in rules]
        assert "scouting_feudal_age" in rule_names
        assert "scouting_castle_age" in rule_names
        assert "scouting_imperial_age" in rule_names

    def test_emit_scouting_rules_init_uses_true_fact(self) -> None:
        """Initialization rules should use Fact(name='true', expression='')."""
        rules = emit_scouting_rules(
            self.config, self.allocator, self.scouting_config
        )
        init_rules = [r for r in rules if r.name.startswith("init_")]

        for rule in init_rules:
            assert len(rule.conditions) == 1, f"Rule {rule.name} should have 1 condition"
            fact = rule.conditions[0]
            assert fact.name == "true", f"Rule {rule.name} should use 'true' fact"
            assert fact.expression == "", f"Rule {rule.name} should have empty expression"

    def test_emit_scouting_rules_init_uses_disable_self(self) -> None:
        """Initialization rules should use disable-self for one-shot behavior."""
        rules = emit_scouting_rules(
            self.config, self.allocator, self.scouting_config
        )
        init_rules = [r for r in rules if r.name.startswith("init_")]

        for rule in init_rules:
            action_names = [a.name for a in rule.actions]
            assert "disable-self" in action_names, (
                f"Rule {rule.name} missing disable-self"
            )

    def test_emit_scouting_rules_init_uses_set_strategic_number(self) -> None:
        """Initialization rules should use set-strategic-number action."""
        rules = emit_scouting_rules(
            self.config, self.allocator, self.scouting_config
        )
        init_rules = [r for r in rules if r.name.startswith("init_")]

        for rule in init_rules:
            action_names = [a.name for a in rule.actions]
            assert "set-strategic-number" in action_names, (
                f"Rule {rule.name} missing set-strategic-number"
            )

    def test_emit_scouting_rules_age_uses_current_age(self) -> None:
        """Age-aware rules should use current-age fact."""
        rules = emit_scouting_rules(
            self.config, self.allocator, self.scouting_config
        )
        age_rules = [r for r in rules if r.name.startswith("scouting_")]

        for rule in age_rules:
            cond_names = [c.name for c in rule.conditions]
            assert "current-age" in cond_names, (
                f"Rule {rule.name} missing current-age condition"
            )

    def test_emit_scouting_rules_age_uses_set_strategic_number(self) -> None:
        """Age-aware rules should use set-strategic-number action."""
        rules = emit_scouting_rules(
            self.config, self.allocator, self.scouting_config
        )
        age_rules = [r for r in rules if r.name.startswith("scouting_")]

        for rule in age_rules:
            action_names = [a.name for a in rule.actions]
            assert "set-strategic-number" in action_names, (
                f"Rule {rule.name} missing set-strategic-number"
            )

    def test_emit_scouting_rules_init_before_age_rules(self) -> None:
        """Initialization rules must appear before age-aware rules."""
        rules = emit_scouting_rules(
            self.config, self.allocator, self.scouting_config
        )
        rule_names = [r.name for r in rules]

        init_indices = [
            i for i, name in enumerate(rule_names) if name.startswith("init_")
        ]
        age_indices = [
            i for i, name in enumerate(rule_names) if name.startswith("scouting_")
        ]

        assert len(init_indices) > 0, "No init_* rules found"
        assert len(age_indices) > 0, "No scouting_* rules found"

        max_init_idx = max(init_indices)
        min_age_idx = min(age_indices)
        assert max_init_idx < min_age_idx, (
            f"Init rules must come before age rules. "
            f"Last init at index {max_init_idx}, first age at index {min_age_idx}"
        )

    def test_emit_scouting_rules_passes_per_linter(self) -> None:
        """All emitted scouting rules should pass PerLinter."""
        rules = emit_scouting_rules(
            self.config, self.allocator, self.scouting_config
        )
        script = Script(name="test_scouting", rules=tuple(rules))
        emitter = PerEmitter()
        lint_result = emitter.lint(script)
        assert lint_result.valid, f"Lint errors: {lint_result.errors}"

    def test_emit_scouting_rules_contains_aoe2_tokens(self) -> None:
        """Emitted rules should contain real AoE2: DE tokens."""
        rules = emit_scouting_rules(
            self.config, self.allocator, self.scouting_config
        )
        all_text = " ".join(
            f"{r.name} {c.name} {c.expression} {a.name} {' '.join(a.commands)}"
            for r in rules
            for c in r.conditions
            for a in r.actions
        )
        # Check for canonical AoE2: DE tokens
        assert "set-strategic-number" in all_text
        assert "sn-total-number-explorers" in all_text
        assert "sn-number-explore-groups" in all_text
        assert "sn-percent-exploration-required" in all_text
        assert "sn-cap-civilian-explorers" in all_text
        assert "disable-self" in all_text
        assert "current-age" in all_text
        assert "feudal-age" in all_text
        assert "castle-age" in all_text
        assert "imperial-age" in all_text

    def test_emit_scouting_rules_emits_correct_per_format(self) -> None:
        """Emitted scouting rules should produce correct .per format."""
        rules = emit_scouting_rules(
            self.config, self.allocator, self.scouting_config
        )
        script = Script(name="test_scouting", rules=tuple(rules))
        emitter = PerEmitter()
        result = emitter.emit_per(script)

        # Check for (true) without duplicate or trailing space
        assert "(true)" in result, "Should emit (true) for init conditions"
        assert "(true true)" not in result, "Should not emit (true true)"
        assert "(true )" not in result, "Should not emit (true ) with trailing space"

        # Check for (disable-self) without trailing space
        assert "(disable-self)" in result, "Should emit (disable-self)"
        assert "(disable-self )" not in result, (
            "Should not emit (disable-self ) with trailing space"
        )
        assert "(disable-self disable-self)" not in result, (
            "Should not emit duplicate disable-self"
        )

    def test_emit_scouting_rules_custom_config(self) -> None:
        """Should use custom ScoutingConfig values when provided."""
        custom_config = ScoutingConfig(
            total_number_explorers=3,
            number_explore_groups=2,
            percent_exploration_required=75,
            cap_civilian_explorers=1,
            feudal_explorers=2,
            castle_explorers=3,
            imperial_explorers=4,
        )
        rules = emit_scouting_rules(self.config, self.allocator, custom_config)

        # Check init rules use custom values
        init_rules = {r.name: r for r in rules if r.name.startswith("init_")}

        # sn-total-number-explorers should be 3
        total_rule = init_rules["init_sn_total_number_explorers"]
        sn_action = next(
            a for a in total_rule.actions if a.name == "set-strategic-number"
        )
        assert sn_action.commands[1] == "3"

        # sn-number-explore-groups should be 2
        groups_rule = init_rules["init_sn_number_explore_groups"]
        sn_action = next(
            a for a in groups_rule.actions if a.name == "set-strategic-number"
        )
        assert sn_action.commands[1] == "2"

        # sn-percent-exploration-required should be 75
        percent_rule = init_rules["init_sn_percent_exploration_required"]
        sn_action = next(
            a for a in percent_rule.actions if a.name == "set-strategic-number"
        )
        assert sn_action.commands[1] == "75"

        # sn-cap-civilian-explorers should be 1
        cap_rule = init_rules["init_sn_cap_civilian_explorers"]
        sn_action = next(
            a for a in cap_rule.actions if a.name == "set-strategic-number"
        )
        assert sn_action.commands[1] == "1"

        # Check age rules use custom values
        age_rules = {r.name: r for r in rules if r.name.startswith("scouting_")}

        # Feudal should be 2
        feudal_rule = age_rules["scouting_feudal_age"]
        sn_action = next(
            a for a in feudal_rule.actions if a.name == "set-strategic-number"
        )
        assert sn_action.commands[1] == "2"

        # Castle should be 3
        castle_rule = age_rules["scouting_castle_age"]
        sn_action = next(
            a for a in castle_rule.actions if a.name == "set-strategic-number"
        )
        assert sn_action.commands[1] == "3"

        # Imperial should be 4
        imperial_rule = age_rules["scouting_imperial_age"]
        sn_action = next(
            a for a in imperial_rule.actions if a.name == "set-strategic-number"
        )
        assert sn_action.commands[1] == "4"

    def test_emit_scouting_rules_default_config(self) -> None:
        """Should use default ScoutingConfig when None is provided."""
        rules = emit_scouting_rules(self.config, self.allocator, None)

        # Check that rules are generated with defaults
        assert len(rules) == 7  # 4 init + 3 age rules

        # Verify default values in init rules
        init_rules = {r.name: r for r in rules if r.name.startswith("init_")}

        total_rule = init_rules["init_sn_total_number_explorers"]
        sn_action = next(
            a for a in total_rule.actions if a.name == "set-strategic-number"
        )
        assert sn_action.commands[1] == "1"  # Default total_number_explorers


if __name__ == "__main__":
    pytest.main([__file__, "-v"])