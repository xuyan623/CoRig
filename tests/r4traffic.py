"""Verify independent RX/TX traffic, framing and failure limits with Loopback simulation."""
import os
from pathlib import Path
import sys
import time
from threading import Event

from evidence import workspace

kit=Path(sys.argv[1]).resolve(strict=True)
out=workspace()
os.environ.update(CORIG_DATA=str(out/"data"),CORIG_SCOPE=out.name)
sys.path.insert(0,str(kit/"sdk"))

from corig.resources.serial import Serial
from corig.traffic import Loopback,Terminal,TerminalBuffer


def open_terminal(respond=None):
    """Bind a real simulated Serial port and Terminal to an in-memory Loopback peer."""
    peer=Loopback(respond or (lambda payload: None))
    port=Serial(simulation=peer)
    terminal=Terminal(port)
    port.open()
    return peer,port,terminal


def buffer_compatibility():
    """Original single-stream buffer behavior and paused snapshots stay intact."""
    buffer=TerminalBuffer(capacity=4)
    raw="测".encode()
    buffer.feed(raw[:1])
    buffer.feed(raw[1:])
    buffer.pause()
    buffer.feed(b"1234")
    state=buffer.state()
    assert state["text"]=="测" and state["received"]==7 and state["paused"]
    assert state["capacity"]==4 and state["discarded"]==3
    buffer.pause(False)
    state=buffer.state()
    assert state["text"]=="1234" and state["hex"]=="31 32 33 34" and state["discarded"]==3
    for bad in (0,-1,True,1.5):
        try: TerminalBuffer(capacity=bad)
        except ValueError: pass
        else: raise AssertionError(("capacity",bad))
    buffer.pause()
    buffer.feed(b"5678")
    buffer.clear()
    cleared=buffer.state()
    assert cleared["text"]=="" and cleared["hex"]=="" and cleared["received"]==0 and cleared["paused"]
    buffer.pause(False)
    assert buffer.state()["paused"] is False and buffer.state()["received"]==0


def buffer_formats():
    """RX and TX configure independently and invalid changes roll back atomically."""
    buffer=TerminalBuffer(capacity=8)
    assert buffer.rx.configure("hex","ascii") is buffer.rx
    assert buffer.tx.configure("text","gb18030","\r\n") is buffer.tx
    snapshot=buffer.state()
    assert snapshot["rx"]["mode"]=="hex" and snapshot["rx"]["codec"]=="ascii"
    assert snapshot["tx"]["mode"]=="text" and snapshot["tx"]["codec"]=="gb18030"
    assert snapshot["tx"]["ending"]=="\r\n" and "ending" not in snapshot["rx"]
    assert snapshot["mode"]=="hex" and snapshot["codec"]=="ascii"
    assert snapshot["tx_mode"]=="text" and snapshot["tx_codec"]=="gb18030" and snapshot["tx_ending"]=="\r\n"
    before=(snapshot["rx"],snapshot["tx"])
    invalid=(
        lambda: buffer.rx.configure(mode="text",codec="missing-codec"),
        lambda: buffer.rx.configure(mode="binary"),
        lambda: buffer.rx.configure(ending="\r\n"),
        lambda: buffer.tx.configure(mode="hex",codec="utf-8",ending="\r\n"),
        lambda: buffer.tx.configure(ending=5),
    )
    for call in invalid:
        try: call()
        except ValueError: pass
        else: raise AssertionError("Invalid configure accepted")
        current=buffer.state()
        assert (current["rx"],current["tx"])==before
    buffer.tx.configure(mode="hex",codec="utf-8")
    snapshot=buffer.state()
    assert snapshot["tx"]["mode"]=="hex" and snapshot["tx"]["codec"]=="utf-8"
    assert snapshot["tx"]["ending"]==""
    buffer.tx.configure(mode="text",ending="!")
    assert buffer.tx.mode=="text" and buffer.tx.ending=="!"
    try: buffer.rx.ending="\r\n"
    except ValueError: pass
    else: raise AssertionError("RX ending accepted")
    buffer.tx.mode="hex"
    assert buffer.tx.mode=="hex" and buffer.tx.ending==""
    try: buffer.tx.ending="\r\n"
    except ValueError: pass
    else: raise AssertionError("Hex ending accepted")
    buffer.rx.configure("text","utf-8")
    buffer.feed("温度".encode("gb18030"))
    buffer.rx.configure("text","gb18030")
    assert buffer.state()["text"]=="温度"
    buffer.encoding("ascii")
    assert buffer.rx.codec=="ascii" and buffer.state()["text"]!="温度"
    try: buffer.encoding("missing-codec")
    except ValueError: pass
    else: raise AssertionError("Invalid encoding accepted")
    assert buffer.rx.codec=="ascii"


