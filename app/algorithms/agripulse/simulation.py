"""Pure deterministic scenario rainfall and biased forecast generators."""

from __future__ import annotations

import random
from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any


def generate_scenario_series(
    *,
    definition: dict[str, Any],
    village_keys: Sequence[str],
    start_date: date,
    seed: int | None = None,
) -> dict[str, list[tuple[date, float]]]:
    """Generate deterministic daily rainfall (mm) per village from a scenario definition.

    Supports both parametric simulation definitions (``daily_base_mm``,
    ``village_multipliers``, ``noise_pct``, ``seed``) and ``historical_replay``
    definitions storing cached archive arrays under ``series_by_village``.
    Complexity: O(D * V) where D = days, V = len(village_keys).
    """
    if definition.get("type") == "historical_replay":
        series_map: dict[str, list[dict[str, Any]]] = definition.get("series_by_village", {})
        out: dict[str, list[tuple[date, float]]] = {}
        for vk in village_keys:
            pts: list[tuple[date, float]] = []
            for row in series_map.get(vk, []):
                obs_dt = date.fromisoformat(str(row["date"]))
                pts.append((obs_dt, round(max(0.0, float(row["mm"])), 1)))
            out[vk] = pts
        return out

    effective_seed = int(seed if seed is not None else definition.get("seed", 42))
    rng = random.Random(effective_seed)
    base_days: list[float] = [float(x) for x in definition.get("daily_base_mm", [])]
    multipliers: dict[str, float] = {
        str(k): float(v) for k, v in definition.get("village_multipliers", {}).items()
    }
    noise_pct = float(definition.get("noise_pct", 0.0))

    result: dict[str, list[tuple[date, float]]] = {vk: [] for vk in village_keys}
    for day_offset, base_mm in enumerate(base_days):
        obs_dt = start_date + timedelta(days=day_offset)
        for vk in sorted(village_keys):
            mult = multipliers.get(vk, 1.0)
            factor = (
                1.0 + rng.uniform(-noise_pct / 100.0, noise_pct / 100.0) if noise_pct > 0 else 1.0
            )
            mm = round(max(0.0, base_mm * mult * factor), 1)
            result[vk].append((obs_dt, mm))
    return result


def generate_forecast_series(
    *,
    true_future_daily: Sequence[float],
    seed: int,
    bias_min: float = 0.85,
    bias_max: float = 1.15,
) -> list[float]:
    """Produce seeded deterministic forecast rainfall by perturbing true future daily values.

    Complexity: O(k) where k = len(true_future_daily).
    """
    rng = random.Random(seed)
    out: list[float] = []
    for mm in true_future_daily:
        bias = rng.uniform(bias_min, bias_max)
        out.append(round(max(0.0, float(mm) * bias), 1))
    return out
