"""Write unhandled Python errors and native faults to crash.log. Costs nothing while the app runs.

On Windows, faulthandler can also record a native exception that the system later handled,
so an entry counts as a crash only if the program stopped with it.
"""
import faulthandler
import os
import platform
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

PATH = Path(__file__).with_name('crash.log')
LIMIT = 1_000_000  # bytes; one older log is kept


def install(path=PATH):
    """Start logging. A log that cannot be opened never stops the app."""
    try:
        if path.exists() and path.stat().st_size > LIMIT:
            path.replace(path.with_name(path.name+'.old'))
        # Stays open for the life of the process: faulthandler writes to it during a fault.
        log = open(path, 'a', encoding='utf-8', buffering=1)
        log.write(f'--- started {datetime.now():%Y-%m-%d %H:%M:%S}, pid {os.getpid()}, '
                  f'Python {platform.python_version()}\n')
        faulthandler.enable(log)
    except OSError as exc:
        print(f'Crash log unavailable: {exc}', file=sys.stderr)
        return

    def record(title, kind, value, trace):
        try:
            log.write(f'{datetime.now():%Y-%m-%d %H:%M:%S} {title}\n')
            log.write(''.join(traceback.format_exception(kind, value, trace)))
        except (OSError, ValueError):
            pass

    def chain(owner, name, describe):
        previous = getattr(owner, name)

        def hook(*args):
            record(*describe(*args))
            previous(*args)
        setattr(owner, name, hook)

    chain(sys, 'excepthook', lambda kind, value, trace: ('Unhandled exception', kind, value, trace))
    chain(threading, 'excepthook', lambda a: (f'Unhandled exception in thread {getattr(a.thread, "name", "?")}',
                                              a.exc_type, a.exc_value, a.exc_traceback))
    # Errors raised inside native callbacks never reach excepthook.
    chain(sys, 'unraisablehook', lambda u: (f'Exception ignored in {u.object!r}',
                                            u.exc_type, u.exc_value, u.exc_traceback))
