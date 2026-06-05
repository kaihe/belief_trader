# Extraction Contract

Each artifact contains the source video ID, URL, creation timestamp, a concise
video summary, and a list of narrative stories.

Each narrative contains:

- `title`
- `story_body`

Every extracted narrative is a research lead. Detailed evidence gathering,
instrument selection, and stock proposals belong to the research skill.

When persisted, each narrative receives a `narrative_date` derived from the
source episode publication date. Downstream skills use this date instead of the
artifact creation timestamp.
