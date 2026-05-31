"""Human-readable formatting helpers for hashrate, hashes, time and XMR."""

from __future__ import annotations
import time


def format_hashrate(h_per_s: float) -> str:
    """Format a hashrate given in H/s using metric prefixes."""
    value = float(h_per_s or 0.0)
    units = ["H/s", "kH/s", "MH/s", "GH/s", "TH/s"]
    idx = 0
    while value >= 1000.0 and idx < len(units) - 1:
        value /= 1000.0
        idx += 1
    if idx == 0:
        return f"{value:.0f} {units[idx]}"
    return f"{value:.2f} {units[idx]}"


def format_count(value: float) -> str:
    """Format a large integer count with thousands separators."""
    return f"{int(value or 0):,}"


def format_xmr(piconero: float) -> str:
    """Convert atomic units (piconero, 1e-12 XMR) to a readable XMR string."""
    return f"{(float(piconero or 0.0) / 1e12):.6f} XMR"


def format_timestamp(ts: float) -> str:
    """Format a unix timestamp (seconds) as local HH:MM:SS on YYYY-MM-DD."""
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(ts)))


def format_age(ts: float, now: float | None = None) -> str:
    """Return a compact 'time ago' string for a unix timestamp."""
    if not ts:
        return "never"
    now = time.time() if now is None else now
    delta = max(0, int(now - float(ts)))
    if delta < 60:
        return f"{delta}s ago"
    if delta < 3600:
        return f"{delta // 60}m ago"
    if delta < 86400:
        return f"{delta // 3600}h ago"
    return f"{delta // 86400}d ago"
