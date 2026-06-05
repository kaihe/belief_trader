# Deep-Research Config

The deep-research loop is bounded by [`../config.json`](../config.json). Edit that
file to retune; `show-config` prints the active values (built-in defaults overlaid
with any keys present in the file). Unknown keys are ignored.

The loop runs on **大胆假设，小心求证** (bold hypothesis, careful verification): form
the strongest medium-to-long-term trading hypothesis, then verify the *logic* behind
it rather than fact-checking the news.

## Opportunity horizon — what window the thesis targets

| Key | Default | Meaning |
| --- | --- | --- |
| `time_horizon` | `medium-to-long term (several weeks to a few quarters)` | The trading window the hypothesis (大胆假设) must target. Drives whether a driver counts as durable: a one-day pop fails this horizon; a multi-quarter structural trend clears it. |

## Iteration budget — how *deep* the loop goes

| Key | Default | Meaning |
| --- | --- | --- |
| `max_iterations` | 4 | Hard cap on research rounds for one story. The loop must stop here even if confidence is below target; report the honest lower-confidence verdict. |
| `min_sub_questions` | 3 | Decompose the thesis into at least this many load-bearing logic links before gathering. |
| `max_sub_questions` | 6 | Upper bound on logic links tracked at once, to keep the loop focused. |

## Retrieval limits — how much each round fetches

Passed straight into `WebResearchClient` by `collect-evidence`.

| Key | Default | Meaning |
| --- | --- | --- |
| `max_queries` | 8 | Distinct search queries honored per `collect-evidence` call. |
| `results_per_query` | 3 | Result links examined per query. |
| `max_pages` | 16 | Global cap on pages fetched per call (deduplicated by URL). |
| `max_excerpt_chars` | 8000 | Characters of extracted text kept per page. |

## Termination / quality gates — when the loop may stop

| Key | Default | Meaning |
| --- | --- | --- |
| `min_sources` | 5 | Refuse to conclude below this many independent webpage sources. |
| `confidence_threshold` | 60 | Target `confidence_score` (0–100) — your conviction in the opportunity. Below it, keep iterating until `max_iterations`. |
| `require_contradictory_evidence` | true | Every round must include queries that try to **break the thesis** (already priced in? one-day pop vs. durable trend? bear case for each logic link?). A thesis you have not tried to break is a guess, not a verified opportunity. |

## Model routing — cheap gathering vs. strong synthesis

`create-job` writes these onto the batch's `research_model` / `synthesis_model`.

| Key | Default | Meaning |
| --- | --- | --- |
| `research_model` | `claude-haiku-4-5` | Fast model for query generation and evidence gathering. |
| `synthesis_model` | `claude-opus-4-8` | Strong model for the final causal reasoning and report. |
