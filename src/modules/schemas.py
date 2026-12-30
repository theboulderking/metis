"""Pydantic v2 schemas for Metis configuration files.

Defines typed models for core_macro.yaml and personality overrides.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class Age(Enum):
    """Age of Empires II ages."""

    DARK = "dark_age"
    FEUDAL = "feudal_age"
    CASTLE = "castle_age"
    IMPERIAL = "imperial_age"


class Resource(Enum):
    """Resource types in AoE2: DE."""

    FOOD = "food"
    WOOD = "wood"
    GOLD = "gold"
    STONE = "stone"


class ResourceCampConfig(BaseModel):
    """Configuration for resource camp placement."""

    priority: list[Resource] = Field(
        default_factory=lambda: [Resource.WOOD, Resource.FOOD, Resource.GOLD, Resource.STONE],
        description="Preferred resource types in order of priority",
    )
    min_distance_from_tc: int = Field(default=50, description="Minimum distance from town center")
    max_distance_from_tc: int = Field(default=200, description="Maximum distance from town center")


class DarkAgeConfig(BaseModel):
    """Dark Age economy configuration."""

    initial_villagers: int = Field(default=5, ge=1, description="Initial villager count")
    target_villagers: int = Field(default=12, ge=1, description="Target villager count")
    house_headroom: int = Field(default=2, ge=0, description="Minimum houses to maintain")
    villager_queue_size: int = Field(default=2, ge=0, description="Villagers to queue at once")
    resource_camps: ResourceCampConfig = Field(
        default_factory=ResourceCampConfig, description="Resource camp placement preferences"
    )


class GathererPercentages(BaseModel):
    """Dynamic gatherer percentage shifts by game state."""

    sn1: float = Field(default=0.70, ge=0.0, le=1.0, description="Dark Age gatherer percentage")
    sn2: float = Field(default=0.60, ge=0.0, le=1.0, description="Feudal Age gatherer percentage")
    sn3: float = Field(default=0.50, ge=0.0, le=1.0, description="Castle Age gatherer percentage")
    sn4: float = Field(default=0.40, ge=0.0, le=1.0, description="Imperial Age gatherer percentage")


class AdaptiveCaps(BaseModel):
    """Adaptive villager/army caps based on player score."""

    min_villager_cap: int = Field(default=15, ge=1, description="Minimum villager cap")
    max_villager_cap: int = Field(default=50, ge=1, description="Maximum villager cap")
    min_army_cap: int = Field(default=5, ge=0, description="Minimum army cap")
    max_army_cap: int = Field(default=30, ge=0, description="Maximum army cap")
    score_thresholds: dict[str, float] = Field(
        default_factory=lambda: {"low": 0.3, "high": 0.7},
        description="Score thresholds for cap adjustments",
    )

    @field_validator("score_thresholds")
    @classmethod
    def validate_thresholds(cls, v: dict[str, float]) -> dict[str, float]:
        """Validate that low < high."""
        if "low" not in v or "high" not in v:
            raise ValueError("score_thresholds must contain 'low' and 'high'")
        if v["low"] >= v["high"]:
            raise ValueError("score_thresholds.low must be less than score_thresholds.high")
        return v


class VillagerConfig(BaseModel):
    """Villager management configuration."""

    gatherer_percentages: GathererPercentages = Field(
        default_factory=GathererPercentages, description="Dynamic gatherer percentage shifts"
    )
    adaptive_caps: AdaptiveCaps = Field(
        default_factory=AdaptiveCaps, description="Adaptive caps based on player score"
    )


class AgeProgression(BaseModel):
    """Age progression triggers."""

    min_food: int = Field(default=0, ge=0, description="Minimum food required")
    min_wood: int = Field(default=0, ge=0, description="Minimum wood required")
    min_gold: int = Field(default=0, ge=0, description="Minimum gold required")


class AgeConfig(BaseModel):
    """Age progression configuration."""

    feudal_age: AgeProgression = Field(
        default_factory=lambda: AgeProgression(min_food=500, min_wood=200),
        description="Feudal Age requirements",
    )
    castle_age: AgeProgression = Field(
        default_factory=lambda: AgeProgression(min_food=1000, min_wood=500, min_gold=200),
        description="Castle Age requirements",
    )
    imperial_age: AgeProgression = Field(
        default_factory=lambda: AgeProgression(min_food=1500, min_wood=800, min_gold=500),
        description="Imperial Age requirements",
    )


class MilitaryConfig(BaseModel):
    """Military unit configuration."""

    initial_units: list[str] = Field(
        default_factory=lambda: ["militia"], description="Initial military unit types"
    )
    feudal_units: list[str] = Field(
        default_factory=lambda: ["men_at_arms"], description="Feudal Age military units"
    )
    castle_units: list[str] = Field(
        default_factory=lambda: ["longbowman", "knight"], description="Castle Age military units"
    )
    imperial_units: list[str] = Field(
        default_factory=lambda: ["crossbowman", "paladin"], description="Imperial Age military units"
    )


class MilestoneConfig(BaseModel):
    """Milestone chat cue configuration."""

    enabled: bool = Field(default=True, description="Enable this milestone cue")
    message: str = Field(default="", description="Chat message to emit")
    warning_time: int = Field(default=30, ge=0, description="Time before event to warn (seconds)")
    check_interval: int = Field(default=60, ge=0, description="Check interval (seconds)")
    counters: dict[str, str] = Field(
        default_factory=dict, description="Counter-unit mappings"
    )


class ChatBusConfig(BaseModel):
    """Chat bus configuration."""

    enabled: bool = Field(default=True, description="Enable milestone-gated chat cues")
    milestones: dict[str, MilestoneConfig] = Field(
        default_factory=lambda: {
            "counter_unit_feedback": MilestoneConfig(
                counters={
                    "knight": "longbowman",
                    "longbowman": "knight",
                    "men_at_arms": "crossbowman",
                    "crossbowman": "men_at_arms",
                    "militia": "men_at_arms",
                    "archer": "knight",
                }
            )
        },
        description="Milestone configurations",
    )


class ResourceStorageLimits(BaseModel):
    """Resource storage limits."""

    food: int = Field(default=500, ge=0, description="Food storage limit")
    wood: int = Field(default=500, ge=0, description="Wood storage limit")
    gold: int = Field(default=500, ge=0, description="Gold storage limit")
    stone: int = Field(default=500, ge=0, description="Stone storage limit")


class ResourceGatheringPriorities(BaseModel):
    """Resource gathering priorities by age."""

    dark_age: list[Resource] = Field(
        default_factory=lambda: [Resource.FOOD, Resource.WOOD], description="Dark Age priorities"
    )
    feudal_age: list[Resource] = Field(
        default_factory=lambda: [Resource.WOOD, Resource.FOOD, Resource.GOLD],
        description="Feudal Age priorities",
    )
    castle_age: list[Resource] = Field(
        default_factory=lambda: [Resource.GOLD, Resource.WOOD, Resource.FOOD, Resource.STONE],
        description="Castle Age and beyond priorities",
    )


class ResourceConfig(BaseModel):
    """Resource management configuration."""

    storage_limits: ResourceStorageLimits = Field(
        default_factory=ResourceStorageLimits, description="Resource storage limits"
    )
    gathering_priorities: ResourceGatheringPriorities = Field(
        default_factory=ResourceGatheringPriorities, description="Resource gathering priorities"
    )


class CoreMacroConfig(BaseModel):
    """Core macro configuration for Metis AI."""

    dark_age: DarkAgeConfig = Field(
        default_factory=DarkAgeConfig, description="Dark Age economy settings"
    )
    villagers: VillagerConfig = Field(
        default_factory=VillagerConfig, description="Villager management"
    )
    ages: AgeConfig = Field(
        default_factory=AgeConfig, description="Age progression triggers"
    )
    military: MilitaryConfig = Field(
        default_factory=MilitaryConfig, description="Military unit configuration"
    )
    chat_bus: ChatBusConfig = Field(
        default_factory=ChatBusConfig, description="Chat bus configuration"
    )
    resources: ResourceConfig = Field(
        default_factory=ResourceConfig, description="Resource management"
    )


class PersonalityChatBus(BaseModel):
    """Personality-specific chat bus overrides."""

    milestones: dict[str, MilestoneConfig] = Field(
        default_factory=dict, description="Milestone message overrides"
    )


class PersonalityLanguage(BaseModel):
    """Personality-specific language settings."""

    simple_vocabulary: bool = Field(default=False, description="Use simple vocabulary")
    avoid_jargon: bool = Field(default=False, description="Avoid military jargon")
    use_emojis: bool = Field(default=False, description="Use emojis")
    emojis: dict[str, str] = Field(
        default_factory=dict, description="Emoji mappings"
    )


class PersonalityCoaching(BaseModel):
    """Personality-specific coaching style."""

    encouragement_level: str = Field(default="moderate", description="Encouragement level")
    one_tip_at_a_time: bool = Field(default=False, description="Give one tip at a time")
    use_questions: bool = Field(default=False, description="Use questions to engage")
    questions: list[str] = Field(
        default_factory=list, description="Example questions"
    )
    strategic_depth: str = Field(default="moderate", description="Strategic depth")
    focus_areas: list[str] = Field(
        default_factory=list, description="Focus areas"
    )


class PersonalityScouting(BaseModel):
    """Personality-specific scouting configuration."""

    total_number_explorers: int = Field(default=1, ge=0, description="Total explorers to maintain")
    number_explore_groups: int = Field(default=1, ge=0, description="Number of explore groups")
    percent_exploration_required: int = Field(default=100, ge=0, le=100, description="Percent exploration required")
    cap_civilian_explorers: int = Field(default=0, ge=0, description="Cap on civilian explorers")
    feudal_explorers: int = Field(default=1, ge=0, description="Explorers in Feudal Age")
    castle_explorers: int = Field(default=2, ge=0, description="Explorers in Castle Age")
    imperial_explorers: int = Field(default=2, ge=0, description="Explorers in Imperial Age")


class PersonalityMilitary(BaseModel):
    """Personality-specific military configuration."""

    barracks_count: int = Field(default=1, ge=0, description="Number of barracks")
    archery_range_count: int = Field(default=1, ge=0, description="Number of archery ranges")
    stable_count: int = Field(default=1, ge=0, description="Number of stables")
    siege_workshop_count: int = Field(default=1, ge=0, description="Number of siege workshops")
    feudal_units: list[str] = Field(
        default_factory=lambda: ["men_at_arms"], description="Feudal Age units"
    )
    castle_units: list[str] = Field(
        default_factory=lambda: ["longbowman", "knight"], description="Castle Age units"
    )
    imperial_units: list[str] = Field(
        default_factory=lambda: ["crossbowman", "paladin"], description="Imperial Age units"
    )
    min_army_cap: int = Field(default=5, ge=0, description="Minimum army cap")
    max_army_cap: int = Field(default=30, ge=0, description="Maximum army cap")
    attack_threshold: int = Field(default=70, ge=0, le=100, description="Attack threshold (0-100)")
    town_size_threshold: int = Field(default=10, ge=0, description="Town size to attack")


class PersonalityDUC(BaseModel):
    """Personality-specific DUC (Doctrine of Unit Control) configuration."""

    attack_group_size: int = Field(default=5, ge=1, description="Minimum units for attack group")
    target_focus_distance: int = Field(default=100, ge=0, description="Target focus distance")
    retreat_threshold: int = Field(default=30, ge=0, le=100, description="Retreat threshold (0-100)")
    regroup_time: int = Field(default=60, ge=0, description="Regroup time (seconds)")
    attack_timer: int = Field(default=30, ge=0, description="Attack check interval (seconds)")


class PersonalityConfig(BaseModel):
    """Personality configuration for coaching style."""

    name: str = Field(..., description="Personality name")
    description: str = Field(default="", description="Personality description")
    tone: str = Field(default="neutral", description="Communication tone")
    chat_bus: PersonalityChatBus = Field(
        default_factory=PersonalityChatBus, description="Chat bus overrides"
    )
    language: PersonalityLanguage = Field(
        default_factory=PersonalityLanguage, description="Language settings"
    )
    coaching: PersonalityCoaching = Field(
        default_factory=PersonalityCoaching, description="Coaching style"
    )
    scouting: PersonalityScouting | None = Field(
        default=None, description="Optional scouting configuration"
    )
    military: PersonalityMilitary | None = Field(
        default=None, description="Optional military configuration"
    )
    duc: PersonalityDUC | None = Field(
        default=None, description="Optional DUC configuration"
    )


class MetisConfig(BaseModel):
    """Top-level Metis configuration combining core macro and personality."""

    core_macro: CoreMacroConfig = Field(
        default_factory=CoreMacroConfig, description="Core macro configuration"
    )
    personality: PersonalityConfig | None = Field(
        default=None, description="Optional personality override"
    )
    scouting: PersonalityScouting | None = Field(
        default=None, description="Optional scouting configuration"
    )
    military: PersonalityMilitary | None = Field(
        default=None, description="Optional military configuration"
    )
    duc: PersonalityDUC | None = Field(
        default=None, description="Optional DUC configuration"
    )

    def get_chat_message(self, milestone: str, default: str, **kwargs: Any) -> str:
        """Get chat message for a milestone, applying personality overrides.

        Args:
            milestone: The milestone name (e.g., 'feudal_age_hit')
            default: Default message if no override
            **kwargs: Additional context for message formatting

        Returns:
            The formatted chat message
        """
        if self.personality and milestone in self.personality.chat_bus.milestones:
            msg = self.personality.chat_bus.milestones[milestone].message
            if msg:
                return msg.format(**kwargs)
        return default.format(**kwargs)


def load_core_macro_config(path: str = "configs/core_macro.yaml") -> CoreMacroConfig:
    """Load core macro configuration from YAML file.

    Args:
        path: Path to the YAML configuration file

    Returns:
        CoreMacroConfig instance

    Raises:
        FileNotFoundError: If the configuration file does not exist
        ValidationError: If the configuration is invalid
    """
    import yaml

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except FileNotFoundError as err:
        raise FileNotFoundError(f"Configuration file not found: {path}") from err

    return CoreMacroConfig.model_validate(data)


def load_personality_config(path: str) -> PersonalityConfig:
    """Load personality configuration from YAML file.

    Args:
        path: Path to the YAML configuration file

    Returns:
        PersonalityConfig instance

    Raises:
        FileNotFoundError: If the configuration file does not exist
        ValidationError: If the configuration is invalid
    """
    import yaml

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except FileNotFoundError as err:
        raise FileNotFoundError(f"Configuration file not found: {path}") from err

    return PersonalityConfig.model_validate(data)
