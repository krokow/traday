"""Fabrique de stratégies à partir de la config."""

from __future__ import annotations

from typing import Any

import pandas as pd

from peabot.config import StrategyConfig
from peabot.strategy.base import Strategy
from peabot.strategy.open_drift import OpenDrift, OpenDriftParams
from peabot.strategy.opening_range_breakout import OpeningRangeBreakout, ORBParams

NAMES = ("opening_range_breakout", "open_drift")


def build_strategy(
    cfg: StrategyConfig,
    overrides: dict[str, Any] | None = None,
    vix: pd.Series | None = None,
) -> Strategy:
    params = {**cfg.params, **(overrides or {})}
    if cfg.name == "opening_range_breakout":
        return OpeningRangeBreakout(ORBParams.model_validate(params))
    if cfg.name == "open_drift":
        return OpenDrift(OpenDriftParams.model_validate(params), vix=vix)
    raise ValueError(f"stratégie inconnue : {cfg.name}")
