"""Verify the windowless plugin dashboard, independently of standalone QML tests."""
from PIL import ImageChops
from appearance import cli, capture, out, events, run
import json


def exercise():
    with run("mixed") as (app,_):
        for i in range(8):
            cli("batch",f"sample.set_value value={i},{i%3},{i%4}","send.click",app=app)
        assert not cli("status","instruments.windows",app=app)["instruments.windows"]
        base=capture(app,"time","dark",traces=True)
        cli("call","instruments.plot.view.fft","enabled=true",app=app)
        spectrum=capture(app,"frequency","dark")
        assert ImageChops.difference(base,spectrum).getbbox()
        assert cli("call","instruments.plot.view.read",app=app)["result"]["fft"]
        cli("call","instruments.plot.view.fft","enabled=false",app=app)
        cli("call","instruments.plot.pause_display","value=true",app=app)
        cli("batch","sample.set_value value=100,-10,50","send.click",app=app)
        assert cli("call","instruments.plot.view.read",app=app)["result"]["paused"]
        cli("call","instruments.plot.pause_display","value=false",app=app)
        cli("call","instruments.plot.export_csv","path="+str(out/"export.csv"),app=app)
        assert (out/"export.csv").stat().st_size>40
        assert cli("read","instruments.plot","--limit","9",app=app)["next"]==9
        assert not cli("inspect",app=app)["display_errors"]
    with run("panels") as (app,_):
        cli("call","instruments.port.connect",app=app)
        cli("call","instruments.console.send","text=Ready",app=app)
        for mode in ("dark","light"):
            cli("theme","set",mode,app=app)
            before=capture(app,"pose-"+mode,mode)
            cli("call","instruments.attitude.view.camera","azimuth=115","elevation=65",app=app)
            after=capture(app,"rotated-"+mode,mode)
            w,h=after.size
            assert ImageChops.difference(before,after).crop((w//8,h//3,w//2,h*2//3)).getbbox()
            cli("call","instruments.attitude.view.reset_camera",app=app)
        assert not cli("inspect",app=app)["display_errors"]
    assert cli("inspect","curves","--view","plot")["renderer"]=="web"


try:
    exercise()
    print("Web panels passed")
finally:
    (out/"panels.json").write_text(json.dumps(events,indent=2),"utf8")
