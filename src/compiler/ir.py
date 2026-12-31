"""Metis Compiler Intermediate Representation (IR).

Defines typed dataclasses for the AoE2: DE AI script compiler pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class RuleType(Enum):
    """Types of rules in an AoE2: DE AI script."""

    CONDITION = "condition"
    ACTION = "action"
    EVENT = "event"


@dataclass(frozen=True)

class DefConst:
    """A constant definition in the IR.

    Represents a named constant that can be referenced in rules.
    Only integer values are allowed (AoE2: DE .per syntax requirement).
    """

    name: str
    value: int
    comment: str = ""

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("DefConst.name must be non-empty")
        if not isinstance(self.value, int) or isinstance(self.value, bool):
            raise ValueError(
                f"DefConst.value must be an integer, got {type(self.value).__name__}"
            )


@dataclass(frozen=True)

class Fact:
    """A fact or condition in the IR.

    Represents a boolean condition that can be evaluated.
    """

    name: str
    expression: str
    comment: str = ""

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("Fact.name must be non-empty")
        # Allow empty expression for 0-arg facts like (true), (false)
        # matching Action's disable-self allowance


@dataclass(frozen=True)

class Action:
    """An action to be performed in the IR.

    Represents a command or sequence of commands to execute.
    """

    name: str
    commands: tuple[str, ...] = ()
    comment: str = ""

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("Action.name must be non-empty")
        # Allow empty commands for 0-arity actions like disable-self, attack-now
        if not self.commands and self.name not in ("disable-self", "attack-now"):
            raise ValueError("Action.commands must be non-empty")


@dataclass(frozen=True)

class DefRule:
    """A rule definition in the IR.

    Represents an if-then rule with conditions and actions.
    Format: (defrule (fact ...) => (action ...))
    """

    name: str
    rule_type: RuleType
    conditions: tuple[Fact, ...] = ()
    actions: tuple[Action, ...] = ()
    comment: str = ""

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("DefRule.name must be non-empty")
        if not self.conditions and not self.actions:
            raise ValueError("DefRule must have at least one condition or action")


@dataclass(frozen=True)

class Script:
    """The top-level script IR.

    Contains all constants and rules for an AI script.
    Facts and actions are only valid within DefRule.
    """

    name: str
    constants: tuple[DefConst, ...] = ()
    rules: tuple[DefRule, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("Script.name must be non-empty")