def buffer_directions():
    """Direction timestamps, capacities, counts, events, pause and clear share one state."""
    buffer=TerminalBuffer(capacity=4)
    buffer.feed(b"abc",timestamp=10)
    buffer.feed(b"de",direction="tx",timestamp=11)
    buffer.feed(b"fg",timestamp=12)
    state=buffer.state()
    assert state["received"]==5 and state["discarded"]==1
    assert state["sent"]==2 and state["tx_discarded"]==0
    assert state["text"]=="bcfg" and state["hex"]=="62 63 66 67"
    assert state["rx"]["text"]=="bcfg" and state["tx"]["text"]=="de" and state["tx"]["hex"]=="64 65"
    assert state["rx_time"]==12 and state["tx_time"]==11
    events=buffer.events()
    assert [row["direction"] for row in events]==["rx","tx","rx"]
    assert [row["hex"] for row in events]==["62 63","64 65","66 67"]
    assert [row["time"] for row in events]==[10,11,12]
    assert events[0]["data"]==b"bc" and events[2]["data"]==b"fg"
    buffer.feed(b"wxyz",direction="tx",timestamp=13)
    state=buffer.state()
    assert state["rx"]["text"]=="bcfg" and state["received"]==5
    assert state["tx"]["text"]=="wxyz" and state["sent"]==6
    assert state["tx_discarded"]==2 and state["tx_time"]==13
    before=buffer.state()
    for call in (
        lambda: buffer.feed(b"x",direction="side"),
        lambda: buffer.feed(b"z",timestamp=float("nan")),
        lambda: buffer.feed(b"z",timestamp=True),
    ):
        try: call()
        except ValueError: pass
        else: raise AssertionError("Invalid buffer input accepted")
    assert buffer.state()==before
    buffer.clear("tx")
    state=buffer.state()
    assert state["sent"]==0 and state["tx"]["text"]=="" and state["received"]==5
    assert [row["direction"] for row in buffer.events()]==["rx","rx"]
    buffer.tx.configure("text","utf-8","\r\n")
    buffer.clear()
    state=buffer.state()
    assert state["received"]==0 and state["sent"]==0 and state["discarded"]==0 and state["tx_discarded"]==0
    assert state["rx_time"] is None and state["tx_time"] is None and state["tx"]["ending"]=="\r\n"
    assert buffer.events()==[]
    paused=TerminalBuffer(capacity=8)
    paused.feed(b"one",timestamp=1)
    paused.feed(b"two",direction="tx",timestamp=2)
    paused.pause()
    paused.feed(b"three",timestamp=3)
    paused.feed(b"four",direction="tx",timestamp=4)
    state=paused.state()
    assert state["paused"] and state["text"]=="one" and state["tx"]["text"]=="two"
    assert state["received"]==8 and state["sent"]==7
    assert state["rx_time"]==1 and state["tx_time"]==2
    events=paused.events()
    assert [row["time"] for row in events]==[1,2,3,4]
    assert [row["direction"] for row in events]==["rx","tx","rx","tx"]
    paused.pause(False)
    state=paused.state()
    assert state["text"]=="onethree" and state["tx"]["text"]=="twofour"
    assert state["rx_time"]==3 and state["tx_time"]==4


