"""Unit tests for Metis Macro Kernel and Chat Bus.

Tests cover:
- Pydantic v2 config schemas
- Dark Age economy decisions
- Villager queue management
- House headroom
- Resource camp placement
- Dynamic gatherer percentage shifts
- Players-score-driven adaptive caps
- Milestone-gated chat cues
- Compile-time rule generation (emit_macro_rules, emit_chat_rules)
"""

import pytest

from compiler.allocator import IDAllocator
from compiler.emitter import PerEmitter
from compiler.ir import DefRule, Script
from modules.chat_bus import ChatBus, ChatCue, MilestoneType, emit_chat_rules
from modules.macro import GameState, MacroKernel, emit_macro_rules
from modules.schemas import (
    Age,
    CoreMacroConfig,
    MetisConfig,
    PersonalityConfig,
    load_core_macro_config,
    load_personality_config,
)


# =============================================================================
# Schema Tests
# =============================================================================


class TestConfigSchemas:
    """Tests for Pydantic v2 configuration schemas."""

    def test_core_macro_config_defaults(self) -> None:
        """CoreMacroConfig should have sensible defaults."""
        config = CoreMacroConfig()
        assert config.dark_age.initial_villagers == 5
        assert config.dark_age.target_villagers == 12
        assert config.dark_age.house_headroom == 2

    def test_core_macro_config_from_yaml(self) -> None:
        """CoreMacroConfig should load from YAML file."""
        config = load_core_macro_config("configs/core_macro.yaml")
        assert config.dark_age.initial_villagers == 5
        assert config.villagers.gatherer_percentages.sn1 == 0.70
        assert config.villagers.gatherer_percentages.sn2 == 0.60

    def test_personality_config_kids(self) -> None:
        """PersonalityConfig should load coach_kids.yaml."""
        config = load_personality_config("configs/personalities/coach_kids.yaml")
        assert config.name == "coach_kids"
        assert config.tone == "friendly"
        assert config.language.use_emojis is True

    def test_personality_config_adult(self) -> None:
        """PersonalityConfig should load coach_adult.yaml."""
        config = load_personality_config("configs/personalities/coach_adult.yaml")
        assert config.name == "coach_adult"
        assert config.tone == "professional"
        assert config.language.use_emojis is False

    def test_adaptive_caps_threshold_validation(self) -> None:
        """AdaptiveCaps should validate that low < high."""
        from modules.schemas import AdaptiveCaps

        # Valid thresholds
        caps = AdaptiveCaps(score_thresholds={"low": 0.3, "high": 0.7})
        assert caps.score_thresholds["low"] < caps.score_thresholds["high"]

        # Invalid thresholds should raise
        with pytest.raises(ValueError):
            AdaptiveCaps(score_thresholds={"low": 0.8, "high": 0.2})


# =============================================================================
# Macro Kernel Tests
# =============================================================================


