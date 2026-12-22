"""Small executable examples shared by discovery, CLI help and the SDK contract test."""
EXAMPLES = {
    "action": 'ui.action("Inspect", handler=print)',
    "columns": 'ui.columns("Voltage", "voltage", unit="V")',
    "status": 'ui.status("online", "Online")',
    "matrix": 'ui.matrix(group, ["voltage"], "single", "matrix_view", {})',
    "plot": 'ui.plot(history, selection=history.selection())',
    "sync_state": 'ui.sync_state((limit, 25))',
    "button": 'ui.button("Reset", name="reset")',
    "value": 'ui.value("Temperature", value=lambda: temp, unit="°C", precision=1, tone=lambda: "danger" if temp>60 else "normal")',
    "text": 'ui.text("Name", placeholder="Device")',
    "switch": 'ui.switch("Enable", value=True)',
    "select": 'ui.select("Mode", {"auto":"Auto","step":"Step"})',
    "segmented": 'ui.segmented("Axis", ["X","Y"])',
    "number": 'ui.number("Gain", min=0, max=100, value=5)',
    "slider": 'ui.slider("Speed", min=0, max=3000)',
    "Style": 'ui.button("Reset", **ui.Style(radius=6, border="border"))',
    "readout": 'ui.readout(sensor, "temp", "Temperature", unit="°C", precision=1)',
    "command": 'ui.command(sensor, "reset", "Reset")',
    "instrument": 'ui.instrument(workspace=reading, toolbar=[reset])',
    "toolbar": 'ui.toolbar(reset, secondary=[limit])',
    "menu": 'ui.menu(reset)',
    "timeline": 'ui.timeline(replay)',
    "indicator": 'ui.indicator(sensor, "online", "Online")',
    "group": 'ui.group("Power", reading)',
    "row": 'ui.row(reading, reset)',
    "column": 'ui.column(reading, reset)',
    "grid": 'ui.grid(reading, limit, columns=2)',
    "tabs": 'ui.tabs({"Monitor":reading, "Setup":limit})',
    "split": 'ui.split(reading, limit, ratio=0.7)',
    "scroll": 'ui.scroll(reading, limit, height=240)',
    "stack": 'ui.stack(reading, reset)',
    "canvas": 'ui.canvas(width=400,height=200,items=[ui.place(reading,x=20,y=20)],scale="fit")',
    "place": 'ui.place(reading, x=10, y=10)',
    "window": 'ui.window("details", reading, title="Details")',
    "meters": 'ui.meters(history, limits={"speed":(0,18)})',
    "parameter_batch": 'ui.parameter_batch({"A":app.parameters(limit,read=lambda keys:dict(bank),write=apply_values)})',
    "metrics": 'ui.metrics(reading, ui.value("Current", value=1.2, unit="A"))',
    "statusbar": 'ui.statusbar(reading)',
    "drawer": 'ui.drawer("Settings", limit)',
    "connection": 'ui.connection(ui.text("Port"), ui.button("Connect"))',
    "actions": 'ui.actions(reset)',
    "workbench": 'ui.workbench(workspace=reading, sidebar=[limit])',
    "monitor": 'ui.monitor(workspace=reading, metrics=[ui.value("Count",value=3)])',
    "experiment": 'ui.experiment(workspace=reading, steps=[limit])',
    "analysis": 'ui.analysis(workspace=reading, filters=[limit])',
    "table": 'ui.table(sensor, "rows", {"temp":"Temperature"})',
    "telemetry": 'ui.telemetry(sensor, {"temp":("Temperature","°C")})',
    "recording": 'ui.recording(recorder)',
    "diagnostics": 'ui.diagnostics(sensor, {"temp":"Temperature"})',
    "log": 'ui.log(sensor, "messages", limit=100)',
    "events": 'ui.events(sensor, "messages")',
    "task": 'ui.task(sensor, "progress", "Sampling")',
    "progress": 'ui.progress(sensor, "progress", "Sampling")',
    "level": 'ui.level(sensor, "temp", "Temperature", maximum=100)',
    "file": 'ui.file("Export", name="output", save=True)',
    "parameters": 'ui.parameters(limit, title="Limits")',
    "scope": 'ui.scope(wave, units=["V"])',
    "hold_button": 'ui.hold_button("Hold",on_press=lambda:limit.set_state(1),on_release=lambda:limit.set_state(0))',
    "workspace": 'ui.workspace(center=reading, left=limit, toolbar=ui.toolbar(reset))',
    "modes": 'ui.modes({"idle":reading}, current=lambda:"idle")',
    "parameter_table": 'ui.parameter_table(limit, read=lambda keys:dict(bank), write=apply_values)',
    "parameter": 'ui.parameter("Gain", name="gain", read=lambda:bank["gain"], apply=lambda v:apply_values({"gain":v})["gain"])',
    "section": 'ui.section("Output", reading, appearance="outlined")',
    "box": 'ui.box(reading, padding=8)',
    "frame": 'ui.frame(reading, border="border")',
    "overlay": 'ui.overlay(reading, ui.badge("Live"))',
    "dialog": 'ui.dialog("Settings", limit)',
    "popover": 'ui.popover("Settings", limit)',
    "divider": 'ui.divider(vertical=True)',
    "spacer": 'ui.spacer(12)',
    "text_label": 'ui.text_label("Voltage")',
    "heading": 'ui.heading("Overview", level=2)',
    "caption": 'ui.caption("Offline")',
    "badge": 'ui.badge("Ready")',
    "icon": 'ui.icon("play", title="Start")',
    "image": 'ui.image(image_path, alt="Channel")',
    "template": 'ui.template(\'<main><corig-slot name="meter"></corig-slot></main>\', meter=reading)',
    "custom": 'ui.custom(html=\'<corig-value data-corig-id="temp" source="temp"></corig-value>\', state=sensor.state, name="meter")',
    "repeat": 'ui.repeat(lambda:["A","B"], key=str, render=lambda k:ui.text(k,name="edit"), name="rows")',
    "hexadecimal": 'ui.hexadecimal("ID", name="address", size=2)',
    "shell": 'ui.shell(reading, toolbar=ui.toolbar(reset))',
    "form": 'ui.form((ui.text_label("Gain"), limit))',
    "inspector": 'ui.inspector(limit, reset)',
    "notice": 'ui.notice(ui.value("Status",value="Offline"), reset)',
}

