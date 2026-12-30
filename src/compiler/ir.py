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
    """

    name: str
    value: Any
    comment: str = ""

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("DefConst.name must be non-empty")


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
        if not self.expression or not self.expression.strip():
            raise ValueError("Fact.expression must be non-empty")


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
        # Allow empty commands for special actions like disable-self
        if not self.commands and self.name != "disable-self":
            raise ValueError("Action.commands must be non-empty")


@dataclass(frozen=True)

class DefRule:
    """A rule definition in the IR.

    Represents an if-then rule with conditions and actions.
    """

    name: str
    rule_type: RuleType
    conditions: tuple[Fact, ...] = ()
    actions: tuple[Action, ...] = ()
    goal_id: int | None = None
    timer_id: int | None = None
    comment: str = ""

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("DefRule.name must be non-empty")
        if not self.conditions and not self.actions:
            raise ValueError("DefRule must have at least one condition or action")


@dataclass(frozen=True)

class Script:
    """The top-level script IR.

    Contains all constants, facts, actions, and rules for an AI script.
    """

    name: str
    constants: tuple[DefConst, ...] = ()
    facts: tuple[Fact, ...] = ()
    actions: tuple[Action, ...] = ()
    rules: tuple[DefRule, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("Script.name must be non-empty")
