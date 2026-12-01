"""Every test under labs/w4/ is a lab check: it carries the `lab` marker, which plain `pytest` deselects
(pyproject.toml addopts `-m 'not live and not lab'`). `tr lab verify` passes `-m lab` to select them.

pytest loads this file before it imports any test module, so the offline guard (tools/offline.py) is installed before
any learner code is imported. Its record of attempts (`offline.HITS`) is cleared only after each test, never before
one: an attempt made while a test module imports learner code stays recorded and is reported by the first test that
runs. A test that passes while its code tried a guarded call (and caught the error) is turned into a failure here.

A watchdog ends a test that runs over LIMIT_S: a learner loop that swallows every stop (a bare `except:` around the
model call, no cap) would otherwise hang the check, and the runner waits for it forever. A thread writes the traceback
and one `E ` line (the runner shows the first `E ` lines) to the terminal's stderr, then exits 1, a failed check.
faulthandler's own timer, a little later, is the backstop if that thread cannot run (a hang inside C code that holds
the GIL) and the only cover while the test modules are imported, before any test has started; it ends the run with
exit 1 and prints the traceback only.
"""

import faulthandler
import importlib.util
import os
import sys
import threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
LIMIT_S = 60  # the slowest honest week-4 test takes under 0.1 s (`--durations` on every solved exercise, W4FIX4)
RAN_OVER = (f"E   this check ran over {LIMIT_S} s: a loop that never stops? an `except:` or `except BaseException` "
            f"around the model call swallows the stop the replay raises; catch `Exception` and give the loop a cap")
_stderr = None  # a file on a dup of the terminal's stderr, taken in pytest_configure

_spec = importlib.util.spec_from_file_location("labs_w4_offline", HERE / "tools" / "offline.py")
offline = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = offline
_spec.loader.exec_module(offline)
offline.install()


@pytest.hookimpl(tryfirst=True)  # before the -m filter deselects by marker
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if HERE in item.path.resolve().parents:
            item.add_marker(pytest.mark.lab)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call):
    outcome = yield
    report = outcome.get_result()
    if call.when != "call":
        return
    hits = list(dict.fromkeys(offline.HITS))
    offline.HITS.clear()
    if hits and report.passed:
        report.outcome = "failed"
        report.longrepr = (f"E   The code under test tried {', '.join(hits)} and caught the error. The week-4 labs "
                           f"open no connection and start no process, so an attempt fails the check even when it is "
                           f"swallowed")


def pytest_configure(config: pytest.Config) -> None:
    # here, not at import: pytest's capture holds fd 2 while it imports this file, and frees it before configure
    global _stderr
    _stderr = os.fdopen(os.dup(2), "w", buffering=1)
    # a learner file that loops forever as it is imported (collection) has no test timer yet: the backstop covers it
    faulthandler.dump_traceback_later(LIMIT_S + 30, exit=True, file=_stderr)


def pytest_unconfigure(config: pytest.Config) -> None:
    if _stderr is not None:
        faulthandler.cancel_dump_traceback_later()
        _stderr.close()


def _ran_over() -> None:
    faulthandler.dump_traceback(file=_stderr, all_threads=True)
    print(RAN_OVER, file=_stderr, flush=True)
    os._exit(1)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item: pytest.Item, nextitem):
    watchdog = threading.Timer(LIMIT_S, _ran_over)
    watchdog.daemon = True
    watchdog.start()
    faulthandler.dump_traceback_later(LIMIT_S + 30, exit=True, file=_stderr)
    yield
    watchdog.cancel()
    faulthandler.cancel_dump_traceback_later()