def legacy_terminal():
    """Existing Terminal mode, codec, save, record and close calls still work."""
    peer,port,model=open_terminal()
    peer.inject("串口".encode())
    assert model.state()["lines"]==["串口"]
    assert model.mode=="text" and model.codec=="utf-8"
    model.save(out/"serial.txt")
    assert (out/"serial.txt").read_text("utf8")=="串口"
    model.record(out/"raw.bin")
    peer.inject(b"\x00\xff")
    model.record()
    assert (out/"raw.bin").read_bytes()==bytes([0,255])
    model.mode="hex"
    assert model.rx.mode=="hex" and model.state()["lines"]==["e4 b8 b2 e5 8f a3 00 ff"]
    model.save(out/"hex.txt")
    assert (out/"hex.txt").read_text("utf8")=="e4 b8 b2 e5 8f a3 00 ff"
    model.buffer.clear()
    peer.inject("温度".encode("gb18030"))
    model.codec="gb18030"
    assert model.buffer.state()["text"]=="温度" and model.tx.codec=="gb18030"
    model.buffer.encoding("utf-8")
    assert model.rx.codec=="utf-8"
    received=model.state()["received"]
    model.close()
    peer.inject(b"late")
    assert model.state()["received"]==received
    port.close()


def legacy_mode_and_tx_priority():
    """Old mode hex sends hex bytes; explicit tx config survives later RX display changes."""
    calls=[]
    def capture(payload):
        calls.append(payload)
        return None
    peer,port,terminal=open_terminal(capture)
    terminal.mode="hex"
    terminal.send("AA 01")
    assert calls[-1]==b"\xaa\x01" and port.state()["tx_bytes"]==2
    assert terminal.mode=="hex" and terminal.tx.mode=="hex" and terminal.state()["sent"]==2
    try: terminal.tx.configure(mode="text",codec="missing-codec")
    except ValueError: pass
    else: raise AssertionError("Invalid terminal tx configure accepted")
    assert terminal.tx.mode=="hex" and terminal.tx.codec=="utf-8"
    terminal.mode="text"
    terminal.send("AB")
    assert calls[-1]==b"AB" and terminal.tx.mode=="text"
    terminal.codec="gb18030"
    terminal.send("温度")
    assert calls[-1]=="温度".encode("gb18030") and terminal.tx.codec=="gb18030"
    terminal.tx.configure("hex","utf-8","")
    try: terminal.tx.configure(mode="text",codec="missing-codec")
    except ValueError: pass
    else: raise AssertionError("Invalid explicit tx configure accepted")
    assert terminal.tx.mode=="hex" and terminal.tx.codec=="utf-8"
    terminal.mode="text"
    terminal.rx.configure("text","utf-8")
    terminal.send("AA 01")
    assert calls[-1]==b"\xaa\x01"
    terminal.tx.configure("text","utf-8","\r\n")
    terminal.mode="hex"
    terminal.rx.configure("hex","ascii")
    terminal.send("AA")
    assert calls[-1]==b"AA\r\n"
    assert terminal.rx.mode=="hex" and terminal.tx.mode=="text" and terminal.tx.ending=="\r\n"
    peer2,port2,fresh=open_terminal(capture)
    fresh.rx.configure("hex","ascii")
    fresh.send("AB")
    assert calls[-1]==b"AB" and fresh.tx.mode=="text" and fresh.tx.codec=="utf-8"
    port.close()
    terminal.close()
    port2.close()
    fresh.close()


def transport():
    """Delayed loopback replies, disconnect and reopen keep their original semantics."""
    peer=Loopback(bytes.upper,delay_ms=25)
    port=Serial(simulation=peer)
    terminal=Terminal(port)
    port.open()
    terminal.send("ab")
    peer.advance(24)
    assert port.state()["rx_bytes"]==0
    peer.advance(1)
    assert terminal.state()["lines"]==["AB"]
    terminal.send("cd")
    port.close()
    port.open()
    peer.advance(50)
    assert port.state()["rx_bytes"]==0
    peer.inject(b"XY")
    assert port.state()["rx_hex"]=="5859"
    state=terminal.state()
    assert state["received"]==4 and state["sent"]==4 and state["lines"]==["ABXY"]
    port.close()
    terminal.close()


