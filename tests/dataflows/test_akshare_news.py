from pathlib import Path
import pandas as pd

from tradingagents.dataflows.akshare import news as ak_news

FIXTURES = Path(__file__).parent.parent / "fixtures" / "akshare"


class TestGetNewsAShare:
    def test_returns_filtered_news(self, monkeypatch):
        df = pd.read_csv(FIXTURES / "stock_news_em_600519.csv")
        monkeypatch.setattr("akshare.stock_news_em", lambda symbol: df.copy())

        result = ak_news.get_news("600519.SH", "2026-04-12", "2026-04-14")

        # within range
        assert "贵州茅台一季度业绩超预期" in result   # 04-13
        assert "白酒行业景气度回升" in result         # 04-12
        # out of range
        assert "茅台经销商大会召开" not in result      # 04-11
        assert "机构调研贵州茅台" not in result        # 04-10

    def test_calls_with_raw_6digit(self, monkeypatch):
        captured = {}
        df = pd.read_csv(FIXTURES / "stock_news_em_600519.csv")

        def fake(symbol):
            captured["symbol"] = symbol
            return df.copy()

        monkeypatch.setattr("akshare.stock_news_em", fake)
        ak_news.get_news("600519.SH", "2026-04-12", "2026-04-14")
        assert captured["symbol"] == "600519"

    def test_returns_message_when_no_news_in_range(self, monkeypatch):
        df = pd.read_csv(FIXTURES / "stock_news_em_600519.csv")
        monkeypatch.setattr("akshare.stock_news_em", lambda symbol: df.copy())
        result = ak_news.get_news("600519.SH", "2026-05-01", "2026-05-10")
        assert "No news" in result or "无新闻" in result


class TestGetNewsHK:
    def test_returns_news_for_hk_ticker(self, monkeypatch):
        df = pd.read_csv(FIXTURES / "stock_news_em_00700.csv")
        monkeypatch.setattr("akshare.stock_news_em", lambda symbol: df.copy())

        result = ak_news.get_news("00700.HK", "2026-04-12", "2026-04-14")

        assert "Currency: HKD" in result
        assert "Market: HK" in result
        assert "腾讯控股连续7日回购" in result   # 04-13 inside range
        assert "腾讯一季度财报点评" in result    # 04-12 inside range
        assert "腾讯AI业务进展" not in result   # 04-11 outside range

    def test_calls_with_5digit_symbol(self, monkeypatch):
        captured = {}
        df = pd.read_csv(FIXTURES / "stock_news_em_00700.csv")

        def fake(symbol):
            captured["symbol"] = symbol
            return df.copy()

        monkeypatch.setattr("akshare.stock_news_em", fake)
        ak_news.get_news("00700.HK", "2026-04-12", "2026-04-14")
        assert captured["symbol"] == "00700"


class TestGetGlobalNews:
    def test_returns_macro_summary(self, monkeypatch):
        df = pd.read_csv(FIXTURES / "stock_news_main_cx.csv")
        monkeypatch.setattr("akshare.stock_news_main_cx", lambda: df.copy())

        result = ak_news.get_global_news("2026-04-14", look_back_days=2, limit=5)

        assert "央行上调LPR利率10个基点" in result
        assert "国家统计局公布3月经济数据" in result

    def test_respects_limit(self, monkeypatch):
        df = pd.read_csv(FIXTURES / "stock_news_main_cx.csv")
        monkeypatch.setattr("akshare.stock_news_main_cx", lambda: df.copy())
        result = ak_news.get_global_news("2026-04-14", look_back_days=7, limit=2)
        # The third and fourth headlines should be omitted; check at most 2 '###' headers
        assert result.count("###") <= 2
