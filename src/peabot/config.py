"""Modèles de configuration (pydantic) et chargement YAML."""

from __future__ import annotations

from datetime import time
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Mode(StrEnum):
    DRY_RUN = "dry_run"
    PAPER = "paper"
    MANUAL = "manual"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CalendarConfig(_Strict):
    exchange: str = "XPAR"
    us_exchange: str = "XNYS"
    us_open_local: time = time(9, 30)
    allow_half_days: bool = False


class WindowConfig(_Strict):
    activity_start_offset_minutes: int = Field(15, ge=0, le=240)
    # négatif = entrées autorisées AVANT l'ouverture US (stratégie open_drift)
    trading_start_offset_minutes: int = Field(0, ge=-120, le=120)
    entry_cutoff: time = time(17, 20)
    force_exit: time = time(17, 25)
    exchange_close_buffer_minutes: int = Field(5, ge=0, le=60)

    @model_validator(mode="after")
    def _order(self) -> WindowConfig:
        if -self.trading_start_offset_minutes > self.activity_start_offset_minutes:
            raise ValueError("le début d'activité doit précéder le début du trading")
        if self.entry_cutoff >= self.force_exit:
            raise ValueError("entry_cutoff doit précéder force_exit")
        return self


class DataConfig(_Strict):
    provider: Literal["yahoo", "synthetic", "store"] = "yahoo"
    interval: str = "1m"
    expected_delay_seconds: int = Field(900, ge=0)
    poll_seconds: int = Field(20, ge=1)
    max_consecutive_errors: int = Field(10, ge=1)


class Instrument(_Strict):
    symbol: str
    name: str = ""
    isin: str = ""
    pea_eligible: bool = False
    boursomarkets_partner: bool = False


class FeeSchedule(_Strict):
    fixed: float = Field(0.0, ge=0)
    pct: float = Field(0.0, ge=0, le=0.05)
    min_fee: float = Field(0.0, ge=0)
    # palier forfaitaire : montant <= flat_up_to -> flat_fee (ex. 1,99 € jusqu'à 500 €)
    flat_up_to: float | None = Field(None, gt=0)
    flat_fee: float = Field(0.0, ge=0)


class FeeProfile(_Strict):
    buy: FeeSchedule
    sell: FeeSchedule
    buy_partner: FeeSchedule | None = None
    partner_min_order_amount: float = Field(0.0, ge=0)


class FeesConfig(_Strict):
    profile: str = "decouverte"
    pea_legal_cap_pct: float = Field(0.005, ge=0, le=0.05)
    spread_bps: float = Field(5.0, ge=0)
    use_measured_spread: bool = True
    slippage_bps: float = Field(2.0, ge=0)
    profiles: dict[str, FeeProfile]

    @model_validator(mode="after")
    def _profile_exists(self) -> FeesConfig:
        if self.profile not in self.profiles:
            raise ValueError(f"profil de frais inconnu : {self.profile}")
        return self

    @property
    def active(self) -> FeeProfile:
        return self.profiles[self.profile]


class RiskConfig(_Strict):
    initial_capital: float = Field(10_000.0, gt=0)
    max_position_pct: float = Field(0.5, gt=0, le=1.0)
    max_risk_per_trade_pct: float = Field(0.005, gt=0, le=0.1)
    max_daily_loss_pct: float = Field(0.01, gt=0, le=0.5)
    max_trades_per_day: int = Field(1, ge=0)
    max_open_positions: int = Field(1, ge=1)
    max_spread_bps: float = Field(20.0, gt=0)
    max_data_age_seconds: int = Field(180, ge=0)
    max_bar_jump_pct: float = Field(0.03, gt=0)
    cash_buffer_pct: float = Field(0.005, ge=0, le=0.1)
    allow_overnight: bool = False
    kill_file: str = "KILL"


class StrategyConfig(_Strict):
    name: str = "opening_range_breakout"
    symbols: list[str] = Field(default_factory=lambda: ["PSP5.PA"])
    params: dict[str, Any] = Field(default_factory=dict)


class BacktestConfig(_Strict):
    interval: str = "1m"
    start: str | None = None
    end: str | None = None
    seed: int = 42


class WalkForwardConfig(_Strict):
    train_days: int = Field(20, ge=1)
    test_days: int = Field(5, ge=1)
    grid: dict[str, list[Any]] = Field(default_factory=dict)


class PathsConfig(_Strict):
    db: str = "data/peabot.sqlite"
    proxy_db: str = "data/proxy.sqlite"  # proxy long (HistData) : 2010 → aujourd'hui
    histdata: str = "data/histdata"
    vix_csv: str = "data/vix_daily.csv"
    logs: str = "logs"
    state: str = "state"
    reports: str = "reports"


class AppConfig(_Strict):
    mode: Mode = Mode.DRY_RUN
    timezone: str = "Europe/Paris"
    calendar: CalendarConfig = CalendarConfig()
    window: WindowConfig = WindowConfig()
    data: DataConfig = DataConfig()
    instruments: list[Instrument]
    fees: FeesConfig
    risk: RiskConfig = RiskConfig()
    strategy: StrategyConfig = StrategyConfig()
    backtest: BacktestConfig = BacktestConfig()
    walkforward: WalkForwardConfig = WalkForwardConfig()
    paths: PathsConfig = PathsConfig()

    @field_validator("timezone")
    @classmethod
    def _tz_paris(cls, v: str) -> str:
        if v != "Europe/Paris":
            raise ValueError("le bot raisonne toujours en Europe/Paris")
        return v

    @model_validator(mode="after")
    def _strategy_symbols_whitelisted(self) -> AppConfig:
        wl = self.whitelist
        bad = [s for s in self.strategy.symbols if s not in wl]
        if bad:
            raise ValueError(f"symboles de stratégie hors whitelist PEA : {bad}")
        return self

    @property
    def whitelist(self) -> frozenset[str]:
        """Instruments autorisés : uniquement ceux marqués éligibles PEA."""
        return frozenset(i.symbol for i in self.instruments if i.pea_eligible)

    def instrument(self, symbol: str) -> Instrument | None:
        return next((i for i in self.instruments if i.symbol == symbol), None)

    def with_updates(self, **updates: Any) -> AppConfig:
        """Copie validée avec des sections remplacées (dicts fusionnés en profondeur)."""
        data = self.model_dump(mode="json")
        _deep_merge(data, updates)
        return AppConfig.model_validate(data)


def _deep_merge(base: dict[str, Any], upd: dict[str, Any]) -> None:
    for k, v in upd.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v


def _load_raw(path: Path, depth: int = 0) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        raw: dict[str, Any] = yaml.safe_load(fh) or {}
    base = raw.pop("extends", None)
    if base is None:
        return raw
    if depth > 5:
        raise ValueError("chaîne « extends » trop longue")
    merged = _load_raw(path.parent / base, depth + 1)
    _deep_merge(merged, raw)
    # les paramètres de stratégie et la grille sont propres à chaque stratégie : remplacés, pas fusionnés
    for section, key in (("strategy", "params"), ("walkforward", "grid")):
        if key in raw.get(section, {}):
            merged[section][key] = raw[section][key]
    return merged


def load_config(path: str | Path = "config/default.yaml") -> AppConfig:
    """Charge une config YAML ; ``extends: autre.yaml`` hérite d'une config (fusion profonde)."""
    return AppConfig.model_validate(_load_raw(Path(path)))
