from __future__ import annotations

import math
import json
import re
from datetime import UTC, datetime, time
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

from narrative_pipeline.database import connect, initialize

from belief_trading import repository as repo
from belief_trading.config import TradeConfig

ET = ZoneInfo("America/New_York")
_MARKET_OPEN = time(9, 30)
_MARKET_CLOSE = time(16, 0)
_PRICE_PATTERN = re.compile(r"\$\s*([0-9][0-9,]*(?:\.[0-9]+)?)")
_NUMBER_PATTERN = re.compile(r"([0-9][0-9,]*(?:\.[0-9]+)?)")


def parse_price(text: str | None) -> float | None:
    """Pull a price out of a prose invalidation/entry condition. Prefer a
    $-prefixed figure; fall back to the first bare number. None if unpriceable."""
    if not text:
        return None
    match = _PRICE_PATTERN.search(text) or _NUMBER_PATTERN.search(text)
    if not match:
        return None
    return float(match.group(1).replace(",", ""))


class PaperPortfolioManager:
    def __init__(
        self,
        database: Path,
        broker,
        now_provider: Callable[[], datetime] | None = None,
        config: TradeConfig | None = None,
    ) -> None:
        self.database = Path(database)
        self.broker = broker
        self.now_provider = now_provider or (lambda: datetime.now(UTC))
        self.config = config or TradeConfig.load()
        initialize(self.database)

    # -- public API ---------------------------------------------------------

    def evaluate(self, submit: bool = False) -> list[dict]:
        now = self._now()
        with connect(self.database) as connection:
            decisions = self._review_open_positions(connection, now, submit)
            decisions += self._consider_new_entries(connection, now, submit)
            if not submit:
                connection.rollback()
        return decisions

    def daily_review(self, submit: bool = False) -> dict:
        now = self._now()
        decisions = self.evaluate(submit=submit)
        account = self.broker.get_paper_account()
        review = {
            "review_date": self._trade_date(now),
            "market_session": "regular" if self._is_regular_session(now) else "closed",
            "action": self._review_action(decisions),
            "reasoning": self._review_reasoning(decisions, now),
            "execution_status": self._execution_status(decisions, submit),
            "execution_error": self._execution_error(decisions, submit),
            "portfolio_value": float(account.portfolio_value),
            "cash": float(account.cash),
            "buying_power": float(account.buying_power),
            "decisions": decisions,
        }
        with connect(self.database) as connection:
            repo.upsert_daily_review(connection, review)
        return review

    # -- function A: review open positions ----------------------------------

    def _review_open_positions(self, connection, now: datetime, submit: bool) -> list[dict]:
        decisions: list[dict] = []
        for position in repo.open_positions(connection):
            symbol = position["symbol"]
            price, bid, _ask = self._snapshot(symbol)
            if price is None:
                continue

            # Refresh the belief from the latest research before judging it.
            position = self._refresh_belief(connection, position, submit)
            stop = position["stop_loss_price"]
            target = position["take_profit_price"]

            if stop is not None and price <= stop:
                action, reason = "exit_stop_loss", f"price {price} hit stop {stop}; belief invalidated"
            elif target is not None and price >= target:
                action, reason = "exit_take_profit", f"price {price} reached target {target}"
            else:
                action, reason = "hold", "belief intact; price between stop and target"

            decision = {
                "action": action,
                "symbol": symbol,
                "belief": position["belief"],
                "market_price": price,
                "reasoning": reason,
                "report_stock_id": position["report_stock_id"],
            }
            if submit and action != "hold":
                self._submit_exit(connection, position, decision, now, bid)
            decisions.append(decision)
        return decisions

    def _refresh_belief(self, connection, position, submit: bool):
        latest = repo.latest_candidate_for_symbol(connection, position["symbol"])
        if latest is None or latest["why_it_fits"] == position["belief"]:
            return position
        # Refresh the belief text to the latest research; keep the stop set at entry.
        if submit:
            repo.update_belief(
                connection, position["symbol"], latest["why_it_fits"],
                position["stop_loss_price"], repo.belief_hash(),
            )
        merged = dict(position)
        merged["belief"] = latest["why_it_fits"]
        return merged

    def _submit_exit(self, connection, position, decision, now, bid) -> None:
        try:
            if self._is_regular_session(now):
                order = self.broker.close_position(position["symbol"])
            elif bid is not None:
                order = self.broker.submit_limit_sell(position["symbol"], float(position["qty"]), bid)
            else:
                order = self.broker.close_position(position["symbol"])
        except ValueError as error:
            decision["error"] = str(error)
            return
        repo.record_exit(connection, position, decision, order)

    # -- function B: open new positions -------------------------------------

    def _consider_new_entries(self, connection, now: datetime, submit: bool) -> list[dict]:
        decisions: list[dict] = []
        # Claim the research backlog (the documented hand-off), not just today's date.
        candidates = repo.pending_candidates(connection)
        if not candidates:
            return decisions

        account = self.broker.get_paper_account()
        equity = float(account.portfolio_value)
        held = repo.held_symbols(connection)
        open_count = repo.open_position_count(connection)
        heat = self._current_heat(connection, equity)
        regular = self._is_regular_session(now)

        for candidate in candidates:
            symbol = candidate["symbol"]
            if symbol in held:
                continue

            state = candidate["recommendation_state"]
            if state != "candidate":
                decisions.append(self._skip(candidate, f"{state}; not an entry candidate"))
                continue
            if not regular:
                decisions.append(self._skip(candidate, "market closed; standing aside on entries"))
                continue

            price, _bid, _ask = self._snapshot(symbol)
            if price is None:
                decisions.append(self._skip(candidate, "no market price available"))
                continue

            # Stop = the research invalidation if it carries a usable stock price, else a
            # config default band below entry. The qualitative invalidation_condition is
            # kept as the position's thesis-monitor (belief), separate from the price stop.
            stop = round(price * (1 - self.config.default_stop_pct), 2)
            one_r = price - stop
            risk_budget = equity * self.config.default_risk_per_trade
            size = math.floor(risk_budget / one_r)
            concentration_cap = math.floor(equity * self.config.max_position_concentration / price)
            size = min(size, concentration_cap)
            if size <= 0:
                decisions.append(self._skip(candidate, "position size rounds to zero"))
                continue
            if open_count >= self.config.max_open_positions:
                decisions.append(self._skip(candidate, "at max active + pending belief slots"))
                continue
            trade_heat = (one_r * size) / equity
            if heat + trade_heat > self.config.max_portfolio_heat:
                decisions.append(self._skip(candidate, "would exceed max portfolio heat"))
                continue

            target = price + self.config.take_profit_r_multiple * one_r
            # Don't-chase entry trigger: check-triggers only enters while the live
            # price stays at-or-below this limit (and above the stop). The reference
            # is the price at sizing time; the limit adds the chase tolerance band.
            entry_limit = round(price * (1 + self.config.entry_chase_tolerance), 2)
            decision = {
                "action": "enter",
                "symbol": symbol,
                "belief": candidate["why_it_fits"],
                "belief_hash": repo.belief_hash(),
                "one_r": {"one_r_per_share": round(one_r, 4), "one_r_dollars": round(one_r * size, 2)},
                "position_size": size,
                "entry_plan": {"reference_price": price, "limit_price": entry_limit},
                "exit_plan": {"stop_loss_price": round(stop, 2), "take_profit_price": round(target, 2)},
                "weakest_link": candidate["key_risk"],
                "market_price": price,
                "report_stock_id": candidate["id"],
                "reasoning": (
                    f"enter {symbol}: 1R=${one_r:.2f}/sh, {size} sh, "
                    f"stop {stop:.2f}, target {target:.2f}, enter at/below {entry_limit:.2f}"
                ),
            }
            if submit:
                self._submit_entry(connection, decision)
            decisions.append(decision)
            held.add(symbol)
            open_count += 1
            heat += trade_heat
        return decisions

    def _submit_entry(self, connection, decision) -> None:
        try:
            order = self.broker.submit_bracket_market_buy(
                decision["symbol"],
                decision["position_size"],
                decision["exit_plan"]["stop_loss_price"],
                decision["exit_plan"]["take_profit_price"],
            )
        except ValueError as error:
            decision["error"] = str(error)
            return
        repo.record_entry(connection, decision, order)

    def _skip(self, candidate, reason: str) -> dict:
        return {
            "action": "skip",
            "symbol": candidate["symbol"],
            "belief": candidate["why_it_fits"],
            "weakest_link": candidate["key_risk"],
            "report_stock_id": candidate["id"],
            "reasoning": reason,
        }

    # -- helpers ------------------------------------------------------------

    def _current_heat(self, connection, equity: float) -> float:
        if equity <= 0:
            return 0.0
        total = 0.0
        for position in repo.open_positions(connection):
            risk = position["initial_risk"]
            if risk is not None:
                total += float(risk) * float(position["qty"])
        return total / equity

    def _snapshot(self, symbol: str) -> tuple[float | None, float | None, float | None]:
        try:
            snapshot = self.broker.get_stock_snapshot(symbol)
        except ValueError:
            return (None, None, None)
        trade = snapshot.get("latestTrade") or {}
        quote = snapshot.get("latestQuote") or {}
        price = trade.get("p")
        return (
            float(price) if price is not None else None,
            float(quote["bp"]) if quote.get("bp") is not None else None,
            float(quote["ap"]) if quote.get("ap") is not None else None,
        )

    def _now(self) -> datetime:
        now = self.now_provider()
        if now.tzinfo is None:
            now = now.replace(tzinfo=UTC)
        return now

    def _trade_date(self, now: datetime) -> str:
        return now.astimezone(ET).date().isoformat()

    def _is_regular_session(self, now: datetime) -> bool:
        local = now.astimezone(ET)
        if local.weekday() >= 5:
            return False
        return _MARKET_OPEN <= local.time() < _MARKET_CLOSE

    def _review_action(self, decisions: list[dict]) -> str:
        if any(d["action"] == "enter" for d in decisions):
            return "invest"
        if any(d["action"].startswith("exit") or d["action"] == "hold" for d in decisions):
            return "manage_positions"
        return "hold_cash"

    def _review_reasoning(self, decisions: list[dict], now: datetime) -> str:
        actionable = [d for d in decisions if d["action"] in ("enter", "exit_stop_loss", "exit_take_profit", "hold")]
        if not actionable:
            return (
                f"No pending researched stock candidate available for {self._trade_date(now)}; holding cash."
            )
        return "; ".join(f"{d['action']} {d['symbol']}" for d in actionable)

    def _execution_status(self, decisions: list[dict], submit: bool) -> str:
        actionable = [d for d in decisions if d["action"] in ("enter", "exit_stop_loss", "exit_take_profit")]
        if not actionable:
            return "enabled"
        if not submit:
            return "disabled"
        if any(d.get("error") for d in decisions):
            return "error"
        return "enabled"

    def _execution_error(self, decisions: list[dict], submit: bool) -> str | None:
        actionable = [d for d in decisions if d["action"] in ("enter", "exit_stop_loss", "exit_take_profit")]
        if not actionable:
            return None
        if not submit:
            return "Order submission is disabled; pass --submit to place orders."
        errors = [d["error"] for d in decisions if d.get("error")]
        return "; ".join(errors) if errors else None


