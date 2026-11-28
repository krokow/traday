"""Cœur de session : relie stratégie, RiskEngine, broker et journal.

Le MÊME code est utilisé en backtest, en paper et en mode manuel, afin que les règles
(anti look-ahead, risque, PEA, sortie forcée) soient identiques partout.

Séquence par barre (``ts`` = début de barre, ``interval`` = durée) :

1. ``on_bar_open(bar)`` à l'instant ``ts`` : seul ``bar.open`` est connu. Les ordres décidés à
   la clôture de la barre précédente sont exécutés à ce prix (+ coûts).
2. ``on_bar_close(bar)`` à l'instant ``ts + interval`` : stops/objectifs vérifiés sur la barre,
   perte journalière, puis la stratégie voit la barre clôturée et peut émettre des signaux,
   qui ne seront exécutés qu'à l'ouverture de la barre suivante.
3. ``on_clock(now)`` : kill switch et sortie forcée à l'heure limite, au dernier prix connu.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal

from peabot.calendar import SessionWindow
from peabot.config import AppConfig
from peabot.execution.broker import Broker
from peabot.execution.costs import CostModel
from peabot.execution.manual import ManualBroker
from peabot.journal import Journal
from peabot.models import (
    Bar,
    Fill,
    MarketSnapshot,
    Order,
    OrderStatus,
    OrderType,
    Side,
    Trade,
    money,
    to_dec,
)
from peabot.risk.engine import DayRiskState, RiskContext, RiskEngine
from peabot.strategy.base import Signal, SignalAction, Strategy, StrategyContext

log = logging.getLogger(__name__)
ZERO = Decimal("0")


@dataclass
class PendingOrder:
    order: Order
    stop: Decimal | None = None
    target_r: float | None = None
    decided_at: datetime | None = None


@dataclass
class OpenTrade:
    symbol: str
    quantity: int
    entry_ts: datetime
    entry_price: Decimal
    cost_total: Decimal  # cash décaissé, frais inclus
    fees: Decimal
    spread: Decimal
    slippage: Decimal
    stop: Decimal | None
    target: Decimal | None
    entry_bar_ts: datetime


@dataclass
class DayResult:
    day: str
    start_equity: Decimal
    end_equity: Decimal
    trades: list[Trade] = field(default_factory=list)
    halted: bool = False
    halt_reason: str = ""


class TradingSession:
    def __init__(
        self,
        cfg: AppConfig,
        strategy: Strategy,
        broker: Broker | None,
        risk: RiskEngine,
        costs: CostModel,
        journal: Journal,
        interval: timedelta = timedelta(minutes=1),
    ) -> None:
        self.cfg = cfg
        self.strategy = strategy
        self.broker = broker  # None = dry-run : aucune exécution
        self.risk = risk
        self.costs = costs
        self.journal = journal
        self.interval = interval
        self._seq = 0
        self.window: SessionWindow | None = None
        self.day: DayRiskState | None = None
        self.bars: dict[str, list[Bar]] = defaultdict(list)
        self.snapshots: dict[str, MarketSnapshot] = {}
        self.pending: list[PendingOrder] = []
        self.open_trades: dict[str, OpenTrade] = {}
        self.manual_meta: dict[str, PendingOrder] = {}
        self.day_trades: list[Trade] = []
        self.forced_exit_done = False
        self.kill_handled = False

    # --- utilitaires -------------------------------------------------------------
    @property
    def dry_run(self) -> bool:
        return self.broker is None

    def _next_id(self, now: datetime) -> str:
        self._seq += 1
        day = self.window.day.strftime("%Y%m%d") if self.window else now.strftime("%Y%m%d")
        return f"{day}-{self._seq:04d}"

    def _cash(self) -> Decimal:
        if self.broker is None:
            return money(Decimal(str(self.cfg.risk.initial_capital)))
        return self.broker.get_cash()

    def _positions(self) -> dict[str, int]:
        if self.broker is None:
            return {}
        return {s: p.quantity for s, p in self.broker.get_positions().items()}

    def positions_qty(self) -> dict[str, int]:
        return self._positions()

    def warmup(self, bar: Bar) -> None:
        """Rejoue une barre passée dans la stratégie SANS exécution (reprise après redémarrage)."""
        assert self.window is not None and self.day is not None
        self.bars[bar.symbol].append(bar)
        ctx = StrategyContext(
            bar=bar,
            bars=tuple(self.bars[bar.symbol]),
            window=self.window,
            interval=self.interval,
            position_qty=self._positions().get(bar.symbol, 0),
            entries_today=self.day.entries,
            order_pending=True,  # aucun signal d'entrée pendant le préchauffage
        )
        self.strategy.on_bar(ctx)
        self.strategy.diagnostics.clear()

    def equity(self) -> Decimal:
        if self.broker is None:
            return self._cash()
        val = self.broker.get_cash()
        for s, p in self.broker.get_positions().items():
            snap = self.snapshots.get(s)
            val += (snap.reference if snap else p.avg_price) * p.quantity
        return money(val)

    def _push_snapshot(self, snap: MarketSnapshot) -> None:
        self.snapshots[snap.symbol] = snap
        upd = getattr(self.broker, "update_market", None)
        if upd is not None:
            upd(snap)

    def _ctx(self, now: datetime, symbol: str) -> RiskContext:
        assert self.window is not None and self.day is not None
        positions = self.broker.get_positions() if self.broker else {}
        return RiskContext(
            now=now,
            window=self.window,
            cash=self._cash(),
            equity=self.equity(),
            positions=positions,
            snapshot=self.snapshots.get(symbol),
            day=self.day,
            kill_active=self.risk.kill_active(),
        )

    # --- cycle de vie ------------------------------------------------------------
    def start_day(self, window: SessionWindow) -> None:
        self.window = window
        self.day = DayRiskState(window.day, self.equity())
        self.bars = defaultdict(list)
        self.pending = []
        self.day_trades = []
        self.forced_exit_done = False
        self.kill_handled = False
        self.strategy.start_day(window)
        self.journal.event(
            window.activity_start,
            "session_start",
            us_open=window.us_open.isoformat(),
            trading_start=window.trading_start.isoformat(),
            entry_cutoff=window.entry_cutoff.isoformat(),
            force_exit=window.force_exit.isoformat(),
            equity=str(self.day.start_equity),
            mode="dry_run" if self.dry_run else type(self.broker).__name__,
        )

    def _cancel_manual(self, now: datetime) -> None:
        if isinstance(self.broker, ManualBroker):
            for oid in list(self.broker.pending):
                self.journal.event(now, "manual_cancel_requested", order_id=oid)
                self.broker.cancel_order(oid)

    def end_day(self, now: datetime) -> DayResult:
        assert self.window is not None and self.day is not None
        self._cancel_manual(now)
        if not self.cfg.risk.allow_overnight and self._positions():
            self.flatten(now, "fin de journée (filet de sécurité)")
        for p in self.pending:
            self.journal.event(now, "order_cancelled", p.order.symbol, reason="fin de journée")
        self.pending = []
        res = DayResult(
            self.window.day.isoformat(),
            self.day.start_equity,
            self.equity(),
            list(self.day_trades),
            self.day.halted,
            self.day.halt_reason,
        )
        self.journal.event(
            now,
            "session_end",
            equity=str(res.end_equity),
            pnl=str(res.end_equity - res.start_equity),
            trades=len(res.trades),
        )
        return res

    # --- événements de marché -----------------------------------------------------
    def on_bar_open(self, bar: Bar, now: datetime | None = None) -> None:
        now = now or bar.ts
        prev = self.bars[bar.symbol][-1].close if self.bars[bar.symbol] else None
        o = to_dec(bar.open)
        self._push_snapshot(
            MarketSnapshot(
                bar.symbol,
                bar.ts,
                o,
                o,
                o,
                o,
                bar.ts,
                prev_close=to_dec(prev) if prev else None,
            )
        )
        self.on_clock(now)
        self._execute_pending(bar.symbol, now)

    def on_bar_close(self, bar: Bar, now: datetime | None = None) -> None:
        assert self.window is not None and self.day is not None
        end = bar.ts + self.interval
        now = now or end
        prev = self.bars[bar.symbol][-1].close if self.bars[bar.symbol] else None
        self.bars[bar.symbol].append(bar)
        self._push_snapshot(
            MarketSnapshot(
                bar.symbol,
                end,
                to_dec(bar.close),
                to_dec(bar.high),
                to_dec(bar.low),
                to_dec(bar.open),
                end,
                prev_close=to_dec(prev) if prev else None,
            )
        )
        self._poll_manual(now)
        self._protective_exits(bar, now)
        halted = self.broker is not None and self.risk.update_daily_loss(self.day, self.equity())
        if halted and self._positions():
            self.flatten(now, self.day.halt_reason)
        self._run_strategy(bar, now)
        self.on_clock(now)

    def on_clock(self, now: datetime) -> None:
        assert self.window is not None and self.day is not None
        self._poll_manual(now)
        if self.risk.kill_active() and not self.kill_handled:
            self.kill_handled = True
            self.day.halted = True
            self.day.halt_reason = "kill switch"
            self.journal.event(now, "kill_switch", reason="fichier KILL détecté")
            self.pending = []
            self.flatten(now, "kill switch")
        if (
            now >= self.window.force_exit
            and not self.forced_exit_done
            and not self.cfg.risk.allow_overnight
        ):
            self.forced_exit_done = True
            self.pending = []
            self._cancel_manual(now)
            if self._positions():
                self.flatten(now, "sortie forcée (heure limite)")

    # --- exécution -----------------------------------------------------------------
    def flatten(self, now: datetime, reason: str) -> None:
        if self.broker is None:
            return
        if isinstance(self.broker, ManualBroker):
            for oid in list(self.broker.pending):
                self.broker.cancel_order(oid)
        for sym, qty in self._positions().items():
            o = Order(
                self._next_id(now),
                sym,
                Side.SELL,
                qty,
                OrderType.MARKET,
                reason=reason,
                created_at=now,
            )
            self._submit(o, now)

    def _execute_pending(self, symbol: str, now: datetime) -> None:
        assert self.window is not None and self.day is not None
        keep: list[PendingOrder] = []
        for p in self.pending:
            if p.order.symbol != symbol:
                keep.append(p)
                continue
            o = p.order
            if o.side is Side.BUY:
                # revalidation à l'instant d'exécution (fenêtre, kill, blocage)
                if not self.window.can_enter(now) or self.day.halted or self.risk.kill_active():
                    self.journal.event(
                        now,
                        "order_cancelled",
                        symbol,
                        order_id=o.order_id,
                        reason="conditions d'entrée plus remplies à l'exécution",
                    )
                    continue
                snap = self.snapshots.get(symbol)
                if snap is not None and p.stop is not None:
                    # redimensionnement au prix d'ouverture, connu à cet instant (pas de look-ahead)
                    q = self.risk.size_entry(
                        symbol,
                        snap.reference,
                        p.stop,
                        self._cash(),
                        self.equity(),
                        snap.measured_spread_bps,
                    )
                    if q < o.quantity:
                        self.journal.event(
                            now,
                            "order_resized",
                            symbol,
                            order_id=o.order_id,
                            planned=o.quantity,
                            qty=q,
                        )
                    if q <= 0:
                        continue
                    o = Order(
                        o.order_id,
                        o.symbol,
                        o.side,
                        min(q, o.quantity),
                        o.order_type,
                        o.limit_price,
                        o.stop_price,
                        o.reason,
                        now,
                    )
            o = Order(
                o.order_id,
                o.symbol,
                o.side,
                o.quantity,
                o.order_type,
                o.limit_price,
                o.stop_price,
                o.reason,
                now,
            )
            self._submit(o, now, p)
        self.pending = keep

    def _submit(self, o: Order, now: datetime, meta: PendingOrder | None = None) -> None:
        ctx = self._ctx(now, o.symbol)
        decision = (
            self.risk.check(o, ctx, meta.stop if meta else None)
            if o.side is Side.BUY
            else (self.risk.check(o, ctx))
        )
        if not decision.approved:
            self.journal.event(
                now,
                "risk_rejected",
                o.symbol,
                order_id=o.order_id,
                side=o.side.value,
                qty=o.quantity,
                reasons=list(decision.reasons),
            )
            return
        if self.broker is None:
            self.journal.event(
                now,
                "dry_run_order",
                o.symbol,
                order_id=o.order_id,
                side=o.side.value,
                qty=o.quantity,
                reason=o.reason,
            )
            return
        res = self.broker.place_order(o)
        self.journal.event(
            now,
            "order",
            o.symbol,
            order_id=o.order_id,
            side=o.side.value,
            qty=o.quantity,
            type=o.order_type.value,
            status=res.status.value,
            price=str(res.fill_price),
            message=res.message,
            reason=o.reason,
        )
        if res.status is OrderStatus.FILLED:
            assert res.fill_price is not None
            fill = Fill(
                o.order_id,
                o.symbol,
                o.side,
                res.filled_qty,
                res.fill_price,
                res.fees,
                res.spread_cost,
                res.slippage_cost,
                o.created_at or now,
                o.reason,
            )
            self._on_fill(fill, meta)
        elif res.status is OrderStatus.PENDING_MANUAL and meta is not None:
            self.manual_meta[o.order_id] = meta

    def _poll_manual(self, now: datetime) -> None:
        if isinstance(self.broker, ManualBroker):
            for f in self.broker.refresh():
                self._on_fill(f, self.manual_meta.pop(f.order_id, None))

    def _on_fill(self, f: Fill, meta: PendingOrder | None) -> None:
        assert self.day is not None
        self.journal.fill(f)
        if f.side is Side.BUY:
            self.day.entries += 1
            stop = meta.stop if meta else None
            target = None
            if meta and meta.target_r and stop is not None and f.price > stop:
                target = to_dec(f.price + Decimal(str(meta.target_r)) * (f.price - stop))
            cost = money(f.price * f.quantity + f.fees)
            bar_ts = f.ts  # en simulation : début de la barre d'exécution
            self.open_trades[f.symbol] = OpenTrade(
                f.symbol,
                f.quantity,
                f.ts,
                f.price,
                cost,
                f.fees,
                f.spread_cost,
                f.slippage_cost,
                stop,
                target,
                bar_ts,
            )
            self.journal.event(
                f.ts,
                "position_opened",
                f.symbol,
                qty=f.quantity,
                price=str(f.price),
                stop=str(stop),
                target=str(target),
            )
            return
        ot = self.open_trades.get(f.symbol)
        if ot is None:
            return
        share = Decimal(f.quantity) / Decimal(ot.quantity)
        pnl = money(f.price * f.quantity - f.fees - ot.cost_total * share)
        trade = Trade(
            f.symbol,
            f.quantity,
            ot.entry_ts,
            ot.entry_price,
            f.ts,
            f.price,
            money(ot.fees * share + f.fees),
            money(ot.spread * share + f.spread_cost),
            money(ot.slippage * share + f.slippage_cost),
            pnl,
            f.reason,
        )
        self.day.realized_pnl += pnl
        self.day_trades.append(trade)
        self.journal.trade(trade)
        self.journal.event(f.ts, "position_closed", f.symbol, pnl=str(pnl), reason=f.reason)
        if f.quantity >= ot.quantity:
            del self.open_trades[f.symbol]
        else:
            ot.quantity -= f.quantity
            ot.cost_total -= ot.cost_total * share

    def _protective_exits(self, bar: Bar, now: datetime) -> None:
        ot = self.open_trades.get(bar.symbol)
        qty = self._positions().get(bar.symbol, 0)
        if ot is None or qty <= 0:
            return
        if isinstance(self.broker, ManualBroker) and self.broker.has_pending(bar.symbol):
            return
        manual = isinstance(self.broker, ManualBroker)
        if ot.stop is not None and to_dec(bar.low) <= ot.stop:
            # manuel : le seuil est déjà franchi -> instruction de vente immédiate (limite)
            otype = OrderType.MARKET if manual else OrderType.STOP
            o = Order(
                self._next_id(now),
                bar.symbol,
                Side.SELL,
                qty,
                otype,
                stop_price=ot.stop,
                reason="stop",
                created_at=now if manual else bar.ts,
            )
            self._submit(o, now)
            return
        # objectif : pas sur la barre d'entrée (ordre intrabarre inconnu -> hypothèse prudente)
        if ot.target is not None and bar.ts > ot.entry_bar_ts and to_dec(bar.high) >= ot.target:
            otype = OrderType.MARKET if manual else OrderType.LIMIT
            o = Order(
                self._next_id(now),
                bar.symbol,
                Side.SELL,
                qty,
                otype,
                limit_price=None if manual else ot.target,
                reason="objectif",
                created_at=now if manual else bar.ts,
            )
            self._submit(o, now)

    def _run_strategy(self, bar: Bar, now: datetime) -> None:
        assert self.window is not None and self.day is not None
        sym = bar.symbol
        pending_sym = any(p.order.symbol == sym for p in self.pending) or (
            isinstance(self.broker, ManualBroker) and self.broker.has_pending(sym)
        )
        ctx = StrategyContext(
            bar=bar,
            bars=tuple(self.bars[sym]),
            window=self.window,
            interval=self.interval,
            position_qty=self._positions().get(sym, 0),
            entries_today=self.day.entries,
            order_pending=pending_sym,
        )
        signals = self.strategy.on_bar(ctx)
        for msg in self.strategy.diagnostics:
            self.journal.event(now, "strategy_note", sym, note=msg)
        self.strategy.diagnostics.clear()
        for s in signals:
            self._handle_signal(s, now)

    def _handle_signal(self, s: Signal, now: datetime) -> None:
        self.journal.event(
            now,
            "signal",
            s.symbol,
            action=s.action.value,
            ref=s.reference,
            stop=s.stop,
            target_r=s.target_r,
            reason=s.reason,
        )
        if s.action is SignalAction.EXIT:
            qty = self._positions().get(s.symbol, 0)
            if qty > 0:
                o = Order(
                    self._next_id(now), s.symbol, Side.SELL, qty, reason=s.reason, created_at=now
                )
                self.pending.append(PendingOrder(o, decided_at=now))
            return
        if s.stop is None:
            self.journal.event(now, "risk_rejected", s.symbol, reasons=["signal sans stop"])
            return
        stop = to_dec(s.stop)
        snap = self.snapshots.get(s.symbol)
        ref = snap.reference if snap else to_dec(s.reference)
        qty = self.risk.size_entry(
            s.symbol,
            ref,
            stop,
            self._cash(),
            self.equity(),
            snap.measured_spread_bps if snap else None,
        )
        if qty <= 0:
            self.journal.event(
                now, "risk_rejected", s.symbol, reasons=["taille calculée nulle (risque/cash)"]
            )
            return
        o = Order(self._next_id(now), s.symbol, Side.BUY, qty, reason=s.reason, created_at=now)
        decision = self.risk.check(o, self._ctx(now, s.symbol), stop)
        self.journal.event(
            now,
            "risk_decision",
            s.symbol,
            order_id=o.order_id,
            qty=qty,
            approved=decision.approved,
            reasons=list(decision.reasons),
        )
        if decision.approved:
            # exécution au plus tôt à l'ouverture de la barre suivante (anti look-ahead)
            self.pending.append(PendingOrder(o, stop, s.target_r, now))
