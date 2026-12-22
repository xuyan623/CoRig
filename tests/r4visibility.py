"""Round 4 visibility: hidden key controls have evidence; long lists, pages and drawers stay quiet."""
from pathlib import Path
import json
import os
import subprocess
import sys

from evidence import workspace

out=workspace()
kit=Path(sys.argv[1]).resolve(strict=True)
exe=kit if kit.is_file() else kit/"corig.exe"
env=dict(os.environ,LOCALAPPDATA=str(out/"profile"),USERPROFILE=str(out/"user"))


def cli(*args,failed=False):
    result=subprocess.run([exe,*args],cwd=out,env=env,capture_output=True,timeout=120)
    assert bool(result.returncode)==failed,(args,result.returncode,
        result.stderr.decode(errors="replace")[-1200:],result.stdout[:500])
    return json.loads(result.stdout)


bad=out/"bad"
bad.mkdir()
(bad/"main.py").write_text('''from corig import App,ui

class Alarms:
    def state(self):
        return {"messages":["High temperature","Door open"],"error":""}

app=App("Visibility")
alarms=Alarms()
app.add("alarms",alarms)
readout=ui.value("Hidden reading",name="hidden_readout",value="12.5",unit="bar")
alarm=ui.events(alarms,"messages",name="hidden_alarm")
stop=ui.button("Emergency stop",name="hidden_stop",priority="primary")
empty_hidden=ui.readout(alarms,"error","Empty hidden",name="empty_hidden")
covered_readout=ui.value("Covered reading",name="covered_readout",value="3.3",unit="bar",height=46)
covered_alarm=ui.events(alarms,"messages",name="covered_alarm",height=46)
covered_action=ui.button("Retry",name="covered_action",height=46)
partial=ui.value("Partial reading",name="partial_readout",value="7.7",unit="bar")
squeezed=ui.value("Squeezed reading",name="squeezed_readout",value="42",unit="bar",
                  value_style={"font_size":"0px","line_height":"0px"})
def sheet():
    return ui.box(ui.text_label("Overlay"),height=46,background="surface")
app.show(ui.column(
    ui.stack(covered_readout,sheet()),
    ui.stack(covered_alarm,sheet()),
    ui.stack(covered_action,sheet()),
    ui.box(partial,height=20,overflow="hidden"),
    ui.scroll(ui.scroll(readout,alarm,stop,empty_hidden,height=4),ui.text_label("Outer note"),ui.spacer(24),height=20),
    ui.drawer("Maintenance",ui.value("Drawer reading",name="drawer_bad",value="9"),
              ui.button("Reset",name="drawer_bad_action")),
    squeezed,
    gap=3))
app.run()
''',"utf8")

review=cli("ui","review",bad,"--size","480x200","--quick","--output",out/"bad-review")
assert not review["ok"],review
records=json.loads((out/"bad-review/report.json").read_text("utf8"))
assert len(records)==1 and records[0]["requested_size"]=="480x200"
issues=records[0]["issues"]
by_id={}
for entry in issues:
    by_id.setdefault(entry["id"],[]).append(entry)
expected={"hidden_readout","hidden_alarm","hidden_stop","empty_hidden","covered_readout",
          "covered_alarm","covered_action","partial_readout","squeezed_readout"}
assert expected<=by_id.keys(),issues
assert "drawer_bad" not in by_id and "drawer_bad_action" not in by_id,issues

hidden_readout=by_id["hidden_readout"][0]
assert hidden_readout["code"]=="key_offscreen" and hidden_readout["role"]=="readout",hidden_readout
assert hidden_readout["reason"]=="scroll" and hidden_readout["nested_scroll"],hidden_readout
assert hidden_readout["scroll_depth"]>=2 and any(clip.startswith("scroll:") for clip in hidden_readout["clips"]),hidden_readout
assert hidden_readout["visible_rect"][2]==0 or hidden_readout["visible_rect"][3]==0,hidden_readout
assert len(hidden_readout["at"])==4,hidden_readout

partial=by_id["partial_readout"][0]
assert partial["code"]=="clipped" and partial["role"]=="readout" and partial["reason"]=="clipped",partial
assert 0<partial["visible_rect"][3]<partial["at"][3],partial

