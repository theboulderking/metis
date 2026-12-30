"""Metis Build CLI.

Click CLI for compiling Metis AI profiles to AoE2: DE .per/.ai scripts.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import click

from analyzer.metrics import extract_coaching_metrics
from analyzer.parser import MatchTimeline, load_replay
from analyzer.report import render_coaching_card
from compiler.allocator import IDAllocator
from compiler.emitter import PerEmitter, PerLinter
from compiler.ir import DefConst, Script
from modules.chat_bus import emit_chat_rules
from modules.duc import DUCConfig, emit_duc_rules
from modules.macro import emit_macro_rules
from modules.military import MilitaryConfig, emit_military_rules
from modules.schemas import MetisConfig, load_core_macro_config, load_personality_config
from modules.scouting import ScoutingConfig, emit_scouting_rules


@click.group()
def cli() -> None:
    """Metis AI Compiler - Build AoE2: DE AI scripts."""
    pass


@cli.command()
@click.argument("profile")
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

    PROFILE is either a bare profile name (e.g., coach_kids, resolving to
    configs/personalities/coach_kids.yaml) or an explicit YAML file path.
    """
    # Resolve profile path: accept bare name or explicit path
    profile_path = Path(profile)
    if not profile_path.exists():
        # Try resolving as bare profile name
        profile_path = Path("configs/personalities") / f"{profile}.yaml"

    if not profile_path.exists():
        click.echo(f"Error: Profile not found: {profile}", err=True)
        sys.exit(1)

    # Extract profile name from filename
    profile_name = profile_path.stem

    # Load configurations
    try:
        core_config = load_core_macro_config("configs/core_macro.yaml")
        personality_config = load_personality_config(str(profile_path))
    except FileNotFoundError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"Error loading configuration: {e}", err=True)
        sys.exit(1)

    # Create combined config with optional personality-specific sections
    config = MetisConfig(
        core_macro=core_config,
        personality=personality_config,
        scouting=personality_config.scouting if personality_config else None,
        military=personality_config.military if personality_config else None,
        duc=personality_config.duc if personality_config else None,
    )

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


