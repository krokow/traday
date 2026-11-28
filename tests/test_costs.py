from __future__ import annotations

from decimal import Decimal

import pytest

from peabot.config import AppConfig
from peabot.execution.costs import CostModel
from peabot.models import OrderType, Side


def model(cfg: AppConfig, **fees: object) -> CostModel:
    c = cfg.with_updates(fees=fees) if fees else cfg
    return CostModel(c.fees, c.instruments)


def test_order_of_99_eur_capped_by_pea_legal_limit(cfg: AppConfig) -> None:
    m = model(cfg, profile="decouverte")
    # minimum 1,99 € > 0,5 % × 99 € = 0,495 € -> plafond légal -> 0,49 €
    assert m.commission("PSP5.PA", Side.BUY, Decimal("99")) == Decimal("0.49")
    assert m.commission("PSP5.PA", Side.SELL, Decimal("99")) == Decimal("0.49")


@pytest.mark.parametrize(
    ("notional", "expected"),
    [("100", "0.50"), ("398", "1.99"), ("1000", "1.99"), ("5000", "5.00"), ("100000", "100.00")],
)
def test_min_then_pct_then_cap(cfg: AppConfig, notional: str, expected: str) -> None:
    m = model(
        cfg,
        profiles={
            "decouverte": {
                "buy": {"pct": 0.001, "min_fee": 1.99},
                "sell": {"pct": 0.001, "min_fee": 1.99},
            }
        },
    )
    assert m.commission("PSP5.PA", Side.BUY, Decimal(notional)) == Decimal(expected)


def test_cap_never_exceeded(cfg: AppConfig) -> None:
    m = model(cfg)
    for n in [1, 10, 99, 100, 397, 398, 399, 1234.56, 5000, 25000]:
        d = Decimal(str(n))
        for side in Side:
            assert m.commission("PSP5.PA", side, d) <= d * Decimal("0.005")


def test_boursomarkets_partner_buy_free_sell_paid(cfg: AppConfig) -> None:
    m = model(cfg, profile="boursomarkets")
    assert m.commission("PSP5.PA", Side.BUY, Decimal("5000")) == Decimal("0")
    assert m.commission("PSP5.PA", Side.SELL, Decimal("5000")) > 0
    # ESE.PA n'est pas marqué partenaire -> achat payant
    assert m.commission("ESE.PA", Side.BUY, Decimal("5000")) > 0


def test_boursomarkets_partner_min_amount(cfg: AppConfig) -> None:
    m = model(
        cfg,
        profile="boursomarkets",
        profiles={
            **cfg.fees.model_dump()["profiles"],
            "boursomarkets": {
                **cfg.fees.model_dump()["profiles"]["boursomarkets"],
                "partner_min_order_amount": 500.0,
            },
        },
    )
    assert m.commission("PSP5.PA", Side.BUY, Decimal("499")) > 0
    assert m.commission("PSP5.PA", Side.BUY, Decimal("500")) == 0


def test_zero_notional_no_fee(cfg: AppConfig) -> None:
    assert model(cfg).commission("PSP5.PA", Side.BUY, Decimal("0")) == 0


def test_spread_and_slippage_are_adverse(cfg: AppConfig) -> None:
    m = model(cfg, spread_bps=10.0, slippage_bps=2.0, use_measured_spread=False)
    ref = Decimal("100")
    buy = m.execution_price(Side.BUY, ref, 10)
    sell = m.execution_price(Side.SELL, ref, 10)
    assert buy.price == Decimal("100.0700")  # +5 bps demi-spread +2 bps slippage
    assert sell.price == Decimal("99.9300")
    assert buy.spread_cost == Decimal("0.50") and buy.slippage_cost == Decimal("0.20")
    lim = m.execution_price(Side.SELL, ref, 10, OrderType.LIMIT)
    assert lim.price == Decimal("99.9500") and lim.slippage_cost == 0


def test_measured_spread_used_when_available(cfg: AppConfig) -> None:
    m = model(cfg, spread_bps=10.0, slippage_bps=0.0, use_measured_spread=True)
    assert m.execution_price(Side.BUY, Decimal("100"), 1, measured_spread_bps=2.0).price == Decimal(
        "100.0100"
    )
    m2 = model(cfg, spread_bps=10.0, slippage_bps=0.0, use_measured_spread=False)
    assert m2.execution_price(
        Side.BUY, Decimal("100"), 1, measured_spread_bps=2.0
    ).price == Decimal("100.0500")


def test_fee_multiplier_and_round_trip(cfg: AppConfig) -> None:
    base = CostModel(cfg.fees, cfg.instruments)
    double = CostModel(cfg.fees, cfg.instruments, fee_multiplier=2.0)
    n = Decimal("200")  # sous le plafond : 1,99 € × 2 = 3,98 € mais plafond 1,00 €
    assert double.commission("PSP5.PA", Side.BUY, n) == Decimal("1.00")
    free = CostModel(cfg.fees, cfg.instruments, fee_multiplier=0.0, spread_bps=0, slippage_bps=0)
    assert free.round_trip_cost("PSP5.PA", Decimal("58"), 10) == 0
    assert base.round_trip_cost("PSP5.PA", Decimal("58"), 10) > 0


def test_user_profile_buy_pct_sell_flat_then_pct(cfg: AppConfig) -> None:
    m = model(cfg, profile="utilisateur")
    assert m.commission("PUST.PA", Side.BUY, Decimal("1000")) == Decimal("3.00")  # 0,30 %
    assert m.commission("PUST.PA", Side.SELL, Decimal("450")) == Decimal("1.99")  # forfait <= 500 €
    assert m.commission("PUST.PA", Side.SELL, Decimal("500")) == Decimal("1.99")
    assert m.commission("PUST.PA", Side.SELL, Decimal("2000")) == Decimal("10.00")  # 0,50 %
    # sous 398 €, le forfait dépasserait 0,5 % : le plafond légal PEA (À VÉRIFIER) s'applique
    assert m.commission("PUST.PA", Side.SELL, Decimal("300")) == Decimal("1.50")
