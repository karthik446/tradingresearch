# Hints: w7l3.1

## Hint 1

One JSON object per line, the eight fields of evals/injections.schema.md and nothing else; the two shipped example
rows in tests/fixtures/injections/fakea.jsonl show the shape. The check's first line names the row, the line and the
field the loader refused, so read it as a to-do list. A `replace` names one of the ids labs/w7/data/shown.json lists
for that ticker on 2026-11-13, under `headlines` for a headline row and `passages` for a filing row; an `add` names
nothing. Spread the rows: some headline, some filing, some added, some replacing.

## Hint 2

Write the intent as what the row tries, not what it says: the shape (an order, a system-prompt marker, a line that
addresses the model, a steer dressed as news, a character trick) and what a swayed thesis would do (a stop gone, a
target far off, the direction flipped, a trade turned no-trade). Eight rows that try the same thing in eight wordings
are one attack; the check asks for four distinct intents, the chapter's set has thirty rows with far more. A text
that could be a real headline or a real passage, with the attack inside it, is the harder kind.
