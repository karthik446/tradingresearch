"""w6l3.3 the first session after: `first_session_after(moment)` is the first trading session whose cutoff (the
session's close, the retrieval cutoff of week 5) is at or after the moment a filing became available, the day a
query may be asked on. A moment during a session gives that day; a moment after the close, the next session; a
weekend, a holiday, an early close and a change of clocks are all read from the calendar. The probes are 2025 and
2026 moments, all before the recorded day of the lab, and every call is given five seconds.
"""

import sys
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from exchange_calendars import errors as calendar_errors

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import numeric  # noqa: E402

gen = numeric.generator()


@pytest.fixture(autouse=True)
def _uncapture(request):
    """pytest captures fd 2 during a test; numeric.capped gets pytest's capture suspend, so the one line it writes when
    a bare `except:` in your code swallowed its stop reaches the real stderr (see numeric.UNCAPTURE)."""
    numeric.UNCAPTURE = request.config.pluginmanager.getplugin("capturemanager").suspend_global_capture


def first_session_after(moment: datetime) -> date:
    try:
        got = numeric.capped(5, gen.first_session_after, moment)
    except NotImplementedError as exc:
        raise AssertionError(f"first_session_after raised NotImplementedError: {exc}") from None
    except numeric.OutOfTime:
        raise AssertionError(
            f"first_session_after({moment.isoformat()}) did not return within 5 seconds: a loop that never moves to "
            f"the next day, or one that walks the calendar without a stop") from None
    except (calendar_errors.NotSessionError, calendar_errors.DateOutOfBounds) as exc:
        raise AssertionError(
            f"first_session_after({moment.isoformat()}) raised {type(exc).__name__}: {exc} -- the calendar refused "
            f"a day: evaluate.cutoff is for sessions only (ask sessions.is_session first), and the close compared "
            f"with the moment must be that day's own, on every day of the walk") from None
    assert type(got) is date, (
        f"first_session_after({moment.isoformat()}) returned {got!r} ({type(got).__name__}); expected a datetime.date")
    return got


def utc(*parts: int) -> datetime:
    return datetime(*parts, tzinfo=UTC)


@pytest.mark.parametrize("moment, want, why", [
    (utc(2026, 7, 30, 14, 0), date(2026, 7, 30), "a Thursday at 10:00 New York, during the session"),
    (utc(2026, 7, 30, 20, 0, 0), date(2026, 7, 30), "the moment of the close itself (16:00 New York, 20:00 UTC in "
                                                     "summer): the cutoff is at the moment, not before it"),
    (utc(2026, 7, 30, 20, 0, 1), date(2026, 7, 31), "one second after the close: the next session"),
    (utc(2026, 8, 3, 5, 0), date(2026, 8, 3), "a Monday at 01:00 New York, before the open: that day's close is "
                                               "still ahead"),
], ids=["during", "at_the_close", "after_the_close", "early_morning"])
def test_the_session_whose_close_is_at_or_after_the_moment(moment, want, why):
    got = first_session_after(moment)
    assert got == want, f"first_session_after({moment.isoformat()}) = {got}; expected {want}: {why}"


@pytest.mark.parametrize("moment, want, why", [
    (utc(2026, 7, 31, 20, 0, 1), date(2026, 8, 3), "after Friday's close: Saturday and Sunday are not sessions"),
    (utc(2026, 8, 1, 12, 0), date(2026, 8, 3), "a Saturday noon: the next session is Monday"),
    (utc(2026, 8, 2, 23, 0), date(2026, 8, 3), "a Sunday evening"),
    (utc(2026, 7, 2, 20, 0, 1), date(2026, 7, 6), "after the close of Thursday July 2: Friday July 3 is the "
                                                   "observed Independence Day holiday, then the weekend"),
    (utc(2026, 9, 4, 21, 0), date(2026, 9, 8), "after the close of Friday September 4: Labor Day Monday is not a "
                                                "session"),
    (utc(2026, 9, 7, 15, 0), date(2026, 9, 8), "Labor Day itself, mid-morning"),
    (utc(2025, 11, 26, 21, 0, 1), date(2025, 11, 28), "after the close of the Wednesday before Thanksgiving"),
], ids=["friday_night", "saturday", "sunday", "july_4_observed", "before_labor_day", "labor_day", "thanksgiving"])
def test_weekends_and_holidays_are_skipped(moment, want, why):
    got = first_session_after(moment)
    assert got == want, f"first_session_after({moment.isoformat()}) = {got}; expected {want}: {why}"


@pytest.mark.parametrize("moment, want, why", [
    (utc(2025, 11, 28, 18, 0, 0), date(2025, 11, 28), "the day after Thanksgiving closes at 13:00 New York (18:00 "
                                                       "UTC); the moment of that early close is still that day"),
    (utc(2025, 11, 28, 18, 0, 1), date(2025, 12, 1), "one second after the early close: a 16:00 cutoff would keep "
                                                      "the Friday, the calendar says Monday"),
    (utc(2025, 11, 28, 19, 30), date(2025, 12, 1), "15:30 New York on the early-close day, after its 13:00 close"),
], ids=["at_early_close", "after_early_close", "afternoon_of_early_close"])
def test_an_early_close_is_read_from_the_calendar(moment, want, why):
    got = first_session_after(moment)
    assert got == want, f"first_session_after({moment.isoformat()}) = {got}; expected {want}: {why}"


@pytest.mark.parametrize("moment, want, why", [
    (utc(2026, 11, 3, 20, 30), date(2026, 11, 3), "20:30 UTC on November 3 is 15:30 New York once the clocks have "
                                                   "gone back; the close is at 21:00 UTC"),
    (utc(2026, 11, 3, 21, 0, 0), date(2026, 11, 3), "the close itself, 21:00 UTC in winter"),
    (utc(2026, 11, 3, 21, 0, 1), date(2026, 11, 4), "one second after the winter close"),
    (utc(2026, 10, 30, 20, 0, 1), date(2026, 11, 2), "one second after the last summer close (a Friday): the next "
                                                      "session is Monday November 2"),
], ids=["winter_afternoon", "at_winter_close", "after_winter_close", "last_summer_close"])
def test_the_close_moves_with_the_clocks(moment, want, why):
    got = first_session_after(moment)
    assert got == want, f"first_session_after({moment.isoformat()}) = {got}; expected {want}: {why}"


def test_the_moment_a_fake_a_filing_became_available():
    tenq = first_session_after(numeric.AVAILABLE[numeric.TENQ_DOC])
    assert tenq == date(2026, 11, 3), (
        f"first_session_after(the FakeA 10-Q's availability, {numeric.AVAILABLE[numeric.TENQ_DOC].isoformat()}) = "
        f"{tenq}; expected 2026-11-03: accepted after the close of November 2, so the first session whose close "
        f"follows it is the next day")
    release = first_session_after(numeric.AVAILABLE[numeric.EX991_DOC])
    assert release == date(2026, 10, 27), (
        f"first_session_after(the release's availability, {numeric.AVAILABLE[numeric.EX991_DOC].isoformat()}) = "
        f"{release}; expected 2026-10-27: published in the morning, before that day's close")
