"""Detect material prediction changes."""

from __future__ import annotations

from typing import Any

PROBABILITY_DELTA = 0.08


def material_change(previous: dict[str, Any] | None, current: dict[str, Any], *, threshold: float = PROBABILITY_DELTA) -> dict[str, Any] | None:
    if current.get("status") != "ok" or not current.get("direction"):
        return None
    if previous is None or previous.get("status") not in {None, "ok"} or not previous.get("direction"):
        return None
    reasons: list[str] = []
    if previous.get("direction") != current.get("direction"):
        reasons.append("direction_changed")
    deltas = {}
    for key in ("up_probability", "down_probability", "neutral_probability"):
        before = previous.get(key)
        after = current.get(key)
        if before is None or after is None:
            continue
        delta = abs(float(after) - float(before))
        deltas[key] = round(delta, 6)
        if delta >= threshold:
            reasons.append(f"{key}_delta")
    if not reasons:
        return None
    return {
        "reasons": reasons,
        "previous_direction": previous.get("direction"),
        "direction": current.get("direction"),
        "deltas": deltas,
        "threshold": threshold,
    }
