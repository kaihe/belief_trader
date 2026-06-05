from __future__ import annotations

import _bootstrap

import json
import unittest
from unittest.mock import patch

from narrative_pipeline.alpaca import AlpacaClient, PAPER_TRADING_BASE_URL


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode()


class AlpacaClientTest(unittest.TestCase):
    def test_uses_fixed_paper_endpoint(self) -> None:
        payload = {
            "id": "account-1",
            "status": "ACTIVE",
            "currency": "USD",
            "cash": "100000",
            "portfolio_value": "100000",
            "buying_power": "200000",
            "trading_blocked": False,
        }
        with patch("narrative_pipeline.alpaca.urlopen", return_value=FakeResponse(payload)) as request:
            account = AlpacaClient("key", "secret").get_paper_account()
        self.assertEqual(account.status, "ACTIVE")
        self.assertEqual(request.call_args.args[0].full_url, f"{PAPER_TRADING_BASE_URL}/v2/account")

    def test_requests_iex_snapshot_by_default(self) -> None:
        with patch(
            "narrative_pipeline.alpaca.urlopen",
            return_value=FakeResponse({"latestTrade": {"p": 123.45}}),
        ) as request:
            snapshot = AlpacaClient("key", "secret").get_stock_snapshot("SPY")
        self.assertEqual(snapshot["latestTrade"]["p"], 123.45)
        self.assertEqual(
            request.call_args.args[0].full_url,
            "https://data.alpaca.markets/v2/stocks/SPY/snapshot?feed=iex",
        )

    def test_submits_protected_bracket_buy(self) -> None:
        with patch(
            "narrative_pipeline.alpaca.urlopen",
            return_value=FakeResponse({"id": "order-1", "status": "accepted"}),
        ) as request:
            AlpacaClient("key", "secret").submit_bracket_market_buy("VRT", 50, 92, 115)
        payload = json.loads(request.call_args.args[0].data)
        self.assertEqual(payload["order_class"], "bracket")
        self.assertEqual(payload["stop_loss"], {"stop_price": 92})
        self.assertEqual(payload["take_profit"], {"limit_price": 115})


if __name__ == "__main__":
    unittest.main()
