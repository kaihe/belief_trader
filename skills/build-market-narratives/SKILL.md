---
name: build-market-narratives
description: Extract structured market narratives from finance YouTube videos, import narrative artifacts, and poll configured channels for new episodes. Use when turning financial media into research leads.
---

# Build Market Narratives

Use this skill to convert finance videos into persisted market-research leads.

## Workflow

1. Process a specific video with:

   ```bash
   python3 skills/build-market-narratives/scripts/run.py process-video --url "<youtube-url>"
   ```

2. Poll enabled channels with:

   ```bash
   python3 skills/build-market-narratives/scripts/run.py poll-channels --max-results 5
   ```

3. Import an existing extraction artifact with:

   ```bash
   python3 skills/build-market-narratives/scripts/run.py import-artifact <artifact.json>
   ```

Gemini Flash extracts a concise title and story body for each narrative. The
deterministic scripts validate and persist the extraction. Treat extracted
narratives as research leads, not validated investment theses.

For the extraction contract, read [references/extraction-schema.md](references/extraction-schema.md).
