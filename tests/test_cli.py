from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from peabot.cli import main
from peabot.config import AppConfig
from peabot.data.store import BarStore


@pytest.fixture
def cfg_path(cfg: AppConfig, tmp_path: Path) -> Path:
    data = cfg.model_dump(mode="json")
    data["paths"] = {k: str(tmp_path / v) for k, v in data["paths"].items()}
    data["risk"]["kill_file"] = str(tmp_path / "KILL")
    p = tmp_path / "cfg.yaml"
    p.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return p


def run(cfg_path: Path, *args: str) -> int:
    return main(["--no-log-file", *args[:1], "--config", str(cfg_path), *args[1:]])


def test_record_full_session_with_fake_provider(
    cfg_path: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        run(cfg_path, "record", "--provider", "synthetic", "--now", "2026-11-25T18:00:00+01:00")
        == 0
    )
    out = capsys.readouterr().out
    assert "OK  PSP5.PA" in out and "couverture" in out
    store = BarStore(tmp_path / "data/peabot.sqlite")
    assert store.count("PSP5.PA") >= 510 * 5


def test_backtest_produces_report_with_fees(
    cfg_path: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run(cfg_path, "record", "--provider", "synthetic", "--now", "2026-11-25T18:00:00+01:00")
    out_md = tmp_path / "bt.md"
    assert run(cfg_path, "backtest", "--out", str(out_md), "--trades") == 0
    txt = out_md.read_text(encoding="utf-8")
    assert "Frais de courtage cumulés" in txt and "Verdict" in txt and "Benchmarks" in txt
    assert (
        run(cfg_path, "backtest", "--synthetic", "--start", "2026-10-01", "--end", "2026-11-20")
        == 0
    )
    assert "SYNTHÉTIQUES" in capsys.readouterr().out


def test_backtest_without_data(cfg_path: Path) -> None:
    assert run(cfg_path, "backtest") == 1


def test_walkforward_and_sensitivity(cfg_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        run(
            cfg_path,
            "walkforward",
            "--synthetic",
            "--start",
            "2026-09-01",
            "--end",
            "2026-11-20",
            "--train-days",
            "10",
            "--test-days",
            "5",
        )
        == 0
    )
    assert "HORS ÉCHANTILLON" in capsys.readouterr().out
    assert (
        run(cfg_path, "sensitivity", "--synthetic", "--start", "2026-11-01", "--end", "2026-11-20")
        == 0
    )
    assert "Sensibilité" in capsys.readouterr().out


def test_paper_replay_end_to_end(
    cfg_path: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cfg_path, "paper", "--replay", "2026-11-25", "--synthetic") == 0
    out = capsys.readouterr().out
    assert "Séance 2026-11-25" in out
    rep = tmp_path / "reports" / "replay-paper-2026-11-25.md"
    assert rep.exists() and "session_end" in rep.read_text(encoding="utf-8")
    assert run(cfg_path, "paper", "--replay", "2026-11-26", "--synthetic") == 1  # Thanksgiving


def test_kill_unkill(cfg_path: Path, tmp_path: Path) -> None:
    assert run(cfg_path, "kill") == 0 and (tmp_path / "KILL").exists()
    assert run(cfg_path, "unkill") == 0 and not (tmp_path / "KILL").exists()


def test_manual_confirm_unknown_order(cfg_path: Path) -> None:
    assert run(cfg_path, "manual-confirm", "NOPE", "--qty", "1", "--price", "1") == 1
    assert run(cfg_path, "manual-pending") == 0


def test_calendar(cfg_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cfg_path, "calendar", "--start", "2026-10-26", "--days", "2") == 0
    assert "ouverture US 14:30" in capsys.readouterr().out
