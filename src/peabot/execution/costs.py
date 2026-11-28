"""Modèle de coûts : courtage (frais réels BoursoBank, paramétrés), spread et slippage."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

from peabot.config import FeeSchedule, FeesConfig, Instrument
from peabot.models import CENT, OrderType, Side, money, to_dec

BPS = Decimal("10000")


@dataclass(frozen=True)
class ExecPrice:
    price: Decimal  # prix d'exécution par part
    spread_cost: Decimal  # coût total dû au demi-spread (EUR)
    slippage_cost: Decimal  # coût total dû au glissement (EUR)


class CostModel:
    def __init__(
        self,
        fees: FeesConfig,
        instruments: list[Instrument],
        fee_multiplier: float = 1.0,
        spread_bps: float | None = None,
        slippage_bps: float | None = None,
    ) -> None:
        self.cfg = fees
        self.instruments = {i.symbol: i for i in instruments}
        self.fee_multiplier = Decimal(str(fee_multiplier))
        self.spread_bps = Decimal(str(fees.spread_bps if spread_bps is None else spread_bps))
        self.slippage_bps = Decimal(
            str(fees.slippage_bps if slippage_bps is None else slippage_bps)
        )
        self.cap = Decimal(str(fees.pea_legal_cap_pct))

    def _schedule(self, symbol: str, side: Side, notional: Decimal) -> FeeSchedule:
        prof = self.cfg.active
        inst = self.instruments.get(symbol)
        if (
            side is Side.BUY
            and prof.buy_partner is not None
            and inst is not None
            and inst.boursomarkets_partner
            and notional >= Decimal(str(prof.partner_min_order_amount))
        ):
            return prof.buy_partner
        return prof.buy if side is Side.BUY else prof.sell

    def commission(self, symbol: str, side: Side, notional: Decimal) -> Decimal:
        """Courtage d'un ordre : max(min, fixe + % × montant), plafonné à ``pea_legal_cap_pct``.

        Le plafond légal PEA s'applique APRÈS le minimum : un ordre de 99 € au tarif
        « 1,99 € minimum » paie au plus 0,49 € (0,5 % × 99 €, arrondi à l'inférieur).
        """
        if notional <= 0:
            return Decimal("0")
        s = self._schedule(symbol, side, notional)
        if s.flat_up_to is not None and notional <= Decimal(str(s.flat_up_to)):
            fee = Decimal(str(s.flat_fee))
        else:
            fee = Decimal(str(s.fixed)) + Decimal(str(s.pct)) * notional
            fee = max(fee, Decimal(str(s.min_fee)))
        fee = money(fee * self.fee_multiplier)
        cap = (self.cap * notional).quantize(CENT, rounding=ROUND_DOWN)
        return min(fee, cap)

    def effective_spread_bps(self, measured_bps: float | None) -> Decimal:
        if self.cfg.use_measured_spread and measured_bps is not None:
            return Decimal(str(measured_bps))
        return self.spread_bps

    def execution_price(
        self,
        side: Side,
        reference: Decimal,
        quantity: int,
        order_type: OrderType = OrderType.MARKET,
        measured_spread_bps: float | None = None,
    ) -> ExecPrice:
        """Prix d'exécution : référence (milieu) ± demi-spread ± slippage (défavorables)."""
        half = reference * self.effective_spread_bps(measured_spread_bps) / BPS / 2
        slip = (
            Decimal("0") if order_type is OrderType.LIMIT else reference * self.slippage_bps / BPS
        )
        sign = Decimal(1) if side is Side.BUY else Decimal(-1)
        price = to_dec(reference + sign * (half + slip))
        q = Decimal(quantity)
        return ExecPrice(price, money(half * q), money(slip * q))

    def estimate_buy_total(
        self,
        symbol: str,
        reference: Decimal,
        quantity: int,
        measured_spread_bps: float | None = None,
    ) -> Decimal:
        ep = self.execution_price(
            Side.BUY, reference, quantity, OrderType.MARKET, measured_spread_bps
        )
        notional = ep.price * quantity
        return money(notional + self.commission(symbol, Side.BUY, notional))

    def round_trip_cost(self, symbol: str, reference: Decimal, quantity: int) -> Decimal:
        """Coût total estimé d'un aller-retour au prix ``reference`` (frais + spread + slippage)."""
        buy = self.execution_price(Side.BUY, reference, quantity)
        sell = self.execution_price(Side.SELL, reference, quantity)
        fees = self.commission(symbol, Side.BUY, buy.price * quantity) + self.commission(
            symbol, Side.SELL, sell.price * quantity
        )
        return money((buy.price - sell.price) * quantity + fees)
