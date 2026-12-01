"""w9l1.1 the scorecard export: report.export(card_list, since) turns the scorecards `tr report` prints into one
document of aggregates (schema 1, stream_from, one entry per card with a graded trade) and report.export_text writes
it as JSON with sorted keys, a 2-space indent and a trailing newline. Every number is checked against what the
shipped report code prints for the same card, on the lab's two invented datasets (labs/w9/data/cards.json and
cards-hidden.json); helper names, key order and entry order are yours.
"""

import json
import math
import statistics
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import cards as data  # noqa: E402

from tradingresearch import report, sessions  # noqa: E402

ARM_KEYS = {"arm", "horizon", "n", "theses", "states", "fill_rate", "abstention", "win_rate", "mean_r_net",
            "real_minus_shadow", "median_mfe_r", "median_mae_r", "mde", "p1"}
STATE_KEYS = {"closed", "expired", "cancelled", "open", "proposed"}
SHAPES = {"fill_rate": {"k", "n", "p"}, "abstention": {"k", "n", "p"}, "win_rate": {"k", "n", "p", "ci95"},
          "mean_r_net": {"value", "clusters", "ci95"}, "real_minus_shadow": {"value", "clusters", "pairs", "ci95"},
          "mde": {"mde_r", "sigma_r", "alpha", "power"}, "p1": {"k", "n", "p", "ci95", "unknown", "two_by_two"}}
NULLABLE = {"real_minus_shadow", "mde", "p1"}
# Each document check runs twice: since = the dataset's first session, and since = None (pre-live sessions included).
each_since = pytest.mark.parametrize("since", ("first", None), ids=("since-first", "since-none"))


def when(since: str | None) -> str:
    return "since=None" if since is None else "since=the first session"


def exported(name: str, since: str | None) -> tuple[list[report.Card], dict[tuple[str, str], dict], dict]:
    """(the dataset's cards, the export's entries by (arm, horizon), the export as plain JSON values); `since` is
    "first" (the dataset's first session) or None."""
    first, card_list = data.load(name)
    doc = report.export(card_list, first if since else None)
    assert isinstance(doc, dict), f"report.export returned {type(doc).__name__}; expected a dict"
    plain = json.loads(json.dumps(doc, default=lambda v: f"<{type(v).__name__} {v}>"))
    arms = plain.get("arms")
    assert isinstance(arms, list), f"`arms` of the export is {arms!r:.80}; expected a list, one entry per graded card"
    found: dict[tuple[str, str], dict] = {}
    for e in arms:
        assert isinstance(e, dict) and {"arm", "horizon"} <= set(e), \
            f"an entry of `arms` is {e!r:.120}; expected a dict that names its `arm` and `horizon`"
        key = (e["arm"], e["horizon"])
        assert key not in found, (f"two entries for {key[0]} {key[1]} in the {name} export ({when(since)}); expected "
                                  f"one per card")
        found[key] = e
    return card_list, found, plain


def printed(c: report.Card, start: str) -> str:
    """The line of the card's printed scorecard that starts with `start`, as `tr report` prints it."""
    lines = [line.strip() for line in report.render_card(c)]
    return next((line for line in lines if line.startswith(start)), " / ".join(lines[:2]))


def close(got, want) -> bool:
    """Equal, floats to 1e-9 (fmean and sum / n may differ in the last bits), None only to None."""
    if want is None or got is None:
        return got is want
    if isinstance(want, list):
        return isinstance(got, list) and len(got) == len(want) and all(close(g, w) for g, w in zip(got, want))
    if isinstance(want, float):
        return isinstance(got, (int, float)) and not isinstance(got, bool) and got == pytest.approx(want, rel=1e-9,
                                                                                                     abs=1e-12)
    return type(got) is type(want) and got == want


def boot(b) -> list[float] | None:
    return None if b is None else [b.ci.lower, b.ci.upper]


def wilson(k: int, n: int) -> dict:
    w = report.wilson_interval(k, n)
    return {"k": k, "n": n, "p": w.proportion, "ci95": [w.ci.lower, w.ci.upper]}


