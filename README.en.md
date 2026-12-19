# CoRig

**Build Windows HMI and data acquisition tools with Python and AI.** · [简体中文](README.md)

[Download for Windows x64](https://github.com/xuyan623/CoRig/releases) · [Offline demo](#try-it-without-hardware) · [Python example](#write-a-control-panel) · [Benchmarks](docs/EVALUATION.md) · [License](LICENSE)

CoRig combines serial communication, live plots, parameter editing and recording in one desktop toolkit. Write the application in Python or ask a coding agent to build and inspect it through the same `corig.exe` that launches the GUI.

> Show six channels from my microcontroller. Keep recording while I pause the display, then export the selected interval to CSV. Start with offline data.

![SignalDesk replay with six live traces and per-channel values](docs/images/signal-dark.png)

[SignalDesk](examples/signal_desk/main.py) ships with an editable decoder, a sample recording and an interactive plot. The screenshot shows the offline replay with the serial port disconnected.

## Try it without hardware

1. Choose the Windows x64 installer or extract the full portable ZIP from [Releases](https://github.com/xuyan623/CoRig/releases). You need the Microsoft Edge WebView2 Runtime. Python is included.
2. Start `corig.exe`, open **SignalDesk** and select replay. Hide a channel, zoom in and save a time range.
3. Copy the example to your workspace before adapting the decoder to your own protocol. Only run trusted projects and extensions.

## Build with a coding agent

Install the [CoRig skills](skills/corig-app/SKILL.md) from the launcher. Start a new session in an agent with local skills and shell access. Give it a protocol or sample data and describe what should happen when you operate the controls.

> Use corig-tool to build a serial monitor for six little-endian float32 values per frame at 921600 baud. Let me select channels and pause the display without interrupting recording. Use the sample recording, stay offline and give me a double-click launcher.

| Choose a skill | Delivery |
|---|---|
| `corig-quick` | A small local debugging tool |
| `corig-tool` | An editable project with a launcher |
| `corig-portable` | A standalone application for another PC |
| `corig-product` | Project-specific branding, verification and release materials |

The CLI can check a project and capture its internal UI without opening a visible window. Hidden execution can still run device code. Use offline inputs for testing.

```powershell
corig check .\main.py
corig ui review .\main.py --quick --output .\review
```

## Write a control panel

Save this as `main.py` and open it in the launcher. At 1,800 rpm the readout should show 30.00 Hz.

```python
from corig import App, ui

app = App("Speed converter")
speed = ui.slider("Speed", name="speed", min=0, max=3000, value=1200, unit="rpm")
rate = ui.value("Frequency", name="rate", unit="Hz")

@speed.on_change
def refresh(_):
    rate.update(f"{speed.value / 60:.2f}")

refresh(None)
app.show(speed, rate)
app.run()
```

## Tune and monitor devices

![Motor tuning panel with a pending edit and live readback](docs/images/motor.png)

The [motor tuning test](tests/responsive.py) keeps the draft separate from the device value when the workspace narrows. The [seven-axis monitoring test](tests/monitoring.py) links row selection to the plotted signals. Both use offline inputs.

For local use, create a shortcut. To share source, use `bundle --editable`. For a standalone app, use `build --portable --zip` and extract the complete archive on the target PC. The recipient needs no separate Python, AI or CoRig installation. Review source and configuration for secrets before sharing. Device drivers may still be required.

## Extend CoRig

Start with the [CSV replay manifest](extensions/csv_replay/resource.toml), [implementation](extensions/csv_replay/__init__.py) and [example](extensions/csv_replay/examples/main.py). CoRig discovers resource packages and categories from manifests.

Further documentation in Chinese covers [usage](docs/USAGE.md), [resources](docs/design/RESOURCES.md), [architecture](docs/DESIGN.md), [building and testing](docs/development/BUILD.md) and [performance measurements](docs/EVALUATION.md).
