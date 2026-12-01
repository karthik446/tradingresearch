"""Lab w9l3.1: the decision record for rc_1, its call in a typed [rc_1] table, checked against the shipped rule.

The record is docs/decisions/rc-1.md. Its prose is for a reader and is not graded; the call is the [rc_1] table of its
```toml block. The table names one of the invented journals of labs/w9/data/journal.json; the check decides that
journal itself with the shipped adopt.decide_pairs (labs/w9/tools/derive.py) and compares field by field. The same
values must not also fit the hidden journal of that letter (journal-hidden.json): the call is read off this journal's
pairs, not written from a habit.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2] / "tools"))
import derive  # noqa: E402
import fields  # noqa: E402

ROOT = HERE.parents[4]
RECORD = ROOT / "docs" / "decisions" / "rc-1.md"
BASE = "week-9-start"
# What the evening runs: the package, its prompts and the prompts' pinned hashes.
CODE = ("src", "prompts", "ci/prompt-hashes.json")
# The week-9 code lab w9l1 writes; the runner's own files (tradingresearch.lab.RUNNER_FILES) are left out too, and so is
# a file added since the tag (a new helper module of the export). So code added beside the package is not seen: a
# package that shadows a module (rules/ beside rules.py) or a sitecustomize.py could change what runs and stay green.
WEEK_9_CODE = ("src/tradingresearch/report.py", "src/tradingresearch/commands/report.py")
# `tr learn` prints a bound to 2 places, the decide line to 3: either copy is within this of the shipped value.
WITHIN = 0.005 + 1e-9


def must(ok: bool, message: str) -> None:
    """A plain AssertionError: pytest's rewritten `assert` would print the replay's number beside the message."""
    if not ok:
        raise AssertionError(message)


def schema(table: object) -> dict:
    """The keys [rc_1] takes: a bound the bootstrap cannot give is written `<name>_computable = false` instead."""
    t = table if isinstance(table, dict) else {}
    s = {"journal": tuple(derive.journals()), "status": ("pending", "insufficient", "rejected", "adopted"),
         "pairs": fields.INT, "n_planned": fields.INT}
    for bound in ("delta", "guard"):
        s.update({f"{bound}_computable": fields.BOOL} if f"{bound}_computable" in t else {f"{bound}_lower": fields.FLOAT})
    s.update({"day60_closed": fields.BOOL, "written": fields.BOOL, "tr_daily": ("unchanged", "changed")})
    return s


def record() -> dict:
    must(RECORD.exists(), "no docs/decisions/rc-1.md; the decision record is written there")
    found, why = fields.read(RECORD.read_text())
    must(why is None, f"docs/decisions/rc-1.md: {why}; the call goes in a ```toml block holding an [rc_1] table")
    table = found.get("rc_1")
    problems = fields.check("rc_1", table, schema(table))
    must(not problems, "; ".join(problems))
    for bound in ("delta", "guard"):
        must(table.get(f"{bound}_computable", False) is False, f"[rc_1] `{bound}_computable` is true; a computable bound "
             f"is written as `{bound}_lower`, and `{bound}_computable = false` stands only where the bootstrap gives none")
    return table


def bound_matches(table: dict, want: dict, bound: str) -> bool:
    if want[f"{bound}_lower"] is None:
        return f"{bound}_computable" in table
    return f"{bound}_lower" in table and abs(table[f"{bound}_lower"] - want[f"{bound}_lower"]) <= WITHIN


def check_bound(table: dict, want: dict, bound: str, what: str) -> None:
    if want[f"{bound}_lower"] is None:
        must(f"{bound}_computable" in table, f"[rc_1] gives `{bound}_lower`, but on this journal the {what} has no "
             "interval: the bootstrap needs at least 10 sessions and `tr learn` prints `insufficient`; such a bound is "
             f"written `{bound}_computable = false`")
        return
    must(f"{bound}_lower" in table, f"[rc_1] says the {what} is not computable, but this journal has the 10 sessions "
         f"the bootstrap needs: `tr learn --status` prints its interval; write its lower end as `{bound}_lower`")
    must(bound_matches(table, want, bound), f"[rc_1] `{bound}_lower` is {table[f'{bound}_lower']!r}; it is the lower "
         f"end of the {what}'s 95% interval (challenger - champion) as `tr learn --status` prints it, to 0.005: not the "
         "difference printed before the interval, not the upper end, and a negative bound keeps its sign (an interval "
         "[-0.04, +0.21] has the lower bound -0.04)")


@pytest.mark.lab
def test_the_record_holds_its_table() -> None:
    record()


@pytest.mark.lab
def test_the_call_is_the_rule_applied_to_the_journal() -> None:
    t = record()
    want = derive.decision(t["journal"])
    must(t["n_planned"] == want["n_planned"], f"[rc_1] `n_planned` is {t['n_planned']}; it is the number of paired "
         "sessions the rule was registered with (the rule line `tr learn` prints, adopt.N_PLANNED), the same for every "
         "journal, not this journal's count")
    must(t["pairs"] == want["pairs"], f"[rc_1] `pairs` is {t['pairs']}; it is the paired sessions the rule counts: "
         "every pair while the journal has fewer than n_planned, and only the first n_planned by date once it has more "
         "(a journal of 26 pairs counts 20)")
    must(t["day60_closed"] == want["day60_closed"], f"[rc_1] `day60_closed` is {str(t['day60_closed']).lower()}; day "
         "60 is closed from 2027-01-15 on, that day included, read on the journal's `today` (adopt.day60_reached): a "
         "journal read on 2027-01-14 still has it open")
    must(t["status"] == want["status"], f"[rc_1] `status` is {t['status']!r}, which is not what the registered rule "
         "gives this journal on its `today`: pending while it has fewer than n_planned pairs and day 60 is open, "
         "insufficient once day 60 closes short, and only with n_planned pairs rejected or adopted by the two bounds (a "
         "guard with no interval cannot pass). The `[pending]` beside the change id is the stored label, not the rule's "
         "answer")
    check_bound(t, want, "delta", "delta of session r_net")
    check_bound(t, want, "guard", "P1 met-rate guard")
    must(t["written"] == want["written"], f"[rc_1] `written` is {str(t['written']).lower()}; `tr learn --decide` "
         "writes a decision to the journal, final, exactly when the rule's answer is not pending, and writes nothing "
         "while it is")
    must(t["tr_daily"] == "unchanged", "[rc_1] `tr_daily` is 'changed'; the decision is recorded in the journal and "
         "this record, and nothing in week 9 edits the rules or the code `tr daily` runs")


@pytest.mark.lab
def test_tr_daily_is_untouched() -> None:
    from tradingresearch.lab import RUNNER_FILES

    known = subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{BASE}"], cwd=ROOT, capture_output=True)
    must(known.returncode == 0, f"no {BASE} tag in this clone; the check compares the code and prompts with it "
         "(`git fetch --tags` brings it)")
    spec = [*CODE, *(f":(exclude){p}" for p in (*WEEK_9_CODE, *sorted(RUNNER_FILES)))]
    moved = {}
    for where, flags in (("working tree", []), ("index", ["--cached"])):
        out = subprocess.run(["git", "diff", *flags, "--name-only", "--diff-filter=a", BASE, "--", *spec], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.split()
        moved |= {path: where for path in out if path not in moved}
    listed = ", ".join(f"{path} ({where})" for path, where in sorted(moved.items())[:5])
    must(not moved, f"the code or the prompts differ from {BASE}: {listed}; a decision is recorded, not acted on in "
         f"code this week (the week-9 export code of lab w9l1 aside): `git diff {BASE} -- <file>` shows what moved, "
         f"`git diff --cached {BASE} -- <file>` what is staged")


@pytest.mark.lab
def test_the_call_was_read_off_this_journal() -> None:
    t = record()
    other = derive.decision(t["journal"], hidden=True)
    fits = (t["status"] == other["status"] and t["pairs"] == other["pairs"]
            and t["day60_closed"] == other["day60_closed"] and t["written"] == other["written"]
            and bound_matches(t, other, "delta") and bound_matches(t, other, "guard"))
    must(not fits, "the same [rc_1] values also fit the hidden journal of that letter (other sessions, another "
         "outcome); the call is read off this journal's pairs and today")
