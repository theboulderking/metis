"""Metis Replay Analyzer - Coaching Card Renderer.

Renders concise, 15-second-readable Markdown coaching cards from replay metrics.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MatchHeader:
    """Match metadata for the coaching card header."""

    player_name: str
    opponent_name: str
    map_name: str
    game_mode: str
    duration_seconds: int
    result: str  # "victory" | "defeat" | "draw"


@dataclass
class UptimeMetric:
    """Uptime metric for a specific unit type."""

    unit_type: str
    uptime_percent: float
    benchmark_percent: float


@dataclass
class TCCadence:
    """Town Center cadence summary."""

    tc_count: int
    avg_build_time_seconds: float
    benchmark_build_time_seconds: float
    efficiency_percent: float


@dataclass
class ResourceFloat:
    """Resource float summary."""

    food_avg: float
    wood_avg: float
    gold_avg: float
    stone_avg: float
    storage_limits: dict[str, int] = field(default_factory=dict)


@dataclass
class Leak:
    """Resource leak detection."""

    resource_type: str
    leak_amount: float
    severity: str  # "critical" | "warning" | "info"


@dataclass
class ReplayMetrics:
    """Complete replay metrics for coaching card rendering."""

    header: MatchHeader
    uptime_metrics: list[UptimeMetric] = field(default_factory=list)
    tc_cadence: TCCadence | None = None
    resource_float: ResourceFloat | None = None
    leaks: list[Leak] = field(default_factory=list)


def render_coaching_card(metrics: ReplayMetrics) -> str:
    """Render a concise Markdown coaching card from replay metrics.

    Args:
        metrics: Complete replay metrics including header, uptime, TC cadence,
                 resource floats, and leaks.

    Returns:
        Markdown-formatted coaching card string.
    """
    lines: list[str] = []

    # Match Header
    lines.append(f"# Coaching Card: {metrics.header.player_name}")
    lines.append("")
    lines.append(f"**Map:** {metrics.header.map_name} | **Mode:** {metrics.header.game_mode}")
    lines.append(f"**Duration:** {format_duration(metrics.header.duration_seconds)} | **Result:** {metrics.header.result}")
    lines.append("")

    # Uptime Table vs. Benchmarks
    lines.append("## Uptime vs. Benchmarks")
    lines.append("")
    lines.append("| Unit Type | Uptime | Benchmark | Status |")
    lines.append("|-----------|--------|-----------|--------|")
    for metric in metrics.uptime_metrics:
        status = "✅" if metric.uptime_percent >= metric.benchmark_percent else "⚠️"
        lines.append(
            f"| {metric.unit_type} | {metric.uptime_percent:.1f}% | "
            f"{metric.benchmark_percent:.1f}% | {status} |"
        )
    lines.append("")

    # TC Cadence Summary
    if metrics.tc_cadence:
        lines.append("## Town Center Cadence")
        lines.append("")
        lines.append(f"- **TC Count:** {metrics.tc_cadence.tc_count}")
        lines.append(
            f"- **Avg Build Time:** {metrics.tc_cadence.avg_build_time_seconds:.1f}s "
            f"(Benchmark: {metrics.tc_cadence.benchmark_build_time_seconds:.1f}s)"
        )
        lines.append(f"- **Efficiency:** {metrics.tc_cadence.efficiency_percent:.1f}%")
        lines.append("")

    # Resource Float Summary
    if metrics.resource_float:
        lines.append("## Resource Floats")
        lines.append("")
        lines.append("| Resource | Avg Float | Storage Limit |")
        lines.append("|----------|-----------|---------------|")
        for resource in ["food", "wood", "gold", "stone"]:
            avg = getattr(metrics.resource_float, f"{resource}_avg", 0)
            limit = metrics.resource_float.storage_limits.get(resource, "N/A")
            lines.append(f"| {resource.capitalize()} | {avg:.0f} | {limit} |")
        lines.append("")

    # Top 2 Leaks
    if metrics.leaks:
        lines.append("## Top 2 Leaks")
        lines.append("")
        top_leaks = sorted(metrics.leaks, key=lambda x: x.leak_amount, reverse=True)[:2]
        for i, leak in enumerate(top_leaks, 1):
            severity_emoji = {"critical": "🔴", "warning": "🟡", "info": "🔵"}.get(leak.severity, "⚪")
            lines.append(f"{i}. {severity_emoji} **{leak.resource_type}**: {leak.leak_amount:.0f} leaked")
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
