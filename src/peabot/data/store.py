"""Stockage SQLite des barres (sqlite3 de la bibliothèque standard)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd

from peabot.calendar import PARIS
from peabot.data.provider import COLUMNS, empty_bars

SCHEMA = """
CREATE TABLE IF NOT EXISTS bars (
    symbol   TEXT    NOT NULL,
    interval TEXT    NOT NULL,
    ts       INTEGER NOT NULL,  -- début de barre, epoch secondes UTC
    open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
    volume REAL NOT NULL,
    source   TEXT    NOT NULL,
    inserted_at TEXT NOT NULL,
    PRIMARY KEY (symbol, interval, ts)
);
CREATE TABLE IF NOT EXISTS recorder_runs (
    run_at   TEXT NOT NULL,
    symbol   TEXT NOT NULL,
    interval TEXT NOT NULL,
    status   TEXT NOT NULL,
    n_bars   INTEGER NOT NULL,
    attempts INTEGER NOT NULL,
    message  TEXT
);
"""


class BarStore:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        self._conn.close()

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._conn:
            yield self._conn

    def upsert(self, symbol: str, interval: str, df: pd.DataFrame, source: str) -> int:
        if df.empty:
            return 0
        now = datetime.now(UTC).isoformat()
        rows = [
            (symbol, interval, int(ts.timestamp()), *(float(v) for v in r), source, now)
            for ts, r in zip(df.index, df[COLUMNS].itertuples(index=False), strict=True)
        ]
        with self._tx() as c:
            c.executemany(
                "INSERT OR REPLACE INTO bars VALUES (?,?,?,?,?,?,?,?,?,?)",
                rows,
            )
        return len(rows)

    def load(
        self,
        symbol: str,
        interval: str = "1m",
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> pd.DataFrame:
        q = "SELECT ts, open, high, low, close, volume FROM bars WHERE symbol=? AND interval=?"
        args: list[object] = [symbol, interval]
        if start is not None:
            q += " AND ts >= ?"
            args.append(int(start.timestamp()))
        if end is not None:
            q += " AND ts < ?"
            args.append(int(end.timestamp()))
        q += " ORDER BY ts"
        rows = self._conn.execute(q, args).fetchall()
        if not rows:
            return empty_bars()
        df = pd.DataFrame(rows, columns=["ts", *COLUMNS])
        df["ts"] = pd.to_datetime(df["ts"], unit="s", utc=True)
        return df.set_index("ts").astype("float64")

    def days(self, symbol: str, interval: str = "1m") -> list[date]:
        rows = self._conn.execute(
            "SELECT ts FROM bars WHERE symbol=? AND interval=?", (symbol, interval)
        ).fetchall()
        return sorted({datetime.fromtimestamp(r[0], tz=UTC).astimezone(PARIS).date() for r in rows})

    def symbols(self) -> list[str]:
        return [r[0] for r in self._conn.execute("SELECT DISTINCT symbol FROM bars ORDER BY 1")]

    def count(self, symbol: str | None = None, interval: str | None = None) -> int:
        q, args = "SELECT COUNT(*) FROM bars WHERE 1=1", []
        if symbol:
            q += " AND symbol=?"
            args.append(symbol)
        if interval:
            q += " AND interval=?"
            args.append(interval)
        return int(self._conn.execute(q, args).fetchone()[0])

    def log_run(
        self, symbol: str, interval: str, status: str, n_bars: int, attempts: int, message: str
    ) -> None:
        with self._tx() as c:
            c.execute(
                "INSERT INTO recorder_runs VALUES (?,?,?,?,?,?,?)",
                (
                    datetime.now(UTC).isoformat(),
                    symbol,
                    interval,
                    status,
                    n_bars,
                    attempts,
                    message,
                ),
            )

    def runs(self, limit: int = 20) -> list[tuple[object, ...]]:
        return list(
            self._conn.execute("SELECT * FROM recorder_runs ORDER BY rowid DESC LIMIT ?", (limit,))
        )