EXAMPLES.update(terminal="ui.terminal(port)",receive="ui.receive(terminal_model)",transmit="ui.transmit(terminal_model)")
SETUP = {
    "port": "from corig.resources.serial import Serial\nport=Serial()",
    "terminal_model": "from corig.resources.serial import Serial\nfrom corig.traffic import Terminal\nterminal_model=Terminal(Serial())",
    "limit": 'limit = ui.number("Gain", name="gain")',
    "reading": 'reading = ui.value("Voltage", value=24.5, unit="V")',
    "temp": "temp = 62.5",
    "reset": 'reset = ui.button("Reset")',
    "group": 'group = app.group("cells", items=["A","B"])\ngroup.signal("voltage", unit="V")',
    "history": 'history = app.series({"speed":"rpm"})\nhistory.append(0,speed=12)\nhistory.append(1,speed=20)',
    "sensor": '''from corig import action
class Sensor:
    temp = 42.5
    @action
    def reset(self):
        self.temp = 0
    def state(self):
        return dict(temp=self.temp, online=True, rows=[{"temp":self.temp}], messages=["Online"], progress=40)
sensor = Sensor()
app.add("sensor", sensor)''',
    "apply_values": '''bank = {"gain":10}
def apply_values(values):
    bank.update(values)
    return dict(bank)''',
    "wave": 'from corig.resources.waveform import Waveform\nfrom corig.streams import SampleStream\nwave = Waveform(SampleStream(1))',
    "recorder": 'from corig.resources.recorder import Recorder\nfrom corig.streams import SampleStream\nrecorder = Recorder(SampleStream(1))',
    "image_path": 'from pathlib import Path\nimport corig\nimage_path = next((Path(corig.__file__).resolve().parents[2]/"branding").rglob("*.ico"))',
    "replay": """from corig import action
class Replay:
    cursor = 0
    speed = 1
    @action
    def seek(self, cursor:int):
        self.cursor = max(0,min(100,cursor))
    @action
    def set_speed(self, speed:float):
        value = float(speed)
        if value not in (.25,.5,1,2,4,8):
            raise ValueError("Unsupported speed")
        self.speed = value
    def state(self):
        return dict(file="offline.csv",cursor=self.cursor,total=100,playing=False,speed=self.speed,error="")
replay = Replay()""",
}


