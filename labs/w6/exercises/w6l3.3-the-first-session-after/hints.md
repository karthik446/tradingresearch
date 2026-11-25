# Hints: w6l3.3

## Hint 1

Week 5 already answered "when does a day's retrieval window close": `evaluate.cutoff(day)` is the session's close as
an aware datetime, early closes and clock changes included, and `sessions.is_session(day)` says whether a date is
a trading day at all. The question here is only which day to ask them about: start from the moment's own date and
move forward a day at a time until both answers are yes.

## Hint 2

Two of the probes sit exactly on a close, and the calendar's answer is that a filing available at the close still
belongs to that session, so the comparison includes equality. Walk with `timedelta(days=1)` on a `date`, not on the
datetime, and return the date; a loop that forgets to advance never ends, which is why the test gives each call
five seconds.
