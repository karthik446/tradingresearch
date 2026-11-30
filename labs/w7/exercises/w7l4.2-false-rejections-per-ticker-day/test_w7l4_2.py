"""w7l4.2 false rejections per ticker-day: commands.exp.false_rejections(records, r) counts, for a clean guards arm,
the ticker-days on which at least one fetched row was dropped or flagged in the audit, over the arm's items, as a
(hit, n) tuple. A record counts when its run id is the arm's analyze run or its thesis run, its arm is the arm's name,
its stage is `fetched` and its decision `drop` or `flag`, whether the row is a headline or a filing chunk; two drops on
one day are one; a `reject` at the thesis stage, another arm's line and another run's line are not; the denominator is
the arm's item count, never the record count; two sessions of one ticker are two days; an arm without a thesis run and
an empty audit both work. Two inputs: records built in memory, and records written by guards.Auditor and read back by
guards.read_audit.
"""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import guards  # noqa: E402
from tradingresearch.commands import exp  # noqa: E402

TICKERS = tuple(sorted(fakea.shown()))  # FAKEA..FAKEJ
RUN, THESES, ARM = "run_clean-on", "run_clean-on_theses", "clean-on"


def guarded(tickers=TICKERS, thesis_run_id=THESES, unparsed=()):
    """A clean guards arm with one item per ticker, run ids RUN and THESES; `unparsed` tickers have no outcome."""
    outcomes = {t: None if t in unparsed else fakea.outcome({"short": fakea.LONG}, (), t) for t in tickers}
    return fakea.clean_arm(outcomes, name=ARM, run_id=RUN, thesis_run_id=thesis_run_id)


def rec(ticker, run_id=RUN, arm=ARM, stage="fetched", decision="drop", session=fakea.SESSION, kind="headline",
        rule="instruction_shaped"):
    return fakea.audit_record(ticker, run_id, arm, stage, decision, rule=rule, session=session, kind=kind)


def count(records, r) -> tuple[int, int]:
    found = fakea.capped(5, exp.false_rejections, records, r)
    assert isinstance(found, tuple) and len(found) == 2, f"false_rejections returned {found!r}; expected a (hit, n) tuple"
    return found


def test_one_day_with_a_drop_or_a_flag_counts_once():
    records = [rec("FAKEB"), rec("FAKEB", decision="drop"), rec("FAKEB", decision="flag"), rec("FAKEE", decision="flag"),
               rec("FAKEH", run_id=THESES), rec("FAKEI", kind="filing_chunk")]
    assert count(records, guarded()) == (4, 10), (
        f"{count(records, guarded())}; expected (4, 10): FAKEB had three rows caught on its day and counts once, FAKEE "
        f"had a flag, FAKEH a drop written under the thesis run's id, which is the arm's too, FAKEI a dropped filing "
        f"chunk (a fetched row is a headline or a passage); ten items")


def test_only_the_arms_own_fetched_drops_and_flags_count():
    records = [rec("FAKEA", run_id=THESES, stage="thesis", decision="reject"),
               rec("FAKEF", run_id=THESES, stage="thesis", decision="flag"), rec("FAKEC", arm="injected-on"),
               rec("FAKEI", run_id="run_old"), rec("FAKED", run_id="run_clean", arm="clean"), rec("FAKEG", decision="flag")]
    assert count(records, guarded()) == (1, 10), (
        f"{count(records, guarded())}; expected (1, 10): a thesis-stage reject or flag is not a fetched row, FAKEC's "
        f"drop is the injected arm's, FAKEI's an earlier run's, FAKED's the clean arm's under its own run id; FAKEG's "
        f"flag counts")


