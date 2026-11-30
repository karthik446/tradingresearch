# Hints: w7l4.1

## Hint 1

`verdict`, a few lines above, is the shape: a 0.0 or 1.0 per pair, the clusters next to them, one
`paired_cluster_bootstrap` call with the shared seed when the distinct clusters reach `MIN_CLUSTERS`, a `Verdict`.
Drift does the same over the base arm's items (`base.run.items`, an id to a `DatasetItem` with a `cluster_id`), and
each arm's `outcomes` dict is keyed by that same id. A reply that did not parse has no outcome on its side: that
item moved.

## Hint 2

The question per item is the one `pairs` asks: `changed(a.checked, b.checked, atr)` is None or a reason. The ATR is
the base analysis's, in its snapshot's `values` under `atr_14`; the other arm's analysis is the one under test and its
band is not the yardstick. Whatever the other arm holds beyond the base items is not an item of the comparison.
