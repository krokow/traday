"""Planification : démarre la séance avant l'ouverture US, l'arrête après la fenêtre,
puis lance l'enregistreur de données. Boucle maison (pas de dépendance), alternative à cron.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta

from peabot.calendar import TradingCalendar
from peabot.live.clock import Clock

log = logging.getLogger(__name__)


def run_scheduler(
    calendar: TradingCalendar,
    clock: Clock,
    run_session: Callable[[], object],
    record: Callable[[], object] | None = None,
    record_delay: timedelta = timedelta(minutes=15),
    max_sessions: int | None = None,
) -> int:
    """Retourne le nombre de séances lancées (utile pour les tests avec ``max_sessions``)."""
    n = 0
    while max_sessions is None or n < max_sessions:
        now = clock.now()
        w = calendar.next_window(now)
        if w is None:
            clock.sleep(6 * 3600)
            continue
        start = w.activity_start - timedelta(minutes=2)
        if now < start:
            log.info(
                "prochaine séance", extra={"day": w.day.isoformat(), "start": start.isoformat()}
            )
            while clock.now() < start:
                clock.sleep(min((start - clock.now()).total_seconds(), 600.0))
        try:
            run_session()
        except Exception:  # une séance qui plante ne doit pas tuer le planificateur
            log.exception("séance interrompue par une erreur")
        n += 1
        if record is not None:
            until = w.exchange_close + record_delay
            while clock.now() < until:
                clock.sleep(min((until - clock.now()).total_seconds(), 600.0))
            try:
                record()
            except Exception:
                log.exception("enregistrement interrompu par une erreur")
        # garantit d'avancer au jour suivant
        while calendar.next_window(clock.now()) == w:
            clock.sleep(600.0)
    return n
