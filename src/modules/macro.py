"""Metis Macro Kernel.

Implements Dark Age economy, villager queue management, house headroom,
resource camp placement, dynamic gatherer percentage shifts, and
players-score-driven adaptive villager/army caps.

Also provides compile-time rule generation for AoE2: DE .per scripts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from compiler.allocator import IDAllocator
from compiler.ir import Action, DefRule, Fact, RuleType
from modules.schemas import (
    Age,
    CoreMacroConfig,
    Resource,
    load_core_macro_config,
)


class GamePhase(Enum):
    """Game phases for macro decisions."""

    DARK_AGE = "dark_age"
    FEUDAL_AGE = "feudal_age"
    CASTLE_AGE = "castle_age"
    IMPERIAL_AGE = "imperial_age"


@dataclass(frozen=True)
class GameState:
    """Current game state for macro decisions."""

    current_age: Age = Age.DARK
    villager_count: int = 5
    army_count: int = 0
    food: int = 0
    wood: int = 0
    gold: int = 0
    stone: int = 0
    house_count: int = 1
    player_score: float = 0.5  # 0.0 to 1.0
    time_since_last_action: int = 0  # seconds
    idle_units: int = 0
    enemy_units: dict[str, int] = field(default_factory=dict)
    wave_time_remaining: int = 0  # seconds until next wave


@dataclass(frozen=True)
class MacroDecision:
    """A macro decision to be executed."""

    action: str
    priority: int = 0
    params: dict[str, Any] = field(default_factory=dict)
    reason: str = ""


class MacroKernel:
    """Core macro decision engine for Metis AI.

    Handles Dark Age economy, villager management, house headroom,
    resource camp placement, and adaptive caps based on player score.
    """

    def __init__(self, config: CoreMacroConfig | None = None) -> None:
        self.config = config or load_core_macro_config()
        self._last_gatherer_percentage: float | None = None

    def get_gatherer_percentage(self, current_age: Age) -> float:
        """Get the dynamic gatherer percentage for the current age.

        Args:
            current_age: The current game age

        Returns:
            The gatherer percentage (0.0 to 1.0)
        """
        gp = self.config.villagers.gatherer_percentages
        match current_age:
            case Age.DARK:
                return gp.sn1
            case Age.FEUDAL:
                return gp.sn2
            case Age.CASTLE:
                return gp.sn3
            case Age.IMPERIAL:
                return gp.sn4
            case _:
                return 0.5

    def calculate_adaptive_caps(self, player_score: float) -> tuple[int, int]:
        """Calculate adaptive villager and army caps based on player score.

        Args:
            player_score: Player performance score (0.0 to 1.0)

        Returns:
            Tuple of (villager_cap, army_cap)
        """
        caps = self.config.villagers.adaptive_caps
        thresholds = caps.score_thresholds

        if player_score <= thresholds["low"]:
            return caps.min_villager_cap, caps.min_army_cap
        elif player_score >= thresholds["high"]:
            return caps.max_villager_cap, caps.max_army_cap
        else:
            # Linear interpolation between min and max
            range_score = thresholds["high"] - thresholds["low"]
            normalized = (player_score - thresholds["low"]) / range_score
            villager_cap = int(
                caps.min_villager_cap + normalized * (caps.max_villager_cap - caps.min_villager_cap)
            )
            army_cap = int(
                caps.min_army_cap + normalized * (caps.max_army_cap - caps.min_army_cap)
            )
            return villager_cap, army_cap

    def should_build_house(self, state: GameState) -> bool:
        """Determine if a house should be built.

        Args:
            state: Current game state

        Returns:
            True if a house should be built
        """
        headroom = self.config.dark_age.house_headroom
        return state.house_count <= headroom

    def should_queue_villager(self, state: GameState) -> bool:
        """Determine if a villager should be queued.

        Args:
            state: Current game state

        Returns:
            True if a villager should be queued
        """
        villager_cap, _ = self.calculate_adaptive_caps(state.player_score)
        return state.villager_count < villager_cap

    def should_queue_military(self, state: GameState) -> bool:
        """Determine if military units should be queued.

        Args:
            state: Current game state

        Returns:
            True if military units should be queued
        """
        _, army_cap = self.calculate_adaptive_caps(state.player_score)
        return state.army_count < army_cap

    def get_resource_camp_priority(self, current_age: Age) -> list[Resource]:
        """Get resource camp placement priority for the current age.

        Args:
            current_age: The current game age

        Returns:
            List of resources in priority order
        """
        priorities = self.config.resources.gathering_priorities
        match current_age:
            case Age.DARK:
                return priorities.dark_age
            case Age.FEUDAL:
                return priorities.feudal_age
            case Age.CASTLE | Age.IMPERIAL:
                return priorities.castle_age
            case _:
                return [Resource.FOOD, Resource.WOOD, Resource.GOLD, Resource.STONE]

    def can_upgrade_age(self, state: GameState, target_age: Age) -> bool:
        """Check if the player can upgrade to the target age.

        Args:
            state: Current game state
            target_age: The target age to upgrade to

        Returns:
            True if upgrade requirements are met
        """
        ages = self.config.ages
        match target_age:
            case Age.FEUDAL:
                req = ages.feudal_age
                return state.food >= req.min_food and state.wood >= req.min_wood
            case Age.CASTLE:
                req = ages.castle_age
                return (
                    state.food >= req.min_food
                    and state.wood >= req.min_wood
                    and state.gold >= req.min_gold
                )
            case Age.IMPERIAL:
                req = ages.imperial_age
                return (
                    state.food >= req.min_food
                    and state.wood >= req.min_wood
                    and state.gold >= req.min_gold
                )
            case _:
                return False

    def get_military_units_for_age(self, current_age: Age) -> list[str]:
        """Get recommended military units for the current age.

        Args:
            current_age: The current game age

        Returns:
            List of unit types
        """
        military = self.config.military
        match current_age:
            case Age.DARK:
                return military.initial_units
            case Age.FEUDAL:
                return military.feudal_units
            case Age.CASTLE:
                return military.castle_units
            case Age.IMPERIAL:
                return military.imperial_units
            case _:
                return []

    def get_counter_units(self, enemy_units: dict[str, int]) -> dict[str, str]:
        """Get counter-unit recommendations for enemy composition.

        Args:
            enemy_units: Dictionary of enemy unit types to counts

        Returns:
            Dictionary mapping enemy unit to counter unit
        """
        counters = self.config.chat_bus.milestones.get("counter_unit_feedback", None)
        if counters is None:
            return {}
        counter_map = counters.counters
        return {unit: counter_map.get(unit, "") for unit in enemy_units if unit in counter_map}

    def make_decisions(self, state: GameState) -> list[MacroDecision]:
        """Make macro decisions based on current game state.

        Args:
            state: Current game state

        Returns:
            List of macro decisions sorted by priority
        """
        decisions: list[MacroDecision] = []

        # 1. House headroom check (highest priority)
        if self.should_build_house(state):
            decisions.append(
                MacroDecision(
                    action="build_house",
                    priority=10,
                    reason=f"House count ({state.house_count}) below headroom ({self.config.dark_age.house_headroom})",
                )
            )

        # 2. Villager queue management
        if self.should_queue_villager(state):
            decisions.append(
                MacroDecision(
                    action="queue_villager",
                    priority=9,
                    params={"queue_size": self.config.dark_age.villager_queue_size},
                    reason=f"Villager count ({state.villager_count}) below adaptive cap",
                )
            )

        # 3. Military queue management
        if self.should_queue_military(state):
            units = self.get_military_units_for_age(state.current_age)
            if units:
                decisions.append(
                    MacroDecision(
                        action="queue_military",
                        priority=8,
                        params={"units": units},
                        reason=f"Army count ({state.army_count}) below adaptive cap",
                    )
                )

        # 4. Age upgrade check
        next_age = self._get_next_age(state.current_age)
        if next_age and self.can_upgrade_age(state, next_age):
            decisions.append(
                MacroDecision(
                    action="upgrade_age",
                    priority=7,
                    params={"target_age": next_age.value},
                    reason=f"Requirements met for {next_age.value}",
                )
            )

        # 5. Resource gathering optimization
        if state.idle_units > 0:
            decisions.append(
                MacroDecision(
                    action="assign_gatherers",
                    priority=6,
                    params={
                        "priority": self.get_resource_camp_priority(state.current_age),
                        "idle_units": state.idle_units,
                    },
                    reason=f"{state.idle_units} idle units detected",
                )
            )

        return sorted(decisions, key=lambda d: d.priority, reverse=True)

    def _get_next_age(self, current_age: Age) -> Age | None:
        """Get the next age in progression.

        Args:
            current_age: The current age

        Returns:
            The next age or None if already at Imperial
        """
        match current_age:
            case Age.DARK:
                return Age.FEUDAL
            case Age.FEUDAL:
                return Age.CASTLE
            case Age.CASTLE:
                return Age.IMPERIAL
            case Age.IMPERIAL:
                return None
            case _:
                return None


def emit_macro_rules(config: CoreMacroConfig, allocator: IDAllocator) -> list[DefRule]:
    """Compile-time rule generator for macro economy rules.

    Emits AoE2: DE .per rules for:
    - set-strategic-number sn-*-gatherer-percentage (0-100 ints) per age
    - Villager training (can-train villager / train villager with unit-type-count-total villager < N)
    - House headroom (housing-headroom < N / can-build house / build house)
    - Resource camps (lumber-camp, mill, mining-camp)
    - Age-up (can-research feudal-age / research feudal-age)

    Args:
        config: Core macro configuration
        allocator: ID allocator for goal/timer IDs

    Returns:
        List of DefRule objects ready for emission
    """
    rules: list[DefRule] = []
    gp = config.villagers.gatherer_percentages
    caps = config.villagers.adaptive_caps
    house_headroom = config.dark_age.house_headroom

    # --- Gatherer percentage rules (set-strategic-number) ---
    # Dark Age: 70% food, 30% wood
    rules.append(
        DefRule(
            name="gatherer_pct_dark",
            rule_type=RuleType.CONDITION,
            conditions=(Fact(name="current-age", expression="== dark-age"),),
            actions=(
                Action(name="set-strategic-number", commands=("sn-food-gatherer-percentage", str(int(gp.sn1 * 100)))),
                Action(name="set-strategic-number", commands=("sn-wood-gatherer-percentage", str(int(gp.sn1 * 100)))),
            ),
            goal_id=allocator.goal("gatherer_pct_dark"),
            comment="Dark Age gatherer percentages",
        )
    )

    # Feudal Age: 60% food, 40% wood
    rules.append(
        DefRule(
            name="gatherer_pct_feudal",
            rule_type=RuleType.CONDITION,
            conditions=(Fact(name="current-age", expression="== feudal-age"),),
            actions=(
                Action(name="set-strategic-number", commands=("sn-food-gatherer-percentage", str(int(gp.sn2 * 100)))),
                Action(name="set-strategic-number", commands=("sn-wood-gatherer-percentage", str(int(gp.sn2 * 100)))),
            ),
            goal_id=allocator.goal("gatherer_pct_feudal"),
            comment="Feudal Age gatherer percentages",
        )
    )

    # Castle Age: 50% food, 50% wood
    rules.append(
        DefRule(
            name="gatherer_pct_castle",
            rule_type=RuleType.CONDITION,
            conditions=(Fact(name="current-age", expression="== castle-age"),),
            actions=(
                Action(name="set-strategic-number", commands=("sn-food-gatherer-percentage", str(int(gp.sn3 * 100)))),
                Action(name="set-strategic-number", commands=("sn-wood-gatherer-percentage", str(int(gp.sn3 * 100)))),
            ),
            goal_id=allocator.goal("gatherer_pct_castle"),
            comment="Castle Age gatherer percentages",
        )
    )

    # Imperial Age: 40% food, 60% wood
    rules.append(
        DefRule(
            name="gatherer_pct_imperial",
            rule_type=RuleType.CONDITION,
            conditions=(Fact(name="current-age", expression="== imperial-age"),),
            actions=(
                Action(name="set-strategic-number", commands=("sn-food-gatherer-percentage", str(int(gp.sn4 * 100)))),
                Action(name="set-strategic-number", commands=("sn-wood-gatherer-percentage", str(int(gp.sn4 * 100)))),
            ),
            goal_id=allocator.goal("gatherer_pct_imperial"),
            comment="Imperial Age gatherer percentages",
        )
    )

    # --- Villager training rules ---
    # Train villager when can-train and below cap
    villager_cap = caps.max_villager_cap
    rules.append(
        DefRule(
            name="train_villager",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(name="can-train", expression="villager"),
                Fact(name="unit-type-count-total", expression=f"villager < {villager_cap}"),
            ),
            actions=(Action(name="train", commands=("villager",)),),
            goal_id=allocator.goal("train_villager"),
            comment="Train villager when below adaptive cap",
        )
    )

    # --- House headroom rules ---
    # Build house when housing-headroom < N and can-build house
    rules.append(
        DefRule(
            name="build_house",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(name="housing-headroom", expression=f"< {house_headroom}"),
                Fact(name="can-build", expression="house"),
            ),
            actions=(Action(name="build", commands=("house",)),),
            goal_id=allocator.goal("build_house"),
            comment="Build house when below headroom",
        )
    )

    # --- Resource camp rules ---
    # Lumber camp
    rules.append(
        DefRule(
            name="build_lumber_camp",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(name="can-build", expression="lumber-camp"),
                Fact(name="building-type-count-total", expression="lumber-camp < 1"),
            ),
            actions=(Action(name="build", commands=("lumber-camp",)),),
            goal_id=allocator.goal("build_lumber_camp"),
            comment="Build lumber camp",
        )
    )

    # Mill
    rules.append(
        DefRule(
            name="build_mill",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(name="can-build", expression="mill"),
                Fact(name="building-type-count-total", expression="mill < 1"),
            ),
            actions=(Action(name="build", commands=("mill",)),),
            goal_id=allocator.goal("build_mill"),
            comment="Build mill",
        )
    )

    # Mining camp
    rules.append(
        DefRule(
            name="build_mining_camp",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(name="can-build", expression="mining-camp"),
                Fact(name="building-type-count-total", expression="mining-camp < 1"),
            ),
            actions=(Action(name="build", commands=("mining-camp",)),),
            goal_id=allocator.goal("build_mining_camp"),
            comment="Build mining camp",
        )
    )

    # --- Age-up rules ---
    # Research feudal age when can-research
    rules.append(
        DefRule(
            name="research_feudal_age",
            rule_type=RuleType.CONDITION,
            conditions=(Fact(name="can-research", expression="feudal-age"),),
            actions=(Action(name="research", commands=("feudal-age",)),),
            goal_id=allocator.goal("research_feudal_age"),
            comment="Research Feudal Age",
        )
    )

    return rules
