"""Test réseau réel (désactivé par défaut) : PEABOT_NETWORK_TESTS=1 pytest -k yahoo."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import pytest

from peabot.data.yahoo import YahooProvider

pytestmark = pytest.mark.skipif(
    os.environ.get("PEABOT_NETWORK_TESTS") != "1", reason="tests réseau désactivés"
)


@pytest.mark.parametrize("symbol", ["PSP5.PA", "PUST.PA", "ESE.PA"])
def test_yahoo_returns_1m_bars(symbol: str) -> None:
    end = datetime.now(UTC)
    df = YahooProvider().fetch_bars(symbol, end - timedelta(days=6), end, "1m")
    assert len(df) > 100
    assert str(df.index.tz) == "UTC"