@cli.command()
@click.argument("replay_path", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "--player",
    type=str,
    default=None,
    help="Player name to analyze (defaults to player 1)",
)
@click.option(
    "--output",
    type=click.Path(dir_okay=False),
    default=None,
    help="Output file path for coaching card (defaults to stdout)",
)
def analyze(replay_path: str, player: str | None, output: str | None) -> None:
    """Analyze a replay file and generate a coaching card.

    REPLAY_PATH is the path to the .aoe2record file to analyze.
    """
    try:
        timeline = load_replay(Path(replay_path))
        
        # Resolve player by name or integer ID, defaulting to first player
        player_id = _resolve_player_id(timeline, player)
        player_summary = timeline.get_player(player_id)
        
        if player_summary is None:
            click.echo("Error: Player not found in replay", err=True)
            sys.exit(1)

        metrics = extract_coaching_metrics(timeline, player_id)
        card = render_coaching_card(metrics, timeline, player_summary)

        if output:
            output_path = Path(output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(card, encoding="utf-8")
            click.echo(f"Coaching card written to: {output_path}")
        else:
            click.echo(card)

    except Exception as e:
        click.echo(f"Error analyzing replay: {e}", err=True)
        sys.exit(1)


def _resolve_player_id(timeline: MatchTimeline, player: str | None) -> int:
    """Resolve player ID from name or integer ID.

    Args:
        timeline: The match timeline
        player: Player name or integer ID string (optional)

    Returns:
        The resolved player ID

    Raises:
        ValueError: If player cannot be resolved
    """
    if player is None:
        # Default to first player
        if not timeline.players:
            raise ValueError("No players found in replay")
        return timeline.players[0].player_id

    # Try to parse as integer ID
    try:
        player_id = int(player)
        # Verify player exists
        if timeline.get_player(player_id) is None:
            raise ValueError(f"Player ID {player_id} not found in replay")
        return player_id
    except ValueError:
        pass

    # Try to match by name
    for p in timeline.players:
        if p.player_name == player:
            return p.player_id

    raise ValueError(f"Player '{player}' not found in replay")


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
    rules: list = []

    # --- Constants ---
    # Gatherer percentages
    gp = config.core_macro.villagers.gatherer_percentages
    constants.append(DefConst(name="gatherer_pct_dark", value=int(round(gp.sn1 * 100)), comment="Dark Age gatherer percentage"))
    constants.append(DefConst(name="gatherer_pct_feudal", value=int(round(gp.sn2 * 100)), comment="Feudal Age gatherer percentage"))
    constants.append(DefConst(name="gatherer_pct_castle", value=int(round(gp.sn3 * 100)), comment="Castle Age gatherer percentage"))
    constants.append(DefConst(name="gatherer_pct_imperial", value=int(round(gp.sn4 * 100)), comment="Imperial Age gatherer percentage"))

    # Adaptive caps
    caps = config.core_macro.villagers.adaptive_caps
    constants.append(DefConst(name="min_villager_cap", value=caps.min_villager_cap, comment="Minimum villager cap"))
    constants.append(DefConst(name="max_villager_cap", value=caps.max_villager_cap, comment="Maximum villager cap"))
    constants.append(DefConst(name="min_army_cap", value=caps.min_army_cap, comment="Minimum army cap"))
    constants.append(DefConst(name="max_army_cap", value=caps.max_army_cap, comment="Maximum army cap"))

    # House headroom
    constants.append(DefConst(name="house_headroom", value=config.core_macro.dark_age.house_headroom, comment="House headroom"))

    # --- Rules from compile-time modules ---
    # Macro economy rules (gatherer percentages, villager training, house headroom, resource camps, age-up)
    macro_rules = emit_macro_rules(config.core_macro, allocator)
    rules.extend(macro_rules)

    # Scouting rules (exploration strategic numbers)
    if config.scouting is not None:
        scouting_dataclass = ScoutingConfig(
            total_number_explorers=config.scouting.total_number_explorers,
            number_explore_groups=config.scouting.number_explore_groups,
            percent_exploration_required=config.scouting.percent_exploration_required,
            cap_civilian_explorers=config.scouting.cap_civilian_explorers,
            feudal_explorers=config.scouting.feudal_explorers,
            castle_explorers=config.scouting.castle_explorers,
            imperial_explorers=config.scouting.imperial_explorers,
        )
        scouting_rules = emit_scouting_rules(config, allocator, scouting_dataclass)
        rules.extend(scouting_rules)

    # Military rules (production buildings, unit training, counter-units)
    if config.military is not None:
        military_dataclass = MilitaryConfig(
            barracks_count=config.military.barracks_count,
            archery_range_count=config.military.archery_range_count,
            stable_count=config.military.stable_count,
            siege_workshop_count=config.military.siege_workshop_count,
            feudal_units=tuple(config.military.feudal_units),
            castle_units=tuple(config.military.castle_units),
            imperial_units=tuple(config.military.imperial_units),
            min_army_cap=config.military.min_army_cap,
            max_army_cap=config.military.max_army_cap,
            attack_threshold=config.military.attack_threshold,
            town_size_threshold=config.military.town_size_threshold,
        )
        military_rules = emit_military_rules(config, allocator, military_dataclass)
        rules.extend(military_rules)

    # DUC rules (attack groups, target focus, retreat/regroup)
    if config.duc is not None:
        duc_dataclass = DUCConfig(
            attack_group_size=config.duc.attack_group_size,
            target_focus_distance=config.duc.target_focus_distance,
            retreat_threshold=config.duc.retreat_threshold,
            regroup_time=config.duc.regroup_time,
            attack_timer=config.duc.attack_timer,
        )
        duc_rules = emit_duc_rules(config, allocator, duc_dataclass)
        rules.extend(duc_rules)

    # Chat bus rules (milestone-gated chat cues with personality-specific copy)
    chat_rules = emit_chat_rules(config, allocator)
    rules.extend(chat_rules)

    return Script(
        name=profile_name,
        constants=tuple(constants),
        rules=tuple(rules),
        metadata={
            "profile": profile_name,
            "personality": config.personality.name if config.personality else "default",
            "tone": config.personality.tone if config.personality else "neutral",
        },
    )


if __name__ == "__main__":
    cli()
