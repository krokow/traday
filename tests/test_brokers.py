from __future__ import annotations

import random
from decimal import Decimal
from pathlib import Path

import pytest

from peabot.config import AppConfig
from peabot.execution.broker import Broker
from peabot.execution.costs import CostModel
from peabot.execution.manual import Confirmation, ManualBroker, append_confirmation
from peabot.execution.paper import PaperBroker
from peabot.models import Order, OrderStatus, OrderType, Side
from tests.helpers import order, snap


def paper(cfg: AppConfig, cash: str = "1000", state: Path | None = None) -> PaperBroker:
    b = PaperBroker(cfg.whitelist, CostModel(cfg.fees, cfg.instruments), Decimal(cash), state)
    for s in cfg.whitelist:
        b.update_market(snap(symbol=s, price="50"))
    return b


def test_paper_implements_protocol(cfg: AppConfig) -> None:
    assert isinstance(paper(cfg), Broker)


def test_short_selling_impossible(cfg: AppConfig) -> None:
    b = paper(cfg)
    r = b.place_order(order(Side.SELL, 1))
    assert r.status is OrderStatus.REJECTED and "découvert" in r.message
    assert b.get_positions() == {}


def test_cannot_sell_more_than_held(cfg: AppConfig) -> None:
    b = paper(cfg)
    assert b.place_order(order(Side.BUY, 5)).status is OrderStatus.FILLED
    r = b.place_order(order(Side.SELL, 6))
    assert r.status is OrderStatus.REJECTED
    assert b.get_positions()["PSP5.PA"].quantity == 5
    assert b.place_order(order(Side.SELL, 5)).status is OrderStatus.FILLED
    assert b.get_positions() == {}


def test_cash_never_negative_insufficient_cash(cfg: AppConfig) -> None:
    b = paper(cfg, cash="1000")
    r = b.place_order(order(Side.BUY, 20))  # 20 × ~50 € + frais > 1000 €
    assert r.status is OrderStatus.REJECTED and "cash insuffisant" in r.message
    assert b.get_cash() == Decimal("1000.00")


def test_non_whitelisted_rejected(cfg: AppConfig) -> None:
    b = paper(cfg)
    b.update_market(snap(symbol="AAPL", price="10"))
    r = b.place_order(order(Side.BUY, 1, symbol="AAPL"))
    assert r.status is OrderStatus.REJECTED and "whitelist" in r.message


@pytest.mark.parametrize("qty", [0, -3])
def test_invalid_quantity(cfg: AppConfig, qty: int) -> None:
    assert paper(cfg).place_order(order(Side.BUY, qty)).status is OrderStatus.REJECTED


def test_fractional_quantity_rejected(cfg: AppConfig) -> None:
    o = Order("F1", "PSP5.PA", Side.BUY, 1.5)  # type: ignore[arg-type]
    assert paper(cfg).place_order(o).status is OrderStatus.REJECTED


def test_random_orders_never_break_pea_rules(cfg: AppConfig) -> None:
    rng = random.Random(1234)
    b = paper(cfg, cash="3000")
    syms = [*sorted(cfg.whitelist), "AAPL", "TSLA"]
    for i in range(2000):
        s = rng.choice(syms)
        price = f"{rng.uniform(20, 120):.2f}"
        b.update_market(snap(symbol=s, price=price))
        o = Order(f"R{i}", s, rng.choice(list(Side)), rng.randint(-5, 80))
        b.place_order(o)
        assert b.get_cash() >= 0
        assert all(p.quantity > 0 for p in b.get_positions().values())
        assert set(b.get_positions()) <= cfg.whitelist


def test_stop_order_fill_rules(cfg: AppConfig) -> None:
    b = paper(cfg, cash="5000")
    b.place_order(order(Side.BUY, 10))
    # barre qui ne touche pas le stop -> non déclenché
    b.update_market(snap(price="50", open_="50.2", high="50.5", low="49.6"))
    r = b.place_order(order(Side.SELL, 10, otype=OrderType.STOP, stop="49.5"))
    assert r.status is OrderStatus.REJECTED
    # gap sous le stop : exécution à l'ouverture (pire que le stop)
    b.update_market(snap(price="49", open_="49.2", high="49.3", low="48.8"))
    r = b.place_order(order(Side.SELL, 10, otype=OrderType.STOP, stop="49.5"))
    assert r.status is OrderStatus.FILLED and r.fill_price is not None
    assert r.fill_price < Decimal("49.2")


def test_paper_state_roundtrip(cfg: AppConfig, tmp_path: Path) -> None:
    st = tmp_path / "paper.json"
    b = paper(cfg, cash="5000", state=st)
    b.place_order(order(Side.BUY, 10))
    b2 = PaperBroker.restore(cfg.whitelist, CostModel(cfg.fees, cfg.instruments), Decimal("1"), st)
    assert b2.get_cash() == b.get_cash()
    assert b2.get_positions()["PSP5.PA"].quantity == 10


def manual(cfg: AppConfig, tmp_path: Path, msgs: list[str]) -> ManualBroker:
    b = ManualBroker(
        cfg.whitelist,
        CostModel(cfg.fees, cfg.instruments),
        cfg.instruments,
        Decimal("5000"),
        tmp_path,
        notify=msgs.append,
    )
    b.update_market(snap(price="50"))
    return b


def test_manual_broker_executes_nothing_until_confirmed(cfg: AppConfig, tmp_path: Path) -> None:
    msgs: list[str] = []
    b = manual(cfg, tmp_path, msgs)
    assert isinstance(b, Broker)
    o = order(Side.BUY, 10)
    r = b.place_order(o)
    assert r.status is OrderStatus.PENDING_MANUAL
    assert b.get_positions() == {} and b.get_cash() == Decimal("5000")
    assert "ACHAT 10 × PSP5.PA" in msgs[0] and "cours limité" in msgs[0]
    # second ordre sur le même titre refusé tant que le premier n'est pas confirmé
    assert b.place_order(order(Side.BUY, 1)).status is OrderStatus.REJECTED
    append_confirmation(
        tmp_path, Confirmation(o.order_id, True, 10, Decimal("50.05"), Decimal("1.99"))
    )
    fills = b.refresh()
    assert len(fills) == 1 and b.get_positions()["PSP5.PA"].quantity == 10
    assert b.get_cash() == Decimal("5000") - Decimal("500.50") - Decimal("1.99")
    # relecture depuis le disque (autre processus / redémarrage)
    b2 = manual(cfg, tmp_path, [])
    assert b2.get_positions()["PSP5.PA"].quantity == 10
    assert b2.refresh() == []


def test_manual_broker_refuses_short_and_handles_not_filled(cfg: AppConfig, tmp_path: Path) -> None:
    b = manual(cfg, tmp_path, [])
    assert b.place_order(order(Side.SELL, 1)).status is OrderStatus.REJECTED
    o = order(Side.BUY, 5)
    b.place_order(o)
    append_confirmation(tmp_path, Confirmation(o.order_id, False))
    assert b.refresh() == [] and not b.has_pending()
    assert b.get_positions() == {}
