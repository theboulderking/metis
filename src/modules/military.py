"""Metis Military Module.

Implements compile-time rule generation for AoE2: DE military production buildings.
Emits rules for:
- Military production building construction (barracks, archery-range, stable, siege-workshop)
- Age-gated unit training respecting adaptive army caps
- Counter-unit reaction rules
- Town-size / attack-now rules
"""

from __future__ import annotations

from dataclasses import dataclass

from compiler.allocator import IDAllocator
from compiler.ir import Action, DefRule, Fact, RuleType
from modules.schemas import MetisConfig


@dataclass(frozen=True)
class MilitaryConfig:
    """Configuration for military rules.

    Attributes:
        barracks_count: Number of barracks to build (default 1)
        archery_range_count: Number of archery ranges to build (default 1)
        stable_count: Number of stables to build (default 1)
        siege_workshop_count: Number of siege workshops to build (default 1)
        feudal_units: Units to train in Feudal Age (default ["men_at_arms"])
        castle_units: Units to train in Castle Age (default ["longbowman", "knight"])
        imperial_units: Units to train in Imperial Age (default ["crossbowman", "paladin"])
        min_army_cap: Minimum army cap (default 5)
        max_army_cap: Maximum army cap (default 30)
        attack_threshold: Enemy score threshold to attack (default 0.7)
        town_size_threshold: Town size to trigger attack (default 10)
    """

    barracks_count: int = 1
    archery_range_count: int = 1
    stable_count: int = 1
    siege_workshop_count: int = 1
    feudal_units: tuple[str, ...] = ("man-at-arms",)
    castle_units: tuple[str, ...] = ("longbowman", "knight")
    imperial_units: tuple[str, ...] = ("crossbowman", "paladin")
    min_army_cap: int = 5
    max_army_cap: int = 30
    attack_threshold: int = 70  # 0-100 percentage
    town_size_threshold: int = 10

    def __post_init__(self) -> None:
        """Validate configuration values."""
        if self.barracks_count < 0:
            raise ValueError("barracks_count must be non-negative")
        if self.archery_range_count < 0:
            raise ValueError("archery_range_count must be non-negative")
        if self.stable_count < 0:
            raise ValueError("stable_count must be non-negative")
        if self.siege_workshop_count < 0:
            raise ValueError("siege_workshop_count must be non-negative")
        if self.min_army_cap < 0:
            raise ValueError("min_army_cap must be non-negative")
        if self.max_army_cap < self.min_army_cap:
            raise ValueError("max_army_cap must be >= min_army_cap")
        if not 0 <= self.attack_threshold <= 100:
            raise ValueError("attack_threshold must be 0-100")
        if self.town_size_threshold < 0:
            raise ValueError("town_size_threshold must be non-negative")


