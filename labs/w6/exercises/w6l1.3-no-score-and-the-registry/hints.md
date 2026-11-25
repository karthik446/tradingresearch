# Hints: w6l1.3

## Hint 1

No score is not a score of zero. The runner has an exception for it, already used by the graders above yours: raise it
before any claim is read when the reply did not parse or has no claims list, and again after the graded claims were
picked when there is none, each with a message that starts with the word the test looks for and then says why. An arm
without retrieval sends a view with no passages key, or with it set to null: read it as an empty mapping, so every
cited chunk is simply not retrieved there.

## Hint 2

Registration is one line, the same one every other grader in the file carries above its class. Once it is there, the
registry maps the id to the class, evals.graders builds an instance from the name, and the retrieval package finds it
without being told; nothing else changes. Keep the w6l1.2 behaviour as it was: the no-score cases come first, the
scoring after.
