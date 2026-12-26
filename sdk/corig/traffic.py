"""Bounded, transport-independent views of byte streams and timestamped frames."""
import codecs
from collections import deque
from math import isfinite
from threading import Event, Lock, RLock, Thread
from time import monotonic
from pathlib import Path

_FRAGMENT_SIZE = 4096
_SUMMARY_TEXT_LIMIT = 160
_SUMMARY_LIST_LIMIT = 32


def _summary_text(text):
    """Bounded display text; mirrors runtime_ops.state summary limits."""
    if len(text) <= _SUMMARY_TEXT_LIMIT:
        return text
    return {"$omitted": {"kind": "str", "length": len(text),
                         "preview": text[:60] + "\u2026" + text[-20:]}}


def _summary_lines(text):
    """Return small line lists directly and summarize larger splitlists."""
    lines = text.splitlines()
    if len(text) <= _SUMMARY_TEXT_LIMIT and len(lines) <= _SUMMARY_LIST_LIMIT:
        return lines
    return {"$omitted": {"kind": "list", "length": len(lines),
                         "first": [_summary_text(line) for line in lines[:1]],
                         "last": [_summary_text(line) for line in lines[-1:]]}}


def _checked_mode(mode):
    if mode not in ("text", "hex"):
        raise ValueError("Mode must be text or hex")
    return mode


def _checked_codec(codec):
    if not isinstance(codec, str) or not codec:
        raise ValueError("Expected codec name")
    try:
        codecs.lookup(codec)
    except LookupError as exc:
        raise ValueError("Unknown codec: " + codec) from exc
    return codec


def _checked_ending(ending):
    if not isinstance(ending, str):
        raise ValueError("Expected string ending")
    return ending


def _decoder(codec):
    return codecs.getincrementaldecoder(codec)(errors="replace")


def _timestamp(timestamp):
    if timestamp is None:
        return monotonic()
    if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)) or not isfinite(timestamp):
        raise ValueError("Expected finite timestamp")
    return float(timestamp)


def _event(direction, when, data):
    raw = bytes(data)
    return dict(direction=direction, time=when, data=raw, hex=raw.hex(" "))


