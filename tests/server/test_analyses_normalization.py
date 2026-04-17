from datetime import date

from fastapi.testclient import TestClient
import pytest

from server.main import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def stub_taskmanager(monkeypatch):
    """Avoid actually launching the analysis task during these schema tests."""

    async def _submit(*_a, **_kw):
        return False

    monkeypatch.setattr("server.api.routes.analyses.task_manager.submit", _submit)


class TestTickerNormalization:
    def test_create_with_6digit_normalizes_to_sh(self, client):
        r = client.post(
            "/api/v1/analyses",
            json={
                "ticker": "600519",
                "analysis_date": str(date.today()),
                "analysts": ["market"],
                "research_depth": 1,
            },
        )
        assert r.status_code == 201
        assert r.json()["ticker"] == "600519.SH"

    def test_create_with_4digit_normalizes_to_hk(self, client):
        r = client.post(
            "/api/v1/analyses",
            json={
                "ticker": "0700",
                "analysis_date": str(date.today()),
                "analysts": ["market"],
                "research_depth": 1,
            },
        )
        assert r.status_code == 201
        assert r.json()["ticker"] == "00700.HK"

    def test_create_with_invalid_ticker_returns_422(self, client):
        r = client.post(
            "/api/v1/analyses",
            json={
                "ticker": "500000",  # invalid first char for A-share
                "analysis_date": str(date.today()),
                "analysts": ["market"],
                "research_depth": 1,
            },
        )
        assert r.status_code == 422 or r.status_code == 400
