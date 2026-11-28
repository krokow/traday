"""PaperBroker : exécutions simulées avec le modèle de coûts, règles PEA dures."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from peabot.execution.broker import ZERO, pea_hard_check, rejected
from peabot.execution.costs import CostModel
from peabot.models import (
    Fill,
    MarketSnapshot,
    Order,
    OrderResult,
    OrderStatus,
    OrderType,
    Position,
    Side,
    money,
)

log = logging.getLogger(__name__)


class PaperBroker:
    def __init__(
        self,
        whitelist: frozenset[str],
        costs: CostModel,
        initial_cash: Decimal,
        state_path: str | Path | None = None,
    ) -> None:
        if initial_cash < 0:
            raise ValueError("cash initial négatif")
        self.whitelist = whitelist
        self.costs = costs
        self.cash = money(initial_cash)
        self.positions: dict[str, Position] = {}
        self.fills: list[Fill] = []
        self.snapshots: dict[str, MarketSnapshot] = {}
        self.total_fees = ZERO
        self.total_spread = ZERO
        self.total_slippage = ZERO
        self.state_path = Path(state_path) if state_path else None

    # --- interface Broker -------------------------------------------------
    def get_cash(self) -> Decimal:
        return self.cash

    def get_positions(self) -> dict[str, Position]:
        return dict(self.positions)

    def cancel_order(self, order_id: str) -> None:
        # Aucun ordre ne reste en carnet : exécution immédiate ou refus.
        log.info("annulation sans effet (pas d'ordre en attente)", extra={"order_id": order_id})

    def place_order(self, order: Order) -> OrderResult:
        reason = pea_hard_check(order, self.whitelist, self.positions)
        if reason:
            return rejected(order, reason)
        snap = self.snapshots.get(order.symbol)
        if snap is None:
            return rejected(order, "aucun prix de marché connu")
        ref = self._reference(order, snap)
        if ref is None:
            return rejected(order, "ordre non déclenché")
        ep = self.costs.execution_price(
            order.side, ref, order.quantity, order.order_type, snap.measured_spread_bps
        )
        notional = ep.price * order.quantity
        fee = self.costs.commission(order.symbol, order.side, notional)
        ts = order.created_at or snap.ts
        if order.side is Side.BUY:
            total = money(notional + fee)
            if total > self.cash:
                return rejected(
                    order, f"cash insuffisant (découvert interdit) : {total} > {self.cash}"
                )
            self.cash = money(self.cash - total)
            pos = self.positions.get(order.symbol)
            if pos is None:
                self.positions[order.symbol] = Position(
                    order.symbol, order.quantity, ep.price, total, ts
                )
            else:
                q = pos.quantity + order.quantity
                pos.avg_price = (pos.avg_price * pos.quantity + notional) / q
                pos.cost_basis += total
                pos.quantity = q
        else:
            pos = self.positions[order.symbol]
            self.cash = money(self.cash + notional - fee)
            share = pos.cost_basis * order.quantity / pos.quantity
            pos.cost_basis -= share
            pos.quantity -= order.quantity
            if pos.quantity == 0:
                del self.positions[order.symbol]
        assert self.cash >= 0, "invariant violé : cash négatif"
        self.total_fees += fee
        self.total_spread += ep.spread_cost
        self.total_slippage += ep.slippage_cost
        fill = Fill(
            order.order_id,
            order.symbol,
            order.side,
            order.quantity,
            ep.price,
            fee,
            ep.spread_cost,
            ep.slippage_cost,
            ts,
            order.reason,
        )
        self.fills.append(fill)
        self.save()
        return OrderResult(
            order.order_id,
            OrderStatus.FILLED,
            order.quantity,
            ep.price,
            fee,
            ep.spread_cost,
            ep.slippage_cost,
            "exécuté (simulation)",
            ts,
        )

    # --- simulation -------------------------------------------------------
    def update_market(self, snap: MarketSnapshot) -> None:
        self.snapshots[snap.symbol] = snap

    @staticmethod
    def _reference(order: Order, snap: MarketSnapshot) -> Decimal | None:
        if order.order_type is OrderType.MARKET:
            return snap.reference
        if order.order_type is OrderType.STOP:
            stop = order.stop_price
            if stop is None:
                return None
            if order.side is Side.SELL:
                return min(snap.open, stop) if snap.low <= stop else None
            return max(snap.open, stop) if snap.high >= stop else None
        lim = order.limit_price
        if lim is None:
            return None
        if order.side is Side.SELL:
            return max(snap.open, lim) if snap.high >= lim else None
        return min(snap.open, lim) if snap.low <= lim else None

    def equity(self) -> Decimal:
        val = self.cash
        for sym, p in self.positions.items():
            snap = self.snapshots.get(sym)
            px = snap.reference if snap else p.avg_price
            val += px * p.quantity
        return money(val)

    # --- persistance (reprise propre après redémarrage) ---------------------
    def to_state(self) -> dict[str, Any]:
        return {
            "cash": str(self.cash),
            "total_fees": str(self.total_fees),
            "total_spread": str(self.total_spread),
            "total_slippage": str(self.total_slippage),
            "positions": {
                s: {
                    "quantity": p.quantity,
                    "avg_price": str(p.avg_price),
                    "cost_basis": str(p.cost_basis),
                    "opened_at": p.opened_at.isoformat() if p.opened_at else None,
                }
                for s, p in self.positions.items()
            },
            "fills": [
                {
                    **asdict(f),
                    "price": str(f.price),
                    "fees": str(f.fees),
                    "spread_cost": str(f.spread_cost),
                    "slippage_cost": str(f.slippage_cost),
                    "ts": f.ts.isoformat(),
                }
                for f in self.fills
            ],
        }

    def load_state(self, st: dict[str, Any]) -> None:
        self.cash = Decimal(st["cash"])
        self.total_fees = Decimal(st.get("total_fees", "0"))
        self.total_spread = Decimal(st.get("total_spread", "0"))
        self.total_slippage = Decimal(st.get("total_slippage", "0"))
        self.positions = {
            s: Position(
                s,
                int(p["quantity"]),
                Decimal(p["avg_price"]),
                Decimal(p["cost_basis"]),
                datetime.fromisoformat(p["opened_at"]) if p["opened_at"] else None,
            )
            for s, p in st.get("positions", {}).items()
        }

    def save(self) -> None:
        if self.state_path is None:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.to_state(), indent=2, default=str), encoding="utf-8")
        tmp.replace(self.state_path)

    @classmethod
    def restore(
        cls,
        whitelist: frozenset[str],
        costs: CostModel,
        initial_cash: Decimal,
        state_path: str | Path,
    ) -> PaperBroker:
        b = cls(whitelist, costs, initial_cash, state_path)
        p = Path(state_path)
        if p.exists():
            b.load_state(json.loads(p.read_text(encoding="utf-8")))
            log.info("état PaperBroker restauré", extra={"cash": str(b.cash), "path": str(p)})
        return b