class _TrafficChannel:
    """One direction's validated format, bounded bytes and timestamped history."""
    def __init__(self, direction, codec, capacity, lock, sequence):
        self.direction = direction
        self.capacity = capacity
        self.lock = lock
        self._sequence = sequence
        self._mode = "text"
        self._codec = codec
        self._ending = ""
        self.decoder = _decoder(codec)
        self.raw = bytearray()
        self.text = ""
        self.total = 0
        self.time = None
        self.entries = deque()
        self._entry_bytes = 0
        self.frozen = None
        self.explicit = False

    @property
    def mode(self):
        return self._mode

    @mode.setter
    def mode(self, value):
        self.configure(mode=value)

    @property
    def codec(self):
        return self._codec

    @codec.setter
    def codec(self, value):
        self.configure(codec=value)

    @property
    def ending(self):
        return self._ending

    @ending.setter
    def ending(self, value):
        self.configure(ending=value)

    def configure(self, mode=None, codec=None, ending=None):
        """Set format atomically; None keeps the current value and failures change nothing."""
        with self.lock:
            new_mode = self._mode if mode is None else _checked_mode(mode)
            new_codec = self._codec if codec is None else _checked_codec(codec)
            new_ending = self._configured_ending(new_mode, mode is not None, ending)
            decoder, text = self._decode_memory(new_codec)
            self._mode, self._codec, self._ending = new_mode, new_codec, new_ending
            if decoder is not None:
                self.decoder, self.text = decoder, text
            self.explicit = True
        return self

    def _sync(self, mode=None, codec=None):
        """Follow legacy RX settings while TX has not been configured explicitly."""
        with self.lock:
            new_mode = self._mode if mode is None else _checked_mode(mode)
            new_codec = self._codec if codec is None else _checked_codec(codec)
            decoder, text = self._decode_memory(new_codec)
            self._mode, self._codec = new_mode, new_codec
            if decoder is not None:
                self.decoder, self.text = decoder, text

    def _configured_ending(self, mode, changing_mode, ending):
        if self.direction == "rx":
            if ending not in (None, ""):
                raise ValueError("Ending applies to transmit only")
            return ""
        if ending is None:
            current = "" if mode == "hex" and changing_mode else self._ending
        else:
            current = _checked_ending(ending)
        if mode == "hex" and current:
            raise ValueError("Include terminators in the hex payload")
        return current

    def _decode_memory(self, codec):
        if codec == self._codec:
            return None, None
        decoder = _decoder(codec)
        return decoder, decoder.decode(bytes(self.raw))

    def snapshot(self):
        with self.lock:
            return self._mode, self._codec, self._ending

    def feed(self, data, timestamp=None):
        """Append bytes for this direction; None flushes an incomplete trailing character."""
        with self.lock:
            if data is None:
                self._append_text(self.decoder.decode(b"", final=True))
                self.decoder.reset()
                return
            payload = bytes(data)
            if not payload:
                return
            stamp = _timestamp(timestamp)
            self._append_text(self.decoder.decode(payload, final=False))
            self.total += len(payload)
            self.raw.extend(payload)
            del self.raw[:-self.capacity]
            self._append_entry(stamp, payload)
            self.time = stamp

    def _append_text(self, decoded):
        self.text = (self.text + decoded)[-self.capacity:]

    def _append_entry(self, stamp, payload):
        self._sequence[0] += 1
        self.entries.append((self._sequence[0], stamp, payload))
        excess = self._entry_bytes + len(payload) - self.capacity
        while excess > 0:
            seq, when, data = self.entries[0]
            if len(data) <= excess:
                self.entries.popleft()
                excess -= len(data)
            else:
                self.entries[0] = (seq, when, data[excess:])
                excess = 0
        self._entry_bytes = min(self.capacity, self._entry_bytes + len(payload))

    def events(self):
        """Return retained chunks with direction, timestamp, exact bytes and hex."""
        with self.lock:
            return [_event(self.direction, when, data) for _, when, data in self.entries]

    def clear(self):
        """Reset retained data and counters, keeping format and pause state."""
        with self.lock:
            self.raw.clear()
            self.decoder.reset()
            self.text = ""
            self.total = 0
            self.time = None
            self.entries.clear()
            self._entry_bytes = 0
            if self.frozen is not None:
                self.frozen = ("", b"", None)

    def freeze(self):
        self.frozen = (self.text, bytes(self.raw), self.time)

    def unfreeze(self):
        self.frozen = None

    def state(self):
        """Return a snapshot of display values, counters and last timestamp."""
        with self.lock:
            return self._state()

    def _state(self, summary=False):
        text, raw, when = self.frozen if self.frozen is not None else (self.text, self.raw, self.time)
        if summary:
            hex_length = max(0, len(raw) * 3 - 1)
            if hex_length > _SUMMARY_TEXT_LIMIT:
                head = raw[:20].hex(" ")
                tail = raw[-20:].hex(" ") if len(raw) > 40 else ""
                preview = head + (" \u2026 " + tail if tail else "")
                hex_text = {"$omitted": {"kind": "str", "length": hex_length, "preview": preview}}
            else:
                hex_text = raw.hex(" ")
            display = _summary_text(text)
        else:
            display, hex_text = text, raw.hex(" ")
        state = dict(mode=self._mode, codec=self._codec, text=display, hex=hex_text,
                     time=when, discarded=self.total - len(self.raw), capacity=self.capacity)
        if self.direction == "rx":
            state["received"] = self.total
        else:
            state["ending"] = self._ending
            state["sent"] = self.total
        return state


