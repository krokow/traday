"""ManualBroker : mode semi-automatique. N'exécute RIEN.

Chaque ordre est affiché/journalisé avec tous les détails nécessaires pour le passer à la main
chez le courtier. La position réelle n'est prise en compte qu'après confirmation explicite de
l'utilisateur (``peabot manual-confirm``), qui écrit dans un fichier append-only lu par le bot.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from peabot.config import Instrument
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
    to_dec,
)

log = logging.getLogger(__name__)

PENDING_FILE = "manual_pending.json"
CONFIRM_FILE = "manual_confirmations.jsonl"
POSITIONS_FILE = "manual_positions.json"


@dataclass(frozen=True)
class Confirmation:
    order_id: str
    filled: bool
    quantity: int = 0
    price: Decimal = ZERO
    fees: Decimal = ZERO
    ts: str = ""


def append_confirmation(state_dir: str | Path, c: Confirmation) -> None:
    """Appelé par la CLI ``peabot manual-confirm`` (processus séparé)."""
    p = Path(state_dir) / CONFIRM_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "order_id": c.order_id,
        "filled": c.filled,
        "quantity": c.quantity,
        "price": str(c.price),
        "fees": str(c.fees),
        "ts": c.ts or datetime.now(UTC).isoformat(),
    }
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def read_pending(state_dir: str | Path) -> dict[str, dict[str, Any]]:
    p = Path(state_dir) / PENDING_FILE
    if not p.exists():
        return {}
    data: dict[str, dict[str, Any]] = json.loads(p.read_text(encoding="utf-8"))
    return data


class ManualBroker:
    def __init__(
        self,
        whitelist: frozenset[str],
        costs: CostModel,
        instruments: list[Instrument],
        initial_cash: Decimal,
        state_dir: str | Path,
        limit_buffer_bps: float = 10.0,
        notify: Callable[[str], None] = print,
    ) -> None:
        self.whitelist = whitelist
        self.costs = costs
        self.instruments = {i.symbol: i for i in instruments}
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.limit_buffer = Decimal(str(limit_buffer_bps)) / Decimal(10_000)
        self.notify = notify
        self.cash = money(initial_cash)
        self.positions: dict[str, Position] = {}
        self.pending: dict[str, dict[str, Any]] = {}
        self.applied: set[str] = set()
        self.snapshots: dict[str, MarketSnapshot] = {}
        self._new_fills: list[Fill] = []
        self._load()

    # --- persistance --------------------------------------------------------
    def _load(self) -> None:
        self.pending = read_pending(self.state_dir)
        p = self.state_dir / POSITIONS_FILE
        if p.exists():
            st = json.loads(p.read_text(encoding="utf-8"))
            self.cash = Decimal(st["cash"])
            self.applied = set(st.get("applied", []))
            self.positions = {
                s: Position(
                    s, int(v["quantity"]), Decimal(v["avg_price"]), Decimal(v["cost_basis"])
                )
                for s, v in st.get("positions", {}).items()
            }

    def _save(self) -> None:
        def write(name: str, obj: object) -> None:
            tmp = self.state_dir / (name + ".tmp")
            tmp.write_text(json.dumps(obj, indent=2, default=str), encoding="utf-8")
            tmp.replace(self.state_dir / name)

        write(PENDING_FILE, self.pending)
        write(
            POSITIONS_FILE,
            {
                "cash": str(self.cash),
                "applied": sorted(self.applied),
                "positions": {
                    s: {
                        "quantity": p.quantity,
                        "avg_price": str(p.avg_price),
                        "cost_basis": str(p.cost_basis),
                    }
                    for s, p in self.positions.items()
                },
            },
        )

    # --- interface Broker -----------------------------------------------------
    def get_cash(self) -> Decimal:
        return self.cash

    def get_positions(self) -> dict[str, Position]:
        return dict(self.positions)

    def update_market(self, snap: MarketSnapshot) -> None:
        self.snapshots[snap.symbol] = snap

    def place_order(self, order: Order) -> OrderResult:
        reason = pea_hard_check(order, self.whitelist, self.positions)
        if reason:
            return rejected(order, reason)
        if any(p["symbol"] == order.symbol for p in self.pending.values()):
            return rejected(order, "un ordre manuel est déjà en attente de confirmation")
        snap = self.snapshots.get(order.symbol)
        limit = order.limit_price
        if limit is None and snap is not None and order.order_type is OrderType.MARKET:
            sign = 1 if order.side is Side.BUY else -1
            limit = to_dec(snap.reference * (1 + sign * self.limit_buffer))
        if order.side is Side.BUY and limit is not None:
            est = money(limit * order.quantity)
            est += self.costs.commission(order.symbol, Side.BUY, est)
            if est > self.cash:
                return rejected(
                    order, f"cash insuffisant (découvert interdit) : {est} > {self.cash}"
                )
        inst = self.instruments.get(order.symbol)
        sens = "ACHAT" if order.side is Side.BUY else "VENTE"
        if order.order_type is OrderType.STOP and order.stop_price is not None:
            kind = f"ordre à seuil de déclenchement (stop) à {order.stop_price} €"
        elif limit is not None:
            kind = f"ordre à cours limité à {limit} €"
        else:
            kind = "ordre au marché (déconseillé)"
        msg = (
            f"\n=== ORDRE À PASSER MANUELLEMENT [{order.order_id}] ===\n"
            f"  {sens} {order.quantity} × {order.symbol}"
            f" ({inst.name if inst else ''}, ISIN {inst.isin if inst else '?'})\n"
            f"  Type : {kind}, validité jour, compte PEA\n"
            f"  Motif : {order.reason}\n"
            f"  Données de référence potentiellement retardées : vérifiez le prix sur l'écran du courtier.\n"
            f"  Puis confirmez : peabot manual-confirm {order.order_id} --qty N --price P --fees F\n"
            f"  ou si non exécuté : peabot manual-confirm {order.order_id} --not-filled\n"
        )
        self.notify(msg)
        self.pending[order.order_id] = {
            "symbol": order.symbol,
            "side": order.side.value,
            "quantity": order.quantity,
            "order_type": order.order_type.value,
            "limit_price": str(limit) if limit is not None else None,
            "stop_price": str(order.stop_price) if order.stop_price is not None else None,
            "reason": order.reason,
            "created_at": order.created_at.isoformat() if order.created_at else None,
        }
        self._save()
        log.info("ordre manuel affiché", extra={"order_id": order.order_id, "symbol": order.symbol})
        return OrderResult(
            order.order_id,
            OrderStatus.PENDING_MANUAL,
            message="en attente de confirmation manuelle",
        )

    def cancel_order(self, order_id: str) -> None:
        if order_id in self.pending:
            self.notify(
                f"=== ANNULEZ chez le courtier l'ordre [{order_id}] s'il n'est pas exécuté ==="
            )
            del self.pending[order_id]
            self._save()

    # --- confirmations ------------------------------------------------------------
    def has_pending(self, symbol: str | None = None) -> bool:
        return any(symbol is None or p["symbol"] == symbol for p in self.pending.values())

    def refresh(self) -> list[Fill]:
        """Applique les confirmations écrites par la CLI ; retourne les nouvelles exécutions."""
        p = self.state_dir / CONFIRM_FILE
        fills: list[Fill] = []
        if not p.exists():
            return fills
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            oid = rec["order_id"]
            if oid in self.applied or oid not in self.pending:
                continue
            self.applied.add(oid)
            po = self.pending.pop(oid)
            if not rec["filled"]:
                log.info("ordre manuel non exécuté", extra={"order_id": oid})
                continue
            fill = self._apply(
                oid,
                po,
                int(rec["quantity"]),
                Decimal(rec["price"]),
                Decimal(rec["fees"]),
                datetime.fromisoformat(rec["ts"]),
            )
            if fill is not None:
                fills.append(fill)
        self._save()
        return fills

    def _apply(
        self, oid: str, po: dict[str, Any], qty: int, price: Decimal, fees: Decimal, ts: datetime
    ) -> Fill | None:
        sym, side = po["symbol"], Side(po["side"])
        if qty <= 0 or price <= 0:
            log.error("confirmation invalide ignorée", extra={"order_id": oid})
            return None
        notional = price * qty
        if side is Side.BUY:
            total = money(notional + fees)
            # Le compte réel ne peut pas être à découvert : une confirmation incohérente est signalée.
            if total > self.cash:
                log.error(
                    "confirmation incohérente : cash simulé insuffisant", extra={"order_id": oid}
                )
            self.cash = money(self.cash - total)
            pos = self.positions.get(sym)
            if pos is None:
                self.positions[sym] = Position(sym, qty, price, total, ts)
            else:
                pos.avg_price = (pos.avg_price * pos.quantity + notional) / (pos.quantity + qty)
                pos.quantity += qty
                pos.cost_basis += total
        else:
            pos = self.positions.get(sym)
            if pos is None or qty > pos.quantity:
                log.error(
                    "confirmation de vente supérieure à la position ignorée",
                    extra={"order_id": oid},
                )
                return None
            self.cash = money(self.cash + notional - fees)
            pos.cost_basis -= pos.cost_basis * qty / pos.quantity
            pos.quantity -= qty
            if pos.quantity == 0:
                del self.positions[sym]
        return Fill(oid, sym, side, qty, price, fees, ZERO, ZERO, ts, po.get("reason", ""))
