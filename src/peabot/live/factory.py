"""Assemblage des composants pour une séance live (dry-run / paper / manuel) ou un rejeu."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from peabot.calendar import TradingCalendar
from peabot.config import AppConfig, Mode
from peabot.core.session import TradingSession
from peabot.data.provider import DataProvider, interval_to_timedelta
from peabot.execution.broker import Broker
from peabot.execution.costs import CostModel
from peabot.execution.manual import ManualBroker
from peabot.execution.paper import PaperBroker
from peabot.journal import Journal
from peabot.live.clock import Clock
from peabot.live.runner import LiveRunner, RunnerSettings
from peabot.risk.engine import RiskEngine
from peabot.strategy.registry import build_strategy


def build_runner(
    cfg: AppConfig,
    mode: Mode,
    provider: DataProvider,
    clock: Clock,
    state_dir: Path,
    reports_dir: Path | None,
    expected_delay_seconds: float | None = None,
    poll_seconds: float | None = None,
    kill_file: Path | None = None,
) -> LiveRunner:
    costs = CostModel(cfg.fees, cfg.instruments)
    initial = Decimal(str(cfg.risk.initial_capital))
    state_dir.mkdir(parents=True, exist_ok=True)
    broker: Broker | None
    if mode is Mode.PAPER:
        broker = PaperBroker.restore(cfg.whitelist, costs, initial, state_dir / "paper_state.json")
    elif mode is Mode.MANUAL:
        broker = ManualBroker(cfg.whitelist, costs, cfg.instruments, initial, state_dir)
    else:
        broker = None  # dry-run : aucune exécution, décisions journalisées seulement
    delay = (
        cfg.data.expected_delay_seconds
        if expected_delay_seconds is None
        else expected_delay_seconds
    )
    risk = RiskEngine(cfg.risk, cfg.whitelist, costs, delay, kill_file=kill_file)
    journal = Journal(state_dir / "journal.sqlite")
    step: timedelta = interval_to_timedelta(cfg.data.interval)
    session = TradingSession(cfg, build_strategy(cfg.strategy), broker, risk, costs, journal, step)
    settings = RunnerSettings(
        symbols=list(cfg.strategy.symbols),
        interval=step,
        poll_seconds=cfg.data.poll_seconds if poll_seconds is None else poll_seconds,
        expected_delay_seconds=delay,
        max_consecutive_errors=cfg.data.max_consecutive_errors,
        state_file=state_dir / f"session_{mode.value}.json",
        reports_dir=reports_dir,
        label=mode.value,
    )
    return LiveRunner(
        session, provider, TradingCalendar(cfg.calendar, cfg.window), clock, journal, settings
    )
