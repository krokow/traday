"""Interface en ligne de commande ``peabot``."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pandas as pd

from peabot.calendar import PARIS, TradingCalendar
from peabot.config import AppConfig, Mode, load_config
from peabot.data.provider import DataProvider
from peabot.data.store import BarStore
from peabot.logging_setup import setup_logging

log = logging.getLogger("peabot")

SYNTH_NOTE = (
    "DONNÉES SYNTHÉTIQUES (marche aléatoire) : démonstration du moteur uniquement, "
    "aucune information sur le marché réel."
)


# --- utilitaires ---------------------------------------------------------------------
def _provider(name: str, seed: int) -> DataProvider:
    if name == "synthetic":
        from peabot.data.synthetic import SyntheticProvider

        return SyntheticProvider(seed=seed)
    from peabot.data.yahoo import YahooProvider

    return YahooProvider()


def _parse_day(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def load_bars(
    cfg: AppConfig,
    interval: str,
    synthetic: bool,
    start: date | None,
    end: date | None,
    proxy: bool = False,
) -> tuple[dict[str, pd.DataFrame], str]:
    if synthetic:
        from peabot.data.synthetic import SyntheticProvider

        prov = SyntheticProvider(seed=cfg.backtest.seed)
        e = end or (datetime.now(PARIS).date() - timedelta(days=1))
        s = start or (e - timedelta(days=90))
        a = datetime.combine(s, datetime.min.time(), tzinfo=PARIS)
        b = datetime.combine(e + timedelta(days=1), datetime.min.time(), tzinfo=PARIS)
        return {sym: prov.fetch_bars(sym, a, b) for sym in cfg.strategy.symbols}, SYNTH_NOTE
    store = BarStore(cfg.paths.proxy_db if proxy else cfg.paths.db)
    a2 = datetime.combine(start, datetime.min.time(), tzinfo=PARIS) if start else None
    b2 = (
        datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=PARIS)
        if end
        else None
    )
    bars = {s: store.load(s, interval, a2, b2) for s in cfg.strategy.symbols}
    n = sum(len(df) for df in bars.values())
    if proxy:
        note = (
            f"PROXY reconstruit (HistData 1 min : indice USD / EURUSD, {n} barres) — pas le prix "
            "réel de l'ETF à Paris. Fidélité mesurée sur le mouvement 15h25→15h45 : voir "
            "`peabot proxy-validate`."
        )
    else:
        note = (
            f"Données réelles enregistrées ({cfg.paths.db}, intervalle {interval}, {n} barres, "
            "source yfinance non officielle)."
        )
    return bars, note


def load_vix(cfg: AppConfig) -> pd.Series | None:
    p = Path(cfg.paths.vix_csv)
    if not p.exists():
        return None
    df = pd.read_csv(p, index_col=0)
    return pd.Series(df.iloc[:, 0].to_numpy(dtype="float64"), index=pd.DatetimeIndex(df.index))


def _emit(text: str, out: str | None) -> None:
    print(text)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text, encoding="utf-8")
        log.info("rapport écrit", extra={"path": out})


# --- commandes -----------------------------------------------------------------------
def cmd_probe(cfg: AppConfig, args: argparse.Namespace) -> int:
    """Étape 0 reproductible : tickers, profondeur 1 min, retard observé."""
    from peabot.data.yahoo import YahooProvider

    prov = YahooProvider()
    now = datetime.now(UTC)
    rc = 0
    for inst in cfg.instruments:
        try:
            df = prov.fetch_bars(inst.symbol, now - timedelta(days=7), now, "1m")
        except Exception as exc:
            print(f"{inst.symbol:10s} ERREUR {exc}")
            rc = 1
            continue
        if df.empty:
            print(f"{inst.symbol:10s} AUCUNE DONNÉE")
            rc = 1
            continue
        first, last = df.index[0], df.index[-1]
        lag = (now - (last.to_pydatetime() + timedelta(minutes=1))).total_seconds() / 60
        delayed = "?"
        try:
            import yfinance as yf

            delayed = str(yf.Ticker(inst.symbol).info.get("exchangeDataDelayedBy"))
        except Exception:
            pass
        print(
            f"{inst.symbol:10s} {len(df):5d} barres 1m  {first.tz_convert(PARIS):%Y-%m-%d %H:%M} → "
            f"{last.tz_convert(PARIS):%Y-%m-%d %H:%M}  dernière barre il y a {lag:.0f} min  "
            f"retard déclaré={delayed} min"
        )
    print("Pendant la séance, « dernière barre il y a X min » mesure le retard réel.")
    return rc


def cmd_record(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.data.recorder import Recorder

    store = BarStore(args.db or cfg.paths.db)
    cal = TradingCalendar(cfg.calendar, cfg.window)
    symbols = args.symbols or [i.symbol for i in cfg.instruments if i.pea_eligible]
    now = datetime.fromisoformat(args.now) if args.now else datetime.now(PARIS)
    rec = Recorder(
        _provider(args.provider, cfg.backtest.seed),
        store,
        cal,
        symbols,
        args.interval,
        args.lookback_days,
    )
    rep = rec.run(now)
    for r in rep.results:
        status = "OK " if r.ok else "ERR"
        print(f"{status} {r.symbol:10s} {r.n_bars:6d} barres  tentatives={r.attempts} {r.message}")
        for g in r.gaps:
            flag = "  !" if g.coverage < 0.8 else "   "
            print(
                f"{flag} {g.day}  couverture fenêtre {g.coverage:6.1%}  manquantes={g.missing:3d}  "
                f"plus long trou={g.longest_gap_minutes} min"
            )
    print(f"Total en base : {store.count()} barres")
    return 0 if rep.ok else 2


def cmd_data_status(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.data.recorder import Recorder

    store = BarStore(cfg.paths.db)
    cal = TradingCalendar(cfg.calendar, cfg.window)
    for sym in store.symbols():
        days = store.days(sym, args.interval)
        print(
            f"{sym}: {len(days)} jours ({days[0] if days else '-'} → {days[-1] if days else '-'})"
        )
        if days:
            rec = Recorder(_provider("synthetic", 0), store, cal, [sym], args.interval)
            for g in rec.gap_reports(sym, days[0], datetime.now(PARIS)):
                print(f"   {g.day} couverture {g.coverage:6.1%} manquantes={g.missing}")
    return 0


def cmd_backtest(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.backtest.benchmarks import benchmarks
    from peabot.backtest.engine import run_backtest
    from peabot.backtest.report import backtest_report
    from peabot.backtest.walkforward import tradable_data_days

    interval = args.interval or cfg.backtest.interval
    start = _parse_day(args.start or cfg.backtest.start)
    end = _parse_day(args.end or cfg.backtest.end)
    bars, note = load_bars(cfg, interval, args.synthetic, start, end, args.proxy)
    if all(df.empty for df in bars.values()):
        print("Aucune donnée. Lancez d'abord `peabot record` (ou utilisez --synthetic).")
        return 1
    res = run_backtest(cfg, bars, interval=interval, keep_events=not args.proxy, vix=load_vix(cfg))
    days = [d for d in tradable_data_days(cfg, bars) if d.isoformat() not in res.skipped_days]
    txt = backtest_report(
        f"Backtest {cfg.strategy.name}",
        res.metrics,
        benchmarks(cfg, bars, days),
        days,
        res.skipped_days,
        note,
    )
    if args.trades:
        txt += "\n## Trades\n\n| Entrée | Sortie | Qté | Prix entrée | Prix sortie | Frais | P&L net | Motif |\n|---|---|---|---|---|---|---|---|\n"
        for t in res.trades:
            txt += (
                f"| {t.entry_ts.astimezone(PARIS):%Y-%m-%d %H:%M} | {t.exit_ts.astimezone(PARIS):%H:%M} "
                f"| {t.quantity} | {t.entry_price} | {t.exit_price} | {t.fees} | {t.pnl_net} | {t.exit_reason} |\n"
            )
    _emit(txt, args.out)
    return 0


def cmd_walkforward(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.backtest.benchmarks import benchmarks
    from peabot.backtest.report import walkforward_report
    from peabot.backtest.walkforward import walk_forward

    interval = args.interval or cfg.backtest.interval
    bars, note = load_bars(
        cfg, interval, args.synthetic, _parse_day(args.start), _parse_day(args.end), args.proxy
    )
    wf = walk_forward(
        cfg, bars, args.train_days, args.test_days, interval=interval, vix=load_vix(cfg)
    )
    _emit(walkforward_report(wf, benchmarks(cfg, bars, wf.oos_days), note), args.out)
    return 0


def cmd_sensitivity(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.backtest.report import sensitivity_report
    from peabot.backtest.walkforward import sensitivity

    interval = args.interval or cfg.backtest.interval
    bars, note = load_bars(
        cfg, interval, args.synthetic, _parse_day(args.start), _parse_day(args.end), args.proxy
    )
    _emit(
        sensitivity_report(sensitivity(cfg, bars, interval=interval, vix=load_vix(cfg)), note),
        args.out,
    )
    return 0


def _run_live(cfg: AppConfig, mode: Mode, args: argparse.Namespace) -> int:
    from peabot.live.clock import RealClock, SimClock
    from peabot.live.factory import build_runner
    from peabot.live.replay import ReplayProvider

    reports = Path(cfg.paths.reports)
    kill = Path(cfg.risk.kill_file)
    if getattr(args, "replay", None):
        day = date.fromisoformat(args.replay)
        cal = TradingCalendar(cfg.calendar, cfg.window)
        w = cal.window(day)
        if w is None:
            print(f"{day} n'est pas une séance tradable : {cal.status(day).reason}")
            return 1
        if args.synthetic:
            from peabot.data.synthetic import SyntheticProvider

            sp = SyntheticProvider(seed=cfg.backtest.seed, vol_per_min=0.0012)
            a = datetime.combine(day, datetime.min.time(), tzinfo=PARIS)
            bars = {s: sp.fetch_bars(s, a, a + timedelta(days=1)) for s in cfg.strategy.symbols}
        else:
            store = BarStore(cfg.paths.db)
            bars = {
                s: store.load(s, "1m", w.activity_start - timedelta(hours=1), w.exchange_close)
                for s in cfg.strategy.symbols
            }
            if all(df.empty for df in bars.values()):
                print(f"Aucune barre enregistrée pour {day}. `peabot record` ou --synthetic.")
                return 1
        clock = SimClock(w.activity_start - timedelta(minutes=1))
        state = Path(cfg.paths.state) / f"replay-{mode.value}-{day.isoformat()}"
        if state.exists() and not args.resume:
            for f in state.iterdir():
                f.unlink()
        runner = build_runner(
            cfg,
            mode,
            ReplayProvider(bars, clock),
            clock,
            state,
            reports,
            expected_delay_seconds=0.0,
            poll_seconds=args.poll or 60.0,
            kill_file=kill,
        )
        runner.s.label = f"replay-{mode.value}"
        res = runner.run_day(day)
    else:
        if mode is not Mode.DRY_RUN:
            print(
                f"Mode {mode.value.upper()} : simulation / instructions manuelles uniquement. "
                "Aucun ordre réel n'est jamais envoyé par ce bot."
            )
        runner = build_runner(
            cfg,
            mode,
            _provider(args.provider, cfg.backtest.seed),
            RealClock(),
            Path(cfg.paths.state) / mode.value,
            reports,
            kill_file=kill,
        )
        res = runner.run_day(_parse_day(getattr(args, "day", None)))
    if res is None:
        print("Pas de séance exécutée (jour fermé ou séance terminée).")
        return 0
    print(
        f"Séance {res.day} : P&L {res.end_equity - res.start_equity} €, {len(res.trades)} trade(s), "
        f"capital {res.end_equity} €" + (f" — BLOQUÉ : {res.halt_reason}" if res.halted else "")
    )
    print(f"Rapport : {reports}/")
    return 0


def cmd_run(cfg: AppConfig, args: argparse.Namespace) -> int:
    return _run_live(cfg, cfg.mode, args)


def cmd_paper(cfg: AppConfig, args: argparse.Namespace) -> int:
    return _run_live(cfg, Mode.PAPER, args)


def cmd_manual(cfg: AppConfig, args: argparse.Namespace) -> int:
    return _run_live(cfg, Mode.MANUAL, args)


def cmd_manual_confirm(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.execution.manual import Confirmation, append_confirmation, read_pending

    state = Path(args.state_dir or Path(cfg.paths.state) / Mode.MANUAL.value)
    pending = read_pending(state)
    if args.order_id not in pending:
        print(
            f"Ordre {args.order_id} inconnu ou déjà confirmé. En attente : {list(pending) or 'aucun'}"
        )
        return 1
    if args.not_filled:
        c = Confirmation(args.order_id, False)
    else:
        if args.qty is None or args.price is None:
            print("--qty et --price sont obligatoires (ou --not-filled).")
            return 1
        c = Confirmation(
            args.order_id, True, int(args.qty), Decimal(args.price), Decimal(args.fees)
        )
    append_confirmation(state, c)
    print(
        f"Confirmation enregistrée pour {args.order_id}. Le bot la prendra en compte au prochain tour."
    )
    return 0


def cmd_manual_pending(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.execution.manual import read_pending

    pending = read_pending(Path(cfg.paths.state) / Mode.MANUAL.value)
    if not pending:
        print("Aucun ordre manuel en attente.")
    for oid, p in pending.items():
        print(
            f"{oid}: {p['side']} {p['quantity']} {p['symbol']} limite={p['limit_price']} ({p['reason']})"
        )
    return 0


def cmd_kill(cfg: AppConfig, args: argparse.Namespace) -> int:
    p = Path(cfg.risk.kill_file)
    p.write_text(f"kill demandé le {datetime.now(PARIS).isoformat()}\n", encoding="utf-8")
    print(f"KILL SWITCH ACTIVÉ ({p}) : plus aucune entrée, positions soldées au prochain tour.")
    return 0


def cmd_unkill(cfg: AppConfig, args: argparse.Namespace) -> int:
    p = Path(cfg.risk.kill_file)
    if p.exists():
        p.unlink()
        print("Kill switch désactivé.")
    else:
        print("Kill switch déjà inactif.")
    return 0


def cmd_report(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.journal import Journal, daily_report

    mode = args.mode or Mode.PAPER.value
    db = Path(args.state_dir or Path(cfg.paths.state) / mode) / "journal.sqlite"
    if not db.exists():
        print(f"Aucun journal trouvé ({db}).")
        return 1
    day = _parse_day(args.day) or datetime.now(PARIS).date()
    _emit(daily_report(Journal(db), day), args.out)
    return 0


def cmd_calendar(cfg: AppConfig, args: argparse.Namespace) -> int:
    cal = TradingCalendar(cfg.calendar, cfg.window)
    d = _parse_day(args.start) or datetime.now(PARIS).date()
    for _ in range(args.days):
        st = cal.status(d)
        if st.window:
            w = st.window
            print(
                f"{d} {d:%a}  activité {w.activity_start:%H:%M}  ouverture US {w.us_open:%H:%M}  "
                f"entrées → {w.entry_cutoff:%H:%M}  sortie forcée {w.force_exit:%H:%M}"
                + ("  (demi-séance)" if w.half_day else "")
            )
        else:
            print(f"{d} {d:%a}  — pas de trading : {st.reason}")
        d += timedelta(days=1)
    return 0


def cmd_schedule(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.live.clock import RealClock
    from peabot.live.scheduler import run_scheduler

    mode = Mode(args.mode) if args.mode else cfg.mode
    cal = TradingCalendar(cfg.calendar, cfg.window)

    def session() -> object:
        return _run_live(cfg, mode, argparse.Namespace(provider="yahoo", day=None, replay=None))

    def record() -> object:
        ns = argparse.Namespace(
            db=None, symbols=None, now=None, provider="yahoo", interval="1m", lookback_days=7
        )
        return cmd_record(cfg, ns)

    run_scheduler(cal, RealClock(), session, record if not args.no_record else None)
    return 0


def cmd_histdata_download(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.data.histdata import HistDataCache

    c = HistDataCache(cfg.paths.histdata)
    missing = c.download(
        ["SPXUSD", "NSXUSD", "EURUSD"], args.start_year, datetime.now(PARIS).date()
    )
    print("Téléchargement terminé." if not missing else f"Fichiers manquants : {missing}")
    _download_vix(cfg)
    return 0 if not missing else 2


def _download_vix(cfg: AppConfig) -> None:
    try:
        import yfinance as yf

        v = yf.Ticker("^VIX").history(period="max", interval="1d")["Close"]
    except Exception as exc:
        print(f"VIX non téléchargé : {exc}")
        return
    v.index = pd.DatetimeIndex(v.index.date)
    Path(cfg.paths.vix_csv).parent.mkdir(parents=True, exist_ok=True)
    v.to_csv(cfg.paths.vix_csv)
    print(f"VIX journalier : {len(v)} jours -> {cfg.paths.vix_csv}")


def cmd_proxy_build(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.data.histdata import HistDataCache
    from peabot.data.proxy import PROXY_MAP, build_proxy

    c = HistDataCache(cfg.paths.histdata)
    today = datetime.now(PARIS).date()
    symbols = args.symbols or [s for s in PROXY_MAP if s in cfg.whitelist]
    idx = {p: c.load(p, args.start_year, today) for p in {PROXY_MAP[s] for s in symbols}}
    fx = c.load("EURUSD", args.start_year, today)
    for r in build_proxy(idx, fx, BarStore(cfg.paths.proxy_db), symbols, BarStore(cfg.paths.db)):
        print(f"{r.symbol}: {r.days} séances, {r.bars} barres, échelle {r.scale:.6g}")
    return 0


def cmd_proxy_validate(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.data.proxy import PROXY_MAP, validate_proxy

    prox, real = BarStore(cfg.paths.proxy_db), BarStore(cfg.paths.db)
    for s in PROXY_MAP:
        v = validate_proxy(prox.load(s, "1m"), real.load(s, "1m"), s)
        if v is None:
            print(f"{s}: recouvrement insuffisant avec les vraies barres (lancez `peabot record`)")
            continue
        print(
            f"{s}: {v.days} séances communes, corr. rendements 1 min {v.corr_1m:.3f}, "
            f"corr. mouvement 15h25→15h45 {v.corr_open_move:.4f}, écart-type de l'écart "
            f"{v.tracking_bps:.1f} pb, bêta {v.beta_open_move:.3f}"
        )
    return 0


def cmd_open_effect(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.research.report import open_effect_report

    bars, note = load_bars(
        cfg, "1m", False, _parse_day(args.start), _parse_day(args.end), not args.real
    )
    sym = cfg.strategy.symbols[0]
    txt = open_effect_report(cfg, bars[sym], sym, load_vix(cfg), args.cost_bps, note)
    _emit(txt, args.out)
    return 0


def cmd_daily_download(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.research.daily_report import download_daily

    for k, n in download_daily(args.folder).items():
        print(f"{k}: {n} jours")
    return 0


def cmd_daily_study(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.research.daily_report import study, study_report

    df = study(cfg, args.folder)
    _emit(study_report(df, cfg.fees.profile), args.out)
    return 0


def cmd_daily_signal(cfg: AppConfig, args: argparse.Namespace) -> int:
    from peabot.research.daily_report import daily_signal

    s = daily_signal(args.folder, args.symbol)
    mom = "n/a" if s.momentum_12m is None else f"{s.momentum_12m:+.1%}"
    print(f"{s.symbol} — dernière clôture {s.date} : {s.close:.2f} €")
    print(
        f"  Momentum 12 mois (fin du dernier mois terminé) : {mom} -> "
        + ("RESTER / ÊTRE INVESTI" if s.momentum_invested else "RESTER / PASSER EN CASH")
    )
    sma = "n/a" if s.sma200 is None else f"{s.sma200:.2f} €"
    print(
        f"  Moyenne 200 jours : {sma} (cours {'au-dessus' if s.above_sma200 else 'en dessous'})"
        " — information seulement"
    )
    print("  Aucun ordre n'est passé. Règle à appliquer à la main, une fois par mois au plus.")
    return 0


# --- parseur -------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="peabot", description="Bot PEA (simulation / semi-automatique)"
    )
    p.add_argument("--config", default="config/default.yaml")
    p.add_argument("--log-level", default="INFO")
    p.add_argument("--no-log-file", action="store_true")
    # mêmes options acceptées après la sous-commande (ex. `peabot backtest --config x.yaml`)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default=argparse.SUPPRESS)
    common.add_argument("--log-level", default=argparse.SUPPRESS)
    common.add_argument("--no-log-file", action="store_true", default=argparse.SUPPRESS)
    subparsers = p.add_subparsers(dest="cmd", required=True)

    class _Sub:
        def add_parser(self, name: str, **kw: object) -> argparse.ArgumentParser:
            return subparsers.add_parser(name, parents=[common], **kw)  # type: ignore[arg-type]

    sub = _Sub()

    sub.add_parser("probe", help="vérifie les tickers Yahoo et le retard des données")

    r = sub.add_parser("record", help="enregistre les barres 1 min en SQLite (cron)")
    r.add_argument("--provider", choices=["yahoo", "synthetic"], default="yahoo")
    r.add_argument("--symbols", nargs="*")
    r.add_argument("--interval", default="1m")
    r.add_argument("--lookback-days", type=int, default=14, help="Yahoo garde ~30 j de 1 min")
    r.add_argument("--db")
    r.add_argument("--now", help="horodatage ISO (tests)")

    ds = sub.add_parser("data-status", help="couverture des données enregistrées")
    ds.add_argument("--interval", default="1m")

    def common_bt(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--start")
        sp.add_argument("--end")
        sp.add_argument("--interval")
        sp.add_argument("--synthetic", action="store_true", help="données synthétiques (démo)")
        sp.add_argument("--proxy", action="store_true", help="proxy long HistData (2010 →)")
        sp.add_argument("--out", help="fichier Markdown de sortie")

    b = sub.add_parser("backtest", help="backtest avec coûts réels")
    common_bt(b)
    b.add_argument("--trades", action="store_true", help="liste des trades")
    wf = sub.add_parser("walkforward", help="validation walk-forward + benchmarks")
    common_bt(wf)
    wf.add_argument("--train-days", type=int)
    wf.add_argument("--test-days", type=int)
    se = sub.add_parser("sensitivity", help="sensibilité aux frais et au spread")
    common_bt(se)

    for name, helptext in [
        ("run", "séance selon le mode de la config (dry_run par défaut)"),
        ("paper", "séance en paper trading (simulation explicite)"),
        ("manual", "séance semi-automatique (ordres à passer à la main)"),
    ]:
        sp = sub.add_parser(name, help=helptext)
        sp.add_argument("--provider", choices=["yahoo", "synthetic"], default="yahoo")
        sp.add_argument("--day")
        sp.add_argument("--replay", help="rejoue une date enregistrée (YYYY-MM-DD) en accéléré")
        sp.add_argument(
            "--synthetic", action="store_true", help="avec --replay : données synthétiques"
        )
        sp.add_argument("--poll", type=float, help="pas de l'horloge simulée en secondes (rejeu)")
        sp.add_argument("--resume", action="store_true", help="rejeu : reprend l'état existant")

    mc = sub.add_parser("manual-confirm", help="confirme l'exécution réelle d'un ordre manuel")
    mc.add_argument("order_id")
    mc.add_argument("--qty", type=int)
    mc.add_argument("--price")
    mc.add_argument("--fees", default="0")
    mc.add_argument("--not-filled", action="store_true")
    mc.add_argument("--state-dir")
    sub.add_parser("manual-pending", help="liste les ordres manuels en attente")

    sub.add_parser("kill", help="active le kill switch (fichier KILL)")
    sub.add_parser("unkill", help="désactive le kill switch")

    rp = sub.add_parser("report", help="rapport quotidien depuis le journal")
    rp.add_argument("--day")
    rp.add_argument("--mode", choices=[m.value for m in Mode])
    rp.add_argument("--state-dir")
    rp.add_argument("--out")

    c = sub.add_parser("calendar", help="fenêtres de trading des prochains jours")
    c.add_argument("--start")
    c.add_argument("--days", type=int, default=10)

    hd = sub.add_parser("histdata-download", help="historique 1 min HistData (2010 →) + VIX")
    hd.add_argument("--start-year", type=int, default=2010)
    pb = sub.add_parser("proxy-build", help="construit le proxy EUR des ETF (SQLite)")
    pb.add_argument("--start-year", type=int, default=2010)
    pb.add_argument("--symbols", nargs="*")
    sub.add_parser("proxy-validate", help="compare proxy et vraies barres Yahoo")
    oe = sub.add_parser("open-effect", help="étude statistique de l'effet d'ouverture US")
    oe.add_argument("--start")
    oe.add_argument("--end")
    oe.add_argument("--real", action="store_true", help="vraies barres Yahoo au lieu du proxy")
    oe.add_argument("--cost-bps", type=float, nargs="*", help="coûts aller-retour à tester (pb)")
    oe.add_argument("--out")

    dd = sub.add_parser("daily-download", help="historiques journaliers longs (Yahoo)")
    dd.add_argument("--folder", default="data/daily")
    dst = sub.add_parser("daily-study", help="étude des stratégies à faible fréquence")
    dst.add_argument("--folder", default="data/daily")
    dst.add_argument("--out")
    dsg = sub.add_parser("daily-signal", help="état du filtre momentum 12 mois (information)")
    dsg.add_argument("--folder", default="data/daily")
    dsg.add_argument("--symbol", default="PUST.PA")

    sc = sub.add_parser("schedule", help="boucle permanente : séance quotidienne + enregistrement")
    sc.add_argument("--mode", choices=[m.value for m in Mode])
    sc.add_argument("--no-record", action="store_true")
    return p


COMMANDS = {
    "probe": cmd_probe,
    "record": cmd_record,
    "data-status": cmd_data_status,
    "backtest": cmd_backtest,
    "walkforward": cmd_walkforward,
    "sensitivity": cmd_sensitivity,
    "run": cmd_run,
    "paper": cmd_paper,
    "manual": cmd_manual,
    "manual-confirm": cmd_manual_confirm,
    "manual-pending": cmd_manual_pending,
    "kill": cmd_kill,
    "unkill": cmd_unkill,
    "report": cmd_report,
    "calendar": cmd_calendar,
    "schedule": cmd_schedule,
    "histdata-download": cmd_histdata_download,
    "proxy-build": cmd_proxy_build,
    "proxy-validate": cmd_proxy_validate,
    "open-effect": cmd_open_effect,
    "daily-download": cmd_daily_download,
    "daily-study": cmd_daily_study,
    "daily-signal": cmd_daily_signal,
}


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = load_config(args.config)
    setup_logging(None if args.no_log_file else cfg.paths.logs, getattr(logging, args.log_level))
    return COMMANDS[args.cmd](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
