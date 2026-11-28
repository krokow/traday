"""Boucle de trading d'une séance (dry-run, paper ou manuel), sur données « live » ou rejouées.

* attend le début d'activité, interroge la source toutes les ``poll_seconds`` ;
* ne transmet au cœur que les barres terminées, dans l'ordre, une seule fois ;
* coupure de données : erreurs journalisées, entrées bloquées par le contrôle de fraîcheur,
  rattrapage des barres manquées au retour (sans entrée sur données périmées) ;
* sortie forcée à l'heure limite même sans données (au dernier prix connu) ;
* reprise propre : l'état de séance est sauvegardé à chaque tour et rechargé au redémarrage.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from peabot.calendar import PARIS, SessionWindow, TradingCalendar
from peabot.core.session import DayResult, OpenTrade, TradingSession
from peabot.data.provider import DataError, DataProvider, df_to_bars
from peabot.journal import Journal, daily_report
from peabot.live.clock import Clock
from peabot.models import Bar

log = logging.getLogger(__name__)


@dataclass
class RunnerSettings:
    symbols: list[str]
    interval: timedelta
    poll_seconds: float
    expected_delay_seconds: float
    max_consecutive_errors: int
    state_file: Path | None = None
    reports_dir: Path | None = None
    label: str = "paper"


class LiveRunner:
    def __init__(
        self,
        session: TradingSession,
        provider: DataProvider,
        calendar: TradingCalendar,
        clock: Clock,
        journal: Journal,
        settings: RunnerSettings,
    ) -> None:
        self.session = session
        self.provider = provider
        self.calendar = calendar
        self.clock = clock
        self.journal = journal
        self.s = settings
        self.last_ts: dict[str, datetime] = {}
        self.errors = 0
        self.outage_logged = False

    # --- état persistant ------------------------------------------------------------
    def _save_state(self, w: SessionWindow) -> None:
        if self.s.state_file is None:
            return
        d = self.session.day
        assert d is not None
        st: dict[str, Any] = {
            "day": w.day.isoformat(),
            "start_equity": str(d.start_equity),
            "entries": d.entries,
            "halted": d.halted,
            "halt_reason": d.halt_reason,
            "realized_pnl": str(d.realized_pnl),
            "forced_exit_done": self.session.forced_exit_done,
            "last_ts": {k: v.isoformat() for k, v in self.last_ts.items()},
            "open_trades": {
                k: {
                    "quantity": t.quantity,
                    "entry_ts": t.entry_ts.isoformat(),
                    "entry_price": str(t.entry_price),
                    "cost_total": str(t.cost_total),
                    "fees": str(t.fees),
                    "spread": str(t.spread),
                    "slippage": str(t.slippage),
                    "stop": str(t.stop) if t.stop is not None else None,
                    "target": str(t.target) if t.target is not None else None,
                    "entry_bar_ts": t.entry_bar_ts.isoformat(),
                }
                for k, t in self.session.open_trades.items()
            },
        }
        self.s.state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.s.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=2), encoding="utf-8")
        tmp.replace(self.s.state_file)

    def _restore_state(self, w: SessionWindow) -> bool:
        f = self.s.state_file
        if f is None or not f.exists():
            return False
        st = json.loads(f.read_text(encoding="utf-8"))
        if st.get("day") != w.day.isoformat():
            return False
        d = self.session.day
        assert d is not None
        d.start_equity = Decimal(st["start_equity"])
        d.entries = int(st["entries"])
        d.halted = bool(st["halted"])
        d.halt_reason = st["halt_reason"]
        d.realized_pnl = Decimal(st["realized_pnl"])
        self.session.forced_exit_done = bool(st["forced_exit_done"])
        self.last_ts = {k: datetime.fromisoformat(v) for k, v in st["last_ts"].items()}

        def dec(x: str | None) -> Decimal | None:
            return Decimal(x) if x is not None else None

        self.session.open_trades = {
            k: OpenTrade(
                k,
                int(t["quantity"]),
                datetime.fromisoformat(t["entry_ts"]),
                Decimal(t["entry_price"]),
                Decimal(t["cost_total"]),
                Decimal(t["fees"]),
                Decimal(t["spread"]),
                Decimal(t["slippage"]),
                dec(t["stop"]),
                dec(t["target"]),
                datetime.fromisoformat(t["entry_bar_ts"]),
            )
            for k, t in st["open_trades"].items()
        }
        self.journal.event(self.clock.now(), "resumed", entries=d.entries, halted=d.halted)
        log.info("reprise de séance", extra={"day": w.day.isoformat(), "entries": d.entries})
        return True

    # --- boucle ---------------------------------------------------------------------
    def _complete_bars(self, sym: str, df: pd.DataFrame, now: datetime) -> list[Bar]:
        if df.empty:
            return []
        data_now = now - timedelta(seconds=self.s.expected_delay_seconds)
        bars = df_to_bars(sym, df)
        last = self.last_ts.get(sym)
        out: list[Bar] = []
        for i, b in enumerate(bars):
            if last is not None and b.ts <= last:
                continue
            complete = (i < len(bars) - 1) or (b.ts + self.s.interval <= data_now)
            if complete:
                out.append(b)
        return out

    def _poll(self, w: SessionWindow, now: datetime) -> None:
        for sym in self.s.symbols:
            start = self.last_ts.get(sym, w.activity_start - timedelta(minutes=1))
            try:
                df = self.provider.fetch_bars(sym, start, now, "1m")
            except DataError as exc:
                self.errors += 1
                self.journal.event(now, "data_error", sym, error=str(exc), consecutive=self.errors)
                if self.errors >= self.s.max_consecutive_errors and not self.outage_logged:
                    self.outage_logged = True
                    self.journal.event(
                        now,
                        "data_outage",
                        sym,
                        message="coupure prolongée : entrées bloquées (données périmées)",
                    )
                    log.error("coupure de données prolongée", extra={"symbol": sym})
                continue
            if self.errors:
                self.journal.event(now, "data_recovered", sym, after_errors=self.errors)
            self.errors = 0
            self.outage_logged = False
            for b in self._complete_bars(sym, df, now):
                self.session.on_bar_open(b, now)
                self.session.on_bar_close(b, now)
                self.last_ts[sym] = b.ts

    def _warmup(self, w: SessionWindow, now: datetime) -> None:
        """Après reprise : reconstruit l'état de la stratégie sans rien exécuter."""
        for sym in self.s.symbols:
            last = self.last_ts.get(sym)
            if last is None:
                continue
            try:
                df = self.provider.fetch_bars(sym, w.activity_start, last + self.s.interval, "1m")
            except DataError:
                continue
            for b in df_to_bars(sym, df):
                self.session.warmup(b)

    def run_day(self, day: date | None = None) -> DayResult | None:
        now = self.clock.now()
        day = day or now.astimezone(PARIS).date()
        st = self.calendar.status(day)
        if not st.tradable or st.window is None:
            log.info("pas de séance", extra={"day": day.isoformat(), "reason": st.reason})
            return None
        w = st.window
        if now >= w.exchange_close:
            log.info("séance déjà terminée", extra={"day": day.isoformat()})
            return None
        while self.clock.now() < w.activity_start:
            wait = (w.activity_start - self.clock.now()).total_seconds()
            self.clock.sleep(min(wait, 300.0))
        self.session.start_day(w)
        if self._restore_state(w):
            self._warmup(w, self.clock.now())
        log.info("séance démarrée", extra={"day": day.isoformat(), "mode": self.s.label})
        while True:
            now = self.clock.now()
            self._poll(w, now)
            self.session.on_clock(now)
            self._save_state(w)
            flat = not self.session.positions_qty()
            if now >= w.exchange_close or (now >= w.force_exit and flat):
                break
            self.clock.sleep(self.s.poll_seconds)
        res = self.session.end_day(self.clock.now())
        self._save_state(w)
        self._write_report(day)
        log.info(
            "séance terminée",
            extra={
                "day": day.isoformat(),
                "pnl": str(res.end_equity - res.start_equity),
                "trades": len(res.trades),
            },
        )
        return res

    def _write_report(self, day: date) -> None:
        if self.s.reports_dir is None:
            return
        try:
            txt = daily_report(self.journal, day)
        except RuntimeError:
            return
        self.s.reports_dir.mkdir(parents=True, exist_ok=True)
        (self.s.reports_dir / f"{self.s.label}-{day.isoformat()}.md").write_text(
            txt, encoding="utf-8"
        )