class BeliefExecutionManager(PaperPortfolioManager):
    """Execute market-triggered actions from the latest managed belief review.

    This intentionally does not scan the research backlog or create new beliefs. It
    reviews active beliefs for exits, then acts on `enter` decisions already written
    by manage-beliefs for the selected trade date.
    """

    def evaluate_triggers(self, submit: bool = False) -> list[dict]:
        now = self._now()
        with connect(self.database) as connection:
            decisions = self._review_open_positions(connection, now, submit)
            decisions += self._execute_pending_entries(connection, now, submit)
            if not submit:
                connection.rollback()
        return decisions

    def execute_review(self, submit: bool = False) -> dict:
        now = self._now()
        decisions = self.evaluate_triggers(submit=submit)
        account = self.broker.get_paper_account()
        return {
            "review_date": self._trade_date(now),
            "market_session": "regular" if self._is_regular_session(now) else "closed",
            "action": self._review_action(decisions),
            "reasoning": self._review_reasoning(decisions, now),
            "execution_status": self._execution_status(decisions, submit),
            "execution_error": self._execution_error(decisions, submit),
            "portfolio_value": float(account.portfolio_value),
            "cash": float(account.cash),
            "buying_power": float(account.buying_power),
            "decisions": decisions,
        }

    def _execute_pending_entries(self, connection, now: datetime, submit: bool) -> list[dict]:
        review = repo.latest_daily_review(connection, self._trade_date(now))
        if review is None:
            return []
        regular = self._is_regular_session(now)
        held = repo.held_symbols(connection)
        open_count = repo.open_position_count(connection)
        decisions = []
        for decision in json.loads(review["decisions_json"]):
            if decision.get("action") != "enter":
                continue
            symbol = decision["symbol"]
            if symbol in held:
                continue
            if open_count >= self.config.max_open_positions:
                decisions.append({**decision, "action": "skip", "reasoning": "at max active belief slots"})
                continue
            if not regular:
                decisions.append({**decision, "action": "skip", "reasoning": "market closed; standing aside on entries"})
                continue

            # The "is now the right time?" gate. manage sized and queued this belief;
            # only enter while the live price is inside the don't-chase band: above the
            # stop (else the thesis invalidated before we were filled) and at-or-below
            # the entry limit (else stand aside and wait for a pullback rather than chase).
            price, _bid, _ask = self._snapshot(symbol)
            if price is None:
                decisions.append({**decision, "action": "skip", "reasoning": "no market price available"})
                continue
            stop = decision["exit_plan"]["stop_loss_price"]
            plan = decision.get("entry_plan") or {}
            reference = plan.get("reference_price", decision["market_price"])
            limit = plan.get("limit_price", round(reference * (1 + self.config.entry_chase_tolerance), 2))
            if price <= stop:
                decisions.append({**decision, "action": "expire", "market_price": price,
                                  "reasoning": f"price {price:.2f} at/through stop {stop:.2f} before entry; belief expired"})
                continue
            if price > limit:
                decisions.append({**decision, "action": "wait", "market_price": price,
                                  "reasoning": f"price {price:.2f} above entry limit {limit:.2f}; waiting for pullback"})
                continue

            triggered = {**decision, "market_price": price,
                         "reasoning": f"enter {symbol}: trigger met at {price:.2f} (<= limit {limit:.2f}), "
                                      f"{decision['position_size']} sh, stop {stop:.2f}"}
            if submit:
                self._submit_entry(connection, triggered)
            decisions.append(triggered)
            held.add(symbol)
            open_count += 1
        return decisions
