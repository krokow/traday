from __future__ import annotations

from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from peabot.calendar import PARIS, TradingCalendar
from peabot.config import AppConfig, Mode
from peabot.data.provider import DataError
from peabot.execution.manual import Confirmation, ManualBroker, append_confirmation
from peabot.execution.paper import PaperBroker
from peabot.live.clock import SimClock
from peabot.live.factory import build_runner
from peabot.live.replay import ReplayProvider
from peabot.live.runner import LiveRunner
from peabot.live.scheduler import run_scheduler
from peabot.models import Side
from tests.test_backtest import DAY, breakout_day, setbar


def at(h: int, m: int) -> datetime:
    return datetime.combine(DAY, time(h, m), tzinfo=PARIS)


class Crash(Exception):
    pass


class HookProvider(ReplayProvider):
    """Rejeu avec crochet appelé à chaque requête (simule l'utilisateur, un crash...)."""

    def __init__(self, bars: dict[str, pd.DataFrame], clock: SimClock, hook=None, **kw) -> None:  # type: ignore[no-untyped-def]
        super().__init__(bars, clock, **kw)
        self.hook = hook

    def fetch_bars(self, symbol, start, end, interval="1m"):  # type: ignore[no-untyped-def]
        if self.hook:
            self.hook(self.clock.now())
        return super().fetch_bars(symbol, start, end, interval)


def make(
    cfg: AppConfig,
    tmp: Path,
    mode: Mode = Mode.PAPER,
    df: pd.DataFrame | None = None,
    hook=None,  # type: ignore[no-untyped-def]
    outages: list[tuple[datetime, datetime]] | None = None,
    clock: SimClock | None = None,
) -> tuple[LiveRunner, SimClock]:
    clock = clock or SimClock(at(15, 10))
    prov = HookProvider(
        {"PSP5.PA": breakout_day() if df is None else df}, clock, hook, outages=outages
    )
    r = build_runner(
        cfg,
        mode,
        prov,
        clock,
        tmp / "state",
        tmp / "reports",
        expected_delay_seconds=0.0,
        poll_seconds=60.0,
        kill_file=tmp / "KILL",
    )
    return r, clock


def kinds(r: LiveRunner) -> list[str]:
    return [e.kind for e in r.journal.events]


def test_paper_session_end_to_end(cfg: AppConfig, tmp_path: Path) -> None:
    r, clock = make(cfg, tmp_path)
    res = r.run_day(DAY)
    assert res is not None and len(res.trades) == 1
    k = kinds(r)
    assert k[0] == "session_start" and k[-1] == "session_end"
    assert {"signal", "risk_decision", "order", "position_opened", "position_closed"} <= set(k)
    fills = r.journal.fills
    assert fills[0].side is Side.BUY and fills[-1].side is Side.SELL
    assert fills[-1].ts <= at(17, 25)
    assert r.session.positions_qty() == {}
    assert clock.now() <= at(17, 26)  # arrêt dès la sortie forcée effectuée
    assert (tmp_path / "reports" / f"paper-{DAY}.md").exists()
    assert (tmp_path / "state" / "paper_state.json").exists()


def test_dry_run_executes_nothing(cfg: AppConfig, tmp_path: Path) -> None:
    r, _ = make(cfg, tmp_path, Mode.DRY_RUN)
    res = r.run_day(DAY)
    assert res is not None and res.trades == []
    assert "dry_run_order" in kinds(r) and r.journal.fills == []


def test_data_outage_no_stale_entry_and_recovery(cfg: AppConfig, tmp_path: Path) -> None:
    # coupure de 15:40 à 16:30 : la cassure de 15:50 arrive en retard -> pas d'entrée sur données périmées
    r, _ = make(cfg, tmp_path, outages=[(at(15, 40), at(16, 30))])
    res = r.run_day(DAY)
    k = kinds(r)
    assert "data_error" in k and "data_outage" in k and "data_recovered" in k
    rej = [e for e in r.journal.events if e.kind in ("risk_rejected", "risk_decision")]
    assert any("périmées" in str(e.payload) for e in rej)
    # l'entrée éventuelle n'a lieu que sur données fraîches, après le retour des données
    assert res is not None
    assert all(f.ts >= at(16, 30) for f in r.journal.fills if f.side is Side.BUY)


def test_outage_over_deadline_still_forces_exit(cfg: AppConfig, tmp_path: Path) -> None:
    r, _ = make(cfg, tmp_path, outages=[(at(16, 30), at(17, 40))])
    res = r.run_day(DAY)
    assert res is not None and len(res.trades) == 1
    exit_fill = r.journal.fills[-1]
    assert exit_fill.side is Side.SELL and exit_fill.ts == at(17, 25)
    assert "sortie forcée" in exit_fill.reason


