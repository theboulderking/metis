"""Metis Scouting Module.

Implements compile-time rule generation for AoE2: DE scouting strategic numbers.
Emits rules for:
- sn-total-number-explorers: Total number of explorers to maintain
- sn-number-explore-groups: Number of explore groups
- sn-percent-exploration-required: Percent of exploration required
- sn-cap-civilian-explorers: Cap on civilian explorers
- Age-aware exploration adjustments
"""

from __future__ import annotations

from dataclasses import dataclass

from compiler.allocator import IDAllocator
from compiler.ir import Action, DefRule, Fact, RuleType
from modules.schemas import MetisConfig


@dataclass(frozen=True)
class ScoutingConfig:
    """Configuration for scouting rules.

    Attributes:
        total_number_explorers: Total number of explorers to maintain (default 1)
        number_explore_groups: Number of explore groups (default 1)
        percent_exploration_required: Percent of exploration required (default 100)
        cap_civilian_explorers: Cap on civilian explorers (default 0)
        feudal_explorers: Number of explorers in Feudal Age (default 1)
        castle_explorers: Number of explorers in Castle Age (default 2)
        imperial_explorers: Number of explorers in Imperial Age (default 2)
    """

    total_number_explorers: int = 1
    number_explore_groups: int = 1
    percent_exploration_required: int = 100
    cap_civilian_explorers: int = 0
    feudal_explorers: int = 1
    castle_explorers: int = 2
    imperial_explorers: int = 2

    def __post_init__(self) -> None:
        """Validate configuration values."""
        if self.total_number_explorers < 0:
            raise ValueError("total_number_explorers must be non-negative")
        if self.number_explore_groups < 0:
            raise ValueError("number_explore_groups must be non-negative")
        if not 0 <= self.percent_exploration_required <= 100:
            raise ValueError("percent_exploration_required must be 0-100")
        if self.cap_civilian_explorers < 0:
            raise ValueError("cap_civilian_explorers must be non-negative")
        if self.feudal_explorers < 0:
            raise ValueError("feudal_explorers must be non-negative")
        if self.castle_explorers < 0:
            raise ValueError("castle_explorers must be non-negative")
        if self.imperial_explorers < 0:
            raise ValueError("imperial_explorers must be non-negative")


def emit_scouting_rules(
    config: MetisConfig,
    allocator: IDAllocator,
    scouting_config: ScoutingConfig | None = None,
) -> list[DefRule]:
    """Compile-time rule generator for scouting strategic numbers.

    Emits AoE2: DE .per rules for:
    - Initialization of scouting strategic numbers with (true) + (disable-self)
    - Age-aware exploration adjustments

    Args:
        config: Metis configuration
        allocator: ID allocator for goal/timer IDs
        scouting_config: Optional scouting configuration (uses defaults if None)

    Returns:
        List of DefRule objects ready for emission
    """
    if scouting_config is None:
        scouting_config = ScoutingConfig()

    rules: list[DefRule] = []

    # --- Initialization rules (MUST come first) ---
    # These use (true) + (disable-self) pattern to set initial values

    # sn-total-number-explorers
    rules.append(
        DefRule(
            name="init_sn_total_number_explorers",
            rule_type=RuleType.EVENT,
            conditions=(Fact(name="true", expression=""),),
            actions=(
                Action(
                    name="set-strategic-number",
                    commands=(
                        "sn-total-number-explorers",
                        str(scouting_config.total_number_explorers),
                    ),
                ),
                Action(name="disable-self", commands=()),
            ),
            comment="Initialize sn-total-number-explorers",
        )
    )

    # sn-number-explore-groups
    rules.append(
        DefRule(
            name="init_sn_number_explore_groups",
            rule_type=RuleType.EVENT,
            conditions=(Fact(name="true", expression=""),),
            actions=(
                Action(
                    name="set-strategic-number",
                    commands=(
                        "sn-number-explore-groups",
                        str(scouting_config.number_explore_groups),
                    ),
                ),
                Action(name="disable-self", commands=()),
            ),
            comment="Initialize sn-number-explore-groups",
        )
    )

    # sn-percent-exploration-required
    rules.append(
        DefRule(
            name="init_sn_percent_exploration_required",
            rule_type=RuleType.EVENT,
            conditions=(Fact(name="true", expression=""),),
            actions=(
                Action(
                    name="set-strategic-number",
                    commands=(
                        "sn-percent-exploration-required",
                        str(scouting_config.percent_exploration_required),
                    ),
                ),
                Action(name="disable-self", commands=()),
            ),
            comment="Initialize sn-percent-exploration-required",
        )
    )

    # sn-cap-civilian-explorers
    rules.append(
        DefRule(
            name="init_sn_cap_civilian_explorers",
            rule_type=RuleType.EVENT,
            conditions=(Fact(name="true", expression=""),),
            actions=(
                Action(
                    name="set-strategic-number",
                    commands=(
                        "sn-cap-civilian-explorers",
                        str(scouting_config.cap_civilian_explorers),
                    ),
                ),
                Action(name="disable-self", commands=()),
            ),
            comment="Initialize sn-cap-civilian-explorers",
        )
    )

    # --- Age-aware exploration adjustments ---
    # These adjust sn-total-number-explorers based on current age

    # Feudal Age exploration
    rules.append(
        DefRule(
            name="scouting_feudal_age",
            rule_type=RuleType.CONDITION,
            conditions=(Fact(name="current-age", expression="== feudal-age"),),
            actions=(
                Action(
                    name="set-strategic-number",
                    commands=(
                        "sn-total-number-explorers",
                        str(scouting_config.feudal_explorers),
                    ),
                ),
            ),
            comment="Feudal Age exploration adjustment",
        )
    )

    # Castle Age exploration
    rules.append(
        DefRule(
            name="scouting_castle_age",
            rule_type=RuleType.CONDITION,
            conditions=(Fact(name="current-age", expression="== castle-age"),),
            actions=(
                Action(
                    name="set-strategic-number",
                    commands=(
                        "sn-total-number-explorers",
                        str(scouting_config.castle_explorers),
                    ),
                ),
            ),
            comment="Castle Age exploration adjustment",
        )
    )

    # Imperial Age exploration
    rules.append(
        DefRule(
            name="scouting_imperial_age",
            rule_type=RuleType.CONDITION,
            conditions=(Fact(name="current-age", expression="== imperial-age"),),
            actions=(
                Action(
                    name="set-strategic-number",
                    commands=(
                        "sn-total-number-explorers",
                        str(scouting_config.imperial_explorers),
                    ),
                ),
            ),
            comment="Imperial Age exploration adjustment",
        )
    )

    return rules
