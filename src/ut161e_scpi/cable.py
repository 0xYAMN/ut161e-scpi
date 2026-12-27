"""The UT-D09 cable (CH9329). Only the thread in run() talks to it."""

import os
import queue
import select
import time

from . import protocol

POLL_PAUSE = 0.3  # seconds


def hid_report(data):
    """HID output report of the CH9329: report ID, length, data."""
    return (b"\x00" + bytes([len(data)]) + data).ljust(65, b"\x00")


class Cable:
    def __init__(self, fd):
        self._fd = fd
        self._keys = queue.Queue()

    def press(self, key):
        """Queue a button press. Safe to call from any thread."""
        self._keys.put(key)

    def run(self, on_reading):
        """Poll the meter until the cable goes away (OSError)."""
        key = None
        while True:
            while key:
                self._write(protocol.key_frame(key))
                time.sleep(0.1)
                key = None if self._keys.empty() else self._keys.get()
            # Drop queued reports (another reader of the cable fills the queue
            # too), so that the next frame is a current one
            while select.select([self._fd], [], [], 0)[0]:
                self._read()
            self._write(protocol.POLL)
            if frame := self._frame(timeout=1):
                on_reading(protocol.decode(frame))
            try:
                key = self._keys.get(timeout=POLL_PAUSE)
            except queue.Empty:
                key = None

    def _write(self, data):
        os.write(self._fd, hid_report(data))

    def _read(self):
        """The data bytes of one input report."""
        report = os.read(self._fd, 64)
        if not report:
            raise OSError("end of file")
        return report[1 : 1 + report[0]]

    def _frame(self, timeout):
        buf = bytearray()
        deadline = time.monotonic() + timeout
        while (left := deadline - time.monotonic()) > 0:
            if not select.select([self._fd], [], [], left)[0]:
                break
            buf += self._read()
            if frame := protocol.take_frame(buf):
                return frame
        return None
