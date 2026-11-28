from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from peabot.calendar import PARIS, SessionWindow, TradingCalendar
from peabot.config import AppConfig
from peabot.models import MarketSnapshot, Order, OrderType, Side

DAY = date(2026, 11, 25)


def window(cfg: AppConfig, day: date = DAY) -> SessionWindow:
    w = TradingCalendar(cfg.calendar, cfg.window).window(day)
    assert w is not None
    return w


def at(h: int, m: int, day: date = DAY) -> datetime:
    return datetime(day.year, day.month, day.day, h, m, tzinfo=PARIS)


def snap(
    symbol: str = "PSP5.PA",
    price: str = "58.00",
    ts: datetime | None = None,
    high: str | None = None,
    low: str | None = None,
    open_: str | None = None,
    bid: str | None = None,
    ask: str | None = None,
    prev_close: str | None = None,
    data_ts: datetime | None = None,
) -> MarketSnapshot:
    t = ts or at(16, 0)
    p = Decimal(price)
    return MarketSnapshot(
        symbol=symbol,
        ts=t,
        reference=p,
        high=Decimal(high) if high else p,
        low=Decimal(low) if low else p,
        open=Decimal(open_) if open_ else p,
        data_ts=data_ts or t,
        bid=Decimal(bid) if bid else None,
        ask=Decimal(ask) if ask else None,
        prev_close=Decimal(prev_close) if prev_close else None,
    )


_n = 0


def order(
    side: Side = Side.BUY,
    qty: int = 10,
    symbol: str = "PSP5.PA",
    otype: OrderType = OrderType.MARKET,
    stop: str | None = None,
    limit: str | None = None,
    ts: datetime | None = None,
) -> Order:
    global _n
    _n += 1
    return Order(
        f"T{_n}",
        symbol,
        side,
        qty,
        otype,
        Decimal(limit) if limit else None,
        Decimal(stop) if stop else None,
        "test",
        ts or at(16, 0),
    )


def minutes(t: datetime, n: int) -> datetime:
    return t + timedelta(minutes=n)
