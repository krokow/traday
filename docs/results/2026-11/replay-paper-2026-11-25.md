# Rapport peabot — 2026-11-25

* Trades : 1
* P&L net (frais inclus) : -36.10 €
* Frais de courtage : 22.03 €
* Événements journalisés : 10

## Trades

| Symbole | Qté | Entrée | Prix | Sortie | Prix | Frais | P&L net | Motif |
|---|---|---|---|---|---|---|---|---|
| PSP5.PA | 39 | 16:00 | 56.7155 | 17:25 | 56.3546 | 22.03 | -36.10 | sortie forcée (heure limite) |

## Décisions

* `15:15:00` **session_start**  us_open=2026-11-25T15:30:00+01:00; trading_start=2026-11-25T15:30:00+01:00; entry_cutoff=2026-11-25T17:20:00+01:00; force_exit=2026-11-25T17:25:00+01:00; equity=10000.00; mode=PaperBroker
* `15:45:00` **strategy_note** PSP5.PA note=PSP5.PA: plage 56.0500–56.6400 (105.3 bps, 15 barres)
* `15:59:00` **signal** PSP5.PA action=ENTER_LONG; ref=56.66999816894531; stop=56.03878923721314; target_r=1.5; reason=cassure du haut de plage 56.6400 (clôture 56.6700)
* `15:59:00` **risk_decision** PSP5.PA order_id=20261125-0001; qty=40; approved=True; reasons=[]
* `16:00:00` **order_resized** PSP5.PA order_id=20261125-0001; planned=40; qty=39
* `16:00:00` **order** PSP5.PA order_id=20261125-0001; side=BUY; qty=39; type=MARKET; status=FILLED; price=56.7155; message=exécuté (simulation); reason=cassure du haut de plage 56.6400 (clôture 56.6700)
* `16:00:00` **position_opened** PSP5.PA qty=39; price=56.7155; stop=56.0388; target=57.7306
* `17:25:00` **order** PSP5.PA order_id=20261125-0002; side=SELL; qty=39; type=MARKET; status=FILLED; price=56.3546; message=exécuté (simulation); reason=sortie forcée (heure limite)
* `17:25:00` **position_closed** PSP5.PA pnl=-36.10; reason=sortie forcée (heure limite)
* `17:25:00` **session_end**  equity=9963.90; pnl=-36.10; trades=1
