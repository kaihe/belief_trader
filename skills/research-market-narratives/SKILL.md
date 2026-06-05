---
name: research-market-narratives
description: Claim each ranked top story, form a bold medium-to-long-term trading hypothesis (大胆假设), then carefully verify the investment logic and its durability against current evidence (小心求证), and persist timestamped Markdown opportunity reports with ranked stock candidates. Use after rank-market-narratives.
---

# Research Market Narratives

Operating principle: **大胆假设，小心求证** — bold hypothesis, careful verification.

This skill is an **opportunity-discovery engine**, not a fact-checker. Assume the
facts the story reports are roughly correct; do **not** spend the loop proving the
news happened. Spend it on two things:

1. **大胆假设 — boldly hypothesize** the strongest *medium-to-long-term*
   (weeks → quarters) trading opportunity the story implies, and
2. **小心求证 — carefully verify the logic** behind that opportunity: does each
   link in the causal chain actually hold, and is the driver durable enough to
   trade over months rather than a single-day pop?

The loop is agent-driven: you are the researcher. The scripts hold state (a claim
queue in SQLite) and give you a config-bounded web tool; you drive the depth,
breadth, and the decision to stop. All limits, the target time horizon, and the
stop gates live in [config.json](config.json) — read them first with `show-config`,
and tune that file rather than hard-coding numbers.

## Outer loop — one story at a time

Repeat this until `create-job` reports no pending top story remains for the date:

1. Read the active config so you know your budget, time horizon, and stop conditions:

   ```bash
   python3 skills/research-market-narratives/scripts/run.py show-config
   ```

2. Claim today's highest-ranked pending top story (sets `research_model` /
   `synthesis_model` from config):

   ```bash
   python3 skills/research-market-narratives/scripts/run.py create-job
   ```

3. Export the claimed batch and read the story, its causal claims, and sources:

   ```bash
   python3 skills/research-market-narratives/scripts/run.py export-job <batch-id>
   ```

4. Run the **inner research loop** (below) for that story.

5. Produce the JSON envelope (complete Markdown report + ranked stock candidates +
   the webpage `evidence_sources` you gathered) and import it:

   ```bash
   python3 skills/research-market-narratives/scripts/run.py import-result <artifact.json>
   ```

   If the story yields no defensible opportunity (the logic does not hold, or there
   is no usable evidence), release it:

   ```bash
   python3 skills/research-market-narratives/scripts/run.py discard-batch <batch-id>
   ```

## Inner loop — 大胆假设，小心求证 for one story

Hypothesize boldly, then verify the logic carefully, stress-test durability, and
converge. Each numbered step maps to a config knob.

1. **大胆假设 — form the hypothesis.** Translate the story into the boldest
   *defensible* medium-to-long-term thesis (target horizon set by `time_horizon`).
   Push past the obvious headline ticker to second-order and structural
   beneficiaries, and name the **durable driver** — structural demand, a margin or
   cost-curve shift, capacity build-out, regulation, or a capital-flow regime — and
   the horizon over which it should play out. Decompose the thesis into
   `min_sub_questions`..`max_sub_questions` **load-bearing logic links**: the
   assumptions the opportunity actually rests on.

2. **小心求证 — verify the logic.** For each link, gather current evidence that
   tests whether the *reasoning* holds (not whether the headline happened).
   Quantify wherever you can: TAM, growth vs. valuation, margins, supply/demand,
   timeline to impact. Use the config-bounded web tool (caps queries/pages, stores
   excerpts on the batch, idempotent by URL):

   ```bash
   python3 skills/research-market-narratives/scripts/run.py collect-evidence <batch-id> \
     --query "logic-test query 1" --query "query 2"
   ```

   You may also use your own web tools; either way keep the gathered pages in the
   envelope's `evidence_sources`. Prefer primary sources over commentary.

3. **Stress-test durability.** When `require_contradictory_evidence` is true
   (default), each round must include queries that try to **break the thesis**, not
   just confirm it: what would kill this trade, is the move already priced in, is it
   a one-day pop versus a multi-quarter trend, what is the strongest bear case for
   each surviving logic link. A thesis you have not tried to break is a guess, not a
   verified opportunity.

4. **Converge — check the stop gates after each round.** Stop when *all* hold:
   - every logic link is verified or explicitly marked unresolved;
   - at least `min_sources` independent webpage sources are gathered;
   - you can state the `weakest_link` and what evidence would invalidate the trade;
   - your `confidence_score` (conviction in the opportunity) clears
     `confidence_threshold`, **or** you have run `max_iterations` rounds (then report
     the honest lower-conviction verdict).

   Otherwise open the next round with the still-open or newly-raised logic links.
   Do not exceed `max_iterations`.

5. **Map to opportunities.** From the *verified* logic only, propose ranked public
   stocks, each with exposure type, the supporting and counter evidence, key risk,
   catalyst, invalidation condition, and a horizon-appropriate entry condition.
   Favor durable medium-to-long-term exposure over a reaction to a single session.

A report is done only when it states the medium-to-long-term thesis, the verified
logic, the weakest link, what would invalidate the trade, and ranked opportunities
each with its own catalyst, invalidation, and entry. The `status` verdict reflects
whether the **trading logic** holds (not whether the news is true). For the required
output fields, read [references/research-report-schema.md](references/research-report-schema.md).
For the meaning of each knob, read [references/deep-research-config.md](references/deep-research-config.md).
