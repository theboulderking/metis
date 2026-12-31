"""AoE2: DE Strict Specification Module.

Defines curated allowlists for AoE2: DE .per vocabulary, arity checks,
and semantic validation rules. Used by PerEmitter and PerLinter when
strict=True to enforce canonical AoE2: DE syntax.
"""

from __future__ import annotations

from dataclasses import dataclass

# =============================================================================
# Valid Facts with Arity/Signature Checks
# =============================================================================

@dataclass(frozen=True)
class FactSpec:
    """Specification for a valid AoE2: DE fact."""

    name: str
    arity: int  # -1 means variable arity
    description: str = ""
    arg_patterns: tuple[str, ...] = ()


# Facts with 0 arguments
VALID_FACTS_ZERO_ARG: tuple[str, ...] = (
    "true",
    "false",
)

# Facts with fixed arity and their specifications
VALID_FACTS: dict[str, FactSpec] = {
    "true": FactSpec(name="true", arity=0, description="Always true condition"),
    "false": FactSpec(name="false", arity=0, description="Always false condition"),
    "goal": FactSpec(
        name="goal",
        arity=2,
        description="Goal check: (goal <id> <int>)",
        arg_patterns=("int", "int"),
    ),
    "timer-triggered": FactSpec(
        name="timer-triggered",
        arity=1,
        description="Timer triggered check: (timer-triggered <id>)",
        arg_patterns=("int",),
    ),
    "players-score": FactSpec(
        name="players-score",
        arity=3,
        description="Player score check: (players-score <player> <relop> <int>)",
        arg_patterns=("player", "relop", "int"),
    ),
    "military-population": FactSpec(
        name="military-population",
        arity=2,
        description="Military population check: (military-population <relop> <int>)",
        arg_patterns=("relop", "int"),
    ),
    "housing-headroom": FactSpec(
        name="housing-headroom",
        arity=2,
        description="Housing headroom check: (housing-headroom <relop> <int>)",
        arg_patterns=("relop", "int"),
    ),
    "population-headroom": FactSpec(
        name="population-headroom",
        arity=2,
        description="Population headroom check: (population-headroom <relop> <int>)",
        arg_patterns=("relop", "int"),
    ),
    "game-time": FactSpec(
        name="game-time",
        arity=2,
        description="Game time check: (game-time <relop> <sec>)",
        arg_patterns=("relop", "int"),
    ),
    "current-age": FactSpec(
        name="current-age",
        arity=2,
        description="Current age check: (current-age == <age>)",
        arg_patterns=("==", "age"),
    ),
    "can-train": FactSpec(
        name="can-train",
        arity=1,
        description="Can train unit check: (can-train <unit>)",
        arg_patterns=("unit",),
    ),
    "can-build": FactSpec(
        name="can-build",
        arity=1,
        description="Can build building check: (can-build <building>)",
        arg_patterns=("building",),
    ),
    "can-research": FactSpec(
        name="can-research",
        arity=1,
        description="Can research age/tech check: (can-research <age-or-tech>)",
        arg_patterns=("age-or-tech",),
    ),
    "unit-type-count-total": FactSpec(
        name="unit-type-count-total",
        arity=3,
        description="Unit type count: (unit-type-count-total <unit> <relop> <int>)",
        arg_patterns=("unit", "relop", "int"),
    ),
    "building-type-count-total": FactSpec(
        name="building-type-count-total",
        arity=3,
        description="Building type count: (building-type-count-total <building> <relop> <int>)",
        arg_patterns=("building", "relop", "int"),
    ),
    "players-unit-type-count": FactSpec(
        name="players-unit-type-count",
        arity=4,
        description="Player unit count: (players-unit-type-count <player> <unit> <relop> <int>)",
        arg_patterns=("player", "unit", "relop", "int"),
    ),
    "players-building-type-count": FactSpec(
        name="players-building-type-count",
        arity=4,
        description="Player building count: (players-building-type-count <player> <building> <relop> <int>)",
        arg_patterns=("player", "building", "relop", "int"),
    ),
    "resource-found": FactSpec(
        name="resource-found",
        arity=1,
        description="Resource found check: (resource-found <resource>)",
        arg_patterns=("resource",),
    ),
}