class TestMacroKernel:
    """Tests for the Macro Kernel decision engine."""

    def setup_method(self) -> None:
        """Set up test fixtures."""
        self.config = CoreMacroConfig()
        self.kernel = MacroKernel(self.config)

    def test_gatherer_percentage_dark_age(self) -> None:
        """Gatherer percentage should be 70% in Dark Age."""
        pct = self.kernel.get_gatherer_percentage(Age.DARK)
        assert pct == 0.70

    def test_gatherer_percentage_feudal_age(self) -> None:
        """Gatherer percentage should be 60% in Feudal Age."""
        pct = self.kernel.get_gatherer_percentage(Age.FEUDAL)
        assert pct == 0.60

    def test_gatherer_percentage_castle_age(self) -> None:
        """Gatherer percentage should be 50% in Castle Age."""
        pct = self.kernel.get_gatherer_percentage(Age.CASTLE)
        assert pct == 0.50

    def test_gatherer_percentage_imperial_age(self) -> None:
        """Gatherer percentage should be 40% in Imperial Age."""
        pct = self.kernel.get_gatherer_percentage(Age.IMPERIAL)
        assert pct == 0.40

    def test_adaptive_caps_low_score(self) -> None:
        """Low player score should use minimum caps."""
        villager_cap, army_cap = self.kernel.calculate_adaptive_caps(0.1)
        assert villager_cap == 15
        assert army_cap == 5

    def test_adaptive_caps_high_score(self) -> None:
        """High player score should use maximum caps."""
        villager_cap, army_cap = self.kernel.calculate_adaptive_caps(0.9)
        assert villager_cap == 50
        assert army_cap == 30

    def test_adaptive_caps_mid_score(self) -> None:
        """Mid player score should interpolate between min and max."""
        villager_cap, army_cap = self.kernel.calculate_adaptive_caps(0.5)
        # Should be between min and max
        assert 15 < villager_cap < 50
        assert 5 < army_cap < 30

    def test_should_build_house_below_headroom(self) -> None:
        """Should build house when count is below headroom."""
        state = GameState(house_count=1)
        assert self.kernel.should_build_house(state) is True

    def test_should_build_house_above_headroom(self) -> None:
        """Should not build house when count is above headroom."""
        state = GameState(house_count=5)
        assert self.kernel.should_build_house(state) is False

    def test_should_queue_villager_below_cap(self) -> None:
        """Should queue villager when below adaptive cap."""
        state = GameState(villager_count=5, player_score=0.5)
        assert self.kernel.should_queue_villager(state) is True

    def test_should_queue_villager_at_cap(self) -> None:
        """Should not queue villager when at adaptive cap."""
        state = GameState(villager_count=50, player_score=0.9)
        assert self.kernel.should_queue_villager(state) is False

    def test_should_queue_military_below_cap(self) -> None:
        """Should queue military when below adaptive cap."""
        state = GameState(army_count=0, player_score=0.5)
        assert self.kernel.should_queue_military(state) is True

    def test_should_queue_military_at_cap(self) -> None:
        """Should not queue military when at adaptive cap."""
        state = GameState(army_count=30, player_score=0.9)
        assert self.kernel.should_queue_military(state) is False

    def test_resource_camp_priority_dark_age(self) -> None:
        """Dark Age should prioritize food and wood."""
        priority = self.kernel.get_resource_camp_priority(Age.DARK)
        assert priority[0].value == "food"
        assert priority[1].value == "wood"

    def test_resource_camp_priority_feudal_age(self) -> None:
        """Feudal Age should prioritize wood, food, gold."""
        priority = self.kernel.get_resource_camp_priority(Age.FEUDAL)
        assert priority[0].value == "wood"
        assert priority[1].value == "food"
        assert priority[2].value == "gold"

    def test_can_upgrade_to_feudal(self) -> None:
        """Should upgrade to Feudal when requirements met."""
        state = GameState(food=600, wood=300)
        assert self.kernel.can_upgrade_age(state, Age.FEUDAL) is True

    def test_cannot_upgrade_to_feudal(self) -> None:
        """Should not upgrade to Feudal when requirements not met."""
        state = GameState(food=400, wood=100)
        assert self.kernel.can_upgrade_age(state, Age.FEUDAL) is False

    def test_can_upgrade_to_castle(self) -> None:
        """Should upgrade to Castle when requirements met."""
        state = GameState(food=1100, wood=600, gold=300)
        assert self.kernel.can_upgrade_age(state, Age.CASTLE) is True

    def test_get_military_units_dark_age(self) -> None:
        """Dark Age should recommend militia."""
        units = self.kernel.get_military_units_for_age(Age.DARK)
        assert "militia" in units

    def test_get_military_units_feudal(self) -> None:
        """Feudal Age should recommend men_at_arms."""
        units = self.kernel.get_military_units_for_age(Age.FEUDAL)
        assert "men_at_arms" in units

    def test_get_counter_units(self) -> None:
        """Should return counter units for enemy composition."""
        enemy_units = {"knight": 5, "longbowman": 3}
        counters = self.kernel.get_counter_units(enemy_units)
        assert counters.get("knight") == "longbowman"
        assert counters.get("longbowman") == "knight"

    def test_make_decisions_house_priority(self) -> None:
        """House building should have highest priority."""
        state = GameState(house_count=1, villager_count=5, army_count=0)
        decisions = self.kernel.make_decisions(state)
        assert decisions[0].action == "build_house"
        assert decisions[0].priority == 10

    def test_make_decisions_villager_queue(self) -> None:
        """Villager queue should have high priority."""
        state = GameState(house_count=5, villager_count=5, army_count=0)
        decisions = self.kernel.make_decisions(state)
        assert any(d.action == "queue_villager" for d in decisions)

    def test_make_decisions_age_upgrade(self) -> None:
        """Age upgrade should be suggested when requirements met."""
        state = GameState(
            current_age=Age.DARK,
            food=600,
            wood=300,
            house_count=5,
            villager_count=10,
        )
        decisions = self.kernel.make_decisions(state)
        assert any(d.action == "upgrade_age" for d in decisions)


