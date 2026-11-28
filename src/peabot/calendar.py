"""Calendrier de trading : jours ouvrés XPAR/XNYS et fenêtre de session en Europe/Paris.

L'heure d'ouverture US n'est jamais codée en heure de Paris : elle est construite en
``America/New_York`` puis convertie, ce qui gère automatiquement les semaines où l'Europe et
les États-Unis ne changent pas d'heure le même jour (ouverture à 14h30 au lieu de 15h30).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import pandas as pd
import pandas_market_calendars as mcal

from peabot.config import CalendarConfig, WindowConfig

PARIS = ZoneInfo("Europe/Paris")
NEW_YORK = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")


@dataclass(frozen=True)
class SessionWindow:
    """Fenêtre de trading d'une journée (datetimes conscients, Europe/Paris)."""

    day: date
    us_open: datetime
    activity_start: datetime
    trading_start: datetime
    entry_cutoff: datetime
    force_exit: datetime
    exchange_close: datetime
    half_day: bool = False

    def can_enter(self, t: datetime) -> bool:
        return self.trading_start <= t < self.entry_cutoff

    def in_activity(self, t: datetime) -> bool:
        return self.activity_start <= t < self.exchange_close


@dataclass(frozen=True)
class DayStatus:
    day: date
    tradable: bool
    reason: str = ""
    window: SessionWindow | None = None


@lru_cache(maxsize=64)
def _schedule(name: str, year: int) -> pd.DataFrame:
    cal = mcal.get_calendar(name)
    sched = cal.schedule(start_date=f"{year}-01-01", end_date=f"{year}-12-31")
    early = set(cal.early_closes(sched).index.date) if len(sched) else set()
    sched = sched.copy()
    sched["early_close"] = [d in early for d in sched.index.date]
    out: pd.DataFrame = sched
    return out


def us_open_paris(day: date, us_open_local: time = time(9, 30)) -> datetime:
    """Ouverture US du jour, construite en heure de New York puis convertie en Europe/Paris."""
    return datetime.combine(day, us_open_local, tzinfo=NEW_YORK).astimezone(PARIS)


class TradingCalendar:
    def __init__(self, cal_cfg: CalendarConfig, win_cfg: WindowConfig) -> None:
        self.cal_cfg = cal_cfg
        self.win_cfg = win_cfg

    def _row(self, name: str, day: date) -> pd.Series | None:
        sched = _schedule(name, day.year)
        ts = pd.Timestamp(day)
        if ts not in sched.index:
            return None
        row = sched.loc[ts]
        assert isinstance(row, pd.Series)
        return row

    def status(self, day: date) -> DayStatus:
        par = self._row(self.cal_cfg.exchange, day)
        if par is None:
            return DayStatus(day, False, f"{self.cal_cfg.exchange} fermé")
        nys = self._row(self.cal_cfg.us_exchange, day)
        if nys is None:
            return DayStatus(day, False, f"{self.cal_cfg.us_exchange} fermé")
        half = bool(par["early_close"]) or bool(nys["early_close"])
        if half and not self.cal_cfg.allow_half_days:
            return DayStatus(day, False, "demi-séance (non confirmée dans la config)")

        w = self.win_cfg
        us_open = us_open_paris(day, self.cal_cfg.us_open_local)
        exch_close = pd.Timestamp(par["market_close"]).to_pydatetime().astimezone(PARIS)
        latest_exit = exch_close - timedelta(minutes=w.exchange_close_buffer_minutes)
        force_exit = min(datetime.combine(day, w.force_exit, tzinfo=PARIS), latest_exit)
        entry_cutoff = min(datetime.combine(day, w.entry_cutoff, tzinfo=PARIS), force_exit)
        trading_start = us_open + timedelta(minutes=w.trading_start_offset_minutes)
        activity_start = us_open - timedelta(minutes=w.activity_start_offset_minutes)
        if trading_start >= entry_cutoff:
            return DayStatus(day, False, "ouverture US trop proche de la clôture Euronext")
        window = SessionWindow(
            day=day,
            us_open=us_open,
            activity_start=activity_start,
            trading_start=trading_start,
            entry_cutoff=entry_cutoff,
            force_exit=force_exit,
            exchange_close=exch_close,
            half_day=half,
        )
        return DayStatus(day, True, "", window)

    def window(self, day: date) -> SessionWindow | None:
        return self.status(day).window

    def trading_days(self, start: date, end: date) -> list[date]:
        days: list[date] = []
        d = start
        while d <= end:
            if self.status(d).tradable:
                days.append(d)
            d += timedelta(days=1)
        return days

    def next_window(self, now: datetime, horizon_days: int = 15) -> SessionWindow | None:
        """Prochaine fenêtre dont la sortie forcée n'est pas encore passée."""
        d = now.astimezone(PARIS).date()
        for _ in range(horizon_days):
            w = self.window(d)
            if w is not None and now < w.force_exit:
                return w
            d += timedelta(days=1)
        return None