# =============================================================================
# Valid Actions with Arity Checks
# =============================================================================

@dataclass(frozen=True)
class ActionSpec:
    """Specification for a valid AoE2: DE action."""

    name: str
    arity: int  # -1 means variable arity
    description: str = ""
    arg_patterns: tuple[str, ...] = ()


VALID_ACTIONS: dict[str, ActionSpec] = {
    "disable-self": ActionSpec(
        name="disable-self",
        arity=0,
        description="Disable self action: (disable-self)",
    ),
    "attack-now": ActionSpec(
        name="attack-now",
        arity=0,
        description="Attack now action: (attack-now)",
    ),
    "set-goal": ActionSpec(
        name="set-goal",
        arity=2,
        description="Set goal: (set-goal <id> <int>)",
        arg_patterns=("int", "int"),
    ),
    "enable-timer": ActionSpec(
        name="enable-timer",
        arity=2,
        description="Enable timer: (enable-timer <id> <sec>)",
        arg_patterns=("int", "int"),
    ),
    "set-strategic-number": ActionSpec(
        name="set-strategic-number",
        arity=2,
        description="Set strategic number: (set-strategic-number <sn> <int>)",
        arg_patterns=("strategic-number", "int"),
    ),
    "train": ActionSpec(
        name="train",
        arity=1,
        description="Train unit: (train <unit>)",
        arg_patterns=("unit",),
    ),
    "build": ActionSpec(
        name="build",
        arity=1,
        description="Build building: (build <building>)",
        arg_patterns=("building",),
    ),
    "research": ActionSpec(
        name="research",
        arity=1,
        description="Research age/tech: (research <age-or-tech>)",
        arg_patterns=("age-or-tech",),
    ),
    "chat-to-all": ActionSpec(
        name="chat-to-all",
        arity=1,
        description="Chat to all: (chat-to-all \"<message>\")",
        arg_patterns=("quoted-string",),
    ),
}


# =============================================================================
# Valid Strategic Numbers (sn-*)
# =============================================================================

VALID_STRATEGIC_NUMBERS: frozenset[str] = frozenset({
    # Gatherer percentages
    "sn-food-gatherer-percentage",
    "sn-wood-gatherer-percentage",
    "sn-gold-gatherer-percentage",
    "sn-stone-gatherer-percentage",
    # Explorer counts
    "sn-total-number-explorers",
    "sn-number-explore-groups",
    "sn-percent-exploration-required",
    "sn-cap-civilian-explorers",
    "sn-percent-civilian-explorers",
    # Attack group settings
    "sn-maximum-attack-group-size",
    "sn-minimum-attack-group-size",
    "sn-number-attack-groups",
    "sn-task-ungrouped-soldiers",
    "sn-group-form-distance",
    "sn-attack-intelligence",
    "sn-retreat-after-target-destroyed",
    # Town settings
    "sn-maximum-town-size",
})


# =============================================================================
# Valid Units (canonical hyphenated AoE2: DE tokens)
# =============================================================================

VALID_UNITS: frozenset[str] = frozenset({
    # Villagers & workers
    "villager",
    "monk",
    # Infantry
    "militia",
    "militiaman-line",
    "man-at-arms",
    "long-swordsman",
    "two-handed-swordsman",
    "champion",
    "swordsmen",
    "spearman",
    "spearman-line",
    "halberdier",
    "pikeman",
    "ranger",
    "archer-line",
    "crossbowman",
    "longbowman",
    "arbalester",
    "archer",
    "skirmisher",
    "skirmisher-line",
    "elite-skirmisher",
    "hand-cannoneer",
    # Siege
    "battering-ram",
    "battering-ram-line",
    "siege-onager",
    "mangonel",
    "mangonel-line",
    "trebuchet",
    "bombard-cannon",
    # Cavalry
    "scout-cavalry",
    "scout-cavalry-line",
    "light-cavalry",
    "hussar",
    "knight",
    "cavalier",
    "knight-line",
    "horseman",
    "cavalry-archer",
    "cavalry-archer-line",
    "paladin",
    "templar",
    "camel-archer",
    "camel",
    "camel-line",
    "scorpion",
    "scorpion-line",
    # Naval
    "fire-galleon",
    "galleon",
    "galley",
    "transport",
    "dromon",
    "fire-ship",
    "war-galleon",
    "war-galley",
    "war-dromon",
    "war-ship",
    "war-barge",
    "war-transport",
    "war-boat",
    "war-vessel",
    "war-craft",
})