ALIASES={
    "Simulation":"模拟 仿真 演示 故障 时钟 毫秒", "meters":"读数 趋势 仪表 阈值 单位 通道",
    "parameter_batch":"参数 批量 设备", "Terminal":"serial 串口 终端 收发 定时发送 配置 编码 换行 configure rx tx ending rx.configure tx.configure",
    "terminal":"serial 串口助手 收发 终端 配置 接收 发送 rx tx configure rx.configure tx.configure 数据位 校验 停止位 流控", "receive":"terminal 接收 显示 编码 换行 搜索 暂停 rx.configure",
    "transmit":"terminal 发送 周期 换行 编码 tx.configure", "connection":"serial 串口连接 端口 波特率 数据位 校验 停止位 流控",
    "TerminalBuffer":"serial 串口 字节缓存 解码 收发 rx tx 配置 configure ending rx.configure tx.configure", "serial":"串口 通信 波特率 数据位 校验 停止位 流控 8n1",
    "Serial":"串口 通信 波特率 数据位 校验 停止位 流控 8n1 uart com",
    "Loopback":"serial 串口 回环 模拟 延迟 注入 离线",
    "FrameLog":"CAN 总线 帧 周期", "alarms":"报警 告警 历史", "series":"曲线 记录 时间序列",
    "plot":"曲线 波形 绘图", "readout":"仪表 读数 字段 单位 只读", "value":"仪表 读数 数值 控件",
    "row":"行 横向 布局 宽度 排列", "column":"列 纵向 布局 高度 排列",
    "metrics":"指标 读数 仪表 容器 响应式", "instrument":"仪表 桌面 工作区 工具栏 状态栏 容器",
    "workspace":"布局 自适应 工作区 侧栏 宽度 断点 密度", "table":"数据表 表格",
    "parameter_table":"参数 批量 回读", "custom":"自定义 面板 HTML", "timeline":"回放 时间轴",
    "recording":"记录 录制", "exercise":"验证 测试", "service":"设备 模拟",
    "channels":"模拟 仿真 通道 波形 信号", "sine":"模拟 正弦 波形 周期 频率",
    "triangle":"模拟 三角 波形 周期", "Channels":"模拟 仿真 通道 波形",
    "waveform":"波形 曲线 采样 流 显示", "curves":"曲线 实时 波形 采样 流 原生",
    "recorder":"记录 CSV 采样 队列", "float_decoder":"浮点 解码 采样 流 字节",
    "simulation":"模拟 仿真 波形 正弦 三角 通道",
}


