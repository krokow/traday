from __future__ import annotations

from pathlib import Path

import pytest

from peabot.config import AppConfig, load_config

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def cfg() -> AppConfig:
    return load_config(ROOT / "config" / "default.yaml")
