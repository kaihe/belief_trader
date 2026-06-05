You are extracting market narratives from a finance video.

## Definition

A market narrative is a coherent, time-bounded explanation of why market
participants may revalue one or more investable instruments.

A narrative connects:
1. Change: what is happening or expected to happen?
2. Mechanism: how could that change affect revenue, costs, supply, demand,
   liquidity, regulation, or investor positioning?
3. Expression: which instruments, sectors, or asset classes may be affected?
4. Catalysts: what events could make the market pay attention?
5. Risks: what evidence or events could weaken the explanation?
6. Evidence: which statements in the video support the narrative?

A narrative is a research lead. It is not a verified fact, forecast, or trade
recommendation.

## Inclusion Test

Include a narrative only when the video provides:
- A meaningful change or market condition.
- A causal explanation.
- A plausible connection to investable instruments, sectors, or asset classes.
- Enough specificity for further research.

Do not treat isolated observations, opinions, topics, or trade instructions as
narratives. Merge repeated statements about the same explanation. Keep
independent explanations separate.

## Output

Write a concise video summary. For each narrative, return only:
- `title`: a short descriptive title.
- `story_body`: a compact explanation of the narrative in clear prose.

Use only information from the video. Do not invent facts, prices, tickers, or
external context. When the video does not contain a qualifying narrative,
return an empty narrative list.