# Complete multi-object examples are requested explicitly. Ordinary signatures
# and public actions are derived from the owning SDK types.
RECIPES={
    "runtime.every":"""from corig import App, ui
app=App("Clock")
ticks=ui.value("Ticks", name="ticks", value=0)
app.show(ticks)
count=0
def tick():
    global count
    count+=1
    app.post(ticks.update,count)
timer=app.every(0.1,tick,simulated=True)
timer.start()
app.exercise("tick",("advance",300),("state","ticks.value",3))
app.run()
""",
    "runtime.series":"""from corig import App, ui

class Meter:
    def snapshot(self):
        return {"voltage": 24, "current": 2}

app = App("Meter")
meter = app.service("meter", Meter())
history = app.series({"V": "V"})
for i in range(256):
    history.append(i / 100, V=i % 20)
app.show(ui.readout(meter, "voltage", "Voltage", name="volts", variant="compact"),
         ui.readout(meter, "current", "Current", name="amps", variant="inline"),
         ui.plot(history, name="trend", tail=10, height=300))
app.run()
""",
    "resource.curves":"""from corig import App, ui
from corig.resources.serial import Serial
from corig.resources.float_decoder import FloatDecoder
from corig.resources.curves import Curves

app = App("Scope")
port = Serial(baudrate=921600)
decoder = FloatDecoder(port.rx, count=6)
wave = Curves(decoder.values)
app.add("port", port)
app.add("decoder", decoder)
app.add("wave", wave)
app.show(ui.instrument(toolbar=[port.view()], workspace=wave.view(),
                       status=[ui.readout(wave, "received", "Samples")]))
app.run()
""",
    "resource.waveform":"""from corig import App, ui
import json
from corig.resources.waveform import Waveform
from corig.streams import Samples, SampleStream
from time import perf_counter_ns

app = App("Waveform")
stream = SampleStream(2)
wave = Waveform(stream, window=64, names=["Voltage", "Current"], unit="V")
summary = wave.configure(names={"Voltage": "Bus"}, colors={"Voltage": "#ff8a80", "Current": None}, visible=["Voltage"])
assert summary["names"]["Voltage"] == "Bus" and summary["colors"]["Voltage"] == "#ff8a80"
assert summary["visible"] == ["Voltage"]
meta = json.loads(wave.channel_meta())
assert meta["names"] == ["Bus", "Current"] and meta["colors"] == {"Voltage": "#ff8a80"}
assert meta["cleared"] == ["Current"]
state = wave.state()
assert state["colors"] == {"Voltage": "#ff8a80"} and state["channel_revisions"] == {"names": 1, "colors": 1, "visible": 1}
stream.publish(Samples(1, perf_counter_ns(), ((1.0, 0.5), (2.0, 0.7))))
app.add("wave", wave)
app.show(wave.view(name="scope"))
app.exercise("snapshot", ("state", "wave.received", 2), ("state", "wave.window", 64))
app.run()
""",
    "runtime.transaction":"""from corig import App, ui

class Device:
    def __init__(self):
        self.value = 0
        self.done = 0
        self.acked = 0
        self.error = ""
    def state(self):
        return dict(value=self.value, done=self.done, acked=self.acked, error=self.error)

app = App("Transaction")
device = Device()
app.add("device", device)
pending = []
def send(token, payload):
    pending.append((token, payload))
def done(token, value):
    device.value = value
    device.done += 1
def failed(token, reason):
    device.error = reason
def ack(token):
    device.acked += 1
tx = app.transaction(send, target=lambda: 1, timeout=30, on_done=done, on_error=failed, on_ack=ack)
def poll():
    if not pending:
        return
    token, payload = pending.pop(0)
    if payload == "ok":
        tx.acknowledge(token)
        tx.resolve(token, 42)
    else:
        tx.reject(token, "Denied")
job = app.every(0.05, poll, simulated=True)
job.start()
read = ui.button("Read", name="read")
read.on_click(lambda: tx.request("ok"))
deny = ui.button("Deny", name="deny")
deny.on_click(lambda: tx.request("deny"))
app.show(ui.row(read, deny))
app.exercise("success", ("click", "read"), ("advance", 100), ("state", "device.value", 42),
             ("state", "device.done", 1), ("state", "device.acked", 1))
app.exercise("rejected", ("click", "deny"), ("advance", 100), ("state", "device.value", 0),
             ("state", "device.error", "Denied"))
app.run()
""",
    "runtime.series.Series":"""from corig import App, ui
from corig.series import Series

app = App("Series")
history = Series({"speed": "rpm"})
for i in range(10):
    history.append(i / 10, speed=i % 4)
history.segment("saved")
region = history.selection(["speed"], start=0.2, end=0.5)
assert region.stats()["speed"]["count"] == 4
assert len(history.samples("speed", segment="saved")) == 10
other = Series({"x": ""})
other.append(0, x=1)
other.append(1, x=2)
other.rotate("past")
assert not other.samples("x") and len(other.samples("x", segment="past")) == 2
app.add("model", history)
app.show(history.view(name="chart", selection=region, height=180))
app.exercise("segment", ("state", "model.segments.0", "saved"), ("state", "model.selected", None))
app.run()
""",
    "runtime.ParameterGrid":"""from corig import App, ui

bank = {"gain": 10}
def read(keys):
    return {key: bank[key] for key in keys}
def write(values):
    bank.update(values)
    return {key: bank[key] for key in values}

app = App("Parameters")
grid = app.parameters(ui.number("Gain", name="gain", min=0, max=100), read=read, write=write)
grid.read_rows()
apply = ui.button("Apply", name="apply")
apply.on_click(lambda: grid.write())
app.show(ui.column(ui.parameter_table(model=grid, name="grid"), apply))
app.exercise("apply", ("state", "grid.rows.0.current", 10), ("set", "grid.gain", "35"),
             ("state", "grid.rows.0.dirty", True), ("click", "apply"),
             ("state", "grid.rows.0.current", 35), ("state", "grid.rows.0.dirty", False),
             ("state", "grid.rows.0.value", 35))
app.run()
""",
    "runtime.Parameters":"""from corig import App, ui

bank = {"gain": 10}
def read():
    return dict(bank)
def write(values):
    bank.update(values)
    return dict(bank)

app = App("Parameters")
model = ui.Parameters(ui.number("Gain", name="gain", min=0, max=100, value=10), apply=write, read=read)
model.refresh()
commit = ui.button("Apply", name="commit")
commit.on_click(model.apply)
app.show(ui.column(ui.parameters(model, title="Limits"), commit))
app.exercise("confirm", ("state", "parameters.phase", "confirmed"), ("set", "gain", "20"),
             ("state", "parameters.phase", "modified"), ("click", "commit"),
             ("state", "parameters.phase", "confirmed"), ("state", "parameters.confirmed.gain", 20))
app.run()
""",
    "runtime.parameter_grid":"""from corig import App, ui

bank = {"v": 5}
app = App("ParameterGrid")
grid = app.parameters(ui.number("V", name="v", min=0, max=100))
pending = []
def send(token, operation, payload):
    pending.append((token, operation, payload))
bridge = grid.connect(app, send, timeout=30)
grid.bind("A")
def poll():
    if not pending:
        return
    token, operation, payload = pending.pop(0)
    if operation == "write":
        bank.update(payload)
    reply = {key: bank[key] for key in payload}
    bridge.acknowledge(token)
    bridge.resolve(token, reply)
job = app.every(0.05, poll, simulated=True)
job.start()
grid.read_rows()
apply = ui.button("Write", name="apply")
apply.on_click(grid.write)
app.show(ui.column(ui.parameter_table(model=grid, name="grid"), apply))
app.exercise("async", ("advance", 100), ("state", "grid.rows.0.current", 5),
             ("set", "grid.v", "20"), ("state", "grid.rows.0.dirty", True),
             ("click", "apply"), ("state", "grid.pending", True), ("advance", 100),
             ("state", "grid.rows.0.current", 20), ("state", "grid.rows.0.value", 20),
             ("state", "grid.rows.0.dirty", False))
app.run()
""",
    "runtime.ParameterBatch":"""from corig import App, ui

banks = {"A": {"v": 1}, "B": {"v": 2}}
app = App("ParameterBatch")
def callbacks(name):
    def read(keys):
        return {key: banks[name][key] for key in keys}
    def write(values):
        banks[name].update(values)
        return {key: banks[name][key] for key in values}
    return read, write
grids = {}
for name in banks:
    read, write = callbacks(name)
    grids[name] = app.parameters(ui.number("Gain", name="v", min=0, max=100), read=read, write=write)
batch = ui.ParameterBatch(grids)
for grid in grids.values():
    grid.read_rows()
app.add("batch", batch)
preview = ui.button("Preview", name="preview")
preview.on_click(lambda: batch.preview(["A"]))
commit = ui.button("Commit", name="commit")
commit.on_click(batch.commit)
app.show(ui.column(ui.parameter_batch(batch), ui.row(preview, commit)))
app.exercise("batch", ("state", "parameters_0.rows.0.current", 1), ("set", "parameters_0.v", "20"),
             ("click", "preview"), ("state", "batch.rows.0.status", "preview"),
             ("state", "batch.rows.0.values.v", 20), ("click", "commit"),
             ("state", "batch.rows.0.status", "confirmed"),
             ("state", "parameters_0.rows.0.current", 20))
app.run()
""",
    "runtime.RecordingReplay":"""from corig import App, ui
from corig.replay import RecordingReplay

app = App("Replay")
folder = app.path("data", key="replay-example")
folder.mkdir(parents=True, exist_ok=True)
path = folder / "samples.csv"
path.write_text('''frame,received_ns,ch1
1,0,1.5
2,1000000,2.5
3,2000000,3.5
''', encoding="utf8")
replay = RecordingReplay(str(path))
app.add("replay", replay)
step = ui.button("Step", name="step")
step.on_click(replay.step)
forward = ui.button("Forward", name="forward")
forward.on_click(lambda: replay.seek(2))
app.show(ui.column(ui.timeline(replay), ui.row(step, forward)))
app.exercise("step", ("state", "replay.cursor", 0), ("click", "step"), ("state", "replay.cursor", 1),
             ("click", "forward"), ("state", "replay.cursor", 2), ("state", "replay.total", 3))
app.run()
""",
    "runtime.History":"""from corig import App, ui
from corig.replay import History

app = App("History")
folder = app.path("recordings", key="history-example")
history = History(folder)
name = f"trace-{len(history.recordings())}.csv"
for i in range(4):
    history.append(name, i, {"V": i}, units={"V": "V"})
assert name in history.recordings()
selection = history.load(name, start=1, end=2)
assert len(selection.rows()) == 2
# Atomic replacement when needed: selection.export(str(folder / name), replace=True)
history.seek(1)
assert history.state()["index"] == 1 and history.state()["count"] == 2
app.add("history", history)
app.show(ui.value("Rows", value=lambda: history.state()["count"], name="rows"))
app.exercise("loaded", ("state", "history.count", 2), ("state", "history.index", 1),
             ("state", "history.current.value", 2.0))
app.run()
""",
    "runtime.sine":"""from corig.simulation import sine

wave = sine(amplitude=2, period=1.0)
assert wave(250) == 2.0 and wave(0) == 0.0
""",
    "runtime.triangle":"""from corig.simulation import triangle

wave = triangle(0, 10, period=2.0)
assert wave(0) == 0.0 and wave(500) == 5.0 and wave(1000) == 10.0
""",
    "runtime.channels":"""from corig import App, ui
from corig.simulation import channels, sine, triangle

app = App("Simulation")
source = channels(wave=sine(amplitude=2, period=1.0), ramp=triangle(0, 10, period=2.0))
app.add("sim", source)
app.show(ui.value("Wave", value=lambda: source.wave, unit="V", name="wave"))
app.exercise("advance", ("advance", 250), ("state", "sim.wave", 2.0), ("state", "sim.ramp", 2.5))
app.run()
""",
}
RECIPES["runtime.Channels"]=RECIPES["runtime.channels"]