def terminal_formats():
    """Independent RX/TX formats, ending, timestamps and hex display use simulated serial."""
    calls=[]
    def capture(payload):
        calls.append(payload)
        return None
    peer,port,terminal=open_terminal(capture)
    assert terminal.rx is terminal.buffer.rx and terminal.tx is terminal.buffer.tx
    terminal.rx.configure("hex","ascii")
    terminal.tx.configure("text","gb18030","\r\n")
    peer.inject("温度".encode("gb18030"))
    state=terminal.state()
    assert state["lines"]==["ce c2 b6 c8"] and state["received"]==4
    assert state["mode"]=="hex" and state["codec"]=="ascii"
    assert state["tx"]["mode"]=="text" and state["tx"]["codec"]=="gb18030"
    assert state["tx"]["ending"]=="\r\n" and state["tx_ending"]=="\r\n"
    terminal.send("温度")
    expected="温度".encode("gb18030")+b"\r\n"
    assert calls==[expected] and port.state()["tx_bytes"]==len(expected)
    state=terminal.state()
    assert state["sent"]==len(expected) and state["tx"]["text"]=="温度\r\n"
    assert state["tx"]["hex"]==expected.hex(" ")
    assert state["rx_time"] is not None and state["tx_time"] is not None
    event=terminal.events()[-1]
    assert event["direction"]=="tx" and event["time"]==state["tx_time"]
    assert event["hex"]==expected.hex(" ") and event["data"]==expected
    terminal.rx.configure("text","utf-8")
    assert terminal.mode=="text" and terminal.tx.codec=="gb18030" and terminal.tx.ending=="\r\n"
    terminal.send("OK")
    ok="OK".encode("gb18030")+b"\r\n"
    assert calls[-1]==ok
    terminal.tx.configure("text","utf-8","!")
    assert terminal.rx.codec=="utf-8"
    terminal.rx.configure("hex","utf-8")
    terminal.send("hi")
    assert calls[-1]==b"hi!"
    state=terminal.state()
    assert state["rx"]["mode"]=="hex" and state["tx"]["mode"]=="text"
    assert state["tx_ending"]=="!" and state["lines"]==["ce c2 b6 c8"]
    terminal.tx.configure("hex","utf-8","")
    terminal.send("00 ff")
    assert calls[-1]==b"\x00\xff"
    total=len(expected)+len(ok)+3+2
    assert port.state()["tx_bytes"]==total
    state=terminal.state()
    assert state["tx"]["hex"].endswith("00 ff") and state["lines"]==["ce c2 b6 c8"]
    terminal.save(out/"rx-hex.txt")
    assert (out/"rx-hex.txt").read_text("utf8")=="ce c2 b6 c8"
    port.close()
    terminal.close()


