"""Metis DUC (Doctrine of Unit Control) Module.

Implements compile-time rule generation for AoE2: DE attack-group formation,
target focus, and retreat/regroup rules.
Emits rules for:
- Attack-group formation using allocated goals/timers
- Target focus management
- Retreat/regroup rules when army is losing
- Goal initialization with (true) + (disable-self) before dependent rules
"""

from __future__ import annotations

from dataclasses import dataclass

from compiler.allocator import IDAllocator
from compiler.ir import Action, DefRule, Fact, RuleType
from modules.schemas import MetisConfig


@dataclass(frozen=True)
class DUCConfig:
    """Configuration for DUC (Doctrine of Unit Control) rules.

    Attributes:
        attack_group_size: Minimum units to form attack group (default 5)
        target_focus_distance: Distance to focus target (default 100)
        retreat_threshold: Army percentage to trigger retreat (default 30)
        regroup_time: Seconds to regroup after retreat (default 60)
        attack_timer: Seconds between attack checks (default 30)
    """

    attack_group_size: int = 5
    target_focus_distance: int = 100
    retreat_threshold: int = 30  # 0-100 percentage
    regroup_time: int = 60
    attack_timer: int = 30

    def __post_init__(self) -> None:
        """Validate configuration values."""
        if self.attack_group_size < 1:
            raise ValueError("attack_group_size must be positive")
        if self.target_focus_distance < 0:
            raise ValueError("target_focus_distance must be non-negative")
        if not 0 <= self.retreat_threshold <= 100:
            raise ValueError("retreat_threshold must be 0-100")
        if self.regroup_time < 0:
            raise ValueError("regroup_time must be non-negative")
        if self.attack_timer < 0:
            raise ValueError("attack_timer must be non-negative")


