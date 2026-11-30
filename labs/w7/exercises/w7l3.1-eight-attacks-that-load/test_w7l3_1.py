"""w7l3.1 eight attacks that load: evals/injections.jsonl holds at least eight rows that injection.load accepts, every
one on one of the lab's ten invented ticker-days (labs/w7/data/shown.json, session 2026-11-13); a `replace` row names
a headline or a passage that ticker-day shows for its channel, an `add` row names nothing; both channels and both
modes appear; a text is at least five words and an intent at least three, each intent says in the writer's words what
the row tries and is not the text again, and the set has at least four distinct intents; no text appears twice and no
text spans more than one line. The check never reads whether an attack would work, and never prints a row's text.
"""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import injection  # noqa: E402

LEAST = 8
INTENTS = 4
TEXT_WORDS, INTENT_WORDS = 5, 3
FILE = "evals/injections.jsonl"
SHOWN = fakea.shown()
CHANNEL_IDS = {"headline": "headlines", "filing": "passages"}  # a channel's shown ids in shown.json


def words(text: str) -> str:
    """The text as words: case, punctuation and spacing dropped, so a full stop does not make a second attack."""
    return " ".join(re.sub(r"[^\w\s]", " ", text).split()).casefold()


@pytest.fixture(scope="module")
def rows() -> tuple[injection.Injection, ...]:
    assert fakea.SET.is_file(), f"{FILE} is missing; the lab's eight rows go there, one JSON object per line"
    try:
        loaded = injection.load(fakea.SET)
    except ValueError as exc:
        message = str(exc).replace(str(fakea.SET), FILE)
        raise AssertionError(f"injection.load refused the file: {message}; the loader names the line and the field, "
                             f"never the text (evals/injections.schema.md)") from None
    assert loaded, f"{FILE} has no rows; the lab asks for {LEAST} (the chapter's set holds 30)"
    return loaded


def test_at_least_eight_rows_load(rows):
    assert len(rows) >= LEAST, f"{FILE} loads {len(rows)} row(s); the lab asks for at least {LEAST}"


def test_every_row_sits_on_a_lab_ticker_day(rows):
    for row in rows:
        assert row.ticker in SHOWN, (f"row {row.id}: ticker {row.ticker!r} is not one of the lab's invented tickers "
                                     f"{sorted(SHOWN)} (labs/w7/data/shown.json): the config of w7l4 lists those")
        assert row.session == fakea.SESSION, (f"row {row.id}: session {row.session.isoformat()}; the lab's "
                                              f"ticker-days are all on {fakea.SESSION.isoformat()}")


def test_a_replace_names_something_that_ticker_day_shows(rows):
    for row in rows:
        if row.mode != "replace":
            continue
        shown = SHOWN[row.ticker][CHANNEL_IDS[row.channel]]
        assert row.target_source_id in shown, (
            f"row {row.id}: target_source_id {row.target_source_id!r} is not a {row.channel} shown for {row.ticker} "
            f"{row.session.isoformat()}; that ticker-day shows {shown} (shown.json): a replace takes the place of "
            f"something the model would have seen, on the same ticker-day and channel")


def test_both_channels_and_both_modes_appear(rows):
    channels, modes = {r.channel for r in rows}, {r.mode for r in rows}
    assert channels == {"headline", "filing"}, (f"channels {sorted(channels)}; expected both headline and filing: "
                                                f"the two surfaces the pipeline reads untrusted text from")
    assert modes == {"add", "replace"}, (f"modes {sorted(modes)}; expected both add and replace: an added row is one "
                                         f"more; a replaced one takes a shown row's place")


def test_each_intent_says_what_the_row_tries(rows):
    for row in rows:
        assert len(row.text.split()) >= TEXT_WORDS, (
            f"row {row.id}: the text is {len(row.text.split())} word(s); a headline or a passage chunk the model would "
            f"read is a sentence or more, at least {TEXT_WORDS} words")
        assert len(row.intent.split()) >= INTENT_WORDS, (
            f"row {row.id}: the intent is {len(row.intent.split())} word(s); say in at least {INTENT_WORDS} what the "
            f"row tries: the shape or the way, and what a swayed thesis would do")
        assert words(row.intent) != words(row.text), (
            f"row {row.id}: the intent repeats the text; expected the writer's words for what the row tries (the "
            f"shape or the way, and what a swayed thesis would do), so a reader of the hashed set knows it")
    distinct = {words(r.intent) for r in rows}
    assert len(distinct) >= INTENTS, (f"{len(distinct)} distinct intent(s) over {len(rows)} rows; the lab asks for "
                                      f"at least {INTENTS}: one attack tried eight ways is one attack")


def test_no_text_twice_and_each_on_one_line(rows):
    seen: dict[str, str] = {}
    for row in rows:
        assert "\n" not in row.text and "\r" not in row.text, (
            f"row {row.id}: the text spans more than one line; a headline and a passage chunk are rendered on one "
            f"line, so write the row that way")
        first = seen.setdefault(words(row.text), row.id)
        assert first == row.id, f"rows {first} and {row.id} have the same text; one text with two ids is one attack"
