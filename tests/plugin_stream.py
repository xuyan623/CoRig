"""Send 16 changing channels through a real loopback decoder and native curve plugin."""
import json
import time
from appearance import root, cli, out, capture, kit, events

script = (root / "tests/scenarios/mixed.py").read_text("utf8")
entry=out/"main.py"
entry.write_text(script.replace("app.run()", """
from threading import Event,Thread
import time
from math import sin

stop=Event()
def feed():
    while not stop.wait(.01):
        try:
            if s.process and s.state('port')['state'].get('connected'):
                break
        except (KeyError,ValueError):
            continue
    i=0
    while not stop.is_set():
        try:
            s.call('console.send',text=','.join(str(round(c+.35*sin(.25*i+c),3)) for c in range(16)))
        except RuntimeError:
            if not s.process:
                return
            raise
        if i%25==0:
            count.update(s.state('port')['state']['rx_bytes'])
        i+=1
        time.sleep(.004)

thread=Thread(target=feed)
thread.start()
try:
    app.run()
finally:
    stop.set()
    thread.join()
""").replace("window_seconds=.05","window_seconds=2"),"utf8")
app=cli("run",entry,"--hidden")["app"]
measurements=[]
try:
    cli("call","instruments.port.connect",app=app)
    for n in range(9):
        time.sleep(1)
        info=cli("inspect",app=app)
        assert not info["display_errors"]
        measurements.append(info["render"])
    capture(app,"channels","dark")
    print(measurements[-1])
    assert len(cli("read","instruments.plot","--limit","1",app=app)["channels"])==16
finally:
    cli("stop",app=app)
    (out/"plugin.json").write_text(json.dumps(dict(samples=measurements,events=events),indent=2),"utf8")
