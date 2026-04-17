"""Project-wide pytest fixtures.

Default to OFFLINE: tests that don't explicitly mock akshare's
``stock_zh_a_spot_em`` / ``stock_hk_spot_em`` (used by
``dataflows.company_names.resolve_company_name``) would otherwise pay a 5s+
network timeout. Tests that need realistic spot data already overwrite this
mock via their own ``monkeypatch.setattr`` calls.
"""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _block_akshare_spot_calls(monkeypatch):
    def _refuse():
        raise ConnectionError("akshare network calls disabled in unit tests")

    try:
        import akshare as ak
    except Exception:
        return

    if hasattr(ak, "stock_zh_a_spot_em"):
        monkeypatch.setattr("akshare.stock_zh_a_spot_em", _refuse, raising=False)
    if hasattr(ak, "stock_hk_spot_em"):
        monkeypatch.setattr("akshare.stock_hk_spot_em", _refuse, raising=False)
