from __future__ import annotations

from datetime import date, datetime, time

import pytest

from peabot.calendar import PARIS, TradingCalendar, us_open_paris
from peabot.config import AppConfig


def cal(cfg: AppConfig) -> TradingCalendar:
    return TradingCalendar(cfg.calendar, cfg.window)


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 1, 15), time(15, 30)),  # hiver des deux côtés
        (date(2026, 7, 15), time(15, 30)),  # été des deux côtés
        # USA en heure d'été le 8 mars 2026, Europe le 29 mars 2026 -> 14h30 à Paris
        (date(2026, 3, 9), time(14, 30)),
        (date(2026, 3, 27), time(14, 30)),
        (date(2026, 3, 30), time(15, 30)),
        # Europe repasse à l'heure d'hiver le 25 oct. 2026, USA le 1er nov. 2026 -> 14h30
        (date(2026, 10, 26), time(14, 30)),
        (date(2026, 10, 30), time(14, 30)),
        (date(2026, 11, 2), time(15, 30)),
        # 2025 : USA 9 mars / Europe 30 mars ; Europe 26 oct / USA 2 nov
        (date(2025, 3, 10), time(14, 30)),
        (date(2025, 10, 27), time(14, 30)),
    ],
)
def test_us_open_derived_from_new_york(day: date, expected: time) -> None:
    t = us_open_paris(day)
    assert t.tzinfo is not None
    assert t.astimezone(PARIS).time() == expected


def test_default_window_normal_day(cfg: AppConfig) -> None:
    w = cal(cfg).window(date(2026, 11, 25))
    assert w is not None
    assert w.activity_start.time() == time(15, 15)
    assert w.trading_start.time() == time(15, 30)
    assert w.entry_cutoff.time() == time(17, 20)
    assert w.force_exit.time() == time(17, 25)
    assert w.exchange_close.astimezone(PARIS).time() == time(17, 30)
    assert w.force_exit < w.exchange_close


def test_window_shift_week(cfg: AppConfig) -> None:
    w = cal(cfg).window(date(2026, 10, 27))
    assert w is not None
    assert w.activity_start.time() == time(14, 15)
    assert w.trading_start.time() == time(14, 30)
    assert w.force_exit.time() == time(17, 25)


@pytest.mark.parametrize(
    ("day", "reason_part"),
    [
        (date(2026, 11, 28), "XPAR"),  # samedi
        (date(2026, 11, 26), "XNYS"),  # Thanksgiving : Paris ouvert, NYSE fermé
        (date(2026, 5, 1), "XPAR"),  # 1er mai : Euronext fermé
        (date(2026, 11, 27), "demi"),  # Black Friday : NYSE ferme à 13h
        (date(2026, 12, 24), "demi"),
        (date(2026, 12, 25), "XPAR"),
    ],
)
def test_closed_and_half_days(cfg: AppConfig, day: date, reason_part: str) -> None:
    st = cal(cfg).status(day)
    assert not st.tradable
    assert reason_part in st.reason


def test_half_day_allowed_when_confirmed(cfg: AppConfig) -> None:
    c2 = cfg.with_updates(calendar={"allow_half_days": True})
    # Black Friday : Paris ferme normalement, NYSE tôt -> fenêtre ouverte si confirmé
    st = TradingCalendar(c2.calendar, c2.window).status(date(2026, 11, 27))
    assert st.tradable and st.window is not None and st.window.half_day
    # 31 décembre : Euronext ferme à 14h05 -> ouverture US après la clôture -> pas de trading
    st2 = TradingCalendar(c2.calendar, c2.window).status(date(2026, 12, 31))
    assert not st2.tradable


def test_trading_days_and_next_window(cfg: AppConfig) -> None:
    c = cal(cfg)
    days = c.trading_days(date(2026, 11, 23), date(2026, 11, 29))
    assert days == [date(2026, 11, 23), date(2026, 11, 24), date(2026, 11, 25)]
    now = datetime(2026, 11, 25, 17, 26, tzinfo=PARIS)
    nw = c.next_window(now)
    assert nw is not None and nw.day == date(2026, 11, 30)


def test_can_enter(cfg: AppConfig) -> None:
    w = cal(cfg).window(date(2026, 11, 25))
    assert w is not None
    assert not w.can_enter(datetime(2026, 11, 25, 15, 29, tzinfo=PARIS))
    assert w.can_enter(datetime(2026, 11, 25, 15, 30, tzinfo=PARIS))
    assert not w.can_enter(datetime(2026, 11, 25, 17, 20, tzinfo=PARIS))