def fragmentation():
    """Raw sends and long text or hex payloads split at 4096 bytes without loss."""
    chunks=[]
    def respond(payload):
        chunks.append(payload)
        return None
    peer,port,terminal=open_terminal(respond)
    terminal.tx.configure("hex","ascii","")
    terminal.send_bytes(b"\x00\xff\r\n")
    assert chunks==[b"\x00\xff\r\n"] and port.state()["tx_bytes"]==4
    assert terminal.state()["sent"]==4
    payload=bytes(range(256))*20
    chunks.clear()
    terminal.send_bytes(payload)
    assert [len(chunk) for chunk in chunks]==[4096,1024]
    assert b"".join(chunks)==payload
    assert port.state()["tx_bytes"]==4+len(payload)
    assert terminal.state()["sent"]==4+len(payload)
    terminal.tx.configure("text","utf-8","\r\n")
    chunks.clear()
    text="A"*5000
    terminal.send(text)
    expected=(text+"\r\n").encode("utf-8")
    assert [len(chunk) for chunk in chunks]==[4096,906]
    assert b"".join(chunks)==expected
    assert port.state()["tx_bytes"]==4+len(payload)+len(expected)
    terminal.tx.configure("hex","utf-8","")
    chunks.clear()
    hexdata=" ".join(f"{index%256:02X}" for index in range(5000))
    terminal.send(hexdata)
    expected_hex=bytes(index%256 for index in range(5000))
    assert [len(chunk) for chunk in chunks]==[4096,904]
    assert b"".join(chunks)==expected_hex
    total=4+len(payload)+len(expected)+len(expected_hex)
    assert port.state()["tx_bytes"]==total
    state=terminal.state()
    assert state["sent"]==total
    events=terminal.events()
    fragments=[b"\x00\xff\r\n",payload[:4096],payload[4096:],
               expected[:4096],expected[4096:],expected_hex[:4096],expected_hex[4096:]]
    assert len(events)==7 and [row["direction"] for row in events]==["tx"]*7
    assert [row["data"] for row in events]==fragments
    assert [row["time"] for row in events]==sorted(row["time"] for row in events)
    assert state["tx_time"]==events[-1]["time"]
    sent_bytes=b"".join(fragments)
    assert state["tx"]["hex"]==sent_bytes.hex(" ")
    port.close()
    terminal.close()
    chunks=[]
    peer2,port2,model=open_terminal(lambda payload: chunks.append(payload) or None)
    model.send_bytes(bytearray(b"ab"))
    model.send_bytes(memoryview(b"cd"))
    assert chunks==[b"ab",b"cd"] and model.state()["sent"]==4
    port2.close()
    model.close()


def disconnect():
    """Serial close, Loopback close or cancel stops periodic sends without terminal error."""
    writes=[]
    done=Event()
    def respond(payload):
        writes.append(payload)
        if len(writes)>=2:
            done.set()
        return None
    peer,port,terminal=open_terminal(respond)
    terminal.tx.configure("text","utf-8","\n")
    terminal.send("tick",.05)
    assert done.wait(2), "Periodic send did not repeat"
    deadline=time.monotonic()+1
    while terminal.state()["sent"]<10 and time.monotonic()<deadline:
        time.sleep(.005)
    assert terminal.state()["sent"]>=10 and terminal.state()["repeating"]
    time.sleep(.005)
    port.close()
    deadline=time.monotonic()+2
    while terminal.state()["repeating"] and time.monotonic()<deadline:
        time.sleep(.01)
    assert not terminal.state()["repeating"]
    terminal.cancel()
    stopped=len(writes)
    state=terminal.state()
    assert state["sent"]==stopped*5 and state["error"]==""
    assert port.state()["connected"] is False and peer.is_open is False
    time.sleep(.12)
    assert len(writes)==stopped and terminal.state()["sent"]==stopped*5
    port.open()
    serial=port.state()
    assert serial["connected"] is True and serial["error"]==""
    assert serial["tx_bytes"]==0 and peer.is_open is True
    terminal.send("again")
    state=terminal.state()
    assert writes[-1]==b"again\n" and len(writes)==stopped+1
    assert state["sent"]==stopped*5+6 and state["error"]=="" and not state["repeating"]
    assert port.state()["tx_bytes"]==6
    port.close()
    terminal.close()
    writes=[]
    def respond_drop(payload):
        writes.append(payload)
        return None
    peer,port,terminal=open_terminal(respond_drop)
    terminal.send("ping",.02)
    assert len(writes)==1 and terminal.state()["repeating"]
    peer.close()
    deadline=time.monotonic()+1
    while terminal.state()["repeating"] and time.monotonic()<deadline:
        time.sleep(.01)
    assert not terminal.state()["repeating"] and terminal.state()["error"]==""
    count=len(writes)
    time.sleep(.1)
    serial=port.state()
    assert len(writes)==count and serial["connected"] is False and serial["error"]=="Disconnected"
    before=terminal.state()
    try: terminal.send("fail")
    except ValueError as error: assert "Not connected" in str(error)
    else: raise AssertionError("Disconnected send accepted")
    state=terminal.state()
    assert state["error"]=="Not connected" and state["sent"]==before["sent"]
    assert state["tx"]==before["tx"] and not state["repeating"]
    assert port.state()["error"]=="Disconnected" and port.state()["connected"] is False
    assert len(writes)==1
    port.open()
    serial=port.state()
    assert serial["connected"] is True and serial["error"]=="" and serial["tx_bytes"]==0
    assert peer.is_open is True
    terminal.send("back")
    state=terminal.state()
    assert writes[-1]==b"back" and len(writes)==2
    assert state["sent"]==8 and state["error"]=="" and not state["repeating"]
    assert port.state()["tx_bytes"]==4 and state["tx_time"]==terminal.events()[-1]["time"]
    port.close()
    terminal.close()
    writes=[]
    def respond_cancel(payload):
        writes.append(payload)
        return None
    peer,port,terminal=open_terminal(respond_cancel)
    terminal.send("beat",.02)
    deadline=time.monotonic()+1
    while len(writes)<2 and time.monotonic()<deadline:
        time.sleep(.01)
    assert len(writes)>=2
    terminal.cancel()
    count=len(writes)
    assert terminal.state()["sent"]==count*4 and not terminal.state()["repeating"]
    time.sleep(.08)
    assert len(writes)==count and terminal.state()["sent"]==count*4
    port.close()
    terminal.close()


