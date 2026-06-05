# Research Report Contract

Return one JSON envelope for the claimed top story. The importer validates its
structured fields, writes `markdown_report` to a dated `.md` file, stores the
full Markdown report plus its report date in `research_reports`, and stores
ranked stock candidates separately in `research_report_stocks`.

The report is an **opportunity verdict** under 大胆假设，小心求证: it states a
medium-to-long-term trading thesis and reports whether its *logic* holds — not
whether the underlying news is true.

Required top-level fields:

- `batch_id`
- `ranked_narrative_id`
- `report_date` in `YYYY-MM-DD` format
- `title`
- `status` — the verdict on the trading **logic**:
  - `validated` — the logic holds; a durable medium-to-long-term opportunity
  - `partially_validated` — the logic holds only under conditions / for part of the chain
  - `rejected` — the logic does not hold (already priced in, one-day pop, broken chain)
  - `unresolved` — not enough evidence to judge the logic within budget
- `executive_summary`
- `narrative_body` — the medium-to-long-term thesis and the verified logic
- non-empty `causal_chain` — the load-bearing logic links, in order
- non-empty `supporting_evidence`
- non-empty `counter_evidence` — what was found when trying to break the thesis
- `weakest_link`
- integer `confidence_score` from `0` to `100` — conviction in the opportunity
- non-empty webpage `evidence_sources`
- complete `markdown_report`
- one or more ranked `stock_candidates`

Each stock candidate must include:

- `rank`, `symbol`, and `company`
- `exposure_type`: `direct`, `indirect`, or `speculative`
- `recommendation_state`: `candidate`, `watchlist`, or `reject`
- `why_it_fits`
- non-empty `supporting_evidence` and `counter_evidence`
- `key_risk`, `catalyst`, `invalidation_condition`, and a horizon-appropriate `entry_condition`
- integer `conviction_score` from `0` to `100`

The Markdown report must explain the medium-to-long-term thesis, the verified logic
(causal chain), evidence for and against it, the weakest link, what would invalidate
the trade, the proposed opportunities with their catalysts and entry/invalidation
conditions, a monitoring checklist, and source links.