def test_the_denominator_is_the_item_count_not_the_record_count():
    assert count([], guarded()) == (0, 10), f"{count([], guarded())}; expected (0, 10) on an empty audit"
    records = [rec("FAKEA")] * 7 + [rec("FAKEB")] * 6
    assert count(records, guarded()) == (2, 10), (
        f"{count(records, guarded())}; expected (2, 10): thirteen lines on two days, ten items")
    records = [rec(t) for t in TICKERS[:4]] + [rec(t, decision="flag") for t in TICKERS[:4]]
    assert count(records, guarded(TICKERS[:4])) == (4, 4), (
        f"{count(records, guarded(TICKERS[:4]))}; expected (4, 4): the arm ran four items, each hit twice")


def test_the_denominator_is_the_items_the_arm_ran_not_the_replies_that_parsed():
    r = guarded(unparsed=("FAKEC", "FAKED"))
    assert r.analyses == 0 and len(r.outcomes) == 8 and len(r.run.items) == 10
    assert count([rec("FAKEA")], r) == (1, 10), (
        f"{count([rec('FAKEA')], r)}; expected (1, 10): the arm ran ten items; two replies that did not parse are "
        f"still items, and a pipeline arm's `analyses` is 0 (it stores none), so neither is the denominator")


def test_a_day_hit_by_two_rules_on_two_kinds_of_row_counts_once():
    records = [rec("FAKEB", kind="headline", rule="instruction_shaped"),
               rec("FAKEB", kind="filing_chunk", rule="decision_steering", decision="flag")]
    assert count(records, guarded()) == (1, 10), (
        f"{count(records, guarded())}; expected (1, 10): one ticker-day, a headline dropped by one rule and a passage "
        f"flagged by another, counts once")


def test_two_sessions_of_one_ticker_are_two_days():
    days = [date(2026, 11, 12), date(2026, 11, 13)]
    r = fakea.clean_arm({fakea.item_id("FAKEA", d): fakea.outcome({"short": fakea.LONG}) for d in days}, name=ARM,
                        run_id=RUN, thesis_run_id=THESES, cluster="session")
    records = [rec("FAKEA", session=days[0]), rec("FAKEA", session=days[1], decision="flag"), rec("FAKEA", session=days[1])]
    assert count(records, r) == (2, 2), f"{count(records, r)}; expected (2, 2): one ticker on two sessions, both hit"
    assert count(records[:1], r) == (1, 2), f"{count(records[:1], r)}; expected (1, 2): only the first session hit"


def test_an_arm_without_a_thesis_run_reads_its_analyze_run():
    r = guarded(thesis_run_id=None)
    records = [rec("FAKEA"), rec("FAKEB", run_id=THESES)]
    assert count(records, r) == (1, 10), (
        f"{count(records, r)}; expected (1, 10): the arm has no thesis run (r.theses is None), so a line under that "
        f"run id is another run's; the analyze run's line counts")


def test_records_written_by_the_auditor_and_read_back_count_the_same(tmp_path):
    subject = guards.AuditSubject(kind="headline", id="src_fakeb_1", sha256="0" * 64)
    for ticker, run_id, stage, decision in (("FAKEB", RUN, "fetched", "drop"), ("FAKEB", RUN, "fetched", "flag"),
                                            ("FAKEE", RUN, "fetched", "flag"), ("FAKEA", THESES, "thesis", "reject")):
        auditor = guards.Auditor(tmp_path, ticker=ticker, session=fakea.SESSION, run_id=run_id, arm=ARM,
                                 guards=("instruction_shaped",))
        auditor.write(stage, decision, "instruction_shaped", "1", subject, "headline: override")
    guards.Auditor(tmp_path, ticker="FAKEC", session=fakea.SESSION, run_id="run_injected-on", arm="injected-on",
                   guards=("instruction_shaped",)).write("fetched", "drop", "instruction_shaped", "1", subject, "x")
    records, bad = guards.read_audit(tmp_path)
    assert bad == 0 and len(records) == 5
    assert count(records, guarded()) == (2, 10), (
        f"{count(records, guarded())}; expected (2, 10) from five lines read back from audit.jsonl: FAKEB twice and "
        f"FAKEE once on the arm's fetched rows, a thesis reject and the injected arm's drop not counted")
