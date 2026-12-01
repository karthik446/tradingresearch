# Hints: w9l2.1

## Hint 1

Every check has the same shape: look at one thing, and return `(False, detail)` at the first problem or
`(True, detail)` at the end. The constants at the top of the file already hold what to look for: `LICENCES` maps
each name to a pattern, `DISCLAIMER`, `IGNORED` and `PRIVATE_DIRS` are spelled out, and `_readme` hands you the
README text or None. Check for a missing file before you read it, so that a repo without one prints a FAIL line
instead of crashing the run. A licence name inside a longer word is not the licence, which is why the patterns
match whole words.

## Hint 2

Two of the checks are questions for git, not for the disk. Whether a path is ignored is git's answer, so ask it
with `check-ignore`. A path that is already committed is never reported as ignored unless you also pass the flag
that makes git read only the .gitignore rules. Whether a file is tracked is also git's answer: the working tree
holds untracked .env and data/ files on every machine. List the tracked paths separated by NUL bytes, so that an
unusual file name comes through whole. Match a folder by its name followed by a slash, and match a .env file by
its file name only.