def mismatch(c: report.Card, key: str, got, want_line: str, why: str) -> str:
    return (f"{c.arm} {c.horizon}: {key} is {json.dumps(got)[:160]}; the printed card says `{want_line}`; "
            f"expected {why}")


@each_since
@pytest.mark.parametrize("name", data.SETS)
def test_one_entry_per_card_with_a_graded_trade(name, since):
    card_list, found, _ = exported(name, since)
    for c in card_list:
        if c.trades:
            assert (c.arm, c.horizon) in found, (
                f"no entry for {c.arm} {c.horizon} ({when(since)}), a card with {len(c.trades)} graded trades; "
                f"expected one entry per card that has a graded trade")
        else:
            assert (c.arm, c.horizon) not in found, (
                f"an entry for {c.arm} {c.horizon} ({when(since)}), whose printed card says "
                f"`{report.render_card(c)[-1].strip()}`; "
                f"expected only cards with a graded trade: a card without one has no statistics to publish")
    plain = report.export([c for c in card_list if not c.trades], date(2027, 1, 4))
    assert isinstance(plain, dict) and plain.get("arms") == [], (
        f"`arms` for cards none of which has a graded trade is {plain.get('arms')!r:.80}; expected an empty list")


@each_since
@pytest.mark.parametrize("name", data.SETS)
def test_the_export_holds_aggregates_only(name, since):
    card_list, found, plain = exported(name, since)
    allowed = {s for e in found.values() for s in (e["arm"], e["horizon"])}

    def walk(value) -> None:
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, str) and value not in allowed:
            raise AssertionError(
                f"the {name} export ({when(since)}) holds the string {value!r:.80}; expected aggregates only: "
                f"numbers, and as text only each entry's arm and horizon (no thesis id, ticker, session, claim or "
                f"note)")

    walk({k: v for k, v in plain.items() if k != "stream_from"})  # stream_from, the one date, has its own test
    text = json.dumps(plain)
    for leak in sorted(data.ids(card_list)) + list(data.TICKERS):
        assert leak not in text, (f"the {name} export ({when(since)}) contains {leak!r}; expected aggregates only: no "
                                  f"thesis id or ticker anywhere, not even inside a key")


@each_since
@pytest.mark.parametrize("name", data.SETS)
def test_every_entry_has_the_pages_keys(name, since):
    _, found, plain = exported(name, since)
    assert set(plain) == {"schema", "stream_from", "arms"}, (
        f"top-level keys {sorted(plain)} ({when(since)}); expected exactly schema, stream_from and arms")
    assert plain["schema"] == 1 and type(plain["schema"]) is int, f"schema is {plain['schema']!r}; expected the int 1"
    for (arm, horizon), e in found.items():
        where = f"{arm} {horizon} ({name}, {when(since)})"
        assert set(e) == ARM_KEYS, (f"{where}: keys missing {sorted(ARM_KEYS - set(e))}, not in the schema "
                                    f"{sorted(set(e) - ARM_KEYS)}; expected exactly the page's {len(ARM_KEYS)} keys")
        assert isinstance(e["states"], dict) and set(e["states"]) == STATE_KEYS, (
            f"{where}: states is {e['states']!r:.120}; expected a count under each of {sorted(STATE_KEYS)}, zeros "
            f"included")
        for key, shape in SHAPES.items():
            value = e[key]
            if value is None and key in NULLABLE:
                continue
            assert isinstance(value, dict) and set(value) == shape, (
                f"{where}: {key} is {json.dumps(value)[:120]}; expected an object with exactly {sorted(shape)}"
                + (" or null" if key in NULLABLE else ""))


