"""Write the 12 `numeric` rows of evals/retrieval_query.jsonl from the SEC's XBRL company facts. No model, no network.

Each row asks for one reported quarterly number (revenue, net income, diluted EPS, operating income, gross profit,
or cash at quarter end) from a 10-Q in the retrieval index. The number comes from the cached companyfacts JSON (the
fact whose `accn` is that 10-Q's accession); the gold quote is the start of the table row that prints it, cut after
the first value cell, e.g. `Net Income Attributable to Shareowners of The Coca-Cola Company | $4,009`. Up to 3 golds:
the 10-Q first, then the ticker's other documents visible at `as_of` that print the same row (the earnings release).
`as_of` is the first NYSE session whose cutoff comes after the 10-Q was accepted.

Deterministic: the same index and companyfacts give the same 12 rows. The hand-written `lookup` and `event` rows
already in the file are kept; the numeric rows are replaced and numbered after them.

    TR_DATA_DIR=$PWD/data-dev uv run python evals/make_numeric_queries.py [--index <digest>]
"""

from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

from tradingresearch import sessions
from tradingresearch.config import settings
from tradingresearch.retrieval import evaluate, manifest

QUERIES = Path(__file__).parent / "retrieval_query.jsonl"
COUNT = 12
MAX_PER_TICKER = 2

NAMES = {"AAPL": "Apple", "AMZN": "Amazon", "CAT": "Caterpillar", "HD": "Home Depot", "JPM": "JPMorgan Chase",
         "KO": "Coca-Cola", "MSFT": "Microsoft", "NVDA": "NVIDIA", "UNH": "UnitedHealth", "XOM": "Exxon Mobil"}

# (name, XBRL concepts tried in order, unit, row-label words, question template); `{end}` is the quarter end
CONCEPTS = (
    ("revenue", ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"), "USD",
     ("revenue", "net sales"), "What was {name}'s total revenue for the quarter ended {end}?"),
    ("net_income", ("NetIncomeLoss",), "USD", ("net income", "net earnings"),
     "What net income did {name} report for the quarter ended {end}?"),
    ("eps_diluted", ("EarningsPerShareDiluted",), "USD/shares", ("diluted",),
     "What were {name}'s diluted earnings per share for the quarter ended {end}?"),
    ("operating_income", ("OperatingIncomeLoss",), "USD", ("operating income", "income from operations"),
     "What was {name}'s operating income for the quarter ended {end}?"),
    ("gross_profit", ("GrossProfit",), "USD", ("gross profit", "gross margin"),
     "What gross profit did {name} report for the quarter ended {end}?"),
    ("cash", ("CashAndCashEquivalentsAtCarryingValue",), "USD", ("cash and cash equivalents",),
     "How much cash and cash equivalents did {name} hold at {end}?"),
)


def quarter_fact(facts: dict, concepts: tuple[str, ...], unit: str, accession: str) -> dict | None:
    # TODO(w6l3.2): the fact a 10-Q reports for its own quarter, out of the companyfacts JSON `facts` (the SEC's
    # shape: facts["facts"]["us-gaap"][concept]["units"][unit] is a list of rows with `accn`, `form`, `end`, `val`
    # and, for a duration, `start`). Only rows of this accession and form 10-Q count; the concepts are tried in the
    # order given and the first with a fact wins. The quarter's own fact ends on the latest date that filing reports
    # and is either an instant (no `start`) or a duration of 80 to 100 days; a year-to-date row is not it. The row
    # comes back with its concept under `concept`; None when no concept has one.
    raise NotImplementedError("write quarter_fact (TODO(w6l3.2))")


def rendered(value: float, unit: str) -> str | None:
    # TODO(w6l3.1): the number as a filing's table prints it. A per-share value (unit "USD/shares") to two decimals;
    # a USD value in whole millions with a thousands separator and no sign (a loss is printed in parentheses, and the
    # row quote strips them); None for a USD value that is not a whole number of millions, since no table prints it.
    raise NotImplementedError("write rendered (TODO(w6l3.1))")


def row_quote(text: str, number: str, words: tuple[str, ...]) -> str | None:
    # TODO(w6l3.1): `<label> | <first value cell>` of the first table row of `text` (one row per line, cells
    # separated by ` | `) whose label holds one of `words` and whose first value cell is `number` once `$`, the
    # parentheses of a loss and spaces are stripped, and the quote is at most 25 words. A row whose label matches
    # but whose value does not is skipped, and the next rows are still tried. None when no row qualifies.
    raise NotImplementedError("write row_quote (TODO(w6l3.1))")


