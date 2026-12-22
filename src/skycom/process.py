"""Bound captured stdout/stderr while draining both pipes under one deadline."""
import os
import selectors
import subprocess
import time


class Capture:
    def __init__(self, limit):
        self.limit = limit
        self.head = bytearray()
        self.tail = bytearray()
        self.total = 0

    def add(self, data):
        self.total += len(data)
        needed = self.limit // 2 - len(self.head)
        self.head.extend(data[:needed])
        self.tail.extend(data[needed:])
        capacity = self.limit - self.limit // 2
        if len(self.tail) > capacity:
            del self.tail[:-capacity]

    def text(self):
        omitted = self.total - len(self.head) - len(self.tail)
        middle = (f'\n[output truncated: {omitted} bytes omitted; inspect a narrower result]\n'.encode()
                  if omitted > 0 else b'')
        return (bytes(self.head) + middle + bytes(self.tail)).decode('utf-8', errors='replace').replace('\r\n','\n').replace('\r','\n')


def collect(proc, timeout, limit=65536):
    """At most limit bytes per stream plus a marker; no spool files or reader threads.

    Caller owns process-group termination on failure. A descendant retaining a pipe
    cannot extend the deadline. UTF-8 fragments at truncation boundaries use replacement.
    """
    if limit < 2:
        raise ValueError('capture limit must be at least two bytes')
    deadline = time.monotonic() + timeout
    stdout, stderr = Capture(limit), Capture(limit)
    with selectors.DefaultSelector() as selector:
        for stream, captured in ((proc.stdout, stdout), (proc.stderr, stderr)):
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ, captured)
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(proc.args, timeout, output=stdout.text(), stderr=stderr.text())
            for key, _ in selector.select(remaining):
                try:
                    data = os.read(key.fileobj.fileno(), 65536)
                except BlockingIOError:
                    continue
                if data:
                    key.data.add(data)
                else:
                    selector.unregister(key.fileobj)
        proc.wait(timeout=max(0, deadline - time.monotonic()))
    return stdout.text(), stderr.text()


def excerpt(text, limit=16000):
    """Retain the start and end of a long observation, with explicit missing context."""
    if len(text) <= limit:
        return text
    marker = '\n[observation shortened; middle omitted; inspect a narrower result]\n'
    size = max(0, limit - len(marker))
    head = size * 3 // 4
    return text[:head] + marker + text[-(size-head):]
