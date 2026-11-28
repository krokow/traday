"""Moteur de risque : valide CHAQUE ordre avant exécution. Non contournable par la stratégie.

Principe : les entrées (achats) sont soumises à toutes les règles ; les sorties (ventes d'une
position détenue) ne sont jamais bloquées par les règles de risque, car elles réduisent le risque.
Les règles PEA dures (long uniquement, pas de découvert, whitelist) s'appliquent à tout.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from peabot.calendar import SessionWindow
from peabot.config import RiskConfig
from peabot.execution.broker import pea_hard_check
from peabot.execution.costs import CostModel
from peabot.models import MarketSnapshot, Order, OrderType, Position, Side, money

log = logging.getLogger(__name__)


@dataclass
class DayRiskState:
    day: date
    start_equity: Decimal
    realized_pnl: Decimal = Decimal("0")
    entries: int = 0
    halted: bool = False
    halt_reason: str = ""


@dataclass(frozen=True)
class RiskContext:
    now: datetime
    window: SessionWindow
    cash: Decimal
    equity: Decimal
    positions: dict[str, Position]
    snapshot: MarketSnapshot | None
    day: DayRiskState
    kill_active: bool = False


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    reasons: tuple[str, ...] = field(default_factory=tuple)

    def __bool__(self) -> bool:
        return self.approved


class RiskEngine:
    def __init__(
        self,
        cfg: RiskConfig,
        whitelist: frozenset[str],
        costs: CostModel,
        expected_delay_seconds: float = 0.0,
        kill_file: str | Path | None = None,
        use_kill_file: bool = True,
    ) -> None:
        self.cfg = cfg
        self.whitelist = whitelist
        self.costs = costs
        self.expected_delay = expected_delay_seconds
        self.kill_path = Path(kill_file if kill_file is not None else cfg.kill_file)
        self.use_kill_file = use_kill_file

    # --- kill switch -------------------------------------------------------------
    def kill_active(self) -> bool:
        return self.use_kill_file and self.kill_path.exists()

    # --- données ----------------------------------------------------------------
    def data_problems(self, snap: MarketSnapshot | None, now: datetime) -> list[str]:
        if snap is None:
            return ["aucune donnée de marché"]
        out: list[str] = []
        age = (now - snap.data_ts).total_seconds() - self.expected_delay
        if age > self.cfg.max_data_age_seconds:
            out.append(f"données périmées ({age:.0f}s au-delà du retard attendu)")
        if (snap.data_ts - now).total_seconds() > 60:
            out.append("données horodatées dans le futur (incohérentes)")
        if snap.reference <= 0 or snap.low <= 0 or snap.high < snap.low:
            out.append("prix incohérents")
        elif not (snap.low <= snap.reference <= snap.high):
            out.append("prix de référence hors de la barre")
        if snap.prev_close is not None and snap.prev_close > 0:
            jump = abs(float(snap.reference / snap.prev_close) - 1.0)
            if jump > self.cfg.max_bar_jump_pct:
                out.append(f"saut de prix anormal ({jump:.2%})")
        spread = snap.measured_spread_bps
        eff = float(self.costs.effective_spread_bps(spread))
        if eff > self.cfg.max_spread_bps:
            out.append(f"spread {eff:.1f} bps > max {self.cfg.max_spread_bps}")
        return out

    # --- validation --------------------------------------------------------------
    def check(self, order: Order, ctx: RiskContext, stop: Decimal | None = None) -> RiskDecision:
        hard = pea_hard_check(order, self.whitelist, ctx.positions)
        if hard:
            return RiskDecision(False, (hard,))
        if order.side is Side.SELL:
            return RiskDecision(True)  # sortie d'une position détenue : toujours autorisée
        return self._check_entry(order, ctx, stop)

    def _check_entry(self, order: Order, ctx: RiskContext, stop: Decimal | None) -> RiskDecision:
        r: list[str] = []
        c = self.cfg
        if ctx.kill_active or self.kill_active():
            r.append("kill switch actif")
        if ctx.day.halted:
            r.append(f"bot bloqué pour la journée : {ctx.day.halt_reason}")
        if not ctx.window.can_enter(ctx.now):
            r.append("hors de la fenêtre d'entrée")
        if ctx.day.entries >= c.max_trades_per_day:
            r.append(f"nombre max de trades/jour atteint ({c.max_trades_per_day})")
        open_pos = [p for p in ctx.positions.values() if p.quantity > 0]
        if len(open_pos) >= c.max_open_positions:
            r.append("une position est déjà ouverte")
        if order.order_type is not OrderType.MARKET and order.order_type is not OrderType.LIMIT:
            r.append("type d'ordre d'entrée non autorisé")
        r.extend(self.data_problems(ctx.snapshot, ctx.now))
        if ctx.snapshot is not None and not r:
            r.extend(self._sizing_problems(order, ctx, stop))
        return RiskDecision(not r, tuple(r))

    def _sizing_problems(self, order: Order, ctx: RiskContext, stop: Decimal | None) -> list[str]:
        assert ctx.snapshot is not None
        snap, c, q = ctx.snapshot, self.cfg, order.quantity
        out: list[str] = []
        ref = order.limit_price or snap.reference
        spread = snap.measured_spread_bps
        total = self.costs.estimate_buy_total(order.symbol, ref, q, spread)
        if total * (1 + Decimal(str(c.cash_buffer_pct))) > ctx.cash:
            out.append(f"cash insuffisant (découvert interdit) : {total} > {ctx.cash}")
        ep = self.costs.execution_price(Side.BUY, ref, q, order.order_type, spread)
        notional = ep.price * q
        if notional > Decimal(str(c.max_position_pct)) * ctx.equity:
            out.append(f"taille de position > {c.max_position_pct:.0%} du capital")
        if stop is None or stop <= 0:
            out.append("stop obligatoire pour toute entrée")
        elif stop >= ep.price:
            out.append("stop au-dessus du prix d'entrée")
        else:
            loss = self._loss_at_stop(order.symbol, ep.price, stop, q)
            budget = Decimal(str(c.max_risk_per_trade_pct)) * ctx.equity
            if loss > budget:
                out.append(f"risque {loss} € > max {money(budget)} € par trade")
        return out

    def _loss_at_stop(self, symbol: str, entry: Decimal, stop: Decimal, q: int) -> Decimal:
        exit_ep = self.costs.execution_price(Side.SELL, stop, q, OrderType.STOP)
        fees = self.costs.commission(symbol, Side.BUY, entry * q) + self.costs.commission(
            symbol, Side.SELL, exit_ep.price * q
        )
        return money((entry - exit_ep.price) * q + fees)

    # --- dimensionnement ------------------------------------------------------------
    def size_entry(
        self,
        symbol: str,
        reference: Decimal,
        stop: Decimal,
        cash: Decimal,
        equity: Decimal,
        measured_spread_bps: float | None = None,
    ) -> int:
        """Plus grande quantité entière respectant cash (avec marge), taille max et risque max."""
        c = self.cfg
        ep1 = self.costs.execution_price(
            Side.BUY, reference, 1, OrderType.MARKET, measured_spread_bps
        )
        if ep1.price <= 0 or stop >= ep1.price:
            return 0
        cash_cap = cash / (1 + Decimal(str(c.cash_buffer_pct)))
        q = int(min(cash_cap, Decimal(str(c.max_position_pct)) * equity) / ep1.price)
        budget = Decimal(str(c.max_risk_per_trade_pct)) * equity
        per_share = ep1.price - stop
        q = min(q, int(budget / per_share)) if per_share > 0 else 0
        while q > 0:
            total = self.costs.estimate_buy_total(symbol, reference, q, measured_spread_bps)
            ok_cash = total <= cash_cap
            ok_risk = self._loss_at_stop(symbol, ep1.price, stop, q) <= budget
            if ok_cash and ok_risk:
                return q
            q -= 1
        return 0

    # --- perte journalière -------------------------------------------------------------
    def update_daily_loss(self, day: DayRiskState, equity: Decimal) -> bool:
        """Bloque la journée si la perte (réalisée + latente) dépasse le seuil. Retourne halted."""
        limit = Decimal(str(self.cfg.max_daily_loss_pct)) * day.start_equity
        if not day.halted and equity - day.start_equity <= -limit:
            day.halted = True
            day.halt_reason = (
                f"perte journalière max atteinte ({money(equity - day.start_equity)} €)"
            )
            log.warning("blocage journalier", extra={"reason": day.halt_reason})
        return day.halted