@each_since
@pytest.mark.parametrize("name", data.SETS)
def test_counts_and_rates_are_the_printed_cards(name, since):
    card_list, found, _ = exported(name, since)
    for c in (c for c in card_list if c.trades):
        e = found[(c.arm, c.horizon)]
        counts = {state.lower(): c.states.get(state, 0) for state in ("CLOSED", "EXPIRED", "CANCELLED", "OPEN",
                                                                      "PROPOSED")}
        head = printed(c, f"{c.arm} {c.horizon}:")
        assert close(e["n"], len(c.trades)), mismatch(c, "n", e["n"], head, "the number of graded trades")
        assert close(e["theses"], sum(counts.values())), mismatch(c, "theses", e["theses"], head,
                                                                  "the number of theses, every state counted")
        assert e["states"] == counts, mismatch(c, "states", e["states"], head,
                                               "each state's count, lower-case names, zeros included")
        expired = counts["expired"]
        fill = {"k": c.filled, "n": c.filled + expired, "p": c.filled / (c.filled + expired)}
        assert all(close(e["fill_rate"].get(k), v) for k, v in fill.items()), mismatch(
            c, "fill_rate", e["fill_rate"], printed(c, "fill rate").split(";")[0], "filled over filled plus expired")
        rate = {"k": c.no_trades, "n": c.answered, "p": c.no_trades / c.answered if c.answered else None}
        assert all(close(e["abstention"].get(k), v) for k, v in rate.items()), mismatch(
            c, "abstention", e["abstention"], printed(c, "fill rate").split("; ")[-1],
            "no-trades over main-analysis decisions")
        want = wilson(sum(t.r_net > 0 for t in c.trades), len(c.trades))
        assert all(close(e["win_rate"].get(k), v) for k, v in want.items()), mismatch(
            c, "win_rate", e["win_rate"], printed(c, "win rate"),
            "the winning trades (r_net above zero) of n, the proportion and its 95% interval, unrounded")


@each_since
@pytest.mark.parametrize("name", data.SETS)
def test_means_and_their_intervals_are_the_printed_cards(name, since):
    card_list, found, _ = exported(name, since)
    for c in (c for c in card_list if c.trades):
        e = found[(c.arm, c.horizon)]
        want = {"value": statistics.fmean(t.r_net for t in c.trades), "clusters": report.cluster_count(c.trades),
                "ci95": boot(report.mean_r(c.trades))}
        assert all(close(e["mean_r_net"].get(k), v) for k, v in want.items()), mismatch(
            c, "mean_r_net", e["mean_r_net"], printed(c, "mean r_net"),
            f"the mean r_net, its distinct entry sessions and its cluster-bootstrap interval (null under "
            f"{report.MIN_CLUSTERS} sessions)")
        pairs = report.paired(c.trades)
        if not pairs:
            assert e["real_minus_shadow"] is None, mismatch(
                c, "real_minus_shadow", e["real_minus_shadow"], printed(c, "real - shadow"),
                "null: no trade of this card has a shadow outcome")
            continue
        want = {"value": statistics.fmean(t.r_net - t.shadow_r_net for t in pairs),
                "clusters": report.cluster_count(pairs), "pairs": len(pairs), "ci95": boot(report.real_vs_shadow(c.trades))}
        got = e["real_minus_shadow"]
        assert isinstance(got, dict) and all(close(got.get(k), v) for k, v in want.items()), mismatch(
            c, "real_minus_shadow", got, printed(c, "real - shadow"),
            "the mean of real minus shadow over the trades with a shadow outcome only, their count, their distinct "
            "sessions and the paired interval")


