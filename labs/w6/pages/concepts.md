# Concept index (week 6, labs w6l1-w6l2)

One entry per term: what it means, where to read it in the [week 6 chapter](https://scout.edgelab.one/learn/ai-engineering/week-6/), and the exercises that practise it.

| Term | Means | Practised in |
|---|---|---|
| [The numbers a passage writes](#the-numbers-a-passage-writes) | every number in a passage's text, in order, as floats: separators dropped, decimals kept, signs and the characters around the digits left out | w6l1.1 |
| [Which claims are graded](#which-claims-are-graded) | a claim is graded by `citation_accuracy` only when one of its `source_ids` is a chunk id; the citation is that id, and the quote is the chunk's text | w6l1.2 |
| [Not retrieved before number mismatch](#not-retrieved-before-number-mismatch) | a cited chunk that is not among the arm's passages fails the claim first; only then is its value looked for in the cited passages, within 0.5% | w6l1.2 |
| [No score is not zero](#no-score-is-not-zero) | a reply with nothing to grade raises `CannotGrade("no_claims: ...")`: no score stored, so a run that never cites a passage is never 1.0 and never 0.0 | w6l1.3, w6l2.2 |
| [The registry](#the-registry) | `evals.GRADERS`, filled by the `@grader` decorator: a config names a grader, and the retrieval package finds the citation grader under its id | w6l1.3 |
| [One knob between two arms](#one-knob-between-two-arms) | two arms on one prompt and one model that differ in the `[arms.retrieval]` table only, so a change belongs to the passages | w6l2.1 |
| [A rule that can say no](#a-rule-that-can-say-no) | a pre-registration with a non-inferiority margin, a citation floor and a citation bar, written above the first key before any paid call | w6l2.2 |

### The numbers a passage writes

The grader compares a claim's `value` with what its cited passage prints, and a filing prints numbers many ways: `$3,210`, `(45)` for a loss, `$1.23` per share, `41.2%`, `No. 2`, `September 30, 2026`. `passage_numbers` reads every match of `\d[\d,]*(\.\d+)?` in the text, drops the separators and reads the rest as a float, in the order written: the statement of operations gives 3210, 2816, 1045, 990, 4255, 3806, 912, 804, 45, 12, 701, 633 and more, with its column dates among them. Signs are never read, since the model writes the loss as `-45` and the filing as `(45)`; the grader takes the absolute value of the claim too. A date's day and year are numbers as well, which is one of the two documented edge cases: a small value can match a page number or a year. Read [section 7 of the chapter](https://scout.edgelab.one/learn/ai-engineering/week-6/#7-the-citation_accuracy-grader-and-its-spec-15-h-0).

### Which claims are graded

analyze-3 claims have no quote field, and a claim whose text holds a digit already fails `number_in_text`. So the citation is the chunk id in `source_ids` (`<doc id>#<n>`, the `CHUNK_ID` pattern), and the quote is the chunk's text, which the arm's grading view keeps under `expected["passages"]`. A claim citing only `SOURCES` rows (`src_...`) is not graded by this grader: the week-4 validator already covers it. On the recorded exchange, 12 claims cite no passage at all, so the grader has nothing to grade; that is the honest finding, not a bug. Read [section 7](https://scout.edgelab.one/learn/ai-engineering/week-6/#7-the-citation_accuracy-grader-and-its-spec-15-h-0).

### Not retrieved before number mismatch

Two reasons, checked in order, one per claim. `not_retrieved`: a chunk id the claim cites is not among the passages the arm was sent; one unseen id fails the whole claim even when another cited passage holds the number, since a citation list is only as good as its worst entry, and ids in the chunk shape are easy to invent. `number_mismatch`: the value is not null and no number written in any cited passage is within `analyze.REL_TOL` (0.5%, relative, of the larger of the two) of it; a value that is not a number matches nothing. A null value has nothing to match and holds on its citation alone. The score is the share of graded claims whose citation holds; below 1.0 the explanation starts with the sorted, distinct reasons, so `not_retrieved, number_mismatch: 2 of 3 claims citing passages fail` reads the same whatever the order of the claims. Read [section 7](https://scout.edgelab.one/learn/ai-engineering/week-6/#7-the-citation_accuracy-grader-and-its-spec-15-h-0).

### No score is not zero

A reply that did not parse, holds no claims list or has no claim citing a chunk id raises `CannotGrade` with a message starting `no_claims`, and core `run` stores no score for it. A 1.0 there would count silence as success in every mean; a 0.0 would punish a reply that had no passage to cite, as every reply of the `none` arm. The cost is a smaller n: in the author's rerun, `citation_accuracy` was 1.000 over 3 of 20 hybrid items, too few for an interval, which is why the decision rule carries a citation floor and not only an accuracy bar. Read [section 7](https://scout.edgelab.one/learn/ai-engineering/week-6/#7-the-citation_accuracy-grader-and-its-spec-15-h-0) and [section 8](https://scout.edgelab.one/learn/ai-engineering/week-6/#8-pre-register-run-once-a-run-that-did-not-count-and-the-rerun-2-h-the-authors-paid-runs-cost-1271586).

### The registry

Every grader in `evals.py` carries `@grader`, which puts the class in `evals.GRADERS` under its `id`; `evals.graders(names)` builds the instances a config names, and `retrieval.evaluate.citation_grader()` looks `citation_accuracy` up there, refusing with a clear message when nothing is registered (the test that pinned that refusal at `week-6-start` is deleted at `week-6-end`). Registration is what lets `experiments/retrieval.toml` name the grader by its id and nothing else. Read [section 7](https://scout.edgelab.one/learn/ai-engineering/week-6/#7-the-citation_accuracy-grader-and-its-spec-15-h-0).

### One knob between two arms

The retrieval config asks analyze-3 of one model in two arms. `none` has no retrieval table; `hybrid` has the knob of section 3, `[arms.retrieval]` with `mode = "hybrid"`, `k = 5` and the digest of one pinned index, so the paid run reads the index the author built and not whatever is in the data dir. Everything else is the same: prompt, model, provider, mode, nothing dropped. The `none` request is byte-identical to week 5's `full` arm, and the `hybrid` request is the same with the top-5 passages before the prompt's closing line, as the recorded request has them. Read [section 3](https://scout.edgelab.one/learn/ai-engineering/week-6/#3-dense-vectors-fusion-a-reranker-and-the-arm-knob-1-h-0-shipped) and [section 8](https://scout.edgelab.one/learn/ai-engineering/week-6/#8-pre-register-run-once-a-run-that-did-not-count-and-the-rerun-2-h-the-authors-paid-runs-cost-1271586).

### A rule that can say no

Week 5's rule had no margin, so it could only say "go". This one is written above the first key, before any paid call: the unit (the ticker-day, paired hybrid minus none, 10 ticker clusters, a 95% interval), the primary (`claims_valid`, non-inferior when the interval's lower bound is above −0.05), and the decision: the retrieval default stays `none` unless hybrid is non-inferior and at least 25% of hybrid items cite a passage and their `citation_accuracy` is at least 0.90. The cluster is written out, `cluster = "ticker"`, since the two sessions of a ticker are not independent. On the author's rerun, the rule said no on all three counts, and the default stayed `none`, a measured negative for one model, one prompt and 20 ticker-days. Read [section 8](https://scout.edgelab.one/learn/ai-engineering/week-6/#8-pre-register-run-once-a-run-that-did-not-count-and-the-rerun-2-h-the-authors-paid-runs-cost-1271586).
