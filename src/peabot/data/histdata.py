"""Historique 1 min gratuit HistData.com (fichiers annuels) : S&P 500, Nasdaq-100, EUR/USD.

Format ASCII M1 : ``AAAAMMJJ HHMMSS;open;high;low;close;volume``, horodatage en « EST sans
heure d'été » (UTC−5 fixe) selon la documentation HistData — vérifié par ``check_timezone``.
Téléchargement : la page d'un fichier fournit un jeton ``tk`` à renvoyer en POST à ``/get.php``.
L'année en cours n'existe qu'en fichiers mensuels.
"""

from __future__ import annotations

import io
import logging
import re
import time
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pandas as pd

from peabot.data.provider import empty_bars

log = logging.getLogger(__name__)

SITE = "https://www.histdata.com"
PAIRS = {"SPX": "SPXUSD", "NSX": "NSXUSD", "EURUSD": "EURUSD"}
UA = "Mozilla/5.0 (peabot research)"
EST_FIXED_OFFSET = pd.Timedelta(hours=5)  # EST sans heure d'été -> UTC


def page_url(pair: str, period: str) -> str:
    if len(period) == 6:  # AAAAMM : fichier mensuel
        return f"{SITE}/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes/{pair.lower()}/{period[:4]}/{int(period[4:])}"
    return f"{SITE}/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes/{pair.lower()}/{period}"


def _http(url: str, data: dict[str, str] | None = None, referer: str | None = None) -> bytes:
    body = urllib.parse.urlencode(data).encode() if data else None
    headers = {"User-Agent": UA}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as r:
        out: bytes = r.read()
        return out


def download_zip(pair: str, period: str, http: Callable[..., bytes] = _http) -> bytes:
    url = page_url(pair, period)
    html = http(url).decode("utf-8", "replace")
    m = re.search(r'name="tk" id="tk" value="([0-9a-f]+)"', html)
    if not m:
        raise RuntimeError(f"jeton introuvable pour {pair} {period} (fichier inexistant ?)")
    form = {
        "tk": m.group(1),
        "date": period[:4],
        "datemonth": period,
        "platform": "ASCII",
        "timeframe": "M1",
        "fxpair": pair,
    }
    data = http(f"{SITE}/get.php", form, url)
    if not data.startswith(b"PK"):
        raise RuntimeError(f"réponse inattendue pour {pair} {period}")
    return data


def parse_zip(data: bytes) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        raw = z.read(name)
    df = pd.read_csv(
        io.BytesIO(raw),
        sep=";",
        header=None,
        names=["dt", "open", "high", "low", "close", "volume"],
        dtype={"dt": str},
    )
    if df.empty:
        return empty_bars()
    ts = pd.to_datetime(df["dt"], format="%Y%m%d %H%M%S") + EST_FIXED_OFFSET
    df.index = pd.DatetimeIndex(ts).tz_localize("UTC").rename("ts")
    out = df[["open", "high", "low", "close", "volume"]].astype("float64")
    out["volume"] = out["volume"].clip(lower=1.0)  # pas de volume pour les CFD/indices
    return out[~out.index.duplicated(keep="last")].sort_index()


class HistDataCache:
    def __init__(
        self,
        root: str | Path,
        http: Callable[..., bytes] = _http,
        pause: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.root = Path(root)
        self.http = http
        self.pause = pause
        self.sleep = sleep

    def path(self, pair: str, period: str) -> Path:
        return self.root / pair / f"{period}.zip"

    def periods(self, start_year: int, today: date) -> list[str]:
        out = [str(y) for y in range(start_year, today.year)]
        out += [f"{today.year}{m:02d}" for m in range(1, today.month + 1)]
        return out

    def get(self, pair: str, period: str, retries: int = 3) -> bytes | None:
        p = self.path(pair, period)
        if p.exists() and p.stat().st_size > 0:
            return p.read_bytes()
        for attempt in range(retries):
            try:
                data = download_zip(pair, period, self.http)
            except Exception as exc:
                log.warning(
                    "histdata échec", extra={"pair": pair, "period": period, "err": str(exc)}
                )
                self.sleep(5.0 * (attempt + 1))
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            self.sleep(self.pause)
            return data
        return None

    def download(self, pairs: list[str], start_year: int, today: date) -> dict[str, list[str]]:
        missing: dict[str, list[str]] = {}
        for pair in pairs:
            for period in self.periods(start_year, today):
                if self.get(pair, period) is None:
                    missing.setdefault(pair, []).append(period)
        return missing

    def load(self, pair: str, start_year: int, today: date) -> pd.DataFrame:
        frames = []
        for period in self.periods(start_year, today):
            p = self.path(pair, period)
            if p.exists() and p.stat().st_size > 0:
                frames.append(parse_zip(p.read_bytes()))
        frames = [f for f in frames if not f.empty]
        if not frames:
            return empty_bars()
        df = pd.concat(frames)
        return df[~df.index.duplicated(keep="last")].sort_index()


def check_timezone(df: pd.DataFrame) -> pd.Series:
    """Volatilité moyenne (|rendement 1 min|) par minute de New York autour de 9h30.

    Si l'hypothèse UTC−5 fixe est juste, le pic doit tomber à 09:30 heure de New York,
    été comme hiver.
    """
    r = df["close"].pct_change().abs()
    ny = pd.DatetimeIndex(df.index).tz_convert("America/New_York")
    hhmm = pd.Series(ny.strftime("%H:%M"), index=df.index)
    sel = hhmm.between("09:20", "09:40")
    return r[sel].groupby(hhmm[sel]).mean()
