"""Metis Replay Analyzer - Coaching Card Renderer.

Renders concise, 15-second-readable Markdown coaching cards from replay metrics.
"""

from __future__ import annotations

from analyzer.metrics import CoachingMetrics, Leak
from analyzer.parser import MatchTimeline, PlayerSummary


def render_coaching_card(
    metrics: CoachingMetrics,
    timeline: MatchTimeline,
    player_summary: PlayerSummary,
) -> str:
    """Render a concise Markdown coaching card from coaching metrics and match data.

    Args:
        metrics: Complete coaching metrics including age timings, TC cadence,
                 resource spikes, and leaks.
        timeline: The match timeline with duration and player data.
        player_summary: The player summary for the analyzed player.

    Returns:
        Markdown-formatted coaching card string.
    """
    lines: list[str] = []

    # Match Header
    lines.append(f"# Coaching Card: {player_summary.player_name}")
    lines.append("")
    lines.append(f"**Civilization:** {player_summary.civilization} | **Color:** {player_summary.color}")
    lines.append(f"**Duration:** {format_duration(int(timeline.duration_seconds))} | **Result:** {'victory' if player_summary.won else 'defeat'}")
    lines.append("")

    # Age Timings vs Benchmarks Table
    if metrics.age_timings:
        lines.append("## Age Timings vs. Benchmarks")
        lines.append("")
        lines.append("| Age | Click Time | Arrival Time | Benchmark Click | Benchmark Arrival | Delta vs. Benchmark |")
        lines.append("|-----|------------|--------------|-----------------|-------------------|---------------------|")
        for timing in metrics.age_timings:
            click_str = f"{timing.click_time:.0f}s" if timing.click_time else "N/A"
            arrival_str = f"{timing.arrival_time:.0f}s" if timing.arrival_time else "N/A"
            bench_click_str = f"{timing.benchmark_click_time:.0f}s" if timing.benchmark_click_time else "N/A"
            bench_arrival_str = f"{timing.benchmark_arrival_time:.0f}s" if timing.benchmark_arrival_time else "N/A"
            delta_str = f"{timing.delta_vs_benchmark_arrival:+.0f}s" if timing.delta_vs_benchmark_arrival is not None else "N/A"
            age_name = timing.age.value.replace('_', ' ').title()
            lines.append(
                f"| {age_name} | {click_str} | {arrival_str} | {bench_click_str} | {bench_arrival_str} | {delta_str} |"
            )
        lines.append("")

    # TC Cadence Summary
    if metrics.tc_cadence:
        lines.append("## Town Center Cadence")
        lines.append("")
        lines.append(f"- **Villager Queue Count:** {metrics.tc_cadence.tc_count}")
        lines.append(f"- **Avg Gap:** {metrics.tc_cadence.avg_gap_seconds:.1f}s")
        lines.append(f"- **Longest Gap:** {metrics.tc_cadence.longest_gap_seconds:.1f}s")
        lines.append(f"- **Gaps Above Threshold:** {metrics.tc_cadence.gap_count_above_threshold}")
        lines.append(f"- **Estimated Idle Time:** {metrics.tc_cadence.estimated_idle_seconds:.1f}s")
        lines.append("")

    # Resource Float Spikes
    if metrics.resource_float_spikes:
        lines.append("## Resource Float Spikes")
        lines.append("")
        lines.append("| Resource | Spike Time | Amount | Duration | Had Matching Spend |")
        lines.append("|----------|------------|--------|----------|--------------------|")
        for spike in metrics.resource_float_spikes:
            spend_str = "Yes" if spike.had_matching_spend else "No"
            lines.append(
                f"| {spike.resource_type.capitalize()} | {spike.spike_time:.0f}s | {spike.amount:.0f} | "
                f"{spike.duration_seconds:.0f}s | {spend_str} |"
            )
        lines.append("")

    # Top 2 Leaks with Observation -> Single Next Action
    if metrics.top_leaks:
        lines.append("## Top 2 Leaks")
        lines.append("")
        for i, leak in enumerate(metrics.top_leaks, 1):
            severity_emoji = {"critical": "🔴", "warning": "🟡", "info": "🔵"}.get(leak.severity, "⚪")
            lines.append(f"{i}. {severity_emoji} **{leak.resource_type}**: {leak.leak_amount:.0f}")
            lines.append(f"   - **Observation:** {leak.observation}")
            lines.append(f"   - **Next Action:** {leak.next_action}")
        lines.append("")

    return "\n".join(lines)


def format_duration(seconds: int) -> str:
    """Format seconds into human-readable duration.

    Args:
        seconds: Duration in seconds.

    Returns:
        Formatted string like "15m 30s" or "1h 5m".
    """
    if seconds < 60:
        return f"{seconds}s"
    minutes = seconds // 60
    remaining_seconds = seconds % 60
    if minutes < 60:
        if remaining_seconds > 0:
            return f"{minutes}m {remaining_seconds}s"
        return f"{minutes}m"
    hours = minutes // 60
    remaining_minutes = minutes % 60
    if remaining_minutes > 0:
        return f"{hours}h {remaining_minutes}m"
    return f"{hours}h"