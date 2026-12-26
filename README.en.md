# CoRig

**Build Windows HMI and data acquisition tools with Python and AI.** · [简体中文](README.md)

[Download for Windows x64](https://github.com/xuyan623/CoRig/releases) · [Offline demo](#try-it-without-hardware) · [Python example](#write-a-control-panel) · [Benchmarks](docs/EVALUATION.md) · [License](LICENSE)

CoRig combines serial communication, live plots, parameter editing and recording in one desktop toolkit. Write the application in Python or ask a coding agent to build and inspect it through the same `corig.exe` that launches the GUI.

> Get signed Windows x64 releases and SHA-256 checksums from [GitHub Releases](https://github.com/xuyan623/CoRig/releases). Local test builds use a temporary key and are intended for isolated testing.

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

The CLI can check a project and capture its internal UI without opening a visible window. Hidden execution can still run device code. Use offline inputs for testing. When an unlocked source project declares shared modules outside its directory via `[python].paths`, `corig verify --copy` also needs `--workspace-root DIR` containing the project and those declared paths; simple standalone projects (or locked bundles carrying `_corig_python`) can use `--copy` without it.

```powershell
corig check .\main.py
corig ui review .\main.py --quick --output .\review
```

Read `verdict`, `coverage`/`complete`, `errors`, `state_trusted`, `execution_ok`, `unverified_reasons` and `not_covered` before accepting a run: `ok` only means no hard error, a `partial` result is not complete coverage, and navigation or restore errors can mark state untrusted. Follow-up probes only fill gaps in the same scope; a page missing from one profile is reported as `not_present_in_profile`, not as a failure. Scope now includes the business-page path (root/tab/mode/declared-view ancestry); hidden structural gaps are filled only within the same scope, never across business pages. Verify and UI review report `failed = len(failures) = failed_pages + errors_count + failed_stages`, full `failures` entries (page/error/stage), `issue_count`/`issue_types`, `failed_reports`, and `affected_pages`/`affected_controls` deduplicated by stable page/control identity; `examples` stays a 3-item preview. Ordinary non-primary business buttons clipped only by a scroll container are probed with bounded read-only scrolling and restored: reachable buttons expose `reachable`/`reachability`/`reachable_rect`/`reachable_via`/`probe` and no longer report `action_offscreen`. Disabled actions retain their business locks. Clipping, obstruction and failed restoration remain failures. Inconclusive probes are reported as unverified.

Without an explicit `ui.window(...)` or a restored position, visible startup measures the first frame and sets the initial window once from content; explicit sizes, maximized/full-screen, saved placement and manual resizing win. Narrow toolbars and filter bars fold low-priority actions into a localized More menu while keeping original control IDs and bindings; parameter tables reflow into a two-line compact layout below 460px; tiny windows use one vertical scroll container with a sticky status bar. Initial-window measurements currently cover a single 150%-scaled desktop; multi-monitor and other DPI settings remain untested.

Verification now reports objective `measurements {version:1, items}` from real plot, data and editing areas instead of usability grades, standalone advice or derived `business_complete`. This is a breaking receipt change: read `measurements`, `issues`/`warnings` and `unverified` reasons instead of `usability`/`grade`/`suggestion`/`advice`/`coverage_layers.business_complete`; preferred-size shortfalls stay measurements only, width collapse or occlusion is still a failure, and height-only shortfall in a nonempty table is a warning. Intact evidence from another review context is historical and not reusable or exportable. Shortcut icons now live under persistent `data/icons/<sha256>.ico`; legacy cache icon links require recreating the shortcut, and `shortcut --check` reports them as errors. Known remaining Beta 11 failures: the monitor UI regression scenarios `monitor_tiny` and `monitor_dashboard` still fail the same pre-existing first assertions as before; they are not passing tests in this release. Beta 11 also shares one safe eviction path for managed verification caches (retaining the newest eight per project) and fixes offline `ui check`, `--pages` capture/check, paired probe/formal error deduplication and missing `--evidence latest` receipts. Verification also exposes per-control `business_state`, and `panel_diagnostics` with request phases and elapsed time. Hidden, unmounted, reloaded or closed panels cancel immediately; only a genuinely silent panel times out at the 1500 ms budget, and late replies are discarded. `verify` and Lab metrics use explicit `report_mode`, `starter` and `complete` proof rules, so compact `--issues` receipts with no passing rows are not mistaken for empty verification. `ui tree` / `ui check` expose stable `composites[]` automation targets for serial, terminal, parameter grids, plots, files, workspaces and overflow menus; UI verbs run real DOM events and confirm against the re-read model while device-effect actions stay marked `ui_only: false`. `corig describe` accepts several names in one call; `--brief --guide` returns the shortest fragment, standalone `--guide` keeps full recipes, and CLI failures return structured `code`/`object`/`allowed`/`missing`/`correction` fields. `verify --steps` accepts UTF-8 with or without BOM and distinguishes sender-side encoding damage. Secondary windows separate `requested_visible` from actual `visible`, `active_hidden` and `closed`, while instance records distinguish the launcher, native host and Python worker (`role`, `launcher`). Lab task scratch lives in `.lab/tmp` (`CORIG_LAB_TEMP`) with bounded task-local cleanup; this is a permission policy, not an OS sandbox. See [usage](docs/USAGE.md) for the full contracts and limits.

### Performance

As historical data, on 2026-12-24 the Beta 10 F4 candidate `faa5404b…` completed a same-load alternating paired comparison against the old da36 baseline (407.8 s; system CPU busy about 34.6%–86.9%). No paired slowdown reached 15%: warm-start paired delta was -10.5 ms (-0.44%), big-inspect output stayed bounded, sequential internal capture was -17.1 ms (-11.8%), the 60 s long-run kept host+worker stable with no leftover processes, and the only >=15% flag was a faster release (-82.1%). Long-run coverage is 60 s; real devices, visible-window interaction and multi-monitor DPI remain untested, and these deterministic numbers do not measure external AI development efficiency. See the [evaluation report](docs/EVALUATION.md#beta-10-f4-同负载配对性能f4-测量候选-faa5404b) for samples, paired deltas and limits. Beta 11 did not repeat the benchmark; these are not a Beta 11 performance claim.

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