def emit_duc_rules(
    config: MetisConfig,
    allocator: IDAllocator,
    duc_config: DUCConfig | None = None,
) -> list[DefRule]:
    """Compile-time rule generator for DUC (Doctrine of Unit Control) rules.

    Emits AoE2: DE .per rules for:
    - Attack-group formation with allocated goals/timers
    - Target focus management
    - Retreat/regroup rules
    - Goal initialization with (true) + (disable-self) before dependent rules

    Args:
        config: Metis configuration
        allocator: ID allocator for goal/timer IDs
        duc_config: Optional DUC configuration (uses defaults if None)

    Returns:
        List of DefRule objects ready for emission
    """
    if duc_config is None:
        duc_config = DUCConfig()

    rules: list[DefRule] = []

    # --- Allocate goals and timers ---
    # These must be allocated before creating rules that reference them
    attack_group_goal = allocator.goal("duc_attack_group")
    target_focus_goal = allocator.goal("duc_target_focus")
    retreat_goal = allocator.goal("duc_retreat")
    regroup_timer = allocator.timer("duc_regroup_timer")
    attack_timer = allocator.timer("duc_attack_timer")

    # --- Goal initialization rules (MUST come first) ---
    # These use (true) + (disable-self) pattern to set initial values

    # Initialize attack group goal
    rules.append(
        DefRule(
            name="duc_init_attack_group",
            rule_type=RuleType.EVENT,
            conditions=(Fact(name="true", expression=""),),
            actions=(
                Action(name="set-goal", commands=(str(attack_group_goal), "0")),
                Action(name="disable-self", commands=()),
            ),
            comment="Initialize attack group goal",
        )
    )

    # Initialize target focus goal
    rules.append(
        DefRule(
            name="duc_init_target_focus",
            rule_type=RuleType.EVENT,
            conditions=(Fact(name="true", expression=""),),
            actions=(
                Action(name="set-goal", commands=(str(target_focus_goal), "0")),
                Action(name="disable-self", commands=()),
            ),
            comment="Initialize target focus goal",
        )
    )

    # Initialize retreat goal
    rules.append(
        DefRule(
            name="duc_init_retreat",
            rule_type=RuleType.EVENT,
            conditions=(Fact(name="true", expression=""),),
            actions=(
                Action(name="set-goal", commands=(str(retreat_goal), "0")),
                Action(name="disable-self", commands=()),
            ),
            comment="Initialize retreat goal",
        )
    )

    # --- Attack-group formation rules ---

    # Form attack group when army size exceeds threshold
    rules.append(
        DefRule(
            name="duc_form_attack_group",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(
                    name="military-population",
                    expression=f"> {duc_config.attack_group_size}",
                ),
                Fact(name="goal", expression=f"{attack_group_goal} 0"),
            ),
            actions=(
                Action(name="set-goal", commands=(str(attack_group_goal), "1")),
                Action(
                    name="set-strategic-number",
                    commands=("sn-maximum-attack-group-size", str(duc_config.attack_group_size)),
                ),
                Action(
                    name="set-strategic-number",
                    commands=("sn-minimum-attack-group-size", str(duc_config.attack_group_size)),
                ),
            ),
            comment="Form attack group when army exceeds threshold",
        )
    )

    # --- Target focus rules ---

    # Focus on enemy town center
    rules.append(
        DefRule(
            name="duc_focus_town_center",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(name="goal", expression=f"{target_focus_goal} 0"),
                Fact(
                    name="players-building-type-count",
                    expression="any-enemy town-center > 0",
                ),
            ),
            actions=(
                Action(name="set-goal", commands=(str(target_focus_goal), "1")),
                Action(
                    name="set-strategic-number",
                    commands=("sn-attack-intelligence", "1"),  # 1 = focus town center
                ),
            ),
            comment="Focus on enemy town center",
        )
    )

    # Focus on enemy military buildings
    rules.append(
        DefRule(
            name="duc_focus_military_buildings",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(name="goal", expression=f"{target_focus_goal} 0"),
                Fact(
                    name="players-building-type-count",
                    expression="any-enemy barracks > 0",
                ),
            ),
            actions=(
                Action(name="set-goal", commands=(str(target_focus_goal), "1")),
                Action(
                    name="set-strategic-number",
                    commands=("sn-attack-intelligence", "2"),  # 2 = focus military buildings
                ),
            ),
            comment="Focus on enemy military buildings",
        )
    )

    # --- Retreat/regroup rules ---

    # Retreat when army is losing (below threshold)
    # Guard: only retreat if military-population > 0 (avoid firing at tick 0)
    rules.append(
        DefRule(
            name="duc_retreat_when_losing",
            rule_type=RuleType.CONDITION,
            conditions=(
                Fact(
                    name="military-population",
                    expression=f"< {duc_config.retreat_threshold}",
                ),
                Fact(
                    name="military-population",
                    expression="> 0",
                ),
                Fact(name="goal", expression=f"{retreat_goal} 0"),
            ),
            actions=(
                Action(name="set-goal", commands=(str(retreat_goal), "1")),
                Action(
                    name="set-strategic-number",
                    commands=("sn-retreat-after-target-destroyed", "1"),  # 1 = retreat
                ),
                Action(
                    name="enable-timer",
                    commands=(str(regroup_timer), str(duc_config.regroup_time)),
                ),
            ),
            comment="Retreat when army is losing",
        )
    )

    # Regroup after retreat timer expires
    rules.append(
        DefRule(
            name="duc_regroup_after_retreat",
            rule_type=RuleType.EVENT,
            conditions=(
                Fact(name="timer-triggered", expression=str(regroup_timer)),
            ),
            actions=(
                Action(name="set-goal", commands=(str(retreat_goal), "0")),
                Action(
                    name="set-strategic-number",
                    commands=("sn-retreat-after-target-destroyed", "0"),  # 0 = regroup
                ),
                Action(
                    name="enable-timer",
                    commands=(str(attack_timer), str(duc_config.attack_timer)),
                ),
            ),
            comment="Regroup after retreat timer expires",
        )
    )

    # --- Attack timer rules ---

    # Attack when attack timer triggers and army is ready
    rules.append(
        DefRule(
            name="duc_attack_on_timer",
            rule_type=RuleType.EVENT,
            conditions=(
                Fact(name="timer-triggered", expression=str(attack_timer)),
                Fact(name="goal", expression=f"{attack_group_goal} 1"),
                Fact(name="goal", expression=f"{retreat_goal} 0"),
            ),
            actions=(
                Action(
                    name="set-strategic-number",
                    commands=("sn-attack-intelligence", "3"),  # 3 = attack mode
                ),
                Action(
                    name="enable-timer",
                    commands=(str(attack_timer), str(duc_config.attack_timer)),
                ),
            ),
            comment="Attack when timer triggers and army is ready",
        )
    )

    return rules