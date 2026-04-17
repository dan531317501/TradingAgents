import pandas as pd
import pytest

from tradingagents.dataflows.akshare.common import (
    AkshareEmptyDataError,
    akshare_retry,
    format_currency_label,
)
from tradingagents.dataflows.markets import Market


class TestAkshareRetry:
    def test_returns_value_on_success(self):
        result = akshare_retry(lambda: pd.DataFrame({"a": [1, 2]}), max_retries=2)
        assert isinstance(result, pd.DataFrame)
        assert len(result) == 2

    def test_raises_on_empty_dataframe(self):
        with pytest.raises(AkshareEmptyDataError):
            akshare_retry(lambda: pd.DataFrame(), max_retries=0)

    def test_retries_on_transient_failure(self):
        attempts = {"n": 0}

        def flaky():
            attempts["n"] += 1
            if attempts["n"] < 2:
                raise ConnectionError("transient")
            return pd.DataFrame({"a": [1]})

        result = akshare_retry(flaky, max_retries=3, base_delay=0.01)
        assert len(result) == 1
        assert attempts["n"] == 2

    def test_gives_up_after_max_retries(self):
        def always_fails():
            raise ConnectionError("permanent")

        with pytest.raises(ConnectionError):
            akshare_retry(always_fails, max_retries=2, base_delay=0.01)

    def test_retries_on_requests_exception(self):
        import requests
        attempts = {"n": 0}

        def flaky():
            attempts["n"] += 1
            if attempts["n"] < 2:
                raise requests.exceptions.HTTPError("502 Bad Gateway")
            return pd.DataFrame({"a": [1]})

        result = akshare_retry(flaky, max_retries=3, base_delay=0.01)
        assert len(result) == 1
        assert attempts["n"] == 2

    def test_retries_on_requests_read_timeout(self):
        import requests
        attempts = {"n": 0}

        def flaky():
            attempts["n"] += 1
            if attempts["n"] < 2:
                raise requests.exceptions.ReadTimeout("slow upstream")
            return pd.DataFrame({"a": [1]})

        result = akshare_retry(flaky, max_retries=3, base_delay=0.01)
        assert attempts["n"] == 2


class TestFormatCurrencyLabel:
    @pytest.mark.parametrize("market,expected", [
        (Market.CN, "CNY"),
        (Market.HK, "HKD"),
        (Market.US, "USD"),
    ])
    def test_currency_per_market(self, market, expected):
        assert format_currency_label(market) == expected