def first_session_after(moment) -> date:
    # TODO(w6l3.3): the first NYSE session (sessions.is_session) whose cutoff (evaluate.cutoff, the last instant a
    # document may appear and still be seen by that session's run) comes at or after `moment`, an aware datetime:
    # the day itself when the moment is at or before its cutoff, else the next session, across weekends and holidays.
    raise NotImplementedError("write first_session_after (TODO(w6l3.3))")


def candidates(index: manifest.Index, edgar: Path) -> list[dict]:
    """Every (10-Q, concept) whose quarterly fact is printed in a table row of the index."""
    ciks = {row["ticker"]: int(row["cik_str"])
            for row in json.loads((edgar / "company_tickers.json").read_text()).values()}
    by_doc: dict[str, list[manifest.Record]] = {}
    for record in index.records:
        by_doc.setdefault(record.doc_id, []).append(record)
    tenqs = sorted(d for d, records in by_doc.items() if records[0].kind == "10-Q")
    found = []
    for doc in tenqs:
        ticker, available = index.docs[doc]
        facts = json.loads((edgar / "companyfacts" / f"CIK{ciks[ticker]:010d}.json").read_text())
        as_of = first_session_after(available)
        end = evaluate.cutoff(as_of)
        others = sorted(d for d, (t, at) in index.docs.items() if t == ticker and at <= end and d != doc)
        for name, concepts, unit, words, template in CONCEPTS:
            fact = quarter_fact(facts, concepts, unit, doc.split("/")[0])
            number = rendered(fact["val"], unit) if fact else None
            if number is None:
                continue
            golds = []
            for gold_doc in [doc, *others]:
                quote = next((q for r in by_doc[gold_doc] if (q := row_quote(r.text, number, words))), None)
                if quote and len(golds) < evaluate.MAX_GOLDS:
                    golds.append({"doc": gold_doc, "quote": quote})
            if not golds or golds[0]["doc"] != doc:
                continue
            quarter_end = date.fromisoformat(fact["end"])
            answer = f"${number}" if unit == "USD/shares" else f"${number} million"
            found.append({"ticker": ticker, "as_of": as_of.isoformat(), "kind": "numeric",
                          "text": template.format(name=NAMES[ticker], end=f"{quarter_end:%B} {quarter_end.day}, "
                                                                          f"{quarter_end.year}"),
                          "gold": golds, "answer": answer,
                          "notes": f"generated: {fact['concept']} {fact['val']} ({unit}), accn {fact['accn']}",
                          "concept": name})
    return found


def pick(found: list[dict]) -> list[dict]:
    # TODO(w6l3.4): COUNT rows out of `found` (the dicts `candidates` builds: ticker, as_of, concept, ...), one
    # concept at a time in CONCEPTS order, round after round: each pick goes to the ticker with the fewest rows chosen
    # so far (ties: the ticker first in alphabetical order, then its newest 10-Q), at most MAX_PER_TICKER rows per
    # ticker, never the same ticker and concept twice, `found` left as it was. SystemExit, with a message that says
    # how many rows could be made and how many were wanted, when a round adds nothing before COUNT is reached.
    raise NotImplementedError("write pick (TODO(w6l3.4))")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--index", help="index digest or prefix (default: the newest)")
    args = parser.parse_args()
    data = settings().data_dir
    index = manifest.load(data / "retrieval", args.index)
    rows = pick(candidates(index, data / "edgar"))
    kept = [row for row in evaluate.read(QUERIES) if row["kind"] != "numeric"] if QUERIES.exists() else []
    numeric = [{"id": f"q{len(kept) + n:02d}", **{k: v for k, v in row.items() if k != "concept"}}
               for n, row in enumerate(sorted(rows, key=lambda r: (r["ticker"], r["as_of"], r["text"])), start=1)]
    QUERIES.write_text("".join(json.dumps(row) + "\n" for row in kept + numeric))
    print(f"{len(numeric)} numeric rows from index {index.digest}, {len(kept)} other rows kept -> {QUERIES}")


if __name__ == "__main__":
    main()
