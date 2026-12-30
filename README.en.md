# CoRig

**Build Windows HMI and data acquisition tools with Python and AI.** · [简体中文](README.md)

[DSH sidebar](#work-in-dsh-or-on-the-desktop) · [Download for Windows x64](https://github.com/xuyan623/CoRig/releases) · [Offline demo](#try-it-without-hardware) · [Python example](#write-a-control-panel) · [Benchmarks](docs/EVALUATION.md) · [License](LICENSE)

CoRig combines serial communication, live plots, parameter editing and recording in one desktop toolkit. Write the application in Python or ask a coding agent to build and inspect it through the same `corig.exe` that launches the GUI.

> **DeepSeek Harness (DSH) support in Beta 12**
>
> With the companion plugin, operate your HMI in the chat sidebar or move the same running instance back to the desktop without restarting acquisition. An agent can also add a project to the session list. Each click opens a new instance. [Install the DSH plugin](#install-the-dsh-plugin) · [How it works](#work-in-dsh-or-on-the-desktop)

**CoRig 1.0.0 Beta 12 · Windows x64 prerelease** · [Setup](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.12/CoRig-1.0.0-beta.12-win-x64-Setup.exe) · [Portable ZIP](https://github.com/xuyan623/CoRig/releases/download/v1.0.0-beta.12/CoRig-1.0.0-beta.12-win-x64.zip) · [Release notes and checksums](https://github.com/xuyan623/CoRig/releases/tag/v1.0.0-beta.12)

## Install the DSH plugin

On Windows x64, enter [`dsh-corig`](https://www.npmjs.com/package/dsh-corig) under **Plugins → Add plugin**, or run this in the target DSH profile:

```powershell
dsh plugin add dsh-corig
```

Plugin 0.1.1 supports DSH `^0.4.0-rc.1`. Restart DSH if prompted, then select **CoRig** in the upper left. The plugin reuses a compatible local installation or asks before downloading CoRig. No API key is needed.

Moving from the Beta 12 tarball? Save your work and stop running instances. Remove only the plugin, keep CoRig installed, and reinstall by package name to enable update checks. The plugin and CoRig update independently.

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

Use `corig find visualization` to browse a feature area and `corig describe ui.scope --knowledge` to check how pausing the display affects acquisition. The [API index](skills/corig-app/references/api/index.md) and CLI use the same contracts for controls, runtime APIs, resources and commands.

The CLI can check a project and capture its internal UI without opening a visible window. Hidden execution can still run device code. Use offline inputs for testing. When an unlocked source project declares shared modules outside its directory via `[python].paths`, `corig verify --copy` also needs `--workspace-root DIR` containing the project and those declared paths; simple standalone projects (or locked bundles carrying `_corig_python`) can use `--copy` without it.

```powershell
corig check .\main.py
corig ui review .\main.py --quick --output .\review
```

Check `verdict`, `complete`, `failures`, `unverified_reasons` and `not_covered`. A partial run can still return `ok`. Use `--details` for measured sizes and individual issues. To test a workflow, replay offline actions on a copy and check the resulting application state. A passing layout check does not prove that a device accepted a command.

## Work in DSH or on the desktop

Open a project in the sidebar, or hand the running instance back to the desktop without restarting it. The session list stores project references, not copies. Each click opens a new instance. Reopen after editing code; collapsing the sidebar does not stop acquisition.

Removing the plugin affects only the current profile by default. Removing the shared CoRig installation requires a separate confirmation and affects other profiles. Run `corig uninstall --check` to review installed versions and active users of the runtime without deleting files.

## What was measured

In one offline comparison across four tasks, both skill sets delivered four CoRig projects that passed the core behavior checks. Summed client time was 37.1% lower with the new skills. Each task ran once per group, and one task used compound queries. This is not a general speed guarantee. See [task results and limitations](docs/EVALUATION.md#ai-创建效率). The older runtime benchmarks are not Beta 12 measurements.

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

## Open locally or share a project

| Recipient | What to send or run |
|---|---|
| You, on the development PC | Double-click the project EXE. It needs the original local CoRig installation. Add one to an existing project with `corig enhance Lab --launcher`. |
| Another developer | Run `corig export Lab` and send the editable directory. The recipient needs a compatible CoRig toolkit. |
| An operator | Run `corig share Lab`, then extract the entire ZIP into a writable folder. Windows x64 and WebView2 are required, but Python and CoRig are included. |

Here `Lab` is the project directory. By default, data follows the project or the portable application. Before moving an older project, check `corig storage status --project Lab`. To copy its old data without deleting the original, use `corig storage migrate --project Lab`. Review source, assets and configuration for secrets before sharing. Hardware may require additional drivers.

## Extend CoRig

Start with the [CSV replay manifest](extensions/csv_replay/resource.toml), [implementation](extensions/csv_replay/__init__.py) and [example](extensions/csv_replay/examples/main.py). CoRig discovers resource packages and categories from manifests.

Further documentation in Chinese covers [usage](docs/USAGE.md), [resources](docs/design/RESOURCES.md), [architecture](docs/DESIGN.md), [building and testing](docs/development/BUILD.md) and [performance measurements](docs/EVALUATION.md).
