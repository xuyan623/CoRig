"""Layout regression with a shared, live three-phase source."""
from phases import app, tr, ui, wave, generate, frequency, amplitude, sequence, reset, rms, period

generate(None)
app.show(frequency, amplitude, sequence, wave.view(), rms, period, reset)
app.run()
