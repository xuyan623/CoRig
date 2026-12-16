"""A control panel with no hardware connection. Both displayed values are calculated."""
from corig import App, tr, ui

app = App(tr("motor"))
speed = ui.slider(tr("speed"), name="speed", min=0, max=3000, value=1200, decimals=0, unit="rpm")
enable = ui.switch(tr("arm"), name="enable")
mode = ui.select(tr("direction"), {"Forward":tr("forward"), "Reverse":tr("reverse")}, name="direction")
ramp = ui.number(tr("ramp"), name="ramp_time", min=0, max=20, value=2, step=0.1, decimals=1, unit="s")
note = ui.text(tr("run_label"), name="run_label", value="Bench 01")
target = ui.value(tr("signed_speed"), name="signed_speed", unit="rpm")
turns = ui.value(tr("turns"), name="revolutions_per_second", unit="Hz")
reset = ui.button(tr("defaults"), name="reset", icon="rotate-ccw")


@speed.on_change
@mode.on_change
@enable.on_change
def calculate(_):
    signed = speed.value * (1 if mode.value == "Forward" else -1) if enable.value else 0
    target.update(f"{signed:.0f}")
    turns.update(f"{signed/60:.2f}")


@reset.on_click
def defaults():
    enable.set_value(False)
    speed.set_value(1200)
    ramp.set_value(2)
    mode.set_value("Forward")
    note.set_value("Bench 01")


calculate(None)
app.show(ui.group(tr("command"), target, turns),
         ui.group(tr("motion"), enable, speed, mode),
         ui.group(tr("setup"), note, ramp, ui.menu(reset)))
app.run()
