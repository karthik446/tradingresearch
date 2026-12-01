"""The typed fields of ADR-011: what the lab's checks grade, instead of reading sentences.

The record keeps its prose (the shipped tests read its labels, options and tables, and a reader reads the rest), but
every claim a lab check grades sits in a fenced ```toml block of the ADR, one table per exercise:

    [preregistration]   w8l2.1      [result]    w8l3.2      [readings]  w8l3.3      [decision]  w8l2.1, then w8l3.3

A check reads the blocks with `read(text)`, then tests each table with `check(table, schema)`; the schema names every
key, its type and, for a choice, the allowed words. A table with a key the schema does not name, a missing key or a
value of the wrong type is a problem the learner is told in one line. Nothing here reads a sentence.
"""

from __future__ import annotations

import re
import tomllib

BLOCK = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})[ \t]*toml\b[^\n]*\n(.*?)^[ ]{0,3}\1[ \t]*$", re.MULTILINE | re.DOTALL | re.IGNORECASE)

# schema value: a type name, or a tuple of the words a choice may take
INT, FLOAT, STR, BOOL = "int", "float", "str", "bool"


def blocks(text: str) -> list[str]:
    return [m.group(2) for m in BLOCK.finditer(text)]


def read(text: str) -> tuple[dict, str | None]:
    """The tables of every ```toml block of the record, each block read on its own and the tables merged; (tables, None) or ({}, why not)."""
    found = blocks(text)
    if not found:
        return {}, "no ```toml block in the record: the graded fields are written as TOML tables in a fenced block"
    tables: dict = {}
    for number, body in enumerate(found, 1):
        try:
            one = tomllib.loads(body)
        except tomllib.TOMLDecodeError as error:
            return {}, f"the ```toml blocks do not read as TOML (block {number}): {error}"
        for name in one:
            if name in tables:
                return {}, f"the table [{name}] is written in two ```toml blocks; each table is written once"
        tables.update(one)
    return tables, None


def _kind(value: object) -> str:
    if isinstance(value, bool):
        return BOOL
    if isinstance(value, int):
        return INT
    if isinstance(value, float):
        return FLOAT
    if isinstance(value, str):
        return STR
    return type(value).__name__


def _a(word: str) -> str:
    return f"{'an' if word[0] in 'aeiou' else 'a'} {word}"


def check(name: str, table: object, schema: dict[str, object]) -> list[str]:
    """Problems of one table against its schema: missing table, missing or unknown keys, wrong types, words off the list."""
    if not isinstance(table, dict):
        return [f"no [{name}] table in the ```toml blocks; it takes {', '.join(schema)}"]
    problems = [f"[{name}] has no `{key}`" for key in schema if key not in table]
    problems += [f"[{name}] has a key `{key}` the record does not take (it takes {', '.join(schema)})" for key in table if key not in schema]
    for key, want in schema.items():
        if key not in table:
            continue
        value = table[key]
        if isinstance(want, tuple):
            if value not in want:
                problems.append(f"[{name}] `{key}` is {value!r}; it is one of {', '.join(map(repr, want))}")
        elif want == FLOAT:
            if _kind(value) not in (INT, FLOAT):
                problems.append(f"[{name}] `{key}` is {value!r}, {_a(_kind(value))}; it is a number")
        elif _kind(value) != want:
            problems.append(f"[{name}] `{key}` is {value!r}, {_a(_kind(value))}; it is {_a(want)}")
    return problems
