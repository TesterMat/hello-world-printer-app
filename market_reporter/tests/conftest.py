import pytest


@pytest.fixture(autouse=True)
def _isolated_files(tmp_path, monkeypatch):
    """Testy nie zapisują reguł alertów ani subskrypcji do katalogu projektu."""
    monkeypatch.setenv("RI_PRICE_ALERTS_FILE", str(tmp_path / "price_alerts_default.json"))
    monkeypatch.setenv("RI_SIGNALS_FILE", str(tmp_path / "signals_default.json"))
    monkeypatch.setenv("RI_PUSH_FILE", str(tmp_path / "push_default.json"))
