from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from peabot.config import AppConfig
from peabot.execution.costs import CostModel
from peabot.models import MarketSnapshot, OrderType, Position, Side
from peabot.risk.engine import DayRiskState, RiskContext, RiskEngine
from tests.helpers import DAY, at, minutes, order, snap, window


def engine(cfg: AppConfig, tmp_path: Path, **risk: object) -> RiskEngine:
    c = cfg.with_updates(risk=risk) if risk else cfg
    costs = CostModel(c.fees, c.instruments)
    return RiskEngine(c.risk, c.whitelist, costs, 0.0, kill_file=tmp_path / "KILL")


def ctx(
    cfg: AppConfig,
    now_h: int = 16,
    now_m: int = 0,
    cash: str = "10000",
    positions: dict[str, Position] | None = None,
    s: MarketSnapshot | None = None,
    day: DayRiskState | None = None,
    kill: bool = False,
) -> RiskContext:
    now = at(now_h, now_m)
    return RiskContext(
        now=now,
        window=window(cfg),
        cash=Decimal(cash),
        equity=Decimal("10000"),
        positions=positions or {},
        snapshot=s if s is not None else snap(ts=now, price="58.00"),
        day=day or DayRiskState(DAY, Decimal("10000")),
        kill_active=kill,
    )


GOOD_STOP = Decimal("57.80")


def test_valid_entry_approved(cfg: AppConfig, tmp_path: Path) -> None:
    d = engine(cfg, tmp_path).check(order(Side.BUY, 20), ctx(cfg), GOOD_STOP)
    assert d.approved, d.reasons


@pytest.mark.parametrize(("h", "m"), [(15, 15), (15, 29), (17, 20), (17, 26), (10, 0)])
def test_entry_outside_window_rejected(cfg: AppConfig, tmp_path: Path, h: int, m: int) -> None:
    c = ctx(cfg, h, m)
    d = engine(cfg, tmp_path).check(order(Side.BUY, 20), c, GOOD_STOP)
    assert not d.approved and any("fenêtre" in r for r in d.reasons)


def test_short_rejected_by_risk(cfg: AppConfig, tmp_path: Path) -> None:
    d = engine(cfg, tmp_path).check(order(Side.SELL, 1), ctx(cfg))
    assert not d.approved and "découvert" in d.reasons[0]


def test_non_whitelisted_rejected(cfg: AppConfig, tmp_path: Path) -> None:
    c = ctx(cfg, s=snap(symbol="AAPL"))
    d = engine(cfg, tmp_path).check(order(Side.BUY, 1, symbol="AAPL"), c, GOOD_STOP)
    assert not d.approved and "whitelist" in d.reasons[0]


def test_insufficient_cash(cfg: AppConfig, tmp_path: Path) -> None:
    d = engine(cfg, tmp_path).check(order(Side.BUY, 20), ctx(cfg, cash="1000"), GOOD_STOP)
    assert not d.approved and any("cash insuffisant" in r for r in d.reasons)


def test_position_size_cap(cfg: AppConfig, tmp_path: Path) -> None:
    e = engine(cfg, tmp_path, max_risk_per_trade_pct=0.1)
    d = e.check(order(Side.BUY, 100), ctx(cfg), Decimal("57.9"))  # 5 800 € > 50 %
    assert not d.approved and any("taille de position" in r for r in d.reasons)


def test_risk_per_trade_cap(cfg: AppConfig, tmp_path: Path) -> None:
    d = engine(cfg, tmp_path).check(order(Side.BUY, 80), ctx(cfg), Decimal("57.00"))
    assert not d.approved and any("risque" in r for r in d.reasons)


def test_stop_required_and_below_price(cfg: AppConfig, tmp_path: Path) -> None:
    e = engine(cfg, tmp_path)
    assert any("stop obligatoire" in r for r in e.check(order(Side.BUY, 5), ctx(cfg)).reasons)
    d = e.check(order(Side.BUY, 5), ctx(cfg), Decimal("59"))
    assert any("au-dessus" in r for r in d.reasons)


def test_max_trades_per_day(cfg: AppConfig, tmp_path: Path) -> None:
    day = DayRiskState(DAY, Decimal("10000"), entries=1)
    d = engine(cfg, tmp_path).check(order(Side.BUY, 20), ctx(cfg, day=day), GOOD_STOP)
    assert not d.approved and any("max de trades" in r for r in d.reasons)


def test_one_position_at_a_time(cfg: AppConfig, tmp_path: Path) -> None:
    pos = {"PUST.PA": Position("PUST.PA", 3, Decimal("97"), Decimal("291"))}
    d = engine(cfg, tmp_path).check(order(Side.BUY, 20), ctx(cfg, positions=pos), GOOD_STOP)
    assert not d.approved and any("déjà ouverte" in r for r in d.reasons)