@each_since
@pytest.mark.parametrize("name", data.SETS)
def test_medians_power_and_p1_are_the_printed_cards(name, since):
    card_list, found, _ = exported(name, since)
    for c in (c for c in card_list if c.trades):
        e, n = found[(c.arm, c.horizon)], len(c.trades)
        medians = (statistics.median(t.mfe_r for t in c.trades), statistics.median(t.mae_r for t in c.trades))
        assert close(e["median_mfe_r"], medians[0]) and close(e["median_mae_r"], medians[1]), mismatch(
            c, "(median_mfe_r, median_mae_r)", [e["median_mfe_r"], e["median_mae_r"]], printed(c, "median MFE"),
            "the medians of the trades' MFE and MAE")
        line = printed(c, "with n =")
        if n < 2:
            assert e["mde"] is None, mismatch(c, "mde", e["mde"], line, "null: sigma needs two trades")
        else:
            sd = statistics.stdev(t.r_net for t in c.trades)
            m = report.mde_continuous(n, sd)
            want = {"mde_r": m.mde, "sigma_r": sd, "alpha": m.alpha, "power": m.power}
            assert isinstance(e["mde"], dict) and all(close(e["mde"].get(k), v) for k, v in want.items()), mismatch(
                c, "mde", e["mde"], line, "the detectable effect at this n, the sample sigma of r_net it is computed "
                "from, alpha and power")
        judged = [t for t in c.trades if t.p1 is not None]
        line = printed(c, "P1")
        if not judged:
            assert e["p1"] is None, mismatch(c, "p1", e["p1"], line, "null: no trade has a P1 result")
            continue
        decided = [t for t in judged if t.p1 != "unknown"]
        met = (wilson(sum(t.p1 == "met" for t in decided), len(decided)) if decided
               else {"k": 0, "n": 0, "p": None, "ci95": None})
        want = {**met, "unknown": len(judged) - len(decided), "two_by_two": report.two_by_two(c.trades)}
        assert isinstance(e["p1"], dict) and all(close(e["p1"].get(k), v) for k, v in want.items()), mismatch(
            c, "p1", e["p1"], line, "met of the met-or-not-met trades with its 95% interval (k and n 0, p and ci95 "
            "null when every judged trade is unknown), the unknowns counted apart, and the 2x2")


@pytest.mark.parametrize("name", data.SETS)
def test_stream_from_is_the_iso_date_or_null(name):
    first, card_list = data.load(name)
    for since in (first, sessions.FIRST_SESSION, None):
        doc = report.export(card_list, since)
        want = since.isoformat() if since else None
        assert doc["stream_from"] == want, (
            f"stream_from is {doc['stream_from']!r} for since={since!r}; expected the first session as an ISO date "
            f"string, or null when pre-live sessions are included")


@each_since
@pytest.mark.parametrize("name", data.SETS)
def test_the_text_is_sorted_indented_and_ends_in_a_newline(name, since):
    first, card_list = data.load(name)
    cut = first if since else None
    text = report.export_text(card_list, cut)
    assert isinstance(text, str), f"report.export_text returned {type(text).__name__}; expected the JSON text, a str"
    doc = json.loads(text)
    assert doc == json.loads(json.dumps(report.export(card_list, cut))), (
        "report.export_text parses to something other than report.export of the same cards; expected the same "
        "document as text")
    assert text.endswith("}\n"), (f"the text ends {text[-12:]!r}; expected exactly one trailing newline after the "
                                  f"closing brace, as a text file ends")
    want = json.dumps(doc, indent=2, sort_keys=True) + "\n"
    if text != want:
        got_lines, want_lines = text.split("\n"), want.split("\n")
        i = next((i for i, (g, w) in enumerate(zip(got_lines, want_lines)) if g != w), len(got_lines) - 1)
        raise AssertionError(
            f"line {i + 1} of the text is {got_lines[i]!r:.80}; expected keys sorted at every level and a 2-space "
            f"indent, so a rerun on the same data is byte-identical and a diff of two exports shows only what "
            f"changed")
    assert report.export_text(card_list, cut) == text, (f"a second call ({when(since)}) gave other text; expected the "
                                                         f"same bytes")


@pytest.mark.parametrize("field", ("r_net", "mfe_r", "mae_r"))
def test_a_nan_is_refused_not_written(field):
    values = {"r_net": 0.4, "mfe_r": 0.5, "mae_r": -0.5} | {field: math.nan}
    bad = report.Trade("th_FAKEA_20270202_day_ch0", date(2027, 2, 2), values["r_net"], None, values["mfe_r"],
                       values["mae_r"])
    card = report.Card("champion", "day", {"CLOSED": 1}, 1, 0, 1, (bad,))
    try:
        text = report.export_text([card], None)
    except ValueError:
        return
    raise AssertionError(f"report.export_text wrote {text.split(chr(10))[0]}... over a trade whose {field} is NaN "
                         f"(`NaN` in the text: {'NaN' in text}); expected a ValueError: NaN is not JSON, and a "
                         f"published file a strict parser rejects is worse than none")