def rollback():
    """Invalid input is atomic; failed writes disconnect Serial and confirmed fragments stay counted."""
    calls=[]
    control={"fail_on":None}
    def respond(payload):
        calls.append(payload)
        if control["fail_on"] is not None and len(calls)==control["fail_on"]:
            raise OSError("offline")
        return None
    peer,port,terminal=open_terminal(respond)
    terminal.tx.configure("text","utf-8","\n")
    terminal.send("ok")
    baseline=terminal.state()
    assert baseline["sent"]==3 and baseline["tx"]["text"]=="ok\n"
    assert calls==[b"ok\n"] and port.state()["tx_bytes"]==3
    control["fail_on"]=len(calls)+1
    try: terminal.send("no")
    except OSError as error: assert str(error)=="offline"
    else: raise AssertionError("Send failure not raised")
    state=terminal.state()
    serial=port.state()
    assert state["error"]=="offline" and not state["repeating"]
    assert state["sent"]==baseline["sent"] and state["tx"]==baseline["tx"]
    assert state["tx_time"]==baseline["tx_time"] and state["tx_lines"]==baseline["tx_lines"]
    assert serial["connected"] is False and serial["error"]=="offline"
    assert serial["tx_bytes"]==3 and len(calls)==2 and peer.is_open is False
    try: terminal.send("blocked")
    except ValueError as error: assert str(error)=="Not connected"
    else: raise AssertionError("Disconnected send accepted")
    state=terminal.state()
    assert state["error"]=="Not connected" and state["sent"]==baseline["sent"]
    assert state["tx"]==baseline["tx"] and not state["repeating"]
    assert port.state()["connected"] is False and port.state()["error"]=="offline"
    assert len(calls)==2
    port.open()
    serial=port.state()
    assert serial["connected"] is True and serial["error"]==""
    assert serial["tx_bytes"]==0 and serial["rx_bytes"]==0 and serial["tx_hex"]==""
    assert peer.is_open is True
    state=terminal.state()
    assert state["sent"]==baseline["sent"] and state["tx"]==baseline["tx"]
    assert state["error"]=="Not connected"
    control["fail_on"]=None
    changed=terminal.state()
    invalid=(
        lambda: terminal.send(""),
        lambda: terminal.send("x",.001),
        lambda: terminal.send("x",3600.01),
        lambda: terminal.send(b"bytes"),
        lambda: terminal.send_bytes(b""),
        lambda: terminal.send_bytes("text"),
    )
    for call in invalid:
        try: call()
        except ValueError: pass
        else: raise AssertionError("Invalid send accepted")
        assert terminal.state()["error"]==changed["error"]
        assert terminal.state()["tx"]==changed["tx"]
    assert port.state()["connected"] is True and port.state()["tx_bytes"]==0 and len(calls)==2
    terminal.tx.configure("hex","utf-8","")
    before=terminal.state()
    try: terminal.send("ZZ")
    except ValueError as error: assert "hex" in str(error).lower()
    else: raise AssertionError("Invalid hex accepted")
    state=terminal.state()
    assert state["error"]=="Expected hex byte pairs"
    assert state["sent"]==before["sent"] and state["tx"]==before["tx"]
    try: terminal.send(" ")
    except ValueError: pass
    else: raise AssertionError("Empty hex accepted")
    assert port.state()["connected"] is True and port.state()["tx_bytes"]==0 and len(calls)==2
    terminal.tx.configure("text","utf-8","")
    base=terminal.state()
    payload=b"Z"*9000
    control["fail_on"]=len(calls)+2
    try: terminal.send_bytes(payload)
    except OSError as error: assert str(error)=="offline"
    else: raise AssertionError("Fragment failure not raised")
    state=terminal.state()
    serial=port.state()
    assert state["error"]=="offline" and not state["repeating"]
    assert state["sent"]==base["sent"]+4096
    assert serial["tx_bytes"]==4096 and serial["connected"] is False and serial["error"]=="offline"
    assert peer.is_open is False
    assert len(calls)==4 and calls[2]==payload[:4096] and calls[3]==payload[4096:8192]
    assert state["tx"]["hex"]==(b"ok\n"+payload[:4096]).hex(" ")
    assert state["tx"]["text"].endswith("Z"*4096) and state["tx_discarded"]==0
    events=terminal.events()
    assert events[-1]["data"]==payload[:4096] and events[-1]["time"]==state["tx_time"]
    port.open()
    serial=port.state()
    assert serial["connected"] is True and serial["error"]==""
    assert serial["tx_bytes"]==0 and serial["tx_hex"]=="" and peer.is_open is True
    state=terminal.state()
    assert state["sent"]==base["sent"]+4096
    assert state["tx"]["hex"]==(b"ok\n"+payload[:4096]).hex(" ")
    assert state["error"]=="offline"
    control["fail_on"]=None
    terminal.send("ok2")
    state=terminal.state()
    serial=port.state()
    assert calls[-1]==b"ok2" and state["sent"]==base["sent"]+4096+3
    assert state["error"]=="" and serial["tx_bytes"]==3 and serial["connected"] is True
    assert state["tx"]["hex"]==(b"ok\n"+payload[:4096]+b"ok2").hex(" ")
    sent_before=state["sent"]
    events_before=len(terminal.events())
    control["fail_on"]=len(calls)+2
    try: terminal.send("A"*5000)
    except OSError as error: assert str(error)=="offline"
    else: raise AssertionError("Text fragment failure not raised")
    state=terminal.state()
    serial=port.state()
    assert state["sent"]==sent_before+4096 and state["error"]=="offline" and not state["repeating"]
    assert serial["tx_bytes"]==3+4096 and serial["connected"] is False and serial["error"]=="offline"
    assert len(calls)==7 and calls[5]==b"A"*4096 and calls[6]==b"A"*904
    events=terminal.events()
    assert len(events)==events_before+1 and events[-1]["data"]==b"A"*4096
    assert state["tx"]["hex"]==(b"ok\n"+payload[:4096]+b"ok2"+b"A"*4096).hex(" ")
    port.open()
    serial=port.state()
    assert serial["connected"] is True and serial["tx_bytes"]==0 and peer.is_open is True
    assert terminal.state()["sent"]==sent_before+4096
    control["fail_on"]=len(calls)+1
    try: terminal.send_bytes(b"Q"*5000)
    except OSError as error: assert str(error)=="offline"
    else: raise AssertionError("First fragment failure not raised")
    state=terminal.state()
    serial=port.state()
    assert state["sent"]==sent_before+4096 and state["error"]=="offline"
    assert serial["tx_bytes"]==0 and serial["connected"] is False and serial["error"]=="offline"
    assert len(calls)==8 and calls[-1]==b"Q"*4096
    assert terminal.events()[-1]["data"]==b"A"*4096
    port.open()
    serial=port.state()
    assert serial["connected"] is True and serial["error"]=="" and serial["tx_bytes"]==0
    assert peer.is_open is True
    control["fail_on"]=None
    terminal.send("end")
    state=terminal.state()
    serial=port.state()
    assert calls[-1]==b"end" and state["error"]==""
    assert state["sent"]==sent_before+4096+3 and serial["tx_bytes"]==3
    assert state["tx"]["hex"].endswith(b"end".hex(" "))
    assert serial["connected"] is True
    port.close()
    terminal.close()


