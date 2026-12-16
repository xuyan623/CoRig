"""Layout regression with a shared, live three-phase source."""
from phases import app, tr, ui, wave, generate, frequency, amplitude, sequence, reset, rms, period

generate(None)
app.show(ui.canvas(width=940, height=490, items=[
    ui.place(ui.group(tr("voltage"), wave.view("compact", height=260, show_grid=True)),
             width=940, height=338),
    ui.place(wave.view("statistics"), x="97%", y=12, anchor="top-right", z=2, width=340),
    ui.place(ui.group("", rms.view(color="trace1"), period.view(color="trace3")),
             x=0, y=357, width=470, height=128),
    ui.place(ui.group("", frequency), x="100%", y=357, anchor="top-right", width=450, height=128),
]), ui.window("tuning", ui.group(tr("source"), amplitude, sequence, frequency, reset),
              title=tr("tuning"), width=490, height=540))
app.run()
