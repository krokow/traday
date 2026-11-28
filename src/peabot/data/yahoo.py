"""Implémentation ``DataProvider`` via yfinance (source gratuite NON officielle).

Limites constatées (voir docs/step0_data_findings.md) : 1 min ≈ 8 jours par requête,
données Paris retardées de 15 min, bid/ask absents.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pandas as pd

from peabot.data.provider import DataError, Quote, empty_bars, normalize_ohlcv

log = logging.getLogger(__name__)


# Étendue maximale d'une requête Yahoo par intervalle (constatée : 8 jours en 1 min).
MAX_SPAN = {
    "1m": timedelta(days=7),
    "2m": timedelta(days=55),
    "5m": timedelta(days=55),
    "15m": timedelta(days=55),
    "30m": timedelta(days=55),
    "1h": timedelta(days=700),
}


class YahooProvider:
    name = "yahoo"

    def fetch_bars(
        self, symbol: str, start: datetime, end: datetime, interval: str = "1m"
    ) -> pd.DataFrame:
        span = MAX_SPAN.get(interval)
        if span is None or end - start <= span:
            return self._fetch(symbol, start, end, interval)
        parts, a = [], start
        while a < end:
            b = min(a + span, end)
            parts.append(self._fetch(symbol, a, b, interval))
            a = b
        parts = [x for x in parts if not x.empty]
        if not parts:
            return empty_bars()
        df = pd.concat(parts)
        return df[~df.index.duplicated(keep="last")].sort_index()

    def _fetch(self, symbol: str, start: datetime, end: datetime, interval: str) -> pd.DataFrame:
        import yfinance as yf  # import local : dépendance réseau isolée

        try:
            raw = yf.Ticker(symbol).history(
                start=start.astimezone(UTC),
                end=end.astimezone(UTC),
                interval=interval,
                prepost=False,
                auto_adjust=False,
                actions=False,
                raise_errors=True,
            )
        except Exception as exc:  # yfinance lève des types variés
            msg = str(exc)
            low = msg.lower()
            if "no price data" in low or "possibly delisted" in low or "not available for" in low:
                return empty_bars()
            raise DataError(f"yfinance {symbol} {interval}: {exc}") from exc
        df, rejected = normalize_ohlcv(raw)
        if rejected:
            log.warning("barres incohérentes rejetées", extra={"symbol": symbol, "n": rejected})
        return df.loc[(df.index >= start) & (df.index < end)]

    def get_quote(self, symbol: str) -> Quote | None:
        import yfinance as yf

        try:
            fi = yf.Ticker(symbol).fast_info
            last = float(fi["lastPrice"])
        except Exception as exc:
            raise DataError(f"quote {symbol}: {exc}") from exc
        return Quote(symbol, datetime.now(UTC), last)