# =============================================================================
# Chat Bus Tests
# =============================================================================


class TestChatBus:
    """Tests for the milestone-gated Chat Bus."""

    def setup_method(self) -> None:
        """Set up test fixtures."""
        self.config = CoreMacroConfig()
        self.chat_bus = ChatBus(MetisConfig(core_macro=self.config))

    def test_feudal_age_hit_emits_once(self) -> None:
        """Feudal Age hit should emit only once."""
        state = GameState(current_age=Age.FEUDAL)

        # First check should emit
        cue = self.chat_bus.check_feudal_age_hit(state)
        assert cue is not None
        assert cue.milestone == MilestoneType.FEUDAL_AGE_HIT

        # Second check should not emit
        cue = self.chat_bus.check_feudal_age_hit(state)
        assert cue is None

    def test_feudal_age_hit_not_emitted_in_dark_age(self) -> None:
        """Feudal Age hit should not emit in Dark Age."""
        state = GameState(current_age=Age.DARK)
        cue = self.chat_bus.check_feudal_age_hit(state)
        assert cue is None

    def test_first_wave_warning_emits_once(self) -> None:
        """First wave warning should emit only once."""
        state = GameState(wave_time_remaining=20)

        # First check should emit
        cue = self.chat_bus.check_first_wave_warning(state)
        assert cue is not None
        assert cue.milestone == MilestoneType.FIRST_WAVE_WARNING

        # Second check should not emit
        cue = self.chat_bus.check_first_wave_warning(state)
        assert cue is None

    def test_first_wave_warning_not_emitted_too_early(self) -> None:
        """First wave warning should not emit too early."""
        state = GameState(wave_time_remaining=100)
        cue = self.chat_bus.check_first_wave_warning(state)
        assert cue is None

    def test_idle_check_emits_when_idle_units(self) -> None:
        """Idle check should emit when idle units detected."""
        state = GameState(idle_units=3)
        cue = self.chat_bus.check_idle_units(state)
        assert cue is not None
        assert cue.milestone == MilestoneType.IDLE_CHECK

    def test_idle_check_not_emitted_when_no_idle(self) -> None:
        """Idle check should not emit when no idle units."""
        state = GameState(idle_units=0)
        cue = self.chat_bus.check_idle_units(state)
        assert cue is None

    def test_counter_unit_feedback_emits(self) -> None:
        """Counter unit feedback should emit for enemy units."""
        state = GameState(enemy_units={"knight": 5})
        cue = self.chat_bus.check_counter_units(state)
        assert cue is not None
        assert cue.milestone == MilestoneType.COUNTER_UNIT_FEEDBACK

    def test_counter_unit_feedback_not_emitted_no_enemies(self) -> None:
        """Counter unit feedback should not emit without enemies."""
        state = GameState(enemy_units={})
        cue = self.chat_bus.check_counter_units(state)
        assert cue is None

    def test_check_all_milestones_returns_sorted(self) -> None:
        """check_all_milestones should return cues sorted by priority."""
        state = GameState(
            current_age=Age.FEUDAL,
            wave_time_remaining=20,
            idle_units=2,
            enemy_units={"knight": 3},
        )
        cues = self.chat_bus.check_all_milestones(state)
        # Should have multiple cues
        assert len(cues) >= 2
        # Should be sorted by priority (highest first)
        priorities = [c.priority for c in cues]
        assert priorities == sorted(priorities, reverse=True)

    def test_chat_bus_reset(self) -> None:
        """Chat bus reset should clear emitted milestones."""
        state = GameState(current_age=Age.FEUDAL)

        # Emit once
        self.chat_bus.check_feudal_age_hit(state)

        # Reset
        self.chat_bus.reset()

        # Should emit again after reset
        cue = self.chat_bus.check_feudal_age_hit(state)
        assert cue is not None

    def test_get_formatted_message_with_personality(self) -> None:
        """Formatted message should include emoji with personality."""
        from modules.schemas import PersonalityLanguage

        personality = PersonalityConfig(
            name="test",
            language=PersonalityLanguage(
                use_emojis=True,
                emojis={"success": "🎉"},
            ),
        )
        config = MetisConfig(core_macro=self.config, personality=personality)
        chat_bus = ChatBus(config)

        cue = ChatCue(
            milestone=MilestoneType.FEUDAL_AGE_HIT,
            message="Feudal Age achieved!",
        )
        formatted = chat_bus.get_formatted_message(cue)
        assert "🎉" in formatted

    def test_get_formatted_message_without_personality(self) -> None:
        """Formatted message should be plain without personality."""
        cue = ChatCue(
            milestone=MilestoneType.FEUDAL_AGE_HIT,
            message="Feudal Age achieved!",
        )
        formatted = self.chat_bus.get_formatted_message(cue)
        assert formatted == "Feudal Age achieved!"


