# Belief

This file teaches the skill **how to build a belief, and what makes a belief correct.**
A position is only as good as the belief behind it, so this is the most important
document in the skill — and the one you revise when results disappoint
(*re-examine the belief, not the entries and exits*).

## A belief is a reason, not a prediction

> *"The market is going to surge in two days."*

That is not a belief. It is a **rootless statement** — a guess about price and timing
with no cause underneath it. It names *what* you hope happens but never *why*, gives no
reason the odds are in your favor, and tells you nothing about when you'd be wrong. You
cannot hold a position on it, because the first red candle gives you no reason to stay.
You will sell in fear or hold in hope — both are gambling.

A real belief is the **solid reason a trader sleeps well at night.** It is a causal
thesis: *this driver, acting over this horizon, should move this company, and here is
why the market hasn't fully priced it yet.* When the position dips, you don't panic —
you check whether the reason still holds. If it does, the dip is noise. If it doesn't,
you're already out, at a price you chose in advance. That is why you sleep.

## The sleep-well test

One question decides whether you have a belief or a guess:

> **Could you hold this position through a bad week without watching the screen,
> because you already know the exact thing that would prove you wrong?**

- **Yes →** it's a belief. Trade it.
- **No, you'd panic on a dip →** it's a guess. **Skip it.**

## Anatomy of a belief that holds

A correct belief has all four. Miss one and you have a guess:

1. **A cause, not a candle.** It rests on a *driver* — structural demand, a margin or
   cost-curve shift, capacity build-out, regulation, a capital-flow regime — not on a
   price pattern or a hunch about direction.
2. **An edge you can name.** A reason the odds are better than even: *why* is this
   mispriced or under-appreciated, and why will the market come around (consensus
   undermodels X; a re-rating catalyst is coming). "It'll go up" is not an edge.
3. **A horizon that matches the driver.** The reason should play out over the time you
   intend to hold (weeks to quarters). A durable cause survives a quiet quarter; a
   two-day forecast cannot.
4. **A priceable invalidation — the line that lets you sleep.** The single condition,
   expressed as a *price*, at which the reason is wrong. This is not an afterthought;
   it is what converts a thesis into something you can hold, because everything above
   that line is noise and below it you are already gone. **No priceable invalidation,
   no belief, no trade.** This line becomes the stop and defines 1R.

A good belief has also **survived its own bear case** — you asked what would kill it
and the reason still stands.

## Building one from a research candidate

The research report hands you the raw material; your job is to forge it into a belief
that passes the test above:

- the **driver** → from the durable thesis and `why_it_fits`,
- the **edge** → why the market hasn't priced it,
- the **catalyst** → from `catalyst`,
- the **invalidation price** → from `invalidation_condition`, made concrete as a level.

If you cannot assemble all four into one sentence you'd stake money on and sleep, the
candidate is a guess dressed as research. **Skip it.**

## From guess to belief — an example

**Rootless:** *"NVDA is going to surge."* — direction and hope, nothing to hold.

**A belief:** *"I believe datacenter accelerator demand is structurally accelerating
and NVDA captures the majority of that spend; consensus still undermodels next year's
datacenter revenue, so as orders confirm over the next two quarters the stock re-rates.
I am wrong — and out — if hyperscaler capex guidance is cut or the stock closes below
$X, the level that says the demand story has cracked."*

The second one names the driver, the edge, the horizon, and the price that ends it. A
−8% week doesn't touch any of those, so you hold and sleep.

## Template

Write the belief onto the position verbatim (it becomes `positions.belief`):

> *"I believe that **[driver]** leads to **[outcome]** over **[horizon]**, and the
> market underprices this because **[edge]**, with **[catalyst]** as the trigger. I
> will hold through adverse movement until **[invalidation price]**, where the reason
> is wrong."*

The clause after *"until"* is the stop. When price reaches it — or the named condition
occurs — the reason is broken and the position is closed. No rationalizing, no widening.