from __future__ import annotations

import pytest
from pydantic import ValidationError

from peabot.config import AppConfig, Mode


def test_default_config_is_dry_run(cfg: AppConfig) -> None:
    assert cfg.mode is Mode.DRY_RUN
    assert cfg.risk.allow_overnight is False
    assert "PSP5.PA" in cfg.whitelist


def test_non_eligible_instrument_not_whitelisted(cfg: AppConfig) -> None:
    data = cfg.model_dump(mode="json")
    data["instruments"].append({"symbol": "AAPL", "pea_eligible": False})
    c = AppConfig.model_validate(data)
    assert "AAPL" not in c.whitelist


def test_strategy_symbol_must_be_whitelisted(cfg: AppConfig) -> None:
    with pytest.raises(ValidationError):
        cfg.with_updates(strategy={"symbols": ["AAPL"]})


def test_window_order_validated(cfg: AppConfig) -> None:
    with pytest.raises(ValidationError):
        cfg.with_updates(window={"entry_cutoff": "17:30", "force_exit": "17:25"})


def test_unknown_key_rejected(cfg: AppConfig) -> None:
    with pytest.raises(ValidationError):
        cfg.with_updates(risk={"allow_short": True})


def test_timezone_forced_paris(cfg: AppConfig) -> None:
    with pytest.raises(ValidationError):
        cfg.with_updates(timezone="UTC")
