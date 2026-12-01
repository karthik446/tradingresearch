"""Typed fields: what a week-9 lab check grades in a record, instead of reading sentences (week 8's reader, its fences
found as a Markdown renderer finds them: top level only, outside other fences and HTML comments).

A record keeps its prose (a reader reads it), but every claim a lab check grades sits in a fenced ```toml block, one
table per exercise that asks for one. A check reads the blocks with `read(text)`, then tests each table with
`check(name, table, schema)`; the schema names every key, its type and, for a choice, the allowed words. A table with a
key the schema does not name, a missing key or a value of the wrong type is a problem the learner is told in one line.
Nothing here reads a sentence. Lab w9l1 and w9l2 grade code; lab w9l3 grades three records this way: the [rc_1] table
of docs/decisions/rc-1.md, the [architecture] and [setup] tables of README.md and the [writeup] table of
docs/writeup.md.
"""

from __future__ import annotations

import re
import tomllib

# A top-level fence (CommonMark): 0-3 spaces, then 3 or more backticks or tildes; it closes at a line of the same
# character at least as long, or at the end of the text. A ```toml block inside another fence or an HTML comment is not
# a block of the record, and neither is one indented 4 spaces or more (a list item's block written as a code block).
FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
COMMENT = re.compile(r"^ {0,3}<!--")

# schema value: a type name, or a tuple of the words a choice may take
INT, FLOAT, STR, BOOL = "int", "float", "str", "bool"
LIST, TABLE = "list", "dict"  # a TOML array, a TOML table: its items are checked by the exercise's own test


def blocks(text: str) -> list[str]:
    """The bodies of the record's top-level ```toml blocks, in order."""
    found: list[str] = []
    fence = None  # (indent, the fence's characters, the body lines or None when the block is not toml)
    comment = False
    for line in text.splitlines():
        if comment:
            comment = "-->" not in line
        elif fence is not None:
            indent, mark, body = fence
            close = FENCE.match(line)
            if close and close.group(2)[0] == mark[0] and len(close.group(2)) >= len(mark) and not close.group(3).strip():
                if body is not None:
                    found.append("".join(f"{b}\n" for b in body))
                fence = None
            elif body is not None:
                body.append(line[min(len(line) - len(line.lstrip(" ")), indent):])
        elif m := FENCE.match(line):
            toml = re.match(r"toml\b", m.group(3).strip(), re.IGNORECASE) is not None
            fence = (len(m.group(1)), m.group(2), [] if toml else None)
        elif COMMENT.match(line):
            comment = "-->" not in line[line.index("<!--") + 4:]
    if fence is not None and fence[2] is not None:  # an unclosed fence runs to the end of the text
        found.append("".join(f"{b}\n" for b in fence[2]))
    return found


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
