"""Layout regression with a shared, live three-phase source."""
from phases import app, tr, ui, wave, generate, frequency, amplitude, sequence, reset, rms, period

generate(None)
app.show(ui.column(
    ui.group(tr("calculated"), rms, period),
    ui.split(ui.group(tr("source"), frequency, amplitude, sequence, reset),
             ui.group(tr("voltage"), wave.view(height=282, line_width=2.3)),
             ratio=.37, height=374),
))
app.run()
