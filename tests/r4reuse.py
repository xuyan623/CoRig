"""Round 4 reuse checks: multi-unit panes, log/event CSV and repeated unsubscribe."""
import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from evidence import workspace

kit = Path(sys.argv[1]).resolve(strict=True)
exe = kit if kit.is_file() else kit / "corig.exe"
kit_dir = kit.parent if kit.is_file() else kit
out = workspace()
(out / "user").mkdir(exist_ok=True)
(out / "profile").mkdir(exist_ok=True)
env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
env.update(CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name,
           USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"))
os.environ.update(CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name)
sdk = kit_dir / "sdk"
if not sdk.is_dir():
    sdk = Path(__file__).resolve().parents[1] / "sdk"
sys.path.insert(0, str(sdk))
from corig.resources.float_decoder import FloatDecoder
from corig.signals import Signal
from corig.streams import Stream


def cli(*args):
    """Run the candidate executable and return its JSON receipt."""
    process = subprocess.run([str(exe), *map(str, args)], cwd=out, env=env,
                             capture_output=True, timeout=120)
    assert process.returncode == 0, (args, process.returncode,
                                     process.stderr.decode("utf8", "replace")[-1200:],
                                     process.stdout.decode("utf8", "replace")[:800])
    return json.loads(process.stdout)


def check_stream_unsubscribe():
    """Repeated unsubscribe is a no-op and never cancels another registration."""
    source = Stream()
    received = []
    first = source.subscribe(received.append)
    second = source.subscribe(received.append)
    first()
    first()
    source.publish("a")
    assert received == ["a"], received
    second()
    second()
    source.publish("b")
    assert received == ["a"], received

    # Real consumers close idempotently while unrelated subscribers keep receiving.
    bytes_source = Stream()
    decoder = FloatDecoder(bytes_source, 1)
    unrelated = []
    cancel = bytes_source.subscribe(unrelated.append)
    decoder.close()
    decoder.close()
    bytes_source.publish(b"\x00\x00\x80?")
    assert unrelated == [b"\x00\x00\x80?"], unrelated
    assert decoder.state()["frames"] == 0, decoder.state()
    cancel()
    cancel()

    signal = Signal("Reading")
    values = []
    def record(batch): values.append(batch.rows[0][0])
    stop = signal.subscribe(record)
    signal.push(3.5)
    assert values == [3.5], values
    signal.close()
    again = signal.subscribe(record)
    stop()
    stop()
    signal.push(4.5)
    assert values == [3.5, 4.5], values
    again()
    again()
    signal.push(5.5)
    assert values == [3.5, 4.5], values
    assert signal.state()["count"] == 3


def write_harness():
    """Create a hidden WebView page that uses the candidate Web libraries verbatim."""
    project = out / "reuse"
    project.mkdir()
    (project / "main.py").write_text('''import json
from pathlib import Path
from corig import App, action


class Probe:
    def __init__(self):
        self.result = None
        self.received = 0

    @action
    def report(self, value: str):
        self.result = json.loads(value)
        self.received += 1

    def state(self):
        return {"result": self.result, "received": self.received}


probe = Probe()
app = App("Reuse")
app.show("Reuse")
app.page = Path(__file__).with_name("controls.html")
app.add("probe", probe)
app.run()
''', "utf8")
    (project / "controls.html").write_text(r'''<!doctype html>
<html lang="en">
<meta charset="utf-8">
<title>Reuse harness</title>
<style>
html,body{margin:0;padding:0;background:#101820;color:#d8e0e8;font:14px sans-serif}
#reuse-root{width:1100px;padding:8px}
.waveform{display:flex;flex-direction:column;width:1000px;height:300px;margin:8px 0}
.waveform .plot-body{display:flex;flex:1;min-height:0;min-width:0}
.waveform canvas{flex:1;min-width:0;width:100%;height:100%}
.waveform .channels{flex:none;width:178px;overflow:auto}
.channel{display:flex;align-items:center;gap:4px}
.data{width:900px;margin:8px 0}
.data-list{max-height:180px;overflow:auto}
</style>
<main id="reuse-root"></main>
<script>
(function(){
  const sent=[];
  window.bridge={postMessage(message){sent.push(String(message));}};
  const host=window.chrome.webview;
  let started=false;
  host.addEventListener('message',event=>{
    const data=typeof event.data==='string'?event.data:'';
    if(data.startsWith('palette '))return;
    // The host strips the "frame " prefix before posting the packet to the page.
    if(!data.startsWith('@patch:')&&!data.includes('|'))return;
    host.postMessage('painted');
    if(!started){started=true;setTimeout(run,0);}
  });
  function takeCsv(){
    for(let i=sent.length-1;i>=0;i--){
      const message=sent[i];
      if(!message.startsWith('action _export?'))continue;
      const params=new URLSearchParams(message.slice('action _export?'.length));
      if(params.get('extension')!=='csv')continue;
      sent.splice(i,1);
      return params.get('data');
    }
    throw Error('No CSV export action was sent');
  }
  function readChannels(el){
    return Array.from(el.querySelectorAll('.channels .channel button')).map(b=>b.textContent);
  }
  function testTables(){
    const result={};
    const root=document.getElementById('reuse-root');
    const logHost=document.createElement('div');root.append(logHost);
    const [logBox,logUpdate]=dataView(logHost,{kind:'log',name:'activity'},new URLSearchParams(''));
    logUpdate(JSON.stringify([
      'plain line',
      'quote " and comma, here',
      'multi\nline',
      '{"json":"inside"}'
    ]),'');
    const logButtons=logBox.querySelectorAll('.filters button');
    if(logButtons.length<2)throw Error('Expected copy and export buttons for log');
    logButtons[logButtons.length-1].click();
    result.log=takeCsv();

    const eventsHost=document.createElement('div');root.append(eventsHost);
    const [eventsBox,eventsUpdate]=dataView(eventsHost,{kind:'events',name:'events'},new URLSearchParams(''));
    eventsUpdate(JSON.stringify([
      {level:'warn',message:'hot "now"'},
      'plain event',
      {code:7}
    ]),'');
    const eventsButtons=eventsBox.querySelectorAll('.filters button');
    if(eventsButtons.length!==2)throw Error('Expected copy and export buttons for events');
    eventsButtons[eventsButtons.length-1].click();
    result.events=takeCsv();

    const tableHost=document.createElement('div');root.append(tableHost);
    const [tableBox,tableUpdate]=dataView(tableHost,
      {kind:'table',name:'rows',fixed:'False',row_key:'id',selection:'single'},
      new URLSearchParams('keys=a&keys=b&headers=A&headers=B'));
    tableUpdate(JSON.stringify([
      {id:'r1',a:'x',b:1},
      {id:'r2',a:'q"z',b:2},
      {id:'r3',a:null,b:2.5}
    ]),'');
    const tableButtons=tableBox.querySelectorAll('.filters button');
    if(tableButtons.length!==2)throw Error('Expected copy and export buttons for table');
    tableButtons[tableButtons.length-1].click();
    result.table=takeCsv();
    return result;
  }
  function testCurves(){
    const result={};
    const root=document.getElementById('reuse-root');
    const streams=new Map();
    window.rigStream=(index,render)=>{streams.set(index,render);};
    const names=['RowA Voltage','RowA Current','RowB Voltage','RowB Current'];
    const calls=[];
    const call=(name,args)=>{calls.push([name,args]);};
    const lanes=document.createElement('div');
    lanes.className='lanes';
    root.append(lanes);
    function mount(spec,index){
      const el=document.createElement('div');el.className='waveform';
      const bar=document.createElement('div');bar.className='bar';
      el.append(bar);lanes.append(el);
      const update=window.rigPlot(el,bar,spec,call,index);
      return {el,update};
    }
    function pane(series,unit,name){
      return {kind:'waveform',view:'plot',name,names:names.slice(),rate:'0',unit,series,
        stride:2,roles:['feedback','feedback'],palette:[],legend:'right',show_legend:'True',
        show_grid:'True',line_width:2,colors:[]};
    }
    function frame(first,rows){
      const buffer=new ArrayBuffer(8+rows.length*names.length*4);
      new DataView(buffer).setFloat64(0,first,true);
      const values=new Float32Array(buffer,8);
      rows.forEach((row,r)=>row.forEach((v,c)=>values[r*names.length+c]=v));
      return buffer;
    }
    function update(pane,selected,index){
      pane.update(new URLSearchParams('selected='+encodeURIComponent(selected)+'&paused=False&window=512'));
      const render=streams.get(index);
      if(typeof render!=='function')throw Error('Missing rigStream sink '+index);
      render(frame(1,[[1,2,3,4],[5,6,7,8]]));
      return readChannels(pane.el);
    }
    const voltage=mount(pane([0,2],'V','voltage_pane'),10);
    const current=mount(pane([1,3],'A','current_pane'),11);
    const single=mount(pane([],'','single_pane'),12);
    result.initial={voltage:readChannels(voltage.el),current:readChannels(current.el)};
    result.selectedRow0={voltage:update(voltage,'0',10),current:update(current,'0',11)};
    result.selectedRows01={voltage:update(voltage,'0,1',10),current:update(current,'0,1',11)};
    result.selectedEmpty={voltage:update(voltage,'',10),current:update(current,'',11)};
    result.singleRow1=update(single,'1',12);
    result.singleRows01=update(single,'0,1',12);
    result.singleEmpty=update(single,'',12);
    return result;
  }
  function run(){
    const result={};
    try{result.tables=testTables();}catch(error){result.tables={error:String(error&&error.stack||error)};}
    try{result.curves=testCurves();}catch(error){result.curves={error:String(error&&error.stack||error)};}
    host.postMessage('action probe.report?value='+encodeURIComponent(JSON.stringify(result)));
  }
  host.postMessage('ready');
})();
</script>
</html>
''', "utf8")
    return project


def check_web_components():
    """Drive the candidate tables.js and bundled curves plot in a real hidden WebView."""
    for relative in ("web/tables.js", "web/instruments.js", "web/theme.js"):
        assert (kit_dir / relative).is_file(), relative
    project = write_harness()
    instance = cli("run", project / "main.py", "--hidden")["app"]
    try:
        deadline = time.monotonic() + 30
        received = 0
        while time.monotonic() < deadline:
            received = cli("status", "probe.received", "--app", instance)["probe.received"]
            if received:
                break
            time.sleep(0.1)
        assert received, cli("status", "--full", "--app", instance)
        result = cli("status", "probe.result", "--app", instance)["probe.result"]
    finally:
        cli("stop", "--app", instance)

    tables = result["tables"]
    assert "error" not in tables, tables["error"]
    log_rows = ["plain line", 'quote " and comma, here', "multi\nline", '{"json":"inside"}']
    parsed_log = list(csv.reader(io.StringIO(tables["log"], newline="")))
    assert parsed_log == [[row] for row in log_rows], parsed_log
    event_rows = [{"level": "warn", "message": 'hot "now"'}, "plain event", {"code": 7}]
    expected_events = [
        json.dumps(row, separators=(",", ":"), ensure_ascii=False)
        if isinstance(row, dict) else row for row in event_rows
    ]
    parsed_events = list(csv.reader(io.StringIO(tables["events"], newline="")))
    assert parsed_events == [[row] for row in expected_events], parsed_events
    parsed_table = list(csv.reader(io.StringIO(tables["table"], newline="")))
    assert parsed_table == [["a", "b"], ["x", "1"], ['q"z', "2"], ["", "2.5"]], parsed_table

    curves = result["curves"]
    assert "error" not in curves, curves["error"]
    all_names = ["RowA Voltage", "RowA Current", "RowB Voltage", "RowB Current"]
    assert curves["initial"] == {
        "voltage": ["RowA Voltage", "RowB Voltage"],
        "current": ["RowA Current", "RowB Current"],
    }, curves["initial"]
    assert curves["selectedRow0"] == {
        "voltage": ["RowA Voltage"],
        "current": ["RowA Current"],
    }, curves["selectedRow0"]
    assert curves["selectedRows01"] == curves["initial"], curves["selectedRows01"]
    assert curves["selectedEmpty"] == curves["initial"], curves["selectedEmpty"]
    assert curves["singleRow1"] == ["RowB Voltage", "RowB Current"], curves["singleRow1"]
    assert curves["singleRows01"] == all_names, curves["singleRows01"]
    assert curves["singleEmpty"] == all_names, curves["singleEmpty"]


check_stream_unsubscribe()
check_web_components()
print("Reuse checks passed: pane series selection, log/event CSV and idempotent unsubscribe")
