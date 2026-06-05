# Narrative Trading Skills — project notes

Skill-based market narrative research and paper-trading pipeline. Each workflow is
a self-contained skill under `skills/`; shared infrastructure lives in `src/`.

## Python environment

- Requires **Python >= 3.11** (the code uses `datetime.UTC`, which 3.10 lacks).
- Use the pinned local venv at `.venv/` for everything. The system `python3` may be
  3.10 and will fail with `cannot import name 'UTC' from 'datetime'`.

```bash
python3.11 -m venv .venv
.venv/bin/pip install -e .
```

Run commands and tests through it:

```bash
.venv/bin/python -m unittest discover -s tests
```

`.venv/` is gitignored.

## Database

There is **one** shared SQLite database: `data/narrative_agent.db` (the "ledger").
Every skill and the dashboard default to it via their `--database` CLI flag. The
schema is defined in one place — `src/narrative_pipeline/database.py` — and each
skill reads/writes through its own `repository.py`.

## Data flow: skills → tables

Skills form a linear pipeline. Each stage claims rows produced by the previous stage
and advances status columns (`ranking_status`, `research_status`,
`position_review_status`) as hand-off signals.

```
build-market-narratives   process-video / poll-channels (Gemini extraction)
  writes: channels, episodes, narratives, narrative_sources
        │  narratives.ranking_status = 'pending_ranking'
        ▼
rank-market-narratives    create-job / export-job / import-result (top-5 deduped)
  reads:  narratives, narrative_sources, episodes, channels
  writes: narrative_ranking_batches, narrative_ranking_batch_narratives,
          ranked_narratives;  updates narratives.ranking_status
        │  ranked_narratives, narratives.research_status = 'pending_research'
        ▼
research-market-narratives create-job / export-job / collect / import-result
  reads:  ranked_narratives (+ joins ranking batches, narratives, sources, episodes)
  writes: research_batches, research_batch_narratives, evidence_sources,
          research_reports, research_report_stocks; updates narratives.research_status
        │  research_report_stocks.position_review_status = 'pending_position_review'
        ▼
manage-beliefs            daily-review / evaluate (belief-book manager)
  Reviews open positions and research_report_stocks, refreshes belief text,
  sizes proposed pending beliefs (1R = entry − invalidation, 1%·equity / 1R),
  and writes trading_daily_reviews.decisions_json. Does not submit orders.
  reads:  research_report_stocks (+ join research_reports), positions,
          trading_daily_reviews
  writes: trading_daily_reviews
        │  max 5 active + pending belief slots; each position capped at 20% equity
        ▼
execute-beliefs           scan-market [--submit] (belief trigger executor)
  Reads the latest managed belief review, scans active positions for stops/targets
  and pending enter beliefs for entry orders. Places Alpaca paper orders only with
  --submit (bracket buys / close_position).
  reads:  trading_daily_reviews, positions
  writes: trading_decisions, positions, paper_orders, position_events;
          updates research_report_stocks.position_review_status
        ▼
dashboard                 read-only app — reads all of the above, writes nothing.
```

### Notes

- `manage-beliefs` and `execute-beliefs` share implementation in
  `src/belief_trading/`, with one entry point per skill: `manage_cli.py`
  (`daily-review` / `evaluate`) and `execute_cli.py` (`scan-market`). The old
  combined `trade` CLI lives on as `src/belief_trading/cli.py` (prog `trade`), kept
  only as a compatibility wrapper for older imports/commands. `belief.md` is the
  editable hypothesis-under-test; the ledger stamps each trade with its content hash
  (`positions.belief_hash`) for per-version attribution.
- The `review-real-portfolio` skill was removed. Its tables
  (`real_account_snapshots`, `real_account_positions`, `portfolio_advice`) are no
  longer in the schema, but pre-existing rows may still live in the `.db` file.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests
```

All 61 tests pass.

## Trade-day dating

`episodes.trade_date` is the US trading session an episode recaps, derived in
`build_market_narratives.repository.trade_date_from`: convert `published_at` to US
Eastern, step back a day if before the 16:00 ET close, then snap weekends to Friday
(holidays not modeled). `narratives.narrative_date` inherits this trade day, and the
ranker sets a merged winner's date to `MAX(source narrative_date)`. Research selects
the day's top stories by this `narrative_date` (the trade day), not by when the
ranking batch ran — so `research create-job --date 2026-06-02` claims the stories
that recap the 2026-06-02 session. `poll-channels` extracts only the single most
recent upload per channel, and `build()` skips the Gemini call for already-processed
episodes.