empty_hidden=by_id["empty_hidden"][0]
assert empty_hidden["code"]=="key_offscreen" and empty_hidden["role"]=="readout",empty_hidden
assert empty_hidden["reason"]=="scroll" and empty_hidden["visible_rect"][3]==0,empty_hidden

squeezed=by_id["squeezed_readout"][0]
assert squeezed["code"]=="clipped" and squeezed["role"]=="readout",squeezed
assert squeezed["reason"]=="zero_size" and squeezed["visible_rect"][2:]==[0,0],squeezed

hidden_alarm=by_id["hidden_alarm"][0]
assert hidden_alarm["role"]=="alarm" and hidden_alarm["reason"]=="scroll",hidden_alarm
hidden_stop=by_id["hidden_stop"]
assert {"action_offscreen","primary_unreachable"}<={entry["code"] for entry in hidden_stop},hidden_stop
assert all(entry["reason"]=="scroll" and entry["nested_scroll"] for entry in hidden_stop),hidden_stop

for identifier,role in (("covered_readout","readout"),("covered_alarm","alarm"),("covered_action","action")):
    entry=by_id[identifier][0]
    assert entry["code"]=="obscured" and entry["reason"]=="obscured",entry
    assert entry["role"]==role and entry["covered_by"] and entry["blocked_points"]>=3,entry

clean=out/"clean"
clean.mkdir()
(clean/"main.py").write_text('''from corig import App,ui

class Alarms:
    def state(self):
        return {"messages":["Ready"],"error":""}

app=App("Clean")
alarms=Alarms()
app.add("alarms",alarms)
fields=[ui.number(f"Row {i}",name=f"row_{i}",value=i) for i in range(40)]
bank=ui.parameter_table(*fields,read=lambda keys:{key:0 for key in keys},
                        write=lambda changes:changes,name="bank")
app.show(ui.tabs({
    "Main": ui.column(
        ui.readout(alarms,"error","Rx error",name="rx_error"),
        ui.button("Good action",name="good_action"),
        ui.events(alarms,"messages",name="good_alarm",height=30),
        ui.drawer("More",ui.value("Drawer reading",name="drawer_readout",value="9"),
                  ui.button("Drawer action",name="drawer_action"),navigation="more"),
        bank),
    "Hidden": ui.column(
        ui.row(ui.value("Good reading",name="good_readout",value="4.2",unit="bar"),
               ui.button("Page action",name="page_action")),
        ui.events(alarms,"messages",name="page_alarm",height=30)),
},gap=6))
app.run()
''',"utf8")

clean_review=cli("ui","review",clean,"--size","480x200","--output",out/"clean-review")
assert clean_review["ok"] and clean_review["pages"]==2,clean_review
clean_records=json.loads((out/"clean-review/report.json").read_text("utf8"))
assert all(not record["issues"] for record in clean_records),clean_records
assert any("Hidden" in record["tab_labels"] for record in clean_records),clean_records

instance=cli("run",clean,"--hidden")["app"]
try:
    check=cli("ui","check","--app",instance,"--size","480x200")
    assert check["ok"] and not check["issues"],check
    tree=cli("ui","tree","--app",instance,"--size","480x200")
    controls={control["id"]:control for control in tree["controls"]}
    for identifier in ("rx_error","good_action","good_alarm"):
        assert controls[identifier]["visible"],controls[identifier]
    assert controls["rx_error"]["value"]=="",controls["rx_error"]
    style=controls["rx_error"]["computed_style"]
    assert set(style)=={"color","backgroundColor","fontSize","fontWeight","borderColor"},style
    assert all(isinstance(value,str) and value for value in style.values()),style
    assert style["fontSize"].endswith("px")
    assert controls["good_action"]["computed_style"]["fontSize"].endswith("px")
    hidden=cli("ui","tree","--app",instance,"--size","480x200","--include-hidden")
    hidden_controls={control["id"]:control for control in hidden["controls"]}
    assert hidden_controls["good_readout"]["visible"] is False,hidden_controls["good_readout"]
    assert "computed_style" not in hidden_controls["good_readout"],hidden_controls["good_readout"]
    assert hidden_controls["drawer_readout"]["visible"] is False,hidden_controls["drawer_readout"]
finally:
    cli("stop","--app",instance)

print("Round 4 visibility evidence, long list, hidden page and drawer checks passed")
