# Narrative Trading Skills

This repository is a skill-based market narrative research and paper-trading
pipeline. Each workflow is a self-contained skill with its own instructions,
scripts, and references. Skills communicate through a shared SQLite ledger.

## Layout

```text
skills/
├── build-market-narratives/
├── rank-market-narratives/
├── research-market-narratives/
├── manage-beliefs/
├── execute-beliefs/
└── trade/                  # compatibility wrapper for older commands/tests
src/
├── dashboard/
├── belief_trading/
└── narrative_pipeline/
```

`src/narrative_pipeline/` contains shared infrastructure: the SQLite schema and
Alpaca client. `src/belief_trading/` contains the shared belief-book and
execution engine used by the belief skills. The read-only dashboard remains an
application under `src/dashboard/`.

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
cp .env.example .env
```

Export the relevant credentials:

```bash
export GEMINI_API_KEY="..."
export YOUTUBE_API_KEY="..."
export ALPACA_API_KEY="..."
export ALPACA_API_SECRET="..."
```

## Narrative Extraction

Process one finance video or poll configured channels:

```bash
python3 skills/build-market-narratives/scripts/run.py process-video \
  --url "https://www.youtube.com/watch?v=9j0I-CW-Zys"
python3 skills/build-market-narratives/scripts/run.py poll-channels --max-results 5
```

The script asks Gemini Flash to extract concise titled narrative story bodies. It
stores timestamped JSON artifacts under `data/narratives/` and persists
normalized channels, episodes, and narrative leads in
`data/narrative_agent.db`. Each persisted narrative records the source episode
date separately from its processing timestamp.

## Narrative Ranking

Claim extracted narratives, export the stable candidate set, and import at most
five deduplicated winners:

```bash
python3 skills/rank-market-narratives/scripts/run.py create-job \
  --since-date 2026-06-01 --until-date 2026-06-02
python3 skills/rank-market-narratives/scripts/run.py export-job <batch-id>
python3 skills/rank-market-narratives/scripts/run.py import-result <ranking.json>
```

The ranker filters on the source `narrative_date`, merges overlapping story leads,
and preserves source narrative IDs for auditability. Both date bounds are
optional and inclusive. Only its top five winners proceed to research.

## Narrative Research

Claim today's highest-ranked pending top story before researching it:

```bash
python3 skills/research-market-narratives/scripts/run.py create-job
python3 skills/research-market-narratives/scripts/run.py export-job <batch-id>
python3 skills/research-market-narratives/scripts/run.py import-result <result.json>
```

Each job runs a deep-research loop for one ranked story. The imported artifact
persists a timestamped Markdown validation report, direct webpage evidence, and
a ranked shortlist of potential stocks. Repeat `create-job` until today's
ranked stories have reports.

## Manage Beliefs

Use `manage-beliefs` to refresh active beliefs from research reports and propose
pending beliefs. This writes the belief book but does not submit orders. The book
maintains at most five belief slots at a time: active positions plus pending
`enter` decisions. Each position is capped at 20% of total portfolio equity.

Preview the belief review without writing:

```bash
python3 skills/manage-beliefs/scripts/run.py evaluate
```

Write/update today's belief review:

```bash
python3 skills/manage-beliefs/scripts/run.py daily-review
```

## Execute Beliefs

Use `execute-beliefs` after `manage-beliefs` to scan active/pending beliefs
against market prices. It submits paper orders only when `--submit` is passed.

Preview triggers without submitting:

```bash
python3 skills/execute-beliefs/scripts/run.py scan-market
```

Submit triggered entries and deterministic risk exits:

```bash
python3 skills/execute-beliefs/scripts/run.py scan-market --submit
```

## Dashboard

Start the local read-only dashboard:

```bash
dashboard --port 8765
```

For development, restart the server automatically when dashboard Python,
HTML, CSS, or JavaScript files change:

```bash
dashboard --port 8765 --reload
```

Open `http://localhost:8765` to inspect narrative leads, research, and the paper
portfolio.

## Tests

```bash
python3 -m unittest discover -s tests -v
```
