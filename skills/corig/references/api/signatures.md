# UI 签名速查

导入：`from corig import ui`。下列为接口签名，不是调用示例。

## 采集与信号

```text
ui.telemetry(device, fields, **style)
```

## 应用与生命周期

```text
ui.window(name: str = '', *items, title='', width=800, height=560, min_width=320, min_height=200, remember=True, maximized=False, fullscreen=False)
```

## 通信与终端

```text
ui.connection(device, *actions, **style)
ui.receive(model, *, prefix='', toolbar=None, status=None, log_tools=True, **style)
ui.receive_controls(model, *, prefix='')
ui.receive_status(model)
ui.terminal(port, *, name='port', model=None, toolbar=None, center=None, bottom=None, **style)
ui.transmit(model, *, prefix='', placeholder='@tr:enter', **style)
ui.transmit_controls(model, *, prefix='', placeholder='@tr:enter')
```

## 控件与操作

```text
ui.action(label, *, handler=None, on_click=None, enabled=True, confirm='', target=None, name='')
ui.actions(*items, **style)
ui.badge(text, **style)
ui.button(label: str = '', *, name: str = '', icon: str = '', tooltip: str = '', enabled=None, **style)
ui.caption(text, **style)
ui.command(device, method: str, label: str, *, name='', **style)
ui.file(label, *, name, extension='csv', save=False, **style)
ui.heading(text, *, level=2, **style)
ui.hexadecimal(label, *, size=2, value='0', **options)
ui.hold_button(label, *, on_press, on_release, timeout_ms=1500, **options)
ui.icon(name, *, title='', **style)
ui.image(source, *, alt='', **style)
ui.indicator(device, field: str, label: str, *, name='', **style)
ui.level(device, field, label, *, maximum=1, name='', **style)
ui.log(device, field, *, limit=300, name='', columns=None, tools=True, search=True, query=None, paused=None, **style)
ui.menu(*items, icon='ellipsis', tooltip='@tr:more', **style)
ui.notice(*items, **style)
ui.number(label: str, *, name: str = '', min: float = 0, max: float = 100, value: float | None = None, step: float = 1, decimals: int = 2, unit: str = '', **style)
ui.progress(device, field, label, *, maximum=100, name='', **style)
ui.readout(device, field: str, label: str, *, name='', unit='', **style)
ui.segmented(label: str, choices, *, name: str = '', value: str | None = None, **style)
ui.select(label: str, choices, *, name: str = '', value: str | None = None, **style)
ui.slider(label: str, *, name: str = '', min: float = 0, max: float = 100, value: float | None = None, step: float = 1, decimals: int = 2, unit: str = '', **style)
ui.status(field, label='')
ui.statusbar(*items, **style)
ui.switch(label: str, *, name: str = '', value: bool = False, **style)
ui.sync_state(*changes)
ui.text(label: str, *, name: str = '', value: str = '', placeholder: str = '', **style)
ui.text_label(text, **style)
ui.toolbar(*items, secondary=(), **style)
ui.value(label, **options)
```

## 主题与自定义视图

```text
ui.Style(**properties)
ui.canvas(*, width: int, height: int, items, scale='width', **style)
ui.custom(source=None, *, html=None, state=None, actions=None, name='', mode='fill', **style)
ui.template(source, **slots)
```

## 布局与导航

```text
ui.box(*items, **style)
ui.column(*items, heights=(), **style)
ui.columns(label, *fields, unit='')
ui.dialog(title, *items, **style)
ui.divider(*, vertical=False, **style)
ui.drawer(title, *items, overlay=False, **style)
ui.form(*pairs, **style)
ui.frame(*items, **style)
ui.grid(*items, columns: int = 2, min_column_width=None, **style)
ui.group(title: str, *items, **style)
ui.modes(pages, *, current, **style)
ui.overlay(*items, **style)
ui.place(item, *, x=0, y=0, anchor='top-left', z=0, **style)
ui.popover(title, *items, **style)
ui.repeat(items, *, key, render, name='', **style)
ui.row(*items, widths=(), **style)
ui.scroll(*items, height=240, **style)
ui.section(title, *items, appearance='divided', tools=(), **style)
ui.settings(**style)
ui.shell(content, *, toolbar=None, status=None, settings=True, **style)
ui.spacer(size=None, **style)
ui.split(first, second, *, ratio=0.5, vertical=False, **style)
ui.stack(*items, **style)
ui.tabs(pages: dict = None, **style)
ui.workbench(*, workspace=None, main=None, bottom=None, actions=(), statusbar=None, inspector=None, sidebar=None, metrics=(), toolbar=(), status=(), density='standard', sidebar_width=340, **style)
ui.workspace(*, center, left=None, right=None, toolbar=None, bottom=None, breakpoints=(780, 1120), density='standard', navigation='', left_width=234, right_width=286, left_min_width=190, left_max_width=16384, right_min_width=190, right_max_width=16384, left_title='', right_title='', left_tooltip='', right_tooltip='', left_icon='', right_icon='', left_priority=1, right_priority=1, left_open=True, right_open=True, left_enabled=True, right_enabled=True, center_min_width=None, center_min_height=None, name='', **style)
```

## 参数与事务

```text
ui.parameter(label, *, name, read, apply, **options)
ui.parameter_batch(targets, **style)
ui.parameter_table(*fields, read=None, write=None, source=None, model=None, name='parameters', tools=True, search=True, filter=None, search_text=None, **style)
ui.parameters(*fields, apply=None, read=None, categories=None, name='parameters', title='', toolbar=None, status=None, filters=True, **style)
```

## 录制与回放

```text
ui.recording(recorder, *, source=None, wave=None, name='', toolbar=None, workspace=None, status=None, **style)
```

## 验证与调试

```text
ui.task(device, field='progress', label='', *, cancel=None, retry=None, maximum=100, **style)
```

## 波形与分析

```text
ui.analysis(*, workspace, filters=(), **options)
ui.diagnostics(device, fields, *, title='@tr:diagnostics', **style)
ui.events(device, field, *, limit=80, name='', tools=True, search=True, query=None, **style)
ui.experiment(*, workspace, steps, **options)
ui.history_channels(chart, *, name='history', **style)
ui.history_stats(chart, *, name='history_stats', columns=None, formatter=None, **style)
ui.history_toolbar(chart, *, pause=True, fit=False, follow=False, export=False, fft=False, channels=False, name='history', **style)
ui.inspector(*items, **style)
ui.instrument(*, workspace, toolbar=(), status=(), **style)
ui.matrix(group, specs, selection, name, style)
ui.meters(history, *, labels=None, limits=None, trend=True, keys=None, views=None, prefix='', **style)
ui.metrics(*items, **style)
ui.monitor(*, workspace, metrics=(), **options)
ui.plot(*signals, groups=None, selection=None, unit='', name='', sample_rate_hz=0, window=512, toolbar=None, status=None, **style)
ui.scope(wave, *, units=(), group_by='unit', legend='auto', **style)
ui.table(device, field=None, columns=None, *, name='', selection='single', row_key=None, fixed=False, on_selection=None, toolbar=None, status=None, tools=True, search=True, query=None, **style)
ui.timeline(device, *, name='timeline', **style)
ui.waveform_channels(wave, *, name='wave', **style)
ui.waveform_toolbar(wave, *, pause=True, clear=False, zoom=False, channels=False, name='wave', **style)
```
