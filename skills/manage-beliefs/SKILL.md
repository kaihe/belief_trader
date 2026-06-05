---
name: manage-beliefs
description: Review research reports and active positions to maintain the five-slot belief book. Use when turning researched stock candidates into active or pending beliefs without submitting orders.
---

# Manage Beliefs

Use this skill to maintain the belief book. It reads research reports, refreshes
active position beliefs, and proposes pending `enter` beliefs. It does **not**
submit orders.

The book holds at most **5 belief slots**:

- active beliefs: open/opening positions in `positions`
- pending beliefs: `enter` decisions generated in today's review

Each belief carries:

- belief text
- symbol
- weakest link
- entry price context
- stop and target
- 1R per share and total 1R
- `belief_hash` from [belief.md](belief.md)

## Workflow

Preview without writing:

```bash
python3 skills/manage-beliefs/scripts/run.py evaluate
```

Write/update today's belief review:

```bash
python3 skills/manage-beliefs/scripts/run.py daily-review
```

For a specific US trade date/session:

```bash
python3 skills/manage-beliefs/scripts/run.py daily-review --as-of "2026-06-03T14:00:00-04:00"
```

## Rules

- Read [belief.md](belief.md) and [config.json](config.json).
- Do not place Alpaca orders.
- Keep active + pending beliefs at or below `max_open_positions` = 5.
- Keep each position at or below `max_position_concentration` = 20% of equity.
- Conviction chooses which beliefs enter the book; it does not change R sizing.