class Loopback:
    """In-memory serial peer with explicit delivery time and a replaceable responder."""
    def __init__(self,respond=bytes,*,delay_ms=0):
        if type(delay_ms) is not int or delay_ms<0:raise ValueError("Invalid delay")
        self.delay=delay_ms
        self.respond=respond
        self.pending=[]
        self.elapsed=0
        self.is_open=False

    def state(self):
        """Report the simulated peer without exposing queued payload bytes."""
        return {"elapsed": self.elapsed, "pending": len(self.pending),
                "delay": self.delay, "is_open": self.is_open}

    def open(self,receive):
        """Bind exactly one port until disconnect. Serial calls this to attach its receiver."""
        if self.is_open:raise ValueError("Loopback already connected")
        self.receive=receive
        self.is_open=True

    def inject(self,data):
        """Deliver an independent incoming packet without incrementing TX."""
        if not self.is_open:raise ValueError("Disconnected")
        self.receive(bytes(data))

    def write(self,payload):
        """A responder may raise, return bytes or omit a response. Serial calls this for TX."""
        if not self.is_open:raise ValueError("Disconnected")
        reply=self.respond(payload)
        if reply is not None:
            if self.delay:self.pending.append((self.elapsed+self.delay,bytes(reply)))
            else:self.inject(reply)
        return len(payload)

    def advance(self,ms):
        """Release only due replies from this connection."""
        if type(ms) is not int or ms<0:raise ValueError("Invalid elapsed time")
        self.elapsed+=ms
        while self.pending and self.pending[0][0]<=self.elapsed:
            self.inject(self.pending.pop(0)[1])

    def close(self):
        """Invalidate delayed replies before the next connection."""
        self.pending.clear()
        if self.is_open:
            self.is_open=False
            self.receive(None)


class TerminalBuffer:
    """Shared bounded RX/TX state. Pausing affects display only, never the source."""
    def __init__(self, encoding="utf-8", capacity=65536):
        if type(capacity) is not int or capacity<1:
            raise ValueError("Expected positive byte capacity")
        self.capacity=capacity
        self.lock=RLock()
        sequence=[0]
        self.rx=_TrafficChannel("rx",encoding,capacity,self.lock,sequence)
        self.tx=_TrafficChannel("tx",encoding,capacity,self.lock,sequence)

    @property
    def decoder(self):
        return self.rx.decoder

    @property
    def raw(self):
        return self.rx.raw

    @property
    def text(self):
        return self.rx.text

    @property
    def total(self):
        return self.rx.total

    @property
    def frozen(self):
        snapshot=self.rx.frozen
        return None if snapshot is None else snapshot[:2]

    def feed(self, data, direction="rx", timestamp=None):
        """Append bytes to rx or tx with a timestamp; None flushes an rx disconnect."""
        if direction=="rx":
            self.rx.feed(data,timestamp)
        elif direction=="tx":
            self.tx.feed(data,timestamp)
        else:
            raise ValueError("Direction must be rx or tx")

    def encoding(self, name):
        """Re-decode retained receive bytes without resetting stream counters."""
        self.rx.configure(codec=name)

    def pause(self, enabled=True):
        with self.lock:
            if enabled and self.rx.frozen is None:
                self.rx.freeze()
                self.tx.freeze()
            if not enabled:
                self.rx.unfreeze()
                self.tx.unfreeze()

    def clear(self, direction="all"):
        """Reset both directions together by default, retaining pause and format state."""
        if direction is None:
            direction="all"
        channels={"all":(self.rx,self.tx),"rx":(self.rx,),"tx":(self.tx,)}
        if direction not in channels:
            raise ValueError("Direction must be rx, tx or all")
        with self.lock:
            for channel in channels[direction]:
                channel.clear()

    def events(self):
        """Return retained chunks from both directions in arrival order."""
        with self.lock:
            rows=[(seq,"rx",when,data) for seq,when,data in self.rx.entries]
            rows.extend((seq,"tx",when,data) for seq,when,data in self.tx.entries)
            rows.sort(key=lambda row:row[0])
            return [_event(direction,when,data) for _,direction,when,data in rows]

    def state(self):
        with self.lock:
            return self._state(False)

    def state_summary(self):
        """Bounded RX/TX snapshot; never builds full hex or text bodies."""
        with self.lock:
            return self._state(True)

    def _state(self, summary):
        rx=self.rx._state(summary)
        tx=self.tx._state(summary)
        return dict(text=rx["text"],hex=rx["hex"],received=rx["received"],
                    paused=self.rx.frozen is not None,discarded=rx["discarded"],
                    capacity=self.capacity,sent=tx["sent"],tx_discarded=tx["discarded"],
                    mode=rx["mode"],codec=rx["codec"],tx_mode=tx["mode"],tx_codec=tx["codec"],
                    tx_ending=tx["ending"],rx_time=rx["time"],tx_time=tx["time"],rx=rx,tx=tx)


