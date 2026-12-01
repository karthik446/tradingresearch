# Hints: w9l2.2

## Hint 1

A secret on the reader's own disk is not a leak: only what git tracks gets published. So the list of files comes
from git, separated by NUL bytes as in w9l2.1, and the untracked .env is never opened. Read each file as bytes
first. A NUL byte means the file is binary, so skip it. Decode the rest without letting one odd byte stop the run.
The patterns in `SECRETS` already need a full key-length body, so the bare prefixes a doc mentions do not match.
Use them as they are. Name each hit by its place, the way an editor counts lines (the first line is 1), and never
put the matched text in the detail: the check prints to a CI log that anyone can read.

## Hint 2

`sections` already splits the README into (title, body) pairs. It ignores `#` lines inside code fences, and each
body runs to the next heading of the same level or higher, so subsections stay inside. Match the titles in
lower case, because writers capitalise headings in different ways. Look for the setup words only in the bodies of
sections whose title says reader setup, not in the whole README: a key named only in a later section is not part
of the setup. In each FAIL detail, name only what is missing.