# =============================================================================
# Integration Tests
# =============================================================================


class TestIntegration:
    """Integration tests for Macro Kernel and Chat Bus together."""

    def test_full_game_flow(self) -> None:
        """Test a full game flow from Dark Age to Feudal."""
        config = CoreMacroConfig()
        kernel = MacroKernel(config)
        chat_bus = ChatBus(MetisConfig(core_macro=config))

        # Dark Age state
        state = GameState(
            current_age=Age.DARK,
            villager_count=5,
            food=600,
            wood=300,
            house_count=1,
        )

        # Should suggest building house and upgrading
        decisions = kernel.make_decisions(state)
        assert any(d.action == "build_house" for d in decisions)
        assert any(d.action == "upgrade_age" for d in decisions)

        # Upgrade to Feudal
        state = GameState(
            current_age=Age.FEUDAL,
            villager_count=10,
            food=500,
            wood=400,
            house_count=3,
        )

        # Should emit Feudal Age hit
        cues = chat_bus.check_all_milestones(state)
        assert any(c.milestone == MilestoneType.FEUDAL_AGE_HIT for c in cues)

    def test_adaptive_economy_with_score(self) -> None:
        """Test adaptive economy based on player score."""
        config = CoreMacroConfig()
        kernel = MacroKernel(config)

        # Low score - conservative economy
        villager_cap_low, _ = kernel.calculate_adaptive_caps(0.2)
        assert villager_cap_low == 15

        # High score - aggressive economy
        state_high = GameState(player_score=0.9, villager_count=40)
        villager_cap_high, _ = kernel.calculate_adaptive_caps(0.9)
        assert villager_cap_high == 50

        # Should queue more villagers at high score
        assert kernel.should_queue_villager(state_high) is True


# =============================================================================
# Compile-Time Rule Generator Tests
# =============================================================================