class Terminal:
    """One subscriber per port. Share this object between views and application code.
    Legacy mode/codec setters sync TX until tx.configure() is called explicitly; afterwards
    RX display changes never override the explicit TX settings."""
    def __init__(self, port, capacity=65536):
        self.port=port
        self.buffer=TerminalBuffer(capacity=capacity)
        self.rx=self.buffer.rx
        self.tx=self.buffer.tx
        self.stop=Event()
        self.worker=None
        self.error=""
        self.record_lock=Lock()
        self.recording=None
        self.record_error=""
        self.unsubscribe=port.rx.subscribe(self.feed)

    @property
    def mode(self):
        return self.rx.mode

    @mode.setter
    def mode(self, value):
        self.rx.configure(mode=value)
        if not self.tx.explicit:
            self.tx._sync(mode=value)

    @property
    def codec(self):
        return self.rx.codec

    @codec.setter
    def codec(self, value):
        self.rx.configure(codec=value)
        if not self.tx.explicit:
            self.tx._sync(codec=value)

    def record(self,path=None):
        """Start a new raw receive file, or close the previous file with record()."""
        with self.record_lock:
            if self.recording:
                file,self.recording=self.recording,None
                file.close()
            if path is not None:
                self.recording=Path(path).open("xb")
                self.record_error=""

    def feed(self,data,timestamp=None):
        if data is None:
            self.stop.set()
        self.buffer.feed(data,timestamp=timestamp)
        with self.record_lock:
            if not self.recording:return
            try:
                if data is None:
                    self.recording.close()
                    self.recording=None
                else:self.recording.write(data)
            except OSError as error:
                self.record_error=str(error)
                file,self.recording=self.recording,None
                try:file.close()
                except OSError:pass

    def cancel(self):
        """Cancel before changing the packet or releasing the connection."""
        self.stop.set()
        if self.worker:
            self.worker.join()
            self.worker=None

    def send(self,data,interval=0):
        """Send text or hex using tx settings; repeat the frozen fragments when interval is set.
        Each completed fragment is counted immediately; failures keep prior writes and stop unsent work."""
        self._check_schedule(data,interval)
        if not isinstance(data,str):
            raise ValueError("Expected text or hex string")
        self.cancel()
        self.error=""
        self.stop.clear()
        try:
            plan=self._prepare_text(data)
        except Exception as error:
            self.error=str(error)
            raise
        self._transmit(plan,interval)

    def send_bytes(self,data,interval=0):
        """Send exact bytes without mode, encoding or ending, in 4096-byte fragments."""
        if interval and not .01<=interval<=3600:
            raise ValueError("Expected data and a 10 ms to 1 hour period")
        try:
            payload=memoryview(data).tobytes()
        except TypeError as exc:
            raise ValueError("Expected bytes") from exc
        if not payload:
            raise ValueError("Expected data and a 10 ms to 1 hour period")
        self.cancel()
        self.error=""
        self.stop.clear()
        _,codec,_=self.tx.snapshot()
        self._transmit(self._fragment_plan(payload,codec),interval)

    @staticmethod
    def _check_schedule(data,interval):
        if not data or interval and not .01<=interval<=3600:
            raise ValueError("Expected data and a 10 ms to 1 hour period")

    def _prepare_text(self,data):
        mode,codec,ending=self.tx.snapshot()
        if mode=="hex":
            if ending:
                raise ValueError("Include terminators in the hex payload")
            payload=self._parse_hex(data)
        else:
            payload=(data+ending).encode(codec)
        if not payload:
            raise ValueError("Send at least 1 byte")
        if len(payload)<=_FRAGMENT_SIZE:
            return [(payload,self._text_call(data,mode,codec,ending))]
        return self._fragment_plan(payload,codec)

    @staticmethod
    def _parse_hex(data):
        try:
            return bytes.fromhex(data)
        except ValueError as exc:
            raise ValueError("Expected hex byte pairs") from exc

    def _text_call(self,data,mode,codec,ending):
        return lambda: self.port.send(data,mode,codec,ending)

    def _fragment_plan(self,payload,codec):
        chunks=[payload[index:index+_FRAGMENT_SIZE] for index in range(0,len(payload),_FRAGMENT_SIZE)]
        send_bytes=getattr(self.port,"send_bytes",None)
        if callable(send_bytes):
            return [(chunk,lambda chunk=chunk: send_bytes(chunk)) for chunk in chunks]
        return [(chunk,lambda chunk=chunk: self.port.send(chunk.hex(),"hex",codec,"")) for chunk in chunks]

    def _transmit(self,plan,interval):
        try:
            self._write_plan(plan)
        except Exception as error:
            self.error=str(error)
            raise
        if not interval:
            return
        self.worker=Thread(target=self._repeat,args=(plan,interval),daemon=True)
        self.worker.start()

    def _write_plan(self,plan):
        """Commit each fragment after its write succeeds; failures stop unsent fragments.
        Transport writes already accepted cannot be rolled back or retried here."""
        for chunk,call in plan:
            call()
            self._record_sent(chunk)

    def _repeat(self,plan,interval):
        while not self.stop.wait(interval):
            if not self._connected():
                return
            try:
                self._write_plan(plan)
            except Exception as error:
                self.error=str(error)
                return

    def _record_sent(self,payload):
        self.buffer.tx.feed(payload,timestamp=monotonic())

    def _connected(self):
        probe=getattr(self.port,"state",None)
        if callable(probe):
            try:
                info=probe()
            except Exception:
                return False
            if isinstance(info,dict) and "connected" in info:
                return bool(info["connected"])
        flag=getattr(self.port,"is_open",None)
        return flag if isinstance(flag,bool) else True

    def save(self,path):
        """Save the visible receive snapshot without overwriting an existing file."""
        with Path(path).open("x",encoding="utf8",newline="") as file:
            file.write(self.buffer.state()[self.rx.mode])

    def _target_state(self):
        """Expose the attached port's real or simulated connection beside buffer state."""
        port=getattr(self.port,"port","")
        connected=simulated=False
        inspect_port=getattr(self.port,"state",None)
        if callable(inspect_port):
            status=inspect_port()
            port=status.get("port",port)
            connected=bool(status.get("connected",False))
            simulated=bool(status.get("simulated",False))
        return dict(port=port,connected=connected,simulated=simulated)

    def state(self):
        snapshot=self.buffer.state()
        rx,tx=snapshot["rx"],snapshot["tx"]
        return dict(lines=snapshot[self.rx.mode].splitlines(),received=snapshot["received"],
                    discarded=snapshot["discarded"],error=self.error or self.record_error,
                    recording=self.recording is not None,
                    repeating=bool(self.worker and self.worker.is_alive()),
                    sent=snapshot["sent"],tx_discarded=snapshot["tx_discarded"],
                    tx_lines=tx[self.tx.mode].splitlines(),mode=self.rx.mode,codec=self.rx.codec,
                    tx_mode=self.tx.mode,tx_codec=self.tx.codec,tx_ending=self.tx.ending,
                    capacity=snapshot["capacity"],rx_time=snapshot["rx_time"],tx_time=snapshot["tx_time"],
                    rx=rx,tx=tx,**self._target_state())

    def state_summary(self):
        """Bounded terminal state without materializing full hex or byte bodies."""
        with self.buffer.lock:
            snapshot=self.buffer.state_summary()
            rx,tx=snapshot["rx"],snapshot["tx"]
            rx_text=self.rx.frozen[0] if self.rx.frozen is not None else self.rx.text
            tx_text=self.tx.frozen[0] if self.tx.frozen is not None else self.tx.text
        def lines(mode,text,part):
            if mode=="hex":
                hex_text=part["hex"]
                if isinstance(hex_text,str):
                    return hex_text.splitlines()
                # A large hex body is a single no-newline line. Mark the list
                # itself so observation hints stay on the dot path term.lines.
                return {"$omitted":{"kind":"list","length":1}}
            return _summary_lines(text)
        return dict(lines=lines(self.rx.mode,rx_text,rx),received=snapshot["received"],
                    discarded=snapshot["discarded"],error=self.error or self.record_error,
                    recording=self.recording is not None,
                    repeating=bool(self.worker and self.worker.is_alive()),
                    sent=snapshot["sent"],tx_discarded=snapshot["tx_discarded"],
                    tx_lines=lines(self.tx.mode,tx_text,tx),mode=self.rx.mode,codec=self.rx.codec,
                    tx_mode=self.tx.mode,tx_codec=self.tx.codec,tx_ending=self.tx.ending,
                    capacity=snapshot["capacity"],rx_time=snapshot["rx_time"],tx_time=snapshot["tx_time"],
                    rx=rx,tx=tx,**self._target_state())

    def events(self):
        """Return timestamped retained chunks from both directions."""
        return self.buffer.events()

    def close(self):
        self.cancel()
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe=None
        self.record()


