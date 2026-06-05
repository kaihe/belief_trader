from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode
from urllib.error import HTTPError
from urllib.request import Request, urlopen

PAPER_TRADING_BASE_URL = "https://paper-api.alpaca.markets"
MARKET_DATA_BASE_URL = "https://data.alpaca.markets"


@dataclass(frozen=True)
class AlpacaAccount:
    account_id: str
    status: str
    currency: str
    cash: str
    portfolio_value: str
    buying_power: str
    trading_blocked: bool


class AlpacaClient:
    def __init__(
        self,
        api_key: str | None = None,
        api_secret: str | None = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("ALPACA_API_KEY")
        self.api_secret = (
            api_secret
            or os.environ.get("ALPACA_API_SECRET")
            or os.environ.get("ALPACA_SECRET_KEY")
        )
        if not self.api_key or not self.api_secret:
            raise ValueError("ALPACA_API_KEY and ALPACA_API_SECRET are required")

    def get_paper_account(self) -> AlpacaAccount:
        payload = self._get_json(f"{PAPER_TRADING_BASE_URL}/v2/account")
        return AlpacaAccount(
            account_id=payload["id"],
            status=payload["status"],
            currency=payload["currency"],
            cash=payload["cash"],
            portfolio_value=payload["portfolio_value"],
            buying_power=payload["buying_power"],
            trading_blocked=payload["trading_blocked"],
        )

    def get_stock_snapshot(self, symbol: str, feed: str = "iex") -> dict[str, Any]:
        query = urlencode({"feed": feed})
        return self._get_json(f"{MARKET_DATA_BASE_URL}/v2/stocks/{symbol}/snapshot?{query}")

    def get_stock_snapshots(self, symbols: list[str], feed: str = "iex") -> dict[str, Any]:
        if not symbols:
            return {}
        query = urlencode({"symbols": ",".join(symbols), "feed": feed})
        return self._get_json(f"{MARKET_DATA_BASE_URL}/v2/stocks/snapshots?{query}")

    def get_positions(self) -> list[dict[str, Any]]:
        return self._request_json(f"{PAPER_TRADING_BASE_URL}/v2/positions")

    def get_asset(self, symbol: str) -> dict[str, Any]:
        return self._request_json(f"{PAPER_TRADING_BASE_URL}/v2/assets/{symbol}")

    def submit_market_buy(self, symbol: str, notional: float) -> dict[str, Any]:
        return self._request_json(
            f"{PAPER_TRADING_BASE_URL}/v2/orders",
            method="POST",
            payload={
                "symbol": symbol,
                "notional": round(notional, 2),
                "side": "buy",
                "type": "market",
                "time_in_force": "day",
            },
        )

    def submit_bracket_market_buy(
        self,
        symbol: str,
        qty: int,
        stop_loss_price: float,
        take_profit_price: float,
    ) -> dict[str, Any]:
        return self._request_json(
            f"{PAPER_TRADING_BASE_URL}/v2/orders",
            method="POST",
            payload={
                "symbol": symbol,
                "qty": qty,
                "side": "buy",
                "type": "market",
                "time_in_force": "day",
                "order_class": "bracket",
                "stop_loss": {"stop_price": round(stop_loss_price, 2)},
                "take_profit": {"limit_price": round(take_profit_price, 2)},
            },
        )

    def submit_limit_buy(self, symbol: str, notional: float, limit_price: float) -> dict[str, Any]:
        return self._submit_extended_limit(symbol, "buy", limit_price, notional=notional)

    def submit_limit_sell(self, symbol: str, qty: float, limit_price: float) -> dict[str, Any]:
        return self._submit_extended_limit(symbol, "sell", limit_price, qty=qty)

    def close_position(self, symbol: str) -> dict[str, Any]:
        return self._request_json(f"{PAPER_TRADING_BASE_URL}/v2/positions/{symbol}", method="DELETE")

    def _submit_extended_limit(
        self,
        symbol: str,
        side: str,
        limit_price: float,
        notional: float | None = None,
        qty: float | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "type": "limit",
            "limit_price": round(limit_price, 2),
            "time_in_force": "day",
            "extended_hours": True,
        }
        if notional is not None:
            payload["notional"] = round(notional, 2)
        if qty is not None:
            payload["qty"] = qty
        return self._request_json(f"{PAPER_TRADING_BASE_URL}/v2/orders", method="POST", payload=payload)

    def _get_json(self, url: str) -> dict[str, Any]:
        return self._request_json(url)

    def _request_json(
        self,
        url: str,
        method: str = "GET",
        payload: dict[str, Any] | None = None,
    ) -> Any:
        request = Request(
            url,
            data=json.dumps(payload).encode() if payload is not None else None,
            method=method,
            headers={
                "APCA-API-KEY-ID": self.api_key,
                "APCA-API-SECRET-KEY": self.api_secret,
                "Content-Type": "application/json",
            },
        )
        try:
            with urlopen(request, timeout=15) as response:
                return json.load(response)
        except HTTPError as error:
            message = error.read().decode("utf-8", "replace")
            raise ValueError(f"Alpaca API request failed ({error.code}): {message}") from error
