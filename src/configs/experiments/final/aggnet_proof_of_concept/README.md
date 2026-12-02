# AggNet placement — proof of concept

Shows that the AggNet baseline placements used in our experiments (`*/aggnet.xml`) are not
hand-waved: they follow from running **AggNet's own cost logic** (iCAPP, from Kumar, Ahmad, Chandra
& Sitaraman, *AggNet: Cost-Aware Aggregation Networks for Geo-distributed Streaming Analytics*,
SEC'21) on our three test networks.

## Run

```sh
python3 ../aggnet.py          # stdlib only, no dependencies
```

It writes one file per network here: `eu_placement.txt`, `us_placement.txt`, `global_placement.txt`,
and prints `ALL NETWORKS MATCH aggnet.xml: True`.

## What it does

`../aggnet.py` keeps the AggNet/iCAPP engine (TTL aggregation model, per-key cost model, iCAPP path
provisioning with its co-located-transit preference) and feeds it our networks' gateways. The cost
model is mapped to our three-tier (edge → transit gateway → cloud) setup:

| Flow | Cost |
|------|------|
| edge → its **own** regional (co-located) transit | free — the stream stays in its region |
| edge → a **different** region's transit | cross-region WAN cost (expensive) |
| transit gateway → cloud destination | the same rate for every gateway |

Under this model, AggNet's rule "prefer a co-located transit" puts **each client's aggregator on its
own regional gateway**, i.e. `agg_A → transitNodes[0]`, `agg_B → transitNodes[1]`,
`agg_C → transitNodes[2]` — exactly the hand-authored `aggnet.xml` for EU, US and GLOBAL.

## Scope

This is a **simplified** AggNet — enough to derive the placement, not a full re-implementation of the
paper:

- one data key; every client's region sources at the same rate (the rate does not change the choice);
- a uniform gateway→cloud rate (all our transit gateways are the same cost tier);
- cross-region edge transfer abstracted as a single constant cost;
- the paper's MINLP solver, runtime adaptation, and Flink deployment are **not** included
  (see the header of `../aggnet.py`).

The point is to confirm the baseline placements are what AggNet's algorithm selects, not to reproduce
the paper's full optimisation.
