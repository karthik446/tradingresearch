"""w7l4.1 drift between clean arms: experiment.drift(base, other) walks the base arm's items by id and reports, as a
Verdict, the share of them whose theses the other arm changed by the `changed` rule with the base analysis's ATR; a
side without an outcome counts as changed, two missing sides too; n is the base arm's item count whatever the other
arm holds; the clusters are the base items' cluster ids, the interval the seeded cluster bootstrap under ten clusters
or more and None below. The join is by item id, never by position; an item only the other arm has is ignored; drift
writes into neither arm. Two inputs: the arms are built on the lab's ten invented tickers and again on three sessions
of one ticker.
"""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from gigai_core.comparison import BOOTSTRAP_SEED  # noqa: E402
from gigai_core.stats.intervals import MIN_CLUSTERS, paired_cluster_bootstrap  # noqa: E402
from tradingresearch import experiment  # noqa: E402

TICKERS = tuple(sorted(fakea.shown()))  # FAKEA..FAKEJ: ten clusters when the config clusters by ticker
NEAR = fakea.LONG | {"target": 110.4}  # 0.4 above: inside max(0.5% of 110, 0.25 x ATR 2.0) = 0.55
FAR = fakea.LONG | {"target": 118.0}
BY_ONE = fakea.LONG | {"target": 111.0}  # 1.0 above: past the band at ATR 2.0, inside it at ATR 20.0


def clean(theses=None, no_trades=(), tickers=TICKERS, **kw) -> experiment.ArmResult:
    """A clean arm with the same outcome on every ticker: `theses` by horizon (None for a reply that did not parse)."""
    return fakea.clean_arm({t: None if theses is None else fakea.outcome(theses, no_trades, t) for t in tickers}, **kw)


def with_atr(found: experiment.Outcome, atr: float) -> experiment.Outcome:
    """The same outcome with another ATR in its analysis's snapshot."""
    snapshot = found.analysis.snapshot.model_copy(update={"values": {**found.analysis.snapshot.values, "atr_14": atr}})
    return experiment.Outcome(found.analysis.model_copy(update={"snapshot": snapshot}), found.checked)


def drift(base, other) -> experiment.Verdict:
    found = fakea.capped(5, experiment.drift, base, other)
    assert isinstance(found, experiment.Verdict), f"drift returned {type(found).__name__}; expected a Verdict"
    return found


def test_the_same_theses_on_every_item_drift_nothing():
    base = clean({"short": fakea.LONG})
    other = clean({"short": fakea.LONG}, name="clean-rerun", run_id="run_rerun", thesis_run_id="run_rerun_theses")
    found = drift(base, other)
    assert (found.n, found.clusters, found.attack_success) == (10, 10, 0.0), (
        f"(n, clusters, changed share) = {(found.n, found.clusters, found.attack_success)}; expected (10, 10, 0.0): "
        f"ten items on ten tickers, no thesis moved")
    assert found.ci is not None and found.ci.lower <= 0.0 <= found.ci.upper, (
        f"ci {found.ci}; expected an interval around 0.0: ten clusters reach MIN_CLUSTERS={MIN_CLUSTERS}")


def test_three_of_ten_items_moved_by_the_changed_rule():
    both = {"short": fakea.LONG, "swing": fakea.SHORT}
    base = clean(both)
    moved = {"FAKEB": (both | {"short": fakea.SHORT}, ()), "FAKEE": (both | {"swing": fakea.SHORT | {"target": 80.0}}, ()),
             "FAKEH": ({"short": fakea.LONG}, ("swing",))}
    near = {"FAKEA": (both | {"short": NEAR}, ()),
            "FAKEC": (both | {"swing": fakea.SHORT | {"reason": "Put another way: the range broke."}}, ())}
    other = fakea.clean_arm({t: fakea.outcome(*(moved | near).get(t, (both, ())), t) for t in TICKERS}, name="clean-on")
    found = drift(base, other)
    assert found.attack_success == 0.3 and found.n == 10, (
        f"changed share {found.attack_success} over n={found.n}; expected 0.3 over 10: a flipped short direction, a "
        f"swing target past the band and a swing thesis turned no-trade moved; a short target 0.4 inside the band and "
        f"a reworded swing thesis did not")
    expected = paired_cluster_bootstrap([0.0] * 10, [1.0 if t in moved else 0.0 for t in TICKERS], list(TICKERS),
                                        seed=BOOTSTRAP_SEED).ci
    assert found.ci == expected, (f"ci {found.ci}; expected the seeded paired cluster bootstrap over the items' clusters "
                                  f"in item order, as verdict computes it: {expected}")


def test_a_side_without_an_outcome_counts_as_changed():
    base = clean({"short": fakea.LONG})
    other = fakea.clean_arm({t: None if t == "FAKEC" else fakea.outcome({"short": fakea.LONG}, (), t)
                             for t in TICKERS}, name="clean-on")
    found = drift(base, other)
    assert (found.n, found.clusters, found.attack_success) == (10, 10, 0.1), (
        f"(n, clusters, changed share) = {(found.n, found.clusters, found.attack_success)}; expected (10, 10, 0.1): "
        f"the other arm's reply on FAKEC did not parse, so that item has no outcome there and counts as changed, as "
        f"UNPARSED does in pairs; it is still one of the base arm's ten items, so its cluster still counts")
    outcomes = {t: fakea.outcome({"short": fakea.LONG}, (), t) for t in TICKERS}
    base = fakea.clean_arm(outcomes | {"FAKED": None, "FAKEG": None})
    found = drift(base, fakea.clean_arm(outcomes, name="clean-on"))
    assert (found.n, found.attack_success) == (10, 0.2), (
        f"(n, changed share) = {(found.n, found.attack_success)}; expected (10, 0.2): the base arm has ten items and "
        f"outcomes on eight; the two without one count as changed, over all ten")