def test_spread_too_wide(cfg: AppConfig, tmp_path: Path) -> None:
    s = snap(price="58.00", bid="57.90", ask="58.10", ts=at(16, 0))  # ~34 bps
    d = engine(cfg, tmp_path).check(order(Side.BUY, 20), ctx(cfg, s=s), GOOD_STOP)
    assert not d.approved and any("spread" in r for r in d.reasons)


def test_stale_data(cfg: AppConfig, tmp_path: Path) -> None:
    s = snap(price="58", ts=at(16, 0), data_ts=minutes(at(16, 0), -10))
    d = engine(cfg, tmp_path).check(order(Side.BUY, 20), ctx(cfg, s=s), GOOD_STOP)
    assert not d.approved and any("périmées" in r for r in d.reasons)


def test_stale_threshold_accounts_for_expected_delay(cfg: AppConfig, tmp_path: Path) -> None:
    e = RiskEngine(
        cfg.risk,
        cfg.whitelist,
        CostModel(cfg.fees, cfg.instruments),
        900.0,
        kill_file=tmp_path / "KILL",
    )
    s = snap(price="58", ts=at(16, 0), data_ts=minutes(at(16, 0), -16))  # 16 min, retard 15 min
    assert e.check(order(Side.BUY, 20), ctx(cfg, s=s), GOOD_STOP).approved
    s2 = snap(price="58", ts=at(16, 0), data_ts=minutes(at(16, 0), -19))
    assert not e.check(order(Side.BUY, 20), ctx(cfg, s=s2), GOOD_STOP).approved


@pytest.mark.parametrize(
    "s",
    [
        snap(price="58", data_ts=minutes(at(16, 0), 5)),  # futur
        snap(price="58", high="57", low="56"),  # référence hors barre
        snap(price="58", prev_close="50"),  # saut de 16 %
    ],
)
def test_incoherent_data(cfg: AppConfig, tmp_path: Path, s: MarketSnapshot) -> None:
    assert not engine(cfg, tmp_path).check(order(Side.BUY, 20), ctx(cfg, s=s), GOOD_STOP).approved


def test_no_snapshot(cfg: AppConfig, tmp_path: Path) -> None:
    c = ctx(cfg)
    c2 = RiskContext(c.now, c.window, c.cash, c.equity, {}, None, c.day)
    assert not engine(cfg, tmp_path).check(order(Side.BUY, 20), c2, GOOD_STOP).approved


def test_kill_switch_file_blocks_entries_not_exits(cfg: AppConfig, tmp_path: Path) -> None:
    e = engine(cfg, tmp_path)
    (tmp_path / "KILL").touch()
    assert e.kill_active()
    d = e.check(order(Side.BUY, 20), ctx(cfg), GOOD_STOP)
    assert not d.approved and any("kill" in r for r in d.reasons)
    pos = {"PSP5.PA": Position("PSP5.PA", 20, Decimal("58"), Decimal("1160"))}
    assert e.check(order(Side.SELL, 20), ctx(cfg, positions=pos, now_h=17, now_m=28)).approved


def test_halted_day_blocks_entries(cfg: AppConfig, tmp_path: Path) -> None:
    e = engine(cfg, tmp_path)
    day = DayRiskState(DAY, Decimal("10000"))
    assert not e.update_daily_loss(day, Decimal("9950"))
    assert e.update_daily_loss(day, Decimal("9900"))  # -1 %
    d = e.check(order(Side.BUY, 20), ctx(cfg, day=day), GOOD_STOP)
    assert not d.approved and any("bloqué" in r for r in d.reasons)


def test_stop_order_not_allowed_for_entry(cfg: AppConfig, tmp_path: Path) -> None:
    o = order(Side.BUY, 5, otype=OrderType.STOP, stop="58.1")
    assert not engine(cfg, tmp_path).check(o, ctx(cfg), GOOD_STOP).approved


def test_size_entry_respects_all_limits(cfg: AppConfig, tmp_path: Path) -> None:
    e = engine(cfg, tmp_path)
    for stop in ["57.95", "57.80", "57.00", "55.00"]:
        for cash in ["300", "2000", "10000"]:
            q = e.size_entry(
                "PSP5.PA", Decimal("58"), Decimal(stop), Decimal(cash), Decimal("10000")
            )
            if q > 0:
                d = e.check(order(Side.BUY, q), ctx(cfg, cash=cash), Decimal(stop))
                assert d.approved, (stop, cash, q, d.reasons)
                d2 = e.check(order(Side.BUY, q + 1), ctx(cfg, cash=cash), Decimal(stop))
                assert not d2.approved, (stop, cash, q)  # q est bien le maximum
    assert (
        e.size_entry("PSP5.PA", Decimal("58"), Decimal("58.5"), Decimal("10000"), Decimal("10000"))
        == 0
    )