class FrameLog:
    """Application-thread bus history. A key may include channel, direction and frame type."""
    def __init__(self, capacity=10000):
        if type(capacity) is not int or capacity<1:
            raise ValueError("Expected positive frame capacity")
        self.rows=deque(maxlen=capacity)
        self.total=0

    def append(self, stamp, key, data):
        """Use monotonic seconds. Preserve the exact payload and stable sequence number."""
        if not isfinite(stamp) or self.rows and stamp<self.rows[-1][1]:
            raise ValueError("Expected ordered finite timestamps")
        payload=bytes(data)
        self.total+=1
        self.rows.append((self.total,stamp,str(key),payload))

    def replay(self, start=None, end=None, keys=None):
        """Return a non-destructive snapshot. Replay never writes to a device."""
        selected=None if keys is None else set(map(str,keys))
        return [r for r in self.rows if (start is None or r[1]>=start) and
                (end is None or r[1]<=end) and (selected is None or r[2] in selected)]

    def close(self):
        self.rows.clear()

    def state(self):
        """Summaries cover only retained frames. Expose capacity losses separately."""
        groups={}
        for seq,t,key,data in self.rows:
            item=groups.setdefault(key,dict(key=key,count=0,time=None))
            previous=item.get("hex")
            old=bytes.fromhex(previous) if previous else b""
            item["changed"]=[i for i in range(max(len(old),len(data)))
                             if old[i:i+1]!=data[i:i+1]] if previous is not None else []
            item.update(seq=seq,count=item["count"]+1,time=t,hex=data.hex(" "),
                        period=None if item["time"] is None else t-item["time"])
        return dict(rows=list(groups.values()),total=self.total,discarded=self.total-len(self.rows))