class TestEmitMacroRules:
    """Tests for compile-time macro rule generation."""

    def setup_method(self) -> None:
        """Set up test fixtures."""
        self.config = CoreMacroConfig()
        self.allocator = IDAllocator()

    def test_emit_macro_rules_returns_list(self) -> None:
        """emit_macro_rules should return a list of DefRule."""
        rules = emit_macro_rules(self.config, self.allocator)
        assert isinstance(rules, list)
        assert len(rules) > 0
        assert all(isinstance(r, DefRule) for r in rules)

    def test_emit_macro_rules_contains_gatherer_percentages(self) -> None:
        """Should emit rules for set-strategic-number sn-*-gatherer-percentage."""
        rules = emit_macro_rules(self.config, self.allocator)
        rule_names = [r.name for r in rules]
        assert "gatherer_pct_dark" in rule_names
        assert "gatherer_pct_feudal" in rule_names
        assert "gatherer_pct_castle" in rule_names
        assert "gatherer_pct_imperial" in rule_names

    def test_emit_macro_rules_contains_villager_training(self) -> None:
        """Should emit villager training rules with can-train and unit-type-count-total."""
        rules = emit_macro_rules(self.config, self.allocator)
        villager_rules = [r for r in rules if r.name == "train_villager"]
        assert len(villager_rules) == 1
        rule = villager_rules[0]
        # Check conditions contain can-train and unit-type-count-total
        cond_names = [c.name for c in rule.conditions]
        assert "can-train" in cond_names
        assert "unit-type-count-total" in cond_names

    def test_emit_macro_rules_contains_house_headroom(self) -> None:
        """Should emit house headroom rules with housing-headroom and can-build."""
        rules = emit_macro_rules(self.config, self.allocator)
        house_rules = [r for r in rules if r.name == "build_house"]
        assert len(house_rules) == 1
        rule = house_rules[0]
        cond_names = [c.name for c in rule.conditions]
        assert "housing-headroom" in cond_names
        assert "can-build" in cond_names

    def test_emit_macro_rules_contains_resource_camps(self) -> None:
        """Should emit rules for lumber-camp, mill, and mining-camp."""
        rules = emit_macro_rules(self.config, self.allocator)
        rule_names = [r.name for r in rules]
        assert "build_lumber_camp" in rule_names
        assert "build_mill" in rule_names
        assert "build_mining_camp" in rule_names

    def test_emit_macro_rules_contains_age_up(self) -> None:
        """Should emit age-up rules with can-research and research."""
        rules = emit_macro_rules(self.config, self.allocator)
        age_rules = [r for r in rules if r.name == "research_feudal_age"]
        assert len(age_rules) == 1
        rule = age_rules[0]
        cond_names = [c.name for c in rule.conditions]
        assert "can-research" in cond_names

    def test_emit_macro_rules_passes_per_linter(self) -> None:
        """All emitted macro rules should pass PerLinter."""
        rules = emit_macro_rules(self.config, self.allocator)
        script = Script(name="test_macro", rules=tuple(rules))
        emitter = PerEmitter()
        lint_result = emitter.lint(script)
        assert lint_result.valid, f"Lint errors: {lint_result.errors}"

    def test_emit_macro_rules_contains_aoe2_tokens(self) -> None:
        """Emitted rules should contain real AoE2: DE tokens."""
        rules = emit_macro_rules(self.config, self.allocator)
        all_text = " ".join(
            f"{r.name} {c.name} {c.expression} {a.name} {' '.join(a.commands)}"
            for r in rules
            for c in r.conditions
            for a in r.actions
        )
        # Check for canonical AoE2: DE tokens
        assert "set-strategic-number" in all_text
        assert "sn-food-gatherer-percentage" in all_text
        assert "can-train" in all_text
        assert "train" in all_text
        assert "housing-headroom" in all_text
        assert "can-build" in all_text
        assert "build" in all_text
        assert "can-research" in all_text
        assert "research" in all_text
        assert "lumber-camp" in all_text
        assert "mill" in all_text
        assert "mining-camp" in all_text


