"""Fabrique de stratégies à partir de la config."""

from __future__ import annotations

from typing import Any

from peabot.config import StrategyConfig
from peabot.strategy.base import Strategy
from peabot.strategy.opening_range_breakout import OpeningRangeBreakout, ORBParams


def build_strategy(cfg: StrategyConfig, overrides: dict[str, Any] | None = None) -> Strategy:
    params = {**cfg.params, **(overrides or {})}
    if cfg.name == "opening_range_breakout":
        return OpeningRangeBreakout(ORBParams.model_validate(params))
    raise ValueError(f"stratégie inconnue : {cfg.name}")
