from fastapi.testclient import TestClient
import pytest

from server.main import app


client = TestClient(app)


class TestDetectEndpoint:
    def test_a_share_6digit(self):
        r = client.get("/api/v1/markets/detect", params={"ticker": "600519"})
        assert r.status_code == 200
        body = r.json()
        assert body["market"] == "CN"
        assert body["ticker"] == "600519.SH"

    def test_hk_4digit(self):
        r = client.get("/api/v1/markets/detect", params={"ticker": "0700"})
        assert r.status_code == 200
        body = r.json()
        assert body["market"] == "HK"
        assert body["ticker"] == "00700.HK"

    def test_us_aapl(self):
        r = client.get("/api/v1/markets/detect", params={"ticker": "aapl"})
        assert r.status_code == 200
        body = r.json()
        assert body["market"] == "US"
        assert body["ticker"] == "AAPL"

    def test_invalid_ticker_returns_400(self):
        r = client.get("/api/v1/markets/detect", params={"ticker": ""})
        # FastAPI validates min_length → 422
        assert r.status_code == 422

    def test_invalid_a_share_first_char_returns_400(self):
        r = client.get("/api/v1/markets/detect", params={"ticker": "500000"})
        assert r.status_code == 400


class TestPopularEndpoint:
    @pytest.mark.parametrize("market", ["US", "HK", "CN"])
    def test_returns_list(self, market):
        r = client.get("/api/v1/markets/popular", params={"market": market})
        assert r.status_code == 200
        items = r.json()
        assert isinstance(items, list)
        assert len(items) >= 5
        for item in items:
            assert "ticker" in item
            assert "name" in item

    def test_invalid_market_returns_422(self):
        r = client.get("/api/v1/markets/popular", params={"market": "INVALID"})
        assert r.status_code == 422

    def test_cn_popular_includes_known_ticker(self):
        r = client.get("/api/v1/markets/popular", params={"market": "CN"})
        tickers = [it["ticker"] for it in r.json()]
        assert "600519.SH" in tickers