def test_kill_switch_flattens_and_blocks(cfg: AppConfig, tmp_path: Path) -> None:
    def hook(now: datetime) -> None:
        if now >= at(16, 10):
            (tmp_path / "KILL").touch()

    r, _ = make(cfg, tmp_path, hook=hook)
    res = r.run_day(DAY)
    assert res is not None and res.halted and res.halt_reason == "kill switch"
    sell = r.journal.fills[-1]
    assert sell.side is Side.SELL and sell.reason == "kill switch" and sell.ts < at(16, 12)


def test_restart_resumes_cleanly(cfg: AppConfig, tmp_path: Path) -> None:
    def crash(now: datetime) -> None:
        if now >= at(16, 30):
            raise Crash

    r1, clock = make(cfg, tmp_path, hook=crash)
    with pytest.raises(Crash):
        r1.run_day(DAY)
    assert r1.session.positions_qty() == {"PSP5.PA": r1.journal.fills[0].quantity}
    r2, _ = make(cfg, tmp_path, clock=clock)  # même répertoire d'état, horloge qui continue
    res = r2.run_day(DAY)
    assert res is not None
    assert "resumed" in kinds(r2)
    assert not any(e.kind == "signal" for e in r2.journal.events)  # pas de seconde entrée
    assert len(res.trades) == 1 and res.trades[0].exit_reason.startswith("sortie forcée")
    assert isinstance(r2.session.broker, PaperBroker) and r2.session.broker.get_positions() == {}


def test_manual_mode_waits_for_confirmation(cfg: AppConfig, tmp_path: Path) -> None:
    state = tmp_path / "state"
    msgs: list[str] = []

    def user(now: datetime) -> None:  # l'utilisateur confirme 2 minutes après chaque ordre
        b = runner.session.broker
        assert isinstance(b, ManualBroker)
        b.notify = msgs.append
        for oid, p in list(b.pending.items()):
            created = datetime.fromisoformat(p["created_at"])
            if now >= created + timedelta(minutes=2):
                price = Decimal(p["limit_price"]) if p["limit_price"] else Decimal("58.3")
                append_confirmation(
                    state, Confirmation(oid, True, p["quantity"], price, Decimal("1.99"))
                )

    runner, _ = make(cfg, tmp_path, Mode.MANUAL, hook=user)
    res = runner.run_day(DAY)
    assert res is not None and len(res.trades) == 1
    assert any("ACHAT" in m for m in msgs) and any("VENTE" in m for m in msgs)
    buy, sell = runner.journal.fills
    assert buy.ts >= at(15, 53)  # exécution prise en compte seulement après confirmation
    assert sell.side is Side.SELL
    assert runner.session.positions_qty() == {}


def test_closed_day_returns_none(cfg: AppConfig, tmp_path: Path) -> None:
    r, _ = make(cfg, tmp_path)
    assert r.run_day(datetime(2026, 11, 26).date()) is None  # Thanksgiving


def test_scheduler_runs_consecutive_sessions(cfg: AppConfig) -> None:
    cal = TradingCalendar(cfg.calendar, cfg.window)
    clock = SimClock(datetime(2026, 11, 20, 18, 0, tzinfo=PARIS))
    started: list[datetime] = []
    recorded: list[datetime] = []

    def session() -> None:
        started.append(clock.now())
        clock.sleep(2.5 * 3600)

    n = run_scheduler(cal, clock, session, lambda: recorded.append(clock.now()), max_sessions=3)
    assert n == 3
    days = [s.date() for s in started]
    assert days == [
        datetime(2026, 11, 23).date(),
        datetime(2026, 11, 24).date(),
        datetime(2026, 11, 25).date(),
    ]
    assert all(s.time() == time(15, 13) for s in started)
    assert all(rr.time() >= time(17, 45) for rr in recorded)


def test_replay_provider_never_serves_future(cfg: AppConfig) -> None:
    clock = SimClock(at(16, 0))
    p = ReplayProvider({"PSP5.PA": breakout_day()}, clock)
    df = p.fetch_bars("PSP5.PA", at(15, 0), at(18, 0))
    assert df.index.max() == pd.Timestamp(at(15, 59))
    clock.t = at(16, 30)
    with pytest.raises(DataError):
        ReplayProvider({}, clock, outages=[(at(16, 0), at(17, 0))]).fetch_bars(
            "X", at(15, 0), at(18, 0)
        )
    _ = setbar


def test_manual_unconfirmed_order_is_cancelled(cfg: AppConfig, tmp_path: Path) -> None:
    msgs: list[str] = []

    def capture(now: datetime) -> None:
        b = runner.session.broker
        assert isinstance(b, ManualBroker)
        b.notify = msgs.append

    runner, _ = make(cfg, tmp_path, Mode.MANUAL, hook=capture)
    res = runner.run_day(DAY)
    assert res is not None and res.trades == [] and runner.journal.fills == []
    assert any("ACHAT" in m for m in msgs) and any("ANNULEZ" in m for m in msgs)
    b = runner.session.broker
    assert isinstance(b, ManualBroker) and not b.has_pending()