def emit_military_rules(
    config: MetisConfig,
    allocator: IDAllocator,
    military_config: MilitaryConfig | None = None,
) -> list[DefRule]:
    """Compile-time rule generator for military production rules.

    Emits AoE2: DE .per rules for:
    - Military production building construction
    - Age-gated unit training with adaptive army caps
    - Counter-unit reaction rules
    - Town-size / attack-now rules

    Args:
        config: Metis configuration
        allocator: ID allocator for goal/timer IDs
        military_config: Optional military configuration (uses defaults if None)

    Returns:
        List of DefRule objects ready for emission
    """
    if military_config is None:
        military_config = MilitaryConfig()

    rules: list[DefRule] = []

    # --- Military production building rules ---
    # These rules build military buildings when can-build and below target count

    # Barracks (skip if target count is <= 0)
    if military_config.barracks_count > 0:
        rules.append(
            DefRule(
                name="build_barracks",
                rule_type=RuleType.CONDITION,
                conditions=(
                    Fact(name="can-build", expression="barracks"),
                    Fact(
                        name="building-type-count-total",
                        expression=f"barracks < {military_config.barracks_count}",
                    ),
                ),
                actions=(Action(name="build", commands=("barracks",)),),
                comment="Build barracks when below target count",
            )
        )

    # Archery Range (skip if target count is <= 0)
    if military_config.archery_range_count > 0:
        rules.append(
            DefRule(
                name="build_archery_range",
                rule_type=RuleType.CONDITION,
                conditions=(
                    Fact(name="can-build", expression="archery-range"),
                    Fact(
                        name="building-type-count-total",
                        expression=f"archery-range < {military_config.archery_range_count}",
                    ),
                ),
                actions=(Action(name="build", commands=("archery-range",)),),
                comment="Build archery range when below target count",
            )
        )

    # Stable (skip if target count is <= 0)
    if military_config.stable_count > 0:
        rules.append(
            DefRule(
                name="build_stable",
                rule_type=RuleType.CONDITION,
                conditions=(
                    Fact(name="can-build", expression="stable"),
                    Fact(
                        name="building-type-count-total",
                        expression=f"stable < {military_config.stable_count}",
                    ),
                ),
                actions=(Action(name="build", commands=("stable",)),),
                comment="Build stable when below target count",
            )
        )

    # Siege Workshop (skip if target count is <= 0)
    if military_config.siege_workshop_count > 0:
        rules.append(
            DefRule(
                name="build_siege_workshop",
                rule_type=RuleType.CONDITION,
                conditions=(
                    Fact(name="can-build", expression="siege-workshop"),
                    Fact(
                        name="building-type-count-total",
                        expression=f"siege-workshop < {military_config.siege_workshop_count}",
                    ),
                ),
                actions=(Action(name="build", commands=("siege-workshop",)),),
                comment="Build siege workshop when below target count",
            )
        )

    # --- Age-gated unit training rules ---
    # These rules train units based on current age and army cap

    # Feudal Age units
    for unit in military_config.feudal_units:
        rules.append(
            DefRule(
                name=f"train_feudal_{unit}",
                rule_type=RuleType.CONDITION,
                conditions=(
                    Fact(name="current-age", expression="== feudal-age"),
                    Fact(name="can-train", expression=unit),
                    Fact(
                        name="unit-type-count-total",
                        expression=f"{unit} < {military_config.max_army_cap}",
                    ),
                ),
                actions=(Action(name="train", commands=(unit,)),),
                comment=f"Train {unit} in Feudal Age",
            )
        )

    # Castle Age units
    for unit in military_config.castle_units:
        rules.append(
            DefRule(
                name=f"train_castle_{unit}",
                rule_type=RuleType.CONDITION,
                conditions=(
                    Fact(name="current-age", expression="== castle-age"),
                    Fact(name="can-train", expression=unit),
                    Fact(
                        name="unit-type-count-total",
                        expression=f"{unit} < {military_config.max_army_cap}",
                    ),
                ),
                actions=(Action(name="train", commands=(unit,)),),
                comment=f"Train {unit} in Castle Age",
            )
        )

    # Imperial Age units
    for unit in military_config.imperial_units:
        rules.append(
            DefRule(
                name=f"train_imperial_{unit}",
                rule_type=RuleType.CONDITION,
                conditions=(
                    Fact(name="current-age", expression="== imperial-age"),
                    Fact(name="can-train", expression=unit),
                    Fact(
                        name="unit-type-count-total",
                        expression=f"{unit} < {military_config.max_army_cap}",
                    ),
                ),
                actions=(Action(name="train", commands=(unit,)),),
                comment=f"Train {unit} in Imperial Age",
            )
        )

    # --- Counter-unit reaction rules ---
    # These rules train counter-units when enemy units are detected

    # Knight counters: train longbowman
    rules.append(
        DefRule(
            name="counter_knight",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(name="players-unit-type-count", expression="any-enemy knight > 0"),
                Fact(name="can-train", expression="longbowman"),
            ),
            actions=(Action(name="train", commands=("longbowman",)),),
            comment="Counter knight with longbowman",
        )
    )

    # Longbowman counters: train knight
    rules.append(
        DefRule(
            name="counter_longbowman",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(name="players-unit-type-count", expression="any-enemy longbowman > 0"),
                Fact(name="can-train", expression="knight"),
            ),
            actions=(Action(name="train", commands=("knight",)),),
            comment="Counter longbowman with knight",
        )
    )

    # Man at Arms counters: train crossbowman
    rules.append(
        DefRule(
            name="counter_man_at_arms",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(name="players-unit-type-count", expression="any-enemy man-at-arms > 0"),
                Fact(name="can-train", expression="crossbowman"),
            ),
            actions=(Action(name="train", commands=("crossbowman",)),),
            comment="Counter man at arms with crossbowman",
        )
    )

    # Crossbowman counters: train man at arms
    rules.append(
        DefRule(
            name="counter_crossbowman",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(name="players-unit-type-count", expression="any-enemy crossbowman > 0"),
                Fact(name="can-train", expression="man-at-arms"),
            ),
            actions=(Action(name="train", commands=("man-at-arms",)),),
            comment="Counter crossbowman with man at arms",
        )
    )

    # --- Town-size / attack-now rules ---
    # These rules trigger attack when conditions are met

    # Attack when enemy score is high
    rules.append(
        DefRule(
            name="attack_now_high_score",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(
                    name="players-score",
                    expression=f"any-enemy >= {military_config.attack_threshold}",
                ),
                Fact(
                    name="military-population",
                    expression=f"> {military_config.min_army_cap}",
                ),
            ),
            actions=(Action(name="attack-now", commands=()),),
            comment="Attack when enemy score is high and army is ready",
        )
    )

    # Attack when town size threshold is reached
    rules.append(
        DefRule(
            name="attack_now_town_size",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(
                    name="building-type-count-total",
                    expression=f"house >= {military_config.town_size_threshold}",
                ),
                Fact(
                    name="military-population",
                    expression=f"> {military_config.min_army_cap}",
                ),
            ),
            actions=(Action(name="attack-now", commands=()),),
            comment="Attack when town size threshold is reached",
        )
    )

    return rules