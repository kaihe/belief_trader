# Ranking Artifact Schema

Return one JSON object:

```json
{
  "batch_id": 7,
  "candidate_narrative_ids": [11, 12, 13],
  "ranked_narratives": [
    {
      "rank": 1,
      "title": "Grid equipment demand",
      "story_body": "Data-center power demand may increase utility grid investment and equipment orders.",
      "ranking_reason": "Specific causal chain with multiple source episodes and a researchable market implication.",
      "source_narrative_ids": [11, 13]
    }
  ]
}
```

## Rules

- Copy `batch_id` and the complete `candidate_narrative_ids` list from `export-job`.
- Return between one and five `ranked_narratives`, with unique consecutive ranks starting at `1`.
- Keep `title` and `story_body` in the same compact style as the extraction agent.
- Put semantically equivalent candidates in one winner's `source_narrative_ids`.
- Use each source ID at most once. Use only IDs from the claimed batch.
- Omit lower-value candidates rather than forcing unrelated stories into the top five.
- Base ranking only on the exported database narratives. Current webpage research happens later.