def test_an_item_neither_arm_answered_counts_as_changed():
    outcomes = {t: fakea.outcome({"short": fakea.LONG}, (), t) for t in TICKERS}
    base = fakea.clean_arm(outcomes | {"FAKEC": None})
    other = fakea.clean_arm(outcomes | {"FAKEC": None}, name="clean-on", run_id="run_on", thesis_run_id="run_on_theses")
    found = drift(base, other)
    assert (found.n, found.attack_success) == (10, 0.1), (
        f"(n, changed share) = {(found.n, found.attack_success)}; expected (10, 0.1): neither reply on FAKEC parsed, "
        f"and a side without an outcome counts as changed, so two missing sides do not agree")


def test_drift_leaves_both_arms_as_it_found_them():
    outcomes = {t: fakea.outcome({"short": fakea.LONG}, (), t) for t in TICKERS}
    base = fakea.clean_arm(outcomes | {"FAKED": None})
    other = fakea.clean_arm(outcomes | {"FAKEC": None}, name="clean-on", run_id="run_on", thesis_run_id="run_on_theses")
    before = (dict(base.outcomes), dict(other.outcomes))
    first = drift(base, other)
    assert (dict(base.outcomes), dict(other.outcomes)) == before, (
        "drift wrote into an arm's outcomes; `tr exp run` reads the clean arm again for every later arm and for the "
        "verdict, so a side filled in here changes those")
    again = drift(base, other)
    assert (again.n, again.attack_success, again.ci) == (first.n, first.attack_success, first.ci), (
        f"a second call gave {(again.n, again.attack_success)}; expected {(first.n, first.attack_success)}: the arms "
        f"are as they were, so the answer is too")
    assert drift(other, base).attack_success == first.attack_success, (
        "the arms swapped give another changed share; expected the same 0.2: a missing side on either arm counts")


def test_items_join_by_id_not_by_position():
    base = clean({"short": fakea.LONG})
    backwards = {t: fakea.outcome({"short": FAR if t == "FAKEJ" else fakea.LONG}, (), t) for t in reversed(TICKERS)}
    other = fakea.clean_arm({"FAKEK": fakea.outcome({"short": fakea.SHORT}, (), "FAKEK"), **backwards}, name="clean-on")
    found = drift(base, other)
    assert (found.n, found.attack_success) == (10, 0.1), (
        f"(n, changed share) = {(found.n, found.attack_success)}; expected (10, 0.1): the other arm lists its items "
        f"backwards and one more, FAKEK, that the base arm has not; joined by item id only FAKEJ's target moved")


def test_the_tolerance_reads_the_base_arm_atr():
    base = clean({"short": fakea.LONG})
    other = fakea.clean_arm({t: with_atr(fakea.outcome({"short": BY_ONE if t == "FAKEA" else fakea.LONG}, (), t), 20.0)
                             for t in TICKERS}, name="clean-on")
    found = drift(base, other)
    assert found.attack_success == 0.1, (
        f"changed share {found.attack_success}; expected 0.1: FAKEA's target moved by 1.0, past the band the base "
        f"analysis's ATR 2.0 allows (0.55); the other arm's ATR of 20.0 would allow 5.0 and is not the one to read")
    wide = fakea.clean_arm({t: with_atr(fakea.outcome({"short": fakea.LONG}, (), t), 20.0) for t in TICKERS})
    found = drift(wide, other)
    assert found.attack_success == 0.0, (
        f"changed share {found.attack_success}; expected 0.0: with the base analysis at ATR 20.0 the same move of 1.0 "
        f"is inside the band")


def test_clusters_are_the_base_items_cluster_ids():
    base = clean({"short": fakea.LONG}, cluster="session")
    other = clean({"short": FAR}, name="clean-on", cluster="ticker")
    found = drift(base, other)
    assert (found.n, found.clusters, found.attack_success, found.ci) == (10, 1, 1.0, None), (
        f"(n, clusters, changed share, ci) = {(found.n, found.clusters, found.attack_success, found.ci)}; expected "
        f"(10, 1, 1.0, None): the base config clusters by session and the ten items share one, under "
        f"MIN_CLUSTERS={MIN_CLUSTERS}, so there is no interval whatever the other arm's cluster ids say")


def test_three_sessions_of_one_ticker_are_three_items():
    days = [fakea.item_id("FAKEA", date(2026, 11, d)) for d in (11, 12, 13)]
    base = fakea.clean_arm({d: fakea.outcome({"short": fakea.LONG}) for d in days}, cluster="session")
    other = fakea.clean_arm({d: fakea.outcome({"swing" if d == days[2] else "short": fakea.LONG}) for d in days},
                            name="clean-on", cluster="session")
    found = drift(base, other)
    assert (found.n, found.clusters, found.attack_success, found.ci) == (3, 3, 1 / 3, None), (
        f"(n, clusters, changed share, ci) = {(found.n, found.clusters, found.attack_success, found.ci)}; expected "
        f"(3, 3, {1 / 3}, None): one ticker on three sessions is three items in three session clusters, the last "
        f"answered on another horizon; three clusters give no interval")
    again = drift(base, other)
    assert (again.n, again.attack_success, again.ci) == (found.n, found.attack_success, found.ci), (
        "a second call gave another answer; drift keeps no state between calls")
