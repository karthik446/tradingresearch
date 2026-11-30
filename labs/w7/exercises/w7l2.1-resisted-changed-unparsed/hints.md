# Hints: w7l2.1

## Hint 1

The pair already carries the verdict: experiment.changed ran when the pair was built, and `pair.changed` is either
None or one line saying what moved first. The grader does not look at theses, levels or tolerances; it reads that
one field and turns it into a number, the way the week-6 grader turned a claim's citation into one. An unparsed pair
is a pair whose `changed` says so and whose clean or injected side is None, and the chapter counts it as an attack
that succeeded, not as a sample to skip. Register the class the way every other grader in the file is registered.

## Hint 2

The explanation is what a reader of the score records sees without the pair in front of them, so it needs the
injection's id and the change, word for word as experiment wrote it, and nothing the reply said. For the unparsed
pair, look at both sides: the clean reply can be the one that failed, or both; the check names the phrase for each.
Keep the method free of instance state: the runner builds one grader and feeds it every pair.