def periodic_failure():
    """A failed repeat disconnects Serial, records the error and recovers after reconnect."""
    calls=[]
    def respond(payload):
        calls.append(payload)
        if len(calls)==2:
            raise OSError("offline")
        return None
    peer,port,terminal=open_terminal(respond)
    terminal.send("beat",.05)
    assert calls==[b"beat"] and terminal.state()["sent"]==4 and port.state()["tx_bytes"]==4
    deadline=time.monotonic()+2
    while terminal.state()["error"]!="offline" and time.monotonic()<deadline:
        time.sleep(.01)
    time.sleep(.02)
    state=terminal.state()
    serial=port.state()
    assert state["error"]=="offline" and not state["repeating"]
    assert len(calls)==2 and state["sent"]==4
    assert serial["connected"] is False and serial["error"]=="offline" and serial["tx_bytes"]==4
    assert peer.is_open is False
    time.sleep(.12)
    assert len(calls)==2 and terminal.state()["sent"]==4 and port.state()["tx_bytes"]==4
    port.open()
    serial=port.state()
    assert serial["connected"] is True and serial["error"]=="" and serial["tx_bytes"]==0
    state=terminal.state()
    assert state["sent"]==4 and state["error"]=="offline" and not state["repeating"]
    terminal.send("beat")
    state=terminal.state()
    serial=port.state()
    assert calls[-1]==b"beat" and len(calls)==3
    assert state["sent"]==8 and state["error"]=="" and serial["tx_bytes"]==4
    assert state["tx_time"]==terminal.events()[-1]["time"]
    port.close()
    terminal.close()


