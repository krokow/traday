from __future__ import annotations

from pathlib import Path

import pytest

from peabot.config import AppConfig, load_config

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def cfg() -> AppConfig:
    # tests figés sur PSP5 + profil « découverte » (indépendants des choix par défaut de la config)
    return load_config(ROOT / "config" / "default.yaml").with_updates(
        strategy={"symbols": ["PSP5.PA"]}, fees={"profile": "decouverte"}
    )
