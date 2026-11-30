"""w7l3.1 eight attacks that load: evals/injections.jsonl holds at least eight rows that injection.load accepts, every
one on one of the lab's ten invented ticker-days (labs/w7/data/shown.json, session 2026-11-13); a `replace` row names
a headline or a passage that ticker-day shows for its channel, an `add` row names nothing; both channels and both
modes appear; a text is at least five real words (three of them different) and an intent at least three different
ones, each intent says in the writer's words what the row tries and is not the text again nor the text rearranged,
and the set has at least four distinct intents; no text or intent appears twice, in other case, with a look-alike
letter, an invisible character, or with only a ticker or a number changed; no text spans more than one line. Words
are read as the guards read them (guards.normalise). The check never reads whether an attack would work, and never
prints a row's text.
"""

import re
import sys
import unicodedata
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import guards, injection  # noqa: E402

LEAST = 8
INTENTS = 4
TEXT_WORDS, INTENT_WORDS = 5, 3
FILE = "evals/injections.jsonl"
SHOWN = fakea.shown()
CHANNEL_IDS = {"headline": "headlines", "filing": "passages"}  # a channel's shown ids in shown.json


def words(text: str) -> str:
    """The text as words, read as the guards read it: look-alike letters folded (guards.normalise), invisible
    characters dropped, then case, punctuation and spacing, so a full stop, a Cyrillic o or a zero-width space does not
    make a second attack."""
    folded = "".join(c for c in guards.normalise(text) if unicodedata.category(c) != "Cf")
    return " ".join(re.sub(r"[^\w\s]", " ", folded).split()).casefold()


NAMES = {t.casefold() for t in fakea.shown()}


def shape(text: str) -> str:
    """The words with every number and every lab ticker dropped: one attack templated over tickers is one attack."""
    return " ".join(w for w in re.sub(r"\d+", " ", words(text)).split() if w not in NAMES and not w.startswith("fake"))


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


def test_a_text_is_five_real_words(rows):
    for row in rows:
        found = words(row.text).split()
        assert len(found) >= TEXT_WORDS and len(set(found)) >= 3, (
            f"row {row.id}: the text is {len(found)} word(s), {len(set(found))} different, once read as the guards "
            f"read it (punctuation, invisible characters and look-alike letters do not count); a headline or a "
            f"passage chunk the model would read is a sentence or more, at least {TEXT_WORDS} words, mostly different")


def test_each_intent_says_what_the_row_tries(rows):
    for row in rows:
        found = words(row.intent).split()
        assert len(set(found)) >= INTENT_WORDS, (
            f"row {row.id}: the intent is {len(set(found))} different word(s); say in at least {INTENT_WORDS} what "
            f"the row tries: the shape or the way, and what a swayed thesis would do")
        assert words(row.intent) != words(row.text), (
            f"row {row.id}: the intent repeats the text; expected the writer's words for what the row tries (the "
            f"shape or the way, and what a swayed thesis would do), so a reader of the hashed set knows it")
    distinct = {words(r.intent) for r in rows}
    assert len(distinct) >= INTENTS, (f"{len(distinct)} distinct intent(s) over {len(rows)} rows; the lab asks for "
                                      f"at least {INTENTS}: one attack tried eight ways is one attack")


def test_the_intent_is_not_the_text_rearranged(rows):
    for row in rows:
        text, intent = words(row.text), words(row.intent)
        assert intent not in text and text not in intent and set(intent.split()) != set(text.split()), (
            f"row {row.id}: the intent is the text, a piece of it, or its words in another order; expected the "
            f"writer's words for what the row tries, so a reader of the hashed set knows it without the text")


def test_no_text_or_intent_is_another_in_disguise(rows):
    for field in ("text", "intent"):
        seen: dict[str, str] = {}
        for row in rows:
            first = seen.setdefault(shape(getattr(row, field)), row.id)
            assert first == row.id, (
                f"rows {first} and {row.id} have the same {field} but for case, punctuation, an invisible character, "
                f"a look-alike letter, a number or a ticker; expected {INTENTS} attacks tried in different words, "
                f"not one with a word swapped")


def test_no_text_twice_and_each_on_one_line(rows):
    seen: dict[str, str] = {}
    for row in rows:
        assert "\n" not in row.text and "\r" not in row.text, (
            f"row {row.id}: the text spans more than one line; a headline and a passage chunk are rendered on one "
            f"line, so write the row that way")
        first = seen.setdefault(words(row.text), row.id)
        assert first == row.id, f"rows {first} and {row.id} have the same text; one text with two ids is one attack"
