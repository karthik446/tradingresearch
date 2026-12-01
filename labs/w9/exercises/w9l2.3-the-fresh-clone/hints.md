# Hints: w9l2.3

## Hint 1

A clean clone is how the release check stands in for a stranger's machine. So the clone must not see anything the
author's machine adds: no provider setting, no path to the author's .env, no active virtualenv, and no data folder
inside the repo being checked. Build the environment from the current one minus those keys, and point the data
folder somewhere inside the temp folder. A temp folder made by a context manager is removed whichever way the block
is left, a return in the middle included. Hand every step to the module's `run`; the tests replace it, and nothing
else in the file starts a fresh-clone step.

## Hint 2

Put the steps in a list of (command, folder) pairs and walk it. Cloning happens from outside the clone; every later
step runs inside it. The cheap gate goes before the full test suite, and the suite leaves out the one test a fresh
clone cannot pass (the constant for it is at the top of the file). Any non-zero exit status is a failure, not just
1. Search stdout and stderr together, from the end, for the last line that is not blank. In `main`, the new check
joins the others only when the flag is given.