# =============================================================================
# Valid Buildings (canonical hyphenated AoE2: DE tokens)
# =============================================================================

VALID_BUILDINGS: frozenset[str] = frozenset({
    # Town center
    "town-center",
    "feudal-tower",
    "castle-tower",
    "imperial-tower",
    # Housing
    "house",
    "long-house",
    "long-house-2",
    # Resource
    "lumber-camp",
    "mill",
    "mining-camp",
    "stone-pit",
    # Military
    "barracks",
    "stable",
    "archery-range",
    "dockyard",
    "siege-workshop",
    # Town
    "blacksmith",
    "market",
    "temple",
    "university",
    "wall",
    "gate",
    "tower",
    "palisade-wall",
    "palisade-gate",
    "stockade",
    "stockade-gate",
    "fortified-wall",
    "fortified-gate",
})


# =============================================================================
# Valid Ages (canonical hyphenated AoE2: DE tokens)
# =============================================================================

VALID_AGES: frozenset[str] = frozenset({
    "dark-age",
    "feudal-age",
    "castle-age",
    "imperial-age",
})


# =============================================================================
# Valid Resources (canonical hyphenated AoE2: DE tokens)
# =============================================================================

VALID_RESOURCES: frozenset[str] = frozenset({
    "food",
    "wood",
    "gold",
    "stone",
})


# =============================================================================
# Valid Players (canonical AoE2: DE player tokens)
# =============================================================================

VALID_PLAYERS: frozenset[str] = frozenset({
    "player-1",
    "player-2",
    "player-3",
    "player-4",
    "player-5",
    "player-6",
    "player-7",
    "player-8",
    "any-enemy",
    "any-ally",
    "all-players",
})


# =============================================================================
# Valid Relative Operators
# =============================================================================

VALID_RELOPS: frozenset[str] = frozenset({
    "<",
    "<=",
    ">",
    ">=",
    "==",
    "!=",
})


# =============================================================================
# Validation Helper Functions
# =============================================================================

def is_valid_fact(name: str) -> bool:
    """Check if a fact name is valid."""
    return name in VALID_FACTS


def is_valid_action(name: str) -> bool:
    """Check if an action name is valid."""
    return name in VALID_ACTIONS


def is_valid_strategic_number(name: str) -> bool:
    """Check if a strategic number name is valid."""
    return name in VALID_STRATEGIC_NUMBERS


def is_valid_unit(name: str) -> bool:
    """Check if a unit name is valid."""
    return name in VALID_UNITS


def is_valid_building(name: str) -> bool:
    """Check if a building name is valid."""
    return name in VALID_BUILDINGS


def is_valid_age(name: str) -> bool:
    """Check if an age name is valid."""
    return name in VALID_AGES


def is_valid_resource(name: str) -> bool:
    """Check if a resource name is valid."""
    return name in VALID_RESOURCES


def is_valid_player(name: str) -> bool:
    """Check if a player name is valid."""
    return name in VALID_PLAYERS


def is_valid_relop(name: str) -> bool:
    """Check if a relative operator is valid."""
    return name in VALID_RELOPS


def get_fact_spec(name: str) -> FactSpec | None:
    """Get the specification for a fact."""
    return VALID_FACTS.get(name)


def get_action_spec(name: str) -> ActionSpec | None:
    """Get the specification for an action."""
    return VALID_ACTIONS.get(name)