def guide(name):
    """Supply only the dependencies referenced by the expression."""
    import ast
    if name=="file":
        return """from corig import App, ui
app=App('File')
item=ui.file('Export',name='output',save=True,value='out.csv')
item.on_change(lambda value:None)
item.set_value('renamed.csv')
assert item.value=='renamed.csv'"""
    if name=="custom":
        return """from corig import App, ui
app=App('Panel')
data={'n':0}
def increment():
    data['n']+=1
item=ui.custom(name='panel',state=lambda:dict(data),actions={'increment':increment},html='''<button data-corig-id="plus" onclick="corig.call('increment',{})">+</button><output data-corig-id="count"></output>
<script>corig.defer();addEventListener('corig',e=>{
 document.querySelector('output').value=e.detail.state.n
 corig.ready()
})</script>''')
app.exercise('increment',('click','panel.plus'),('state','panel.data.n',1))"""
    if name=="button":
        return """from corig import App, ui
app=App('Click')
item=ui.button('Reset',name='reset')
count=[]
item.on_click(lambda:count.append(1))
app.exercise('press',('click','reset'),('state','reset.value',1))"""
    if name=="terminal":
        return """from corig import App,ui
from corig.resources.serial import Serial
from corig.traffic import Terminal, Loopback
app=App('Terminal')
port=Serial(simulation=Loopback() if app.mode!="live" else None)
model=Terminal(port)
model.rx.configure(mode="text",codec="utf-8")
model.tx.configure(mode="text",codec="utf-8",ending="\\r\\n")
assert model.state()["tx_ending"]=="\\r\\n"
item=ui.terminal(port,model=model)
if app.mode=='preview':
    port.rx.publish(b'OK')
    assert model.state()['lines']==['OK']"""
    if name not in EXAMPLES:
        raise ValueError("No example declared for ui."+name)
    expression = EXAMPLES[name]
    names = {node.id for node in ast.walk(ast.parse(expression)) if isinstance(node, ast.Name)}
    return "\n".join(['from corig import App, ui', 'app = App("Example")',
                      *(source for key,source in SETUP.items() if key in names), "item = "+expression])


# Non-inferable UI semantics supplement the live declarations.

def runnable(name):
    """Return a standalone app only for mountable examples."""
    source=guide(name)
    if name in {"status","columns","action","sync_state","window","place"}:
        return source
    return source+"\napp.show(item)\napp.run()\n"
