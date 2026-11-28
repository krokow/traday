"""Journal des décisions, exécutions et trades + rapport quotidien.

En mémoire par défaut (backtest) ; persistant en SQLite si un chemin est fourni (live / paper).
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from peabot.calendar import PARIS
from peabot.models import Fill, Trade

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    ts TEXT NOT NULL, day TEXT NOT NULL, kind TEXT NOT NULL, symbol TEXT, payload TEXT
);
CREATE TABLE IF NOT EXISTS fills (
    ts TEXT, day TEXT, order_id TEXT, symbol TEXT, side TEXT, quantity INTEGER, price TEXT,
    fees TEXT, spread_cost TEXT, slippage_cost TEXT, reason TEXT
);
CREATE TABLE IF NOT EXISTS trades (
    day TEXT, symbol TEXT, quantity INTEGER, entry_ts TEXT, entry_price TEXT, exit_ts TEXT,
    exit_price TEXT, fees TEXT, spread_cost TEXT, slippage_cost TEXT, pnl_net TEXT, exit_reason TEXT
);
"""


@dataclass(frozen=True)
class Event:
    ts: datetime
    kind: str
    symbol: str
    payload: dict[str, Any]


def _day(ts: datetime) -> str:
    return ts.astimezone(PARIS).date().isoformat()


class Journal:
    def __init__(self, db_path: str | Path | None = None, keep_events: bool = True) -> None:
        self.events: list[Event] = []
        self.fills: list[Fill] = []
        self.trades: list[Trade] = []
        self.keep_events = keep_events
        self._conn: sqlite3.Connection | None = None
        if db_path is not None:
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(db_path))
            self._conn.executescript(SCHEMA)

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()

    def event(self, ts: datetime, kind: str, symbol: str = "", **payload: Any) -> None:
        if self.keep_events:
            self.events.append(Event(ts, kind, symbol, payload))
        if self._conn is not None:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO events VALUES (?,?,?,?,?)",
                    (ts.isoformat(), _day(ts), kind, symbol, json.dumps(payload, default=str)),
                )

    def fill(self, f: Fill) -> None:
        self.fills.append(f)
        if self._conn is not None:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO fills VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        f.ts.isoformat(),
                        _day(f.ts),
                        f.order_id,
                        f.symbol,
                        f.side.value,
                        f.quantity,
                        str(f.price),
                        str(f.fees),
                        str(f.spread_cost),
                        str(f.slippage_cost),
                        f.reason,
                    ),
                )

    def trade(self, t: Trade) -> None:
        self.trades.append(t)
        if self._conn is not None:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        _day(t.exit_ts),
                        t.symbol,
                        t.quantity,
                        t.entry_ts.isoformat(),
                        str(t.entry_price),
                        t.exit_ts.isoformat(),
                        str(t.exit_price),
                        str(t.fees),
                        str(t.spread_cost),
                        str(t.slippage_cost),
                        str(t.pnl_net),
                        t.exit_reason,
                    ),
                )

    # --- lecture (rapport) -----------------------------------------------------------
    def load_day(self, day: date) -> tuple[list[tuple[Any, ...]], list[tuple[Any, ...]]]:
        if self._conn is None:
            raise RuntimeError("journal non persistant")
        d = day.isoformat()
        ev = list(
            self._conn.execute(
                "SELECT ts, kind, symbol, payload FROM events WHERE day=? ORDER BY rowid", (d,)
            )
        )
        tr = list(self._conn.execute("SELECT * FROM trades WHERE day=? ORDER BY rowid", (d,)))
        return ev, tr


def daily_report(journal: Journal, day: date) -> str:
    """Rapport Markdown d'une journée à partir du journal persistant."""
    events, trades = journal.load_day(day)
    lines = [f"# Rapport peabot — {day.isoformat()}", ""]
    pnl = sum((Decimal(t[10]) for t in trades), Decimal("0"))
    fees = sum((Decimal(t[7]) for t in trades), Decimal("0"))
    lines += [
        f"* Trades : {len(trades)}",
        f"* P&L net (frais inclus) : {pnl} €",
        f"* Frais de courtage : {fees} €",
        f"* Événements journalisés : {len(events)}",
        "",
        "## Trades",
        "",
    ]
    if trades:
        lines.append("| Symbole | Qté | Entrée | Prix | Sortie | Prix | Frais | P&L net | Motif |")
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for t in trades:
            lines.append(
                f"| {t[1]} | {t[2]} | {t[3][11:16]} | {t[4]} | {t[5][11:16]} | {t[6]} | {t[7]} "
                f"| {t[10]} | {t[11]} |"
            )
    else:
        lines.append("Aucun trade.")
    lines += ["", "## Décisions", ""]
    for ts, kind, sym, payload in events:
        if kind in {"bar", "heartbeat"}:
            continue
        p = json.loads(payload) if payload else {}
        detail = "; ".join(f"{k}={v}" for k, v in p.items())
        lines.append(f"* `{str(ts)[11:19]}` **{kind}** {sym} {detail}")
    return "\n".join(lines) + "\n"
