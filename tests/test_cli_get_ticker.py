from unittest.mock import patch, MagicMock
import pytest


class TestNormalizeTickerSymbol:
    def test_a_share_normalized(self):
        from cli.utils import normalize_ticker_symbol
        assert normalize_ticker_symbol("600519") == "600519.SH"

    def test_hk_normalized(self):
        from cli.utils import normalize_ticker_symbol
        assert normalize_ticker_symbol("0700") == "00700.HK"

    def test_us_uppercased(self):
        from cli.utils import normalize_ticker_symbol
        assert normalize_ticker_symbol("aapl") == "AAPL"

    def test_us_with_exchange_suffix_preserved(self):
        from cli.utils import normalize_ticker_symbol
        assert normalize_ticker_symbol("cnc.to") == "CNC.TO"

    def test_invalid_raises(self):
        from cli.utils import normalize_ticker_symbol
        with pytest.raises(ValueError):
            normalize_ticker_symbol("500000")


class TestGetTicker:
    def test_returns_normalized_after_confirmation(self):
        from cli import utils
        mock_text = MagicMock()
        mock_text.ask.return_value = "600519"
        mock_confirm = MagicMock()
        mock_confirm.ask.return_value = True

        with patch.object(utils.questionary, "text", return_value=mock_text), \
             patch.object(utils.questionary, "confirm", return_value=mock_confirm):
            result = utils.get_ticker()
            assert result == "600519.SH"

    def test_re_prompts_on_rejection(self):
        from cli import utils

        text_mock = MagicMock()
        text_mock.ask.side_effect = ["600519", "AAPL"]
        confirm_mock = MagicMock()
        confirm_mock.ask.side_effect = [False, True]

        with patch.object(utils.questionary, "text", return_value=text_mock), \
             patch.object(utils.questionary, "confirm", return_value=confirm_mock):
            result = utils.get_ticker()
            assert result == "AAPL"

    def test_re_prompts_on_invalid_then_accepts_valid(self):
        from cli import utils

        text_mock = MagicMock()
        text_mock.ask.side_effect = ["500000", "AAPL"]
        confirm_mock = MagicMock()
        confirm_mock.ask.return_value = True

        with patch.object(utils.questionary, "text", return_value=text_mock), \
             patch.object(utils.questionary, "confirm", return_value=confirm_mock):
            result = utils.get_ticker()
            assert result == "AAPL"
