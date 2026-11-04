"""One run at a time. An OS file lock (flock), not a pid file: the OS drops it when the process dies, so a crash can
never leave a stale lock behind."""
from __future__ import annotations

import fcntl
import os
from contextlib import contextmanager


class Locked(Exception):
    pass


@contextmanager
def file_lock(path):
    fd = os.open(str(path), os.O_CREAT | os.O_RDWR)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Locked(str(path)) from None
        yield
    finally:
        os.close(fd)  # closing releases the lock