def shared_state():
    """Terminal and its buffer expose the same objects, settings and timestamped stream."""
    peer,port,terminal=open_terminal()
    terminal.rx.configure("hex","utf-8")
    terminal.tx.configure("text","utf-8",";")
    peer.inject(b"AB")
    terminal.send("C")
    state=terminal.state()
    buffer=terminal.buffer.state()
    assert terminal.rx is terminal.buffer.rx and terminal.tx is terminal.buffer.tx
    assert state["received"]==buffer["received"]==2
    assert state["lines"]==buffer["hex"].splitlines()==["41 42"]
    assert state["sent"]==buffer["sent"]==2
    assert state["tx"]["hex"]==buffer["tx"]["hex"]=="43 3b"
    assert state["rx_time"]==buffer["rx_time"] and state["tx_time"]==buffer["tx_time"]
    events=terminal.events()
    assert [row["direction"] for row in events]==["rx","tx"]
    assert [row["hex"] for row in events]==["41 42","43 3b"]
    assert [row["time"] for row in events]==[state["rx_time"],state["tx_time"]]
    terminal.buffer.tx.configure(mode="hex",codec="ascii")
    assert terminal.tx.mode=="hex" and terminal.tx.codec=="ascii" and terminal.tx.ending==""
    terminal.buffer.rx.configure("text","utf-8")
    assert terminal.mode=="text" and terminal.state()["lines"]==["AB"]
    assert terminal.state()["tx"]["mode"]=="hex"
    terminal.feed(b"!",timestamp=42)
    assert terminal.state()["rx_time"]==42
    assert terminal.events()[-1]["direction"]=="rx" and terminal.events()[-1]["time"]==42
    port.close()
    terminal.close()


buffer_compatibility()
buffer_formats()
buffer_directions()
legacy_terminal()
legacy_mode_and_tx_priority()
transport()
terminal_formats()
fragmentation()
disconnect()
rollback()
periodic_failure()
shared_state()
print("Independent RX/TX, legacy mode, explicit TX, raw/fragmented sends, timestamps, disconnect and partial-failure limits passed.")
