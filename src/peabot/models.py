"""Types de base partagés : barres, ordres, positions, résultats d'exécution."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

CENT = Decimal("0.01")
PRICE_Q = Decimal("0.0001")


def to_dec(x: float | int | str | Decimal, q: Decimal = PRICE_Q) -> Decimal:
    if isinstance(x, float) and not math.isfinite(x):
        raise ValueError(f"valeur non finie : {x}")
    return Decimal(str(x)).quantize(q, rounding=ROUND_HALF_UP)


def money(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Bar:
    """Barre OHLCV. ``ts`` = début de la barre (datetime conscient)."""

    symbol: str
    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


class Side(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(StrEnum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"


class OrderStatus(StrEnum):
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    PENDING_MANUAL = "PENDING_MANUAL"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class Order:
    order_id: str
    symbol: str
    side: Side
    quantity: int
    order_type: OrderType = OrderType.MARKET
    limit_price: Decimal | None = None
    stop_price: Decimal | None = None
    reason: str = ""
    created_at: datetime | None = None


@dataclass(frozen=True)
class OrderResult:
    order_id: str
    status: OrderStatus
    filled_qty: int = 0
    fill_price: Decimal | None = None
    fees: Decimal = Decimal("0")
    spread_cost: Decimal = Decimal("0")
    slippage_cost: Decimal = Decimal("0")
    message: str = ""
    ts: datetime | None = None


@dataclass
class Position:
    symbol: str
    quantity: int
    avg_price: Decimal  # prix moyen d'exécution (hors frais)
    cost_basis: Decimal  # cash total décaissé, frais d'achat inclus
    opened_at: datetime | None = None


@dataclass(frozen=True)
class MarketSnapshot:
    """État du marché connu à l'instant ``ts`` pour un symbole.

    ``reference`` est le prix auquel un ordre au marché serait évalué maintenant.
    ``high``/``low`` sont les extrêmes de la barre en cours d'évaluation (pour les stops).
    """

    symbol: str
    ts: datetime
    reference: Decimal
    high: Decimal
    low: Decimal
    open: Decimal
    data_ts: datetime
    bid: Decimal | None = None
    ask: Decimal | None = None
    prev_close: Decimal | None = None

    @property
    def measured_spread_bps(self) -> float | None:
        if self.bid is None or self.ask is None or self.bid <= 0 or self.ask < self.bid:
            return None
        mid = (self.bid + self.ask) / 2
        return float((self.ask - self.bid) / mid * 10_000)


@dataclass
class Fill:
    order_id: str
    symbol: str
    side: Side
    quantity: int
    price: Decimal
    fees: Decimal
    spread_cost: Decimal
    slippage_cost: Decimal
    ts: datetime
    reason: str = ""


@dataclass
class Trade:
    """Aller-retour complet (entrée + sortie)."""

    symbol: str
    quantity: int
    entry_ts: datetime
    entry_price: Decimal
    exit_ts: datetime
    exit_price: Decimal
    fees: Decimal
    spread_cost: Decimal
    slippage_cost: Decimal
    pnl_net: Decimal
    exit_reason: str
    extra: dict[str, str] = field(default_factory=dict)
