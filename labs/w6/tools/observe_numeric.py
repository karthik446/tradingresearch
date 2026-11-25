"""Observe for lab w6l3: what your evals/make_numeric_queries.py does on hand-built inputs ($0, no network).

    python labs/w6/tools/observe_numeric.py

Each of the generator's four functions is run on the inputs of tools/numeric.py (FakeA's recorded exhibit 99.1 table,
a hand-built FakeA 10-Q statement with the same numbers, companyfacts-shaped facts for FakeA and Gizmo, a tiny
index), in the order the lab writes them: `rendered` on sample values, `row_quote` for each concept on both tables,
`quarter_fact` for each concept, `first_session_after` on the documents' availability moments and a few probes,
then `candidates` and `pick` end to end (NAMES extended with FakeA and Gizmo for the run). A function the lab has
not written yet is reported as such and the rest still runs.

Exits 0 in every case but one: it shows what your code does, the exercise's check decides. The one exception is a
loop that never ends under a bare `except:`, which swallows the 10-second stop; `numeric.capped` then prints one
FAIL line and ends the run with exit 1 rather than hang. The offline guard (tools/offline.py) is installed before
your code is imported; a guarded call it tried is named in a `note:` line.
"""

from __future__ import annotations

import sys
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import offline  # noqa: E402

offline.install()  # before numeric and your code are imported
import numeric  # noqa: E402

PROBES = (
    (datetime(2026, 7, 30, 20, 0, 0, tzinfo=UTC), "a Thursday's close itself (20:00 UTC in summer)"),
    (datetime(2026, 7, 30, 20, 0, 1, tzinfo=UTC), "one second after it"),
    (datetime(2026, 7, 2, 20, 0, 1, tzinfo=UTC), "after the close before the July 3 holiday and the weekend"),
    (datetime(2025, 11, 28, 18, 0, 1, tzinfo=UTC), "after the 13:00 New York early close of the day after Thanksgiving"),
    (datetime(2026, 11, 3, 20, 30, tzinfo=UTC), "20:30 UTC in winter, half an hour before the close"),
)


def attempt(label: str, call, *args, show: bool = True) -> object:
    """Run `call(*args)` and print the result (when `show`) or what went wrong; NOT_WRITTEN when the lab has not
    written it yet."""
    try:
        got = numeric.capped(10, call, *args)
    except NotImplementedError as exc:
        print(f"  {label}: not written yet ({exc})")
        return NOT_WRITTEN
    except SystemExit as exc:
        print(f"  {label}: stopped with SystemExit: {exc}")
        return None
    except numeric.OutOfTime as exc:
        print(f"  {label}: {exc}")
        return None
    except Exception as exc:  # noqa: BLE001 - observe reports, the check decides
        print(f"  {label}: raised {type(exc).__name__}: {exc}")
        return None
    if show:
        print(f"  {label}: {got!r}")
    return got


NOT_WRITTEN = object()


def main() -> int:
    try:
        gen = numeric.generator()
    except Exception as exc:  # noqa: BLE001
        print(f"evals/make_numeric_queries.py did not import: {type(exc).__name__}: {exc}")
        return 0

    print("rendered (w6l3.1): the number as a filing's table prints it")
    for value, unit in ((701_000_000, "USD"), (3_210_000_000, "USD"), (109_417_000_000, "USD"), (-45_000_000, "USD"),
                        (4_766_500_000, "USD"), (1.23, "USD/shares")):
        if attempt(f"rendered({value!r}, {unit!r})", gen.rendered, value, unit) is NOT_WRITTEN:
            break

    print("row_quote (w6l3.1): each concept's row in the two FakeA tables")
    numbers = {"revenue": "4,255", "net_income": "701", "eps_diluted": "1.23", "operating_income": "912",
               "gross_profit": "1,753", "cash": "2,980"}
    for name, _concepts, _unit, words, _template in gen.CONCEPTS:
        ex = attempt(f"{name} in the release", gen.row_quote, numeric.EX991_TABLE, numbers[name], words)
        if ex is NOT_WRITTEN:
            break
        attempt(f"{name} in the 10-Q  ", gen.row_quote, numeric.TENQ_TABLE, numbers[name], words)

    print("quarter_fact (w6l3.2): the Q3 2026 10-Q's own fact for each concept, from the hand-built facts")
    for name, concepts, unit, _words, _template in gen.CONCEPTS:
        got = attempt(f"{name:16} {unit:10}", gen.quarter_fact, numeric.FACTS, concepts, unit, numeric.TENQ_ACCN)
        if got is NOT_WRITTEN:
            break
    attempt("gizmo net_income", gen.quarter_fact, numeric.GIZMO_FACTS, ("NetIncomeLoss",), "USD", numeric.GIZMO_ACCN)

    print("first_session_after (w6l3.3): the day a query about each document may be asked on")
    for doc, moment in numeric.AVAILABLE.items():
        if attempt(f"{doc} available {moment.isoformat()}", gen.first_session_after, moment) is NOT_WRITTEN:
            break
    else:
        for moment, why in PROBES:
            attempt(f"{moment.isoformat()} ({why})", gen.first_session_after, moment)

    print("candidates + pick (w6l3.4): the generator end to end on the hand-built index and facts")
    gen.NAMES.update(FAKEA="FakeA", GIZMO="Gizmo")
    with tempfile.TemporaryDirectory() as tmp:
        found = attempt("candidates", gen.candidates, numeric.index(), numeric.edgar(Path(tmp)), show=False)
    if isinstance(found, list):
        print(f"  candidates: {len(found)} rows")
        for row in found:
            print(f"    {row['ticker']:5} {row['as_of']} {row['concept']:16} {row['answer']:14} "
                  f"{[g['quote'] for g in row['gold']]}")
        for count in (4, gen.COUNT):
            gen.COUNT = count
            rows = attempt(f"pick with COUNT {count}", gen.pick, found, show=False)
            if isinstance(rows, list):
                print(f"  pick with COUNT {count}: " + ", ".join(f"{r['ticker']} {r['concept']}" for r in rows))
    if offline.HITS:
        print(f"note: your code tried {', '.join(dict.fromkeys(offline.HITS))}: blocked, the week-6 labs open no "
              f"connection and start no process")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
