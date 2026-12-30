"""Metis Chat Bus.

Emits milestone-gated chat cues for coaching players through the game.
Supports personality overrides for different coaching styles.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from modules.macro import GameState
from modules.schemas import MetisConfig, load_core_macro_config, load_personality_config


class MilestoneType(Enum):
    """Types of game milestones that trigger chat cues."""

    FEUDAL_AGE_HIT = "feudal_age_hit"
    FIRST_WAVE_WARNING = "first_wave_warning"
    IDLE_CHECK = "idle_check"
    COUNTER_UNIT_FEEDBACK = "counter_unit_feedback"


@dataclass(frozen=True)
class ChatCue:
    """A chat cue to be emitted."""

    milestone: MilestoneType
    message: str
    timestamp: datetime = field(default_factory=datetime.now)
    priority: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


class ChatBus:
    """Milestone-gated chat bus for coaching cues.

    Emits 5-6 one-shot milestone-gated chat cues:
    - Feudal Age hit
    - First wave warning
    - Idle-check reminder
    - Counter-unit feedback
    """

    def __init__(
        self,
        config: MetisConfig | None = None,
        core_config_path: str = "configs/core_macro.yaml",
        personality_path: str | None = None,
    ) -> None:
        if config is not None:
            self.config = config
        else:
            core = load_core_macro_config(core_config_path)
            personality = None
            if personality_path:
                personality = load_personality_config(personality_path)
            self.config = MetisConfig(core_macro=core, personality=personality)

        self._emitted_milestones: set[MilestoneType] = set()
        self._last_idle_check: datetime | None = None
        self._last_wave_warning: datetime | None = None

    def reset(self) -> None:
        """Reset the chat bus state (for new game)."""
        self._emitted_milestones.clear()
        self._last_idle_check = None
        self._last_wave_warning = None

    def _has_emitted(self, milestone: MilestoneType) -> bool:
        """Check if a milestone has already been emitted."""
        return milestone in self._emitted_milestones

    def _mark_emitted(self, milestone: MilestoneType) -> None:
        """Mark a milestone as emitted."""
        self._emitted_milestones.add(milestone)

    def check_feudal_age_hit(self, state: GameState) -> ChatCue | None:
        """Check if Feudal Age has been reached.

        Args:
            state: Current game state

        Returns:
            ChatCue if milestone triggered, None otherwise
        """
        if self._has_emitted(MilestoneType.FEUDAL_AGE_HIT):
            return None

        if state.current_age.value == "feudal_age":
            default_msg = "Feudal Age achieved! Focus on military production."
            msg = self.config.get_chat_message("feudal_age_hit", default_msg)
            self._mark_emitted(MilestoneType.FEUDAL_AGE_HIT)
            return ChatCue(
                milestone=MilestoneType.FEUDAL_AGE_HIT,
                message=msg,
                priority=10,
                metadata={"age": state.current_age.value},
            )
        return None

    def check_first_wave_warning(self, state: GameState) -> ChatCue | None:
        """Check if first wave warning should be emitted.

        Args:
            state: Current game state

        Returns:
            ChatCue if warning should be emitted, None otherwise
        """
        if self._has_emitted(MilestoneType.FIRST_WAVE_WARNING):
            return None

        # Check if wave is approaching (within warning time)
        warning_time = 30  # default
        milestones = self.config.core_macro.chat_bus.milestones
        if "first_wave_warning" in milestones:
            warning_time = milestones["first_wave_warning"].warning_time

        if state.wave_time_remaining > 0 and state.wave_time_remaining <= warning_time:
            default_msg = "First wave approaching! Prepare defenses."
            msg = self.config.get_chat_message("first_wave_warning", default_msg)
            self._mark_emitted(MilestoneType.FIRST_WAVE_WARNING)
            return ChatCue(
                milestone=MilestoneType.FIRST_WAVE_WARNING,
                message=msg,
                priority=9,
                metadata={"time_remaining": state.wave_time_remaining},
            )
        return None

    def check_idle_units(self, state: GameState) -> ChatCue | None:
        """Check if idle units reminder should be emitted.

        Args:
            state: Current game state

        Returns:
            ChatCue if reminder should be emitted, None otherwise
        """
        if state.idle_units <= 0:
            return None

        # Check if we should emit (rate limiting)
        check_interval = 60  # default
        milestones = self.config.core_macro.chat_bus.milestones
        if "idle_check" in milestones:
            check_interval = milestones["idle_check"].check_interval

        if self._last_idle_check is not None:
            elapsed = (datetime.now() - self._last_idle_check).total_seconds()
            if elapsed < check_interval:
                return None

        default_msg = "Idle units detected! Assign them to tasks."
        msg = self.config.get_chat_message("idle_check", default_msg)
        self._last_idle_check = datetime.now()

        return ChatCue(
            milestone=MilestoneType.IDLE_CHECK,
            message=msg,
            priority=5,
            metadata={"idle_units": state.idle_units},
        )

    def check_counter_units(self, state: GameState) -> ChatCue | None:
        """Check if counter-unit feedback should be emitted.

        Args:
            state: Current game state

        Returns:
            ChatCue if feedback should be emitted, None otherwise
        """
        if not state.enemy_units:
            return None

        # Get counter recommendations
        counters = self._get_counter_recommendations(state.enemy_units)
        if not counters:
            return None

        # Format message with counter info
        counter_str = ", ".join(f"{enemy} -> {counter}" for enemy, counter in counters.items())
        default_msg = f"Counter available: {counter_str}"
        msg = self.config.get_chat_message(
            "counter_unit_feedback", default_msg, counter=counter_str, enemy=""
        )

        return ChatCue(
            milestone=MilestoneType.COUNTER_UNIT_FEEDBACK,
            message=msg,
            priority=7,
            metadata={"counters": counters},
        )

    def check_all_milestones(self, state: GameState) -> list[ChatCue]:
        """Check all milestones and return any triggered cues.

        Args:
            state: Current game state

        Returns:
            List of ChatCue objects for triggered milestones
        """
        cues: list[ChatCue] = []

        # Check each milestone
        feudal_cue = self.check_feudal_age_hit(state)
        if feudal_cue:
            cues.append(feudal_cue)

        wave_cue = self.check_first_wave_warning(state)
        if wave_cue:
            cues.append(wave_cue)

        idle_cue = self.check_idle_units(state)
        if idle_cue:
            cues.append(idle_cue)

        counter_cue = self.check_counter_units(state)
        if counter_cue:
            cues.append(counter_cue)

        # Sort by priority (highest first)
        return sorted(cues, key=lambda c: c.priority, reverse=True)

    def _get_counter_recommendations(self, enemy_units: dict[str, int]) -> dict[str, str]:
        """Get counter-unit recommendations for enemy composition.

        Args:
            enemy_units: Dictionary of enemy unit types to counts

        Returns:
            Dictionary mapping enemy unit to counter unit
        """
        milestones = self.config.core_macro.chat_bus.milestones
        if "counter_unit_feedback" not in milestones:
            return {}

        counter_config = milestones["counter_unit_feedback"]
        counter_map = counter_config.counters

        return {unit: counter_map[unit] for unit in enemy_units if unit in counter_map}

    def get_formatted_message(self, cue: ChatCue) -> str:
        """Get a formatted message for a chat cue.

        Args:
            cue: The chat cue to format

        Returns:
            Formatted message string
        """
        # Apply personality formatting if available
        if self.config.personality:
            lang = self.config.personality.language
            if lang.use_emojis:
                emoji = self._get_emoji_for_milestone(cue.milestone)
                if emoji:
                    return f"{emoji} {cue.message}"

        return cue.message

    def _get_emoji_for_milestone(self, milestone: MilestoneType) -> str | None:
        """Get emoji for a milestone type.

        Args:
            milestone: The milestone type

        Returns:
            Emoji string or None
        """
        if not self.config.personality:
            return None

        emojis = self.config.personality.language.emojis
        match milestone:
            case MilestoneType.FEUDAL_AGE_HIT:
                return emojis.get("success")
            case MilestoneType.FIRST_WAVE_WARNING:
                return emojis.get("warning")
            case MilestoneType.IDLE_CHECK:
                return emojis.get("info")
            case MilestoneType.COUNTER_UNIT_FEEDBACK:
                return emojis.get("military")
            case _:
                return None
