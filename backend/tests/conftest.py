"""Keep implicit app startup away from developers' databases."""
import pytest


@pytest.fixture(autouse=True)
def isolate_storage(tmp_path, monkeypatch):
    monkeypatch.delenv("RELIABLEAI_DATABASE_URL", raising=False)
    monkeypatch.setenv("RELIABLEAI_DATABASE_PATH", str(tmp_path / "startup.sqlite3"))
