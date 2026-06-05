---
name: rank-market-narratives
description: Claim extracted market narratives from SQLite, merge semantically similar stories, and persist the top five ranked research leads. Use after narrative extraction and before current-webpage research when the database may contain repeated or overlapping market stories.
---

# Rank Market Narratives

Use this skill to reduce extracted market stories to a small, auditable research queue.

## Workflow

1. Claim the unranked narratives to rank. **To rank for a given trade day, pass
   `--date`; it automatically rolls the window back three days ending on that day**
   (e.g. `--date 2026-06-03` claims `2026-06-01..2026-06-03`):

   ```bash
   python3 skills/rank-market-narratives/scripts/run.py create-job --date 2026-06-03
   ```

   With no `--date`, the window anchors to today. A batch requires at least one
   unranked narrative in the window. Resize the look-back with `--window-days`, or set
   an exact range with explicit bounds (these override `--date`):

   ```bash
   python3 skills/rank-market-narratives/scripts/run.py create-job --date 2026-06-03 --window-days 7
   python3 skills/rank-market-narratives/scripts/run.py create-job \
     --since-date 2026-06-01 --until-date 2026-06-02
   ```

2. Export the exact claimed candidates:

   ```bash
   python3 skills/rank-market-narratives/scripts/run.py export-job <batch-id>
   ```

   The output also includes `recent_top_stories`: the top stories already chosen in the
   **previous 7 days** (read-only context, not candidates). Use them to avoid spending a
   top-five slot on a topic that has already been researched.

3. Merge stories that express the same causal market explanation. Rank at most five
   distinct stories by research value, timeliness, specificity, source support, and
   actionability. **Before selecting, check each candidate against `recent_top_stories`:
   if a candidate restates a topic already covered by a recent top story, drop it — keep
   it only if it adds a materially new development.** Research downstream is expensive,
   so spend the slots on genuinely new angles. Do not invent external evidence at this
   stage.

4. Import the JSON artifact:

   ```bash
   python3 skills/rank-market-narratives/scripts/run.py import-result <artifact.json>
   ```

The importer persists the winners for `research-market-narratives`, merges their
episode sources, and marks lower-ranked candidates as skipped. For the required
fields, read [references/ranking-schema.md](references/ranking-schema.md).
