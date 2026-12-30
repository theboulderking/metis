"""Metis Build CLI.

Click CLI for compiling Metis AI profiles to AoE2: DE .per/.ai scripts.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import click

from compiler.allocator import IDAllocator
from compiler.emitter import PerEmitter, PerLinter
from compiler.ir import Action, DefConst, DefRule, Fact, RuleType, Script
from modules.schemas import MetisConfig, load_core_macro_config, load_personality_config


@click.group()
def cli() -> None:
    """Metis AI Compiler - Build AoE2: DE AI scripts."""
    pass


@cli.command()
@click.argument("profile", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "--deploy",
    is_flag=True,
    default=False,
    help="Deploy compiled artifacts to AoE2: DE AI directory",
)
@click.option(
    "--deploy-dir",
    type=click.Path(exists=True, file_okay=False),
    default=None,
    help="Override deploy directory (defaults to METIS_AOE2_AI_DIR env var)",
)
@click.option(
    "--output-dir",
    type=click.Path(file_okay=False),
    default="dist",
    help="Output directory for compiled artifacts (default: dist)",
)
def build(
    profile: str,
    deploy: bool,
    deploy_dir: str | None,
    output_dir: str,
) -> None:
    """Build a Metis AI profile to .per and .ai scripts.

    PROFILE is the path to the personality YAML file (e.g., configs/personalities/coach_kids.yaml).
    """
    # Extract profile name from filename
    profile_name = Path(profile).stem

    # Load configurations
    try:
        core_config = load_core_macro_config("configs/core_macro.yaml")
        personality_config = load_personality_config(profile)
    except FileNotFoundError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"Error loading configuration: {e}", err=True)
        sys.exit(1)

    # Create combined config
    config = MetisConfig(core_macro=core_config, personality=personality_config)

    # Compile to Script IR
    try:
        script = compile_profile(config, profile_name)
    except Exception as e:
        click.echo(f"Error compiling profile: {e}", err=True)
        sys.exit(1)

    # Emit to files
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    per_file = output_path / f"{profile_name}.per"
    ai_file = output_path / f"{profile_name}.ai"

    emitter = PerEmitter()

    try:
        # Write .per file
        emitter.write_per(script, per_file)
        click.echo(f"Compiled: {per_file}")

        # Write .ai stub
        emitter.write_ai_stub(script, ai_file, per_file.name)
        click.echo(f"Compiled: {ai_file}")
    except Exception as e:
        click.echo(f"Error writing output files: {e}", err=True)
        sys.exit(1)

    # Lint the output
    linter = PerLinter()
    lint_result = linter.lint_file(per_file)

    if not lint_result.valid:
        click.echo("Lint errors found:", err=True)
        for error in lint_result.errors:
            click.echo(f"  - {error}", err=True)
        sys.exit(1)

    click.echo(f"Lint passed: {per_file}")

    # Deploy if requested
    if deploy:
        target_dir = deploy_dir or os.environ.get("METIS_AOE2_AI_DIR")

        if not target_dir:
            click.echo(
                "Error: --deploy requires either --deploy-dir or METIS_AOE2_AI_DIR env var",
                err=True,
            )
            sys.exit(1)

        target_path = Path(target_dir)
        if not target_path.exists():
            click.echo(f"Error: Deploy directory does not exist: {target_dir}", err=True)
            sys.exit(1)

        try:
            # Copy files to deploy directory
            import shutil

            shutil.copy2(per_file, target_path / per_file.name)
            shutil.copy2(ai_file, target_path / ai_file.name)
            click.echo(f"Deployed to: {target_path}")
        except Exception as e:
            click.echo(f"Error deploying: {e}", err=True)
            sys.exit(1)


def compile_profile(config: MetisConfig, profile_name: str) -> Script:
    """Compile a Metis profile to Script IR.

    Args:
        config: The combined Metis configuration
        profile_name: The name of the profile

    Returns:
        Script IR ready for emission
    """
    allocator = IDAllocator()
    constants: list[DefConst] = []
    facts: list[Fact] = []
    actions: list[Action] = []
    rules: list[DefRule] = []

    # --- Constants ---
    # Gatherer percentages
    gp = config.core_macro.villagers.gatherer_percentages
    constants.append(DefConst(name="gatherer_pct_dark", value=gp.sn1, comment="Dark Age gatherer percentage"))
    constants.append(DefConst(name="gatherer_pct_feudal", value=gp.sn2, comment="Feudal Age gatherer percentage"))
    constants.append(DefConst(name="gatherer_pct_castle", value=gp.sn3, comment="Castle Age gatherer percentage"))
    constants.append(DefConst(name="gatherer_pct_imperial", value=gp.sn4, comment="Imperial Age gatherer percentage"))

    # Adaptive caps
    caps = config.core_macro.villagers.adaptive_caps
    constants.append(DefConst(name="min_villager_cap", value=caps.min_villager_cap, comment="Minimum villager cap"))
    constants.append(DefConst(name="max_villager_cap", value=caps.max_villager_cap, comment="Maximum villager cap"))
    constants.append(DefConst(name="min_army_cap", value=caps.min_army_cap, comment="Minimum army cap"))
    constants.append(DefConst(name="max_army_cap", value=caps.max_army_cap, comment="Maximum army cap"))

    # House headroom
    constants.append(DefConst(name="house_headroom", value=config.core_macro.dark_age.house_headroom, comment="House headroom"))

    # --- Facts ---
    facts.append(Fact(name="is_dark_age", expression="(age-equal dark)", comment="Check if in Dark Age"))
    facts.append(Fact(name="is_feudal_age", expression="(age-equal feudal)", comment="Check if in Feudal Age"))
    facts.append(Fact(name="is_castle_age", expression="(age-equal castle)", comment="Check if in Castle Age"))
    facts.append(Fact(name="is_imperial_age", expression="(age-equal imperial)", comment="Check if in Imperial Age"))

    facts.append(Fact(name="house_below_headroom", expression="(house-count < house_headroom)", comment="House count below headroom"))
    facts.append(Fact(name="villagers_below_cap", expression="(villager-count < villager-cap)", comment="Villagers below adaptive cap"))
    facts.append(Fact(name="army_below_cap", expression="(army-count < army-cap)", comment="Army below adaptive cap"))
    facts.append(Fact(name="has_idle_units", expression="(idle-units > 0)", comment="Idle units detected"))
    facts.append(Fact(name="wave_approaching", expression="(wave-time < 30)", comment="Wave approaching"))

    # --- Actions ---
    actions.append(Action(name="build_house", commands=("(build house)",), comment="Build a house"))
    actions.append(Action(name="queue_villager", commands=("(queue villager)",), comment="Queue a villager"))
    actions.append(Action(name="queue_military", commands=("(queue military)",), comment="Queue military units"))
    actions.append(Action(name="upgrade_age", commands=("(upgrade-age)",), comment="Upgrade to next age"))
    actions.append(Action(name="assign_gatherers", commands=("(assign-gatherers)",), comment="Assign idle units to gathering"))

    # Chat actions
    actions.append(Action(name="chat_feudal_hit", commands=("(chat feudal-age-hit)",), comment="Chat: Feudal Age hit"))
    actions.append(Action(name="chat_wave_warning", commands=("(chat wave-warning)",), comment="Chat: Wave warning"))
    actions.append(Action(name="chat_idle_check", commands=("(chat idle-check)",), comment="Chat: Idle check"))
    actions.append(Action(name="chat_counter_feedback", commands=("(chat counter-feedback)",), comment="Chat: Counter feedback"))

    # --- Rules ---
    # House building rule
    rules.append(
        DefRule(
            name="house_headroom_rule",
            rule_type=RuleType.CONDITION,
            conditions=(facts[4],),  # house_below_headroom
            actions=(actions[0],),  # build_house
            goal_id=allocator.goal("house_headroom"),
            comment="Build house when below headroom",
        )
    )

    # Villager queue rule
    rules.append(
        DefRule(
            name="villager_queue_rule",
            rule_type=RuleType.CONDITION,
            conditions=(facts[5],),  # villagers_below_cap
            actions=(actions[1],),  # queue_villager
            goal_id=allocator.goal("villager_queue"),
            comment="Queue villager when below cap",
        )
    )

    # Military queue rule
    rules.append(
        DefRule(
            name="military_queue_rule",
            rule_type=RuleType.CONDITION,
            conditions=(facts[6],),  # army_below_cap
            actions=(actions[2],),  # queue_military
            goal_id=allocator.goal("military_queue"),
            comment="Queue military when below cap",
        )
    )

    # Age upgrade rule
    rules.append(
        DefRule(
            name="age_upgrade_rule",
            rule_type=RuleType.CONDITION,
            conditions=(facts[1],),  # is_feudal_age (simplified)
            actions=(actions[3],),  # upgrade_age
            goal_id=allocator.goal("age_upgrade"),
            comment="Upgrade age when requirements met",
        )
    )

    # Idle unit assignment rule
    rules.append(
        DefRule(
            name="idle_assignment_rule",
            rule_type=RuleType.CONDITION,
            conditions=(facts[7],),  # has_idle_units
            actions=(actions[4],),  # assign_gatherers
            goal_id=allocator.goal("idle_assignment"),
            comment="Assign idle units to gathering",
        )
    )

    # Chat bus rules
    # Feudal Age hit
    rules.append(
        DefRule(
            name="chat_feudal_rule",
            rule_type=RuleType.EVENT,
            conditions=(facts[1],),  # is_feudal_age
            actions=(actions[5],),  # chat_feudal_hit
            timer_id=allocator.timer("feudal_chat"),
            comment="Chat cue on Feudal Age hit",
        )
    )

    # Wave warning
    rules.append(
        DefRule(
            name="chat_wave_rule",
            rule_type=RuleType.EVENT,
            conditions=(facts[8],),  # wave_approaching
            actions=(actions[6],),  # chat_wave_warning
            timer_id=allocator.timer("wave_chat"),
            comment="Chat cue on wave warning",
        )
    )

    # Idle check
    rules.append(
        DefRule(
            name="chat_idle_rule",
            rule_type=RuleType.EVENT,
            conditions=(facts[7],),  # has_idle_units
            actions=(actions[7],),  # chat_idle_check
            timer_id=allocator.timer("idle_chat"),
            comment="Chat cue on idle check",
        )
    )

    # Counter feedback
    rules.append(
        DefRule(
            name="chat_counter_rule",
            rule_type=RuleType.EVENT,
            conditions=(facts[7],),  # has_idle_units (simplified trigger)
            actions=(actions[8],),  # chat_counter_feedback
            timer_id=allocator.timer("counter_chat"),
            comment="Chat cue on counter feedback",
        )
    )

    return Script(
        name=profile_name,
        constants=tuple(constants),
        facts=tuple(facts),
        actions=tuple(actions),
        rules=tuple(rules),
        metadata={
            "profile": profile_name,
            "personality": config.personality.name if config.personality else "default",
            "tone": config.personality.tone if config.personality else "neutral",
        },
    )


if __name__ == "__main__":
    cli()