class TestEmitChatRules:
    """Tests for compile-time chat rule generation."""

    def setup_method(self) -> None:
        """Set up test fixtures."""
        self.config = MetisConfig(core_macro=CoreMacroConfig())
        self.allocator = IDAllocator()

    def test_emit_chat_rules_returns_list(self) -> None:
        """emit_chat_rules should return a list of DefRule."""
        rules = emit_chat_rules(self.config, self.allocator)
        assert isinstance(rules, list)
        assert len(rules) >= 5  # Should have 5-6 rules
        assert all(isinstance(r, DefRule) for r in rules)

    def test_emit_chat_rules_contains_milestones(self) -> None:
        """Should emit rules for all milestone types."""
        rules = emit_chat_rules(self.config, self.allocator)
        rule_names = [r.name for r in rules]
        assert "chat_feudal_age_hit" in rule_names
        assert "chat_first_wave_warning" in rule_names
        assert "chat_idle_check" in rule_names
        assert "chat_counter_unit_feedback" in rule_names
        assert "chat_castle_age_hit" in rule_names

    def test_emit_chat_rules_uses_goal_pattern(self) -> None:
        """Rules should use goal <id> 0 pattern for one-shot triggering."""
        rules = emit_chat_rules(self.config, self.allocator)
        for rule in rules:
            # Skip initialization rules (they use true condition, not goal)
            if rule.name.startswith("init_goal_"):
                continue
            # Check that conditions include goal fact
            cond_names = [c.name for c in rule.conditions]
            assert "goal" in cond_names, f"Rule {rule.name} missing goal condition"

    def test_emit_chat_rules_uses_disable_self(self) -> None:
        """Rules should use disable-self to ensure one-shot behavior."""
        rules = emit_chat_rules(self.config, self.allocator)
        for rule in rules:
            action_names = [a.name for a in rule.actions]
            assert "disable-self" in action_names, f"Rule {rule.name} missing disable-self"

    def test_emit_chat_rules_uses_set_goal(self) -> None:
        """Rules should use set-goal to mark milestone as emitted."""
        rules = emit_chat_rules(self.config, self.allocator)
        for rule in rules:
            action_names = [a.name for a in rule.actions]
            assert "set-goal" in action_names, f"Rule {rule.name} missing set-goal"

    def test_emit_chat_rules_uses_chat_to_all(self) -> None:
        """Rules should use chat-to-all for messaging."""
        rules = emit_chat_rules(self.config, self.allocator)
        for rule in rules:
            # Skip initialization rules (they don't emit chat messages)
            if rule.name.startswith("init_goal_"):
                continue
            action_names = [a.name for a in rule.actions]
            assert "chat-to-all" in action_names, f"Rule {rule.name} missing chat-to-all"

    def test_emit_chat_rules_kids_personality(self) -> None:
        """Should use kid-friendly copy for coach_kids personality."""
        personality = PersonalityConfig(
            name="coach_kids",
            tone="friendly",
        )
        config = MetisConfig(core_macro=CoreMacroConfig(), personality=personality)
        allocator = IDAllocator()
        rules = emit_chat_rules(config, allocator)
        # Check that messages contain kid-friendly language
        feudal_rule = next(r for r in rules if r.name == "chat_feudal_age_hit")
        chat_action = next(a for a in feudal_rule.actions if a.name == "chat-to-all")
        msg = chat_action.commands[0]
        assert "You reached" in msg or "You have" in msg or "Click" in msg

    def test_emit_chat_rules_adult_personality(self) -> None:
        """Should use professional copy for coach_adult personality."""
        personality = PersonalityConfig(
            name="coach_adult",
            tone="professional",
        )
        config = MetisConfig(core_macro=CoreMacroConfig(), personality=personality)
        allocator = IDAllocator()
        rules = emit_chat_rules(config, allocator)
        # Check that messages contain professional language
        feudal_rule = next(r for r in rules if r.name == "chat_feudal_age_hit")
        chat_action = next(a for a in feudal_rule.actions if a.name == "chat-to-all")
        msg = chat_action.commands[0]
        assert "achieved" in msg or "focus" in msg or "production" in msg

    def test_emit_chat_rules_passes_per_linter(self) -> None:
        """All emitted chat rules should pass PerLinter."""
        rules = emit_chat_rules(self.config, self.allocator)
        script = Script(name="test_chat", rules=tuple(rules))
        emitter = PerEmitter()
        lint_result = emitter.lint(script)
        assert lint_result.valid, f"Lint errors: {lint_result.errors}"

    def test_emit_chat_rules_contains_aoe2_tokens(self) -> None:
        """Emitted rules should contain real AoE2: DE tokens."""
        rules = emit_chat_rules(self.config, self.allocator)
        all_text = " ".join(
            f"{r.name} {c.name} {c.expression} {a.name} {' '.join(a.commands)}"
            for r in rules
            for c in r.conditions
            for a in r.actions
        )
        # Check for canonical AoE2: DE tokens
        assert "goal" in all_text
        assert "set-goal" in all_text
        assert "disable-self" in all_text
        assert "chat-to-all" in all_text
        assert "current-age" in all_text
        assert "game-time" in all_text

    def test_emit_chat_rules_goal_init_before_chat_rules(self) -> None:
        """Goal initialization rules must appear before chat_* rules."""
        rules = emit_chat_rules(self.config, self.allocator)
        rule_names = [r.name for r in rules]
        
        # Find indices of init_goal_* rules and chat_* rules
        init_indices = [i for i, name in enumerate(rule_names) if name.startswith("init_goal_")]
        chat_indices = [i for i, name in enumerate(rule_names) if name.startswith("chat_")]
        
        # Should have both init and chat rules
        assert len(init_indices) > 0, "No init_goal_* rules found"
        assert len(chat_indices) > 0, "No chat_* rules found"
        
        # All init rules should come before all chat rules
        max_init_idx = max(init_indices)
        min_chat_idx = min(chat_indices)
        assert max_init_idx < min_chat_idx, (
            f"Goal init rules must come before chat rules. "
            f"Last init at index {max_init_idx}, first chat at index {min_chat_idx}"
        )

    def test_emit_chat_rules_goal_init_uses_true_fact(self) -> None:
        """Goal initialization rules should use Fact(name='true', expression='')."""
        rules = emit_chat_rules(self.config, self.allocator)
        init_rules = [r for r in rules if r.name.startswith("init_goal_")]
        
        for rule in init_rules:
            # Should have exactly one condition with name='true' and empty expression
            assert len(rule.conditions) == 1, f"Rule {rule.name} should have 1 condition"
            fact = rule.conditions[0]
            assert fact.name == "true", f"Rule {rule.name} should use 'true' fact"
            assert fact.expression == "", f"Rule {rule.name} should have empty expression"

    def test_emit_chat_rules_emits_correct_per_format(self) -> None:
        """Emitted chat rules should produce correct .per format with (true) and (disable-self)."""
        rules = emit_chat_rules(self.config, self.allocator)
        script = Script(name="test_chat", rules=tuple(rules))
        emitter = PerEmitter()
        result = emitter.emit_per(script)
        
        # Check for (true) without duplicate or trailing space
        assert "(true)" in result, "Should emit (true) for goal init conditions"
        assert "(true true)" not in result, "Should not emit (true true)"
        assert "(true )" not in result, "Should not emit (true ) with trailing space"
        
        # Check for (disable-self) without trailing space
        assert "(disable-self)" in result, "Should emit (disable-self)"
        assert "(disable-self )" not in result, "Should not emit (disable-self ) with trailing space"
        assert "(disable-self disable-self)" not in result, "Should not emit duplicate disable-self"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
