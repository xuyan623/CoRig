"""One bounded, single-writer display buffer per WebView subscription."""
import ctypes as ct
from threading import Event, Lock, Thread
import time
import struct

kernel = ct.WinDLL("kernel32", use_last_error=True)
kernel.MapViewOfFile.restype = ct.c_void_p
kernel.MapViewOfFile.argtypes = [ct.c_void_p, ct.c_uint32, ct.c_uint32, ct.c_uint32, ct.c_size_t]
header = struct.Struct("<IIIdd")


class Display:
    """Poll a resource independently of commands and the recording path."""

    def __init__(self, handle: int, size: int, source):
        ref = ct.c_void_p(handle)
        self.address = kernel.MapViewOfFile(ref, 2, 0, 0, size)
        error = ct.get_last_error()
        kernel.CloseHandle(ref)
        if not self.address:
            raise ct.WinError(error)
        self.capacity = size - 32
        self.source = source
        self.previous = None
        self.version = ct.c_uint32.from_address(self.address)
        self.stop = Event()
        self.lock = Lock()
        self.error = ""
        self.thread = Thread(target=self.run, daemon=True, name="display")

    def publish(self):
        with self.lock:
            update = self.source(self.previous)
            if update is None:
                return
            key, channels, payload, stamp = update
            if len(payload) > self.capacity:
                raise ValueError("Display buffer capacity exceeded")
            # Odd versions are in flight. Win64 x86 preserves store order for aligned uint32 writes.
            meta = header.pack(len(payload), channels, 0, stamp, time.time_ns()/1e6)
            self.version.value += 1
            ct.memmove(self.address + 4, meta, len(meta))
            ct.memmove(self.address + 32, payload, len(payload))
            self.version.value += 1
            self.previous = key
            self.error = ""

    def run(self):
        while not self.stop.is_set():
            # CPython's Windows sleep uses a high-resolution timer. Event.wait
            # can round a 6 ms deadline up to a whole scheduler tick.
            time.sleep(.006)
            try:
                self.publish()
            except Exception as exc:
                self.error = str(exc)
                self.stop.wait(.25)

    def close(self):
        self.stop.set()
        self.thread.join()
        kernel.UnmapViewOfFile(ct.c_void_p(self.address))
