"""Interface ``Broker`` : point d'extension unique vers un courtier.

Toute implémentation DOIT refuser (statut REJECTED) ce que le PEA interdit : vente à découvert,
découvert de cash, instrument hors whitelist, quantité non entière ou nulle.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Protocol, runtime_checkable

from peabot.models import Order, OrderResult, OrderStatus, Position, Side


@runtime_checkable
class Broker(Protocol):
    def get_cash(self) -> Decimal: ...
    def get_positions(self) -> dict[str, Position]: ...
    def place_order(self, order: Order) -> OrderResult: ...
    def cancel_order(self, order_id: str) -> None: ...


def pea_hard_check(
    order: Order, whitelist: frozenset[str], positions: dict[str, Position]
) -> str | None:
    """Règles PEA indépendantes du prix. Retourne un motif de refus ou None."""
    if order.symbol not in whitelist:
        return f"instrument hors whitelist PEA : {order.symbol}"
    if not isinstance(order.quantity, int) or isinstance(order.quantity, bool):
        return "quantité non entière"
    if order.quantity <= 0:
        return "quantité nulle ou négative"
    if order.side not in (Side.BUY, Side.SELL):
        return "sens d'ordre invalide"
    if order.side is Side.SELL:
        held = positions.get(order.symbol)
        held_qty = held.quantity if held else 0
        if order.quantity > held_qty:
            return (
                f"vente à découvert interdite : {order.quantity} demandé(s), {held_qty} détenu(s)"
            )
    return None


def rejected(order: Order, msg: str) -> OrderResult:
    return OrderResult(order.order_id, OrderStatus.REJECTED, message=msg, ts=order.created_at)


ZERO = Decimal("0")
