"""Hand-built inputs for lab w6l3, the numeric-label generator (`evals/make_numeric_queries.py`), and its loader.

Nothing here is a real filing: FakeA Inc. is the invented ticker of weeks 5 and 6, and every number below is the
one its invented exhibit 99.1 prints (data/retrieved.json, the statement of operations the recorded call was sent).
The 10-Q statement (`TENQ_TABLE`), the company facts (`FACTS`, in the shape of the SEC's companyfacts JSON) and the
tiny index (`index()`) are built here to agree with that exhibit, so the generator can be run on them for $0.

    generator()          the learner's evals/make_numeric_queries.py, imported fresh from the repo root
    EX991_TABLE          the recorded exhibit 99.1 statement (chunk #1 of fakea-ex991.htm)
    TENQ_TABLE           a hand-built FakeA 10-Q statement of operations and balance sheet, same numbers
    FACTS                FakeA's company facts: the Q3 2026 10-Q (accession ...102) with its comparatives, the Q2
                         10-Q (...080), the FY2025 10-K (...050) and the next year's filings
    index(), edgar(dir)  a manifest.Index of the three FakeA documents and a second ticker, and the edgar/ folder
                         (company_tickers.json, companyfacts/) `candidates` reads
    capped(seconds, f, ...) f(...) with a time limit, so a loop that never ends fails a test instead of hanging it
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "evals" / "make_numeric_queries.py"

TENQ_ACCN = "0009999999-26-000102"  # the Q3 2026 10-Q
EX991_ACCN = "0009999999-26-000101"  # the Q3 2026 earnings release (8-K exhibit 99.1)
RECALL_ACCN = "0009999999-26-000103"  # the Gizmo recall 8-K
Q2_ACCN = "0009999999-26-000080"  # the Q2 2026 10-Q
TENK_ACCN = "0009999999-26-000050"  # the FY2025 10-K
NEXT_Q_ACCN = "0009999999-27-000005"  # the Q1 2027 10-Q, filed after
NEXT_K_ACCN = "0009999999-27-000003"  # the FY2026 10-K, filed after

TENQ_DOC = f"{TENQ_ACCN}/fakea-20260930.htm"
EX991_DOC = f"{EX991_ACCN}/fakea-ex991.htm"
RECALL_DOC = f"{RECALL_ACCN}/fakea-8k_20261106.htm"

# When each document became available: the 10-Q was accepted on 2026-11-02 after the close (so as_of 2026-11-03),
# the release the week before, the recall 8-K after the as_of session.
AVAILABLE = {TENQ_DOC: datetime(2026, 11, 2, 21, 30, tzinfo=UTC), EX991_DOC: datetime(2026, 10, 27, 12, 0, tzinfo=UTC),
             RECALL_DOC: datetime(2026, 11, 6, 13, 0, tzinfo=UTC)}


def generator():
    """The learner's generator as a module, loaded from evals/make_numeric_queries.py (never cached)."""
    if not SCRIPT.exists():
        raise ImportError(f"{SCRIPT.relative_to(REPO)} is missing: lab w6l3 writes it (the stub creates it)")
    spec = importlib.util.spec_from_file_location("make_numeric_queries", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


EX991_TABLE = """Condensed consolidated statements of operations (unaudited)
(in millions, except per-share amounts) | Three Months Ended
September 30, 2026 | September 30, 2025
2026 | 2025
Widget revenue | $3,210 | $2,816
Service revenue | 1,045 | 990
Total net revenue | $4,255 | $3,806
Operating income | 912 | 804
Restructuring charges | (45) | (12)
Net income | $701 | $633
Diluted earnings per share | $1.23 | $1.10
Gross margin | 41.2% | 39.8%
About FakeA. FakeA Inc. makes widgets and gizmos. This release is invented for software tests.
"""

TENQ_TABLE = """FORM 10-Q
Condensed Consolidated Statements of Operations (Unaudited)
Net income was $701 million for the quarter, against $633 million a year earlier.
(In millions, except per share data) | Three Months Ended September 30, | Nine Months Ended September 30,
 | 2026 | 2025 | 2026 | 2025
Net sales | $4,255 | $3,806 | $12,480 | $11,120
Cost of sales | 2,502 | 2,291 | 7,340 | 6,700
Gross profit | 1,753 | 1,515 | 5,140 | 4,420
Operating income | 912 | 804 | 2,690 | 2,310
Restructuring charges | (45) | (12) | (45) | (30)
Net income | $701 | $633 | $2,060 | $1,810
Earnings per share – diluted | $1.23 | $1.10 | $3.60 | $3.15
Condensed Consolidated Balance Sheets (Unaudited)
(In millions) | September 30, 2026 | December 31, 2025
Cash and cash equivalents | $2,980 | $2,500
Total assets | 21,400 | 19,900
"""


def _row(accn: str, form: str, end: str, val: float, start: str | None = None) -> dict:
    row = {"accn": accn, "form": form, "end": end, "val": val, "fy": int(end[:4]), "filed": end}
    return row if start is None else {"start": start, **row}


def _usd(concept: str, rows: list[dict], unit: str = "USD") -> dict:
    return {concept: {"units": {unit: rows}}}


Q3, Q3_START = "2026-09-30", "2026-07-01"
YTD_START, PRIOR_Q3, PRIOR_Q3_START, PRIOR_YTD_START = "2026-01-01", "2025-09-30", "2025-07-01", "2025-01-01"

FACTS = {
    "cik": 9999999,
    "entityName": "FakeA Inc.",
    "facts": {"us-gaap": {
        # no `Revenues` at all: the generator's second revenue concept holds the quarter
        **_usd("RevenueFromContractWithCustomerExcludingAssessedTax", [
            _row(TENQ_ACCN, "10-Q", Q3, 12_480_000_000, YTD_START),  # the nine months come first in the file
            _row(TENQ_ACCN, "10-Q", Q3, 4_255_000_000, Q3_START),
            _row(TENQ_ACCN, "10-Q", PRIOR_Q3, 3_806_000_000, PRIOR_Q3_START),
            _row(TENQ_ACCN, "10-Q", PRIOR_Q3, 11_120_000_000, PRIOR_YTD_START),
            _row(Q2_ACCN, "10-Q", "2026-06-30", 4_100_000_000, "2026-04-01"),
            _row(TENK_ACCN, "10-K", "2025-12-31", 15_000_000_000, "2025-01-01"),
            _row(NEXT_K_ACCN, "10-K", "2026-12-31", 16_900_000_000, "2026-01-01"),
            _row(NEXT_Q_ACCN, "10-Q", "2027-03-31", 4_400_000_000, "2027-01-01"),
        ]),
        **_usd("NetIncomeLoss", [
            _row(TENQ_ACCN, "10-Q", Q3, 2_060_000_000, YTD_START),
            _row(TENQ_ACCN, "10-Q", Q3, 701_000_000, Q3_START),
            _row(TENQ_ACCN, "10-Q", PRIOR_Q3, 633_000_000, PRIOR_Q3_START),
            _row(Q2_ACCN, "10-Q", "2026-06-30", 640_000_000, "2026-04-01"),
            _row(TENK_ACCN, "10-K", "2025-12-31", 2_400_000_000, "2025-01-01"),
        ]),
        **_usd("EarningsPerShareDiluted", [
            _row(TENQ_ACCN, "10-Q", Q3, 3.60, YTD_START),
            _row(TENQ_ACCN, "10-Q", Q3, 1.23, Q3_START),
            _row(TENQ_ACCN, "10-Q", PRIOR_Q3, 1.10, PRIOR_Q3_START),
        ], unit="USD/shares"),
        **_usd("OperatingIncomeLoss", [
            _row(TENQ_ACCN, "10-Q", Q3, 912_000_000, Q3_START),
            _row(TENQ_ACCN, "10-Q", Q3, 2_690_000_000, YTD_START),
        ]),
        **_usd("GrossProfit", [
            _row(TENQ_ACCN, "10-Q", Q3, 1_753_000_000, Q3_START),
            _row(TENQ_ACCN, "10-Q", Q3, 5_140_000_000, YTD_START),
        ]),
        **_usd("CashAndCashEquivalentsAtCarryingValue", [
            _row(TENQ_ACCN, "10-Q", "2025-12-31", 2_500_000_000),  # the 10-Q's balance sheet shows the year end too
            _row(TENQ_ACCN, "10-Q", Q3, 2_980_000_000),
            _row(Q2_ACCN, "10-Q", "2026-06-30", 2_700_000_000),
            _row(TENK_ACCN, "10-K", "2025-12-31", 2_500_000_000),
            _row(NEXT_K_ACCN, "10-K", "2026-12-31", 3_100_000_000),
        ]),
    }},
}

COMPANY_TICKERS = {"0": {"cik_str": 9999999, "ticker": "FAKEA", "title": "FakeA Inc."},
                   "1": {"cik_str": 9999998, "ticker": "GIZMO", "title": "Gizmo Holdings"}}

# A second ticker with one 10-Q that prints net income and cash only; its facts hold just those two concepts.
GIZMO_ACCN = "0009999998-26-000040"
GIZMO_DOC = f"{GIZMO_ACCN}/gizmo-20260930.htm"
GIZMO_TABLE = """Condensed Consolidated Statements of Income (Unaudited)
(In millions) | Three Months Ended September 30, 2026 | Three Months Ended September 30, 2025
Net earnings | $58 | $51
Cash and cash equivalents | 412 | 390
"""
GIZMO_FACTS = {"cik": 9999998, "entityName": "Gizmo Holdings", "facts": {"us-gaap": {
    **_usd("NetIncomeLoss", [_row(GIZMO_ACCN, "10-Q", Q3, 58_000_000, Q3_START),
                             _row(GIZMO_ACCN, "10-Q", PRIOR_Q3, 51_000_000, PRIOR_Q3_START)]),
    **_usd("CashAndCashEquivalentsAtCarryingValue", [_row(GIZMO_ACCN, "10-Q", Q3, 412_000_000)]),
}}}
AVAILABLE[GIZMO_DOC] = datetime(2026, 11, 4, 22, 0, tzinfo=UTC)


def index():
    """A manifest.Index over the three FakeA documents and the Gizmo 10-Q: one chunk per table, two for the 10-Q."""
    from tradingresearch.retrieval import manifest

    def record(doc: str, n: int, ticker: str, kind: str, text: str) -> manifest.Record:
        return manifest.Record(f"{doc}#{n}", doc, n, ticker, kind, AVAILABLE[doc], f"{'0' * 60}{n:04d}",
                               len(text.split()), text)

    records = [
        record(RECALL_DOC, 0, "FAKEA", "8-K", "Item 2.02 Results of Operations and Financial Condition.\n"
                                            "On November 6, 2026, FakeA Inc. announced a voluntary recall of the "
                                            "Gizmo line."),
        record(EX991_DOC, 0, "FAKEA", "8-K", "FakeA Inc. reports third quarter results."),
        record(EX991_DOC, 1, "FAKEA", "8-K", EX991_TABLE),
        record(TENQ_DOC, 0, "FAKEA", "10-Q", "FORM 10-Q\nItem 2. Management's Discussion and Analysis of Financial "
                                            "Condition and Results of Operations\nCash and cash equivalents were "
                                            "$2,980 million at September 30, 2026."),
        record(TENQ_DOC, 1, "FAKEA", "10-Q", TENQ_TABLE),
        record(GIZMO_DOC, 0, "GIZMO", "10-Q", GIZMO_TABLE),
    ]
    return manifest.Index("sha256:" + "0" * 64, {"schema": "hand-built"}, records)


def edgar(root: Path) -> Path:
    """Write the edgar/ folder `candidates` reads (company_tickers.json, companyfacts/CIK*.json) under `root`."""
    (root / "companyfacts").mkdir(parents=True, exist_ok=True)
    (root / "company_tickers.json").write_text(json.dumps(COMPANY_TICKERS))
    (root / "companyfacts" / "CIK0009999999.json").write_text(json.dumps(FACTS))
    (root / "companyfacts" / "CIK0009999998.json").write_text(json.dumps(GIZMO_FACTS))
    return root


class OutOfTime(BaseException):
    """`capped` ran out of time. A BaseException, not an Exception, so a `try: ... except Exception: pass` inside
    the loop under test cannot swallow it and keep looping until pytest is killed."""


UNCAPTURE = None
"""Set by a check's tests to pytest's capture suspend: during a test, fd 2 is pytest's capture file, and the one line
`capped` writes before it ends the process (a bare `except:` swallowed the stop) must reach the real stderr, where
`tr lab` and prove.py read it. Observe runs without pytest and leaves it None."""


def capped(seconds: float, call, *args):
    """`call(*args)`, interrupted with OutOfTime after `seconds` (an interval timer on the main thread), so a loop
    that never ends fails the test instead of hanging it. A bare `except:` (or `except BaseException`) around the
    loop swallows even that, and a one-shot timer would never fire again; so the timer keeps firing once a second,
    and on the second firing, the loop still running, `capped` writes one pytest-shaped `E   FAIL: ...` line to
    stderr and ends the process with exit 1: a red check, not a hang. A call that swallowed the stop and returned
    anyway is OutOfTime too. Nothing stays armed after a normal return or a normal stop."""
    import os
    import signal

    message = f"{getattr(call, '__name__', call)} did not return within {seconds:g} seconds"
    fired = 0

    def out_of_time(signum, frame):
        nonlocal fired
        fired += 1
        if fired == 1:
            raise OutOfTime(message)
        if UNCAPTURE is not None:
            UNCAPTURE()
        os.write(2, f"\nE   FAIL: {message}, and an except: in your code swallowed the stop; let numeric.OutOfTime "
                    f"through (catch Exception, not everything)\n".encode())
        os._exit(1)

    previous = signal.signal(signal.SIGALRM, out_of_time)
    signal.setitimer(signal.ITIMER_REAL, seconds, 1.0)
    try:
        result = call(*args)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
    if fired:
        raise OutOfTime(f"{message}, and an except: in your code swallowed the stop")
    return result
