"""Beta 10 B3/B4 verification: objective content measurements and panel request lifecycle.

Runs two independent kinds of real checks:
- B3/B4 on isolated hidden WebView2 applications from a candidate kit copy: content
  objective measurements (plot area, table/log data area, editable input area,
  workspace center, composite panel actions), business_state passthrough, and a
  genuinely stalled custom panel timing out with structured phase diagnostics.
- B4 lifecycle harness in headless Chrome: loads the candidate web/panels.js and
  drives real MessageChannels/iframes/timers through normal & concurrent calls,
  pre-load queueing, fold/hidden cancellation, unmount/remount with latest state,
  target replacement, true timeouts in processing/dispatched/awaiting_frame,
  late replies and window close. No Lab project name or source is embedded here.

Usage: python -B tests/beta10_b12_verify.py [kit-directory] [--label NAME] [--motor-fixture PATH]
Evidence is written under build/verification/beta10-b12-r0/verify-runtime/test-runs/<label>/.
"""


from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "build/verification/beta10-b12-r0/verify-runtime"


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", nargs="?", default=str(ROLE / "kit"),
                        help="Isolated candidate toolkit directory (never dist/CoRig)")
    parser.add_argument("--label", default=time.strftime("run-%Y%m%d-%H%M%S"))
    parser.add_argument("--only", default="", help="Comma-separated: lifecycle,b3,timeout,fixture")
    parser.add_argument("--motor-fixture", default="",
                        help="Optional reconstructed failing-version fixture directory for B4 regression")
    parser.add_argument("--keep-work", action="store_true")
    return parser.parse_args()


def which_chrome():
    for candidate in (os.environ.get("CORIG_TEST_CHROME"),
                      r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                      r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                      r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def which_node():
    found = os.environ.get("NODE") or shutil.which("node")
    if found and Path(found).is_file():
        return found
    for candidate in (r"D:\Software\DevTools\Nodejs\node.exe", r"C:\Program Files\nodejs\node.exe"):
        if Path(candidate).is_file():
            return candidate
    return None


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def cli(exe, env, args, cwd, timeout=120):
    proc = subprocess.run([str(exe), *map(str, args)], cwd=str(cwd), env=env,
                          capture_output=True, timeout=timeout)
    out = proc.stdout.decode("utf8", "replace")
    err = proc.stderr.decode("utf8", "replace")
    data = None
    if out.strip():
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            # Some commands print a short diagnostic object followed by evidence lines; keep raw text.
            data = None
    return {"rc": proc.returncode, "data": data, "stdout": out, "stderr": err}


def make_env(state):
    state = Path(state)
    env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
    env.update(CORIG_SCOPE="verify-runtime", CORIG_DATA=str(state / "data"),
               USERPROFILE=str(state / "user"), LOCALAPPDATA=str(state / "local"),
               PYTHONDONTWRITEBYTECODE="1")
    for name in ("data", "user", "local"):
        (state / name).mkdir(parents=True, exist_ok=True)
    return env


def write_case(work, name, main_py, toml=None):
    folder = Path(work) / "cases" / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "main.py").write_text(main_py, encoding="utf8")
    (folder / "corig.toml").write_text(toml or '[app]\nname = "' + name + '"\n\n[appearance]\nlanguage = "zh-CN"\ntheme = "dark"\ntheme_switch = false\n', encoding="utf8")
    return folder


HARNESS_HEAD = r"""
<!doctype html><meta charset="utf-8"><body><div id="stage"></div>
<script>
function add(parent,tag,cls,text){const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;parent.append(el);return el}
function send(){}
function gesture(){}
// Track palettechange registrations so repeated mount/unmount can prove paired add/remove.
window.__listeners={};
const __origAdd=window.addEventListener.bind(window),__origRemove=window.removeEventListener.bind(window);
window.addEventListener=function(type,fn,opt){if(type==='palettechange'){(__listeners[type]||(__listeners[type]=new Set())).add(fn)}return __origAdd(type,fn,opt)};
window.removeEventListener=function(type,fn,opt){if(type==='palettechange'&&__listeners[type])__listeners[type].delete(fn);return __origRemove(type,fn,opt)};
window.__paletteListeners=()=>__listeners.palettechange?__listeners.palettechange.size:0;
</script>
<script>
"""

HARNESS_TAIL = r"""
</script>
<script>
(async()=>{
const results={};
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const assert=(ok,msg)=>{if(!ok)throw Error(msg)};
const until=async(cond,ms,label)=>{const start=performance.now();while(performance.now()-start<ms){if(await cond())return true;await sleep(15)}throw Error('timed out waiting for '+label)};
const withTimeout=(promise,ms,label)=>Promise.race([promise,new Promise((_,rej)=>setTimeout(()=>rej(Error('harness wait timeout: '+label)),ms))]);
const rejection=async(promise,label,ms=6000)=>{let settled=false;try{await withTimeout(promise,ms,label);settled=true}catch(error){if(/harness wait timeout/.test(String(error&&error.message)))throw error;return error}if(settled)throw Error('expected rejection: '+label)};
const CLOSE='<'+'/script>';
const htmlBasic=id=>'<div data-corig-id="'+id+'">'+id+'</div>';
const HOLD='<script>(function(){window.__held=[];window.addEventListener("corig",function once(){window.removeEventListener("corig",once);window.requestAnimationFrame=function(cb){window.__held.push(cb);return window.__held.length};window.addEventListener("message",function(e){if(e.data==="release"){var guard=0,cb;while((cb=window.__held.shift())&&guard++<120)cb(performance.now());}});});})()'+CLOSE;
const htmlHold=id=>htmlBasic(id)+HOLD;
const htmlValue=id=>'<corig-value data-corig-id="'+id+'" source="text">?</corig-value>';
const htmlValueHold=id=>htmlValue(id)+HOLD;
const htmlBusyLoad=(id,ms)=>htmlBasic(id)+'<script>var __end=performance.now()+'+ms+';while(performance.now()<__end){}'+CLOSE;
const htmlBusyState=(id,ms)=>htmlBasic(id)+'<script>window.addEventListener("corig",function once(){window.removeEventListener("corig",once);var __end=performance.now()+'+ms+';while(performance.now()<__end){}});'+CLOSE;
const stage=document.getElementById('stage');
const state=()=>JSON.stringify({data:{text:'first',x:1},invalid:{}});
const make=(name,html,parent)=>{const holder=document.createElement('div');(parent||stage).append(holder);const [root,update]=customPanel(holder,{name,mode:'fill',html});return {holder,root,update}};
const release=root=>root.querySelector('iframe').contentWindow.postMessage('release','*');
const scenarios=[
['normal_and_concurrent',async()=>{
  const A=make('live',htmlBasic('go')),B=make('held',htmlHold('go'));
  await withTimeout(Promise.all([A.update(state()),B.update(state())]),4000,'initial updates');
  assert(A.root.panelReady===true&&B.root.panelReady===true,'panels should report ready');
  const a1=A.root.panelCall({action:'snapshot'});
  const b1=B.root.panelCall({action:'paint'});
  const b2=B.root.panelCall({action:'snapshot'});
  const sa=await withTimeout(a1,2000,'live snapshot');
  const sb=await withTimeout(b2,2000,'held snapshot');
  assert(sa.controls&&sa.controls.length===1&&sb.controls&&sb.controls.length===1,'snapshot replies should include controls');
  const pendingB=B.root.panelDiagnostics().pending;
  assert(pendingB.length===1&&pendingB[0].action==='paint'&&pendingB[0].phase==='processing'&&pendingB[0].acknowledged===true,'held paint should be acknowledged and still pending: '+JSON.stringify(pendingB));
  release(B.root);
  const painted=await withTimeout(b1,3000,'held paint after release');
  assert(painted.viewport&&painted.viewport.length===2,'paint reply should include viewport');
  const diagA=A.root.panelDiagnostics();
  assert(diagA.requests.length===1&&diagA.requests[0].outcome==='resolved'&&diagA.requests[0].acknowledged===true,'live request diag: '+JSON.stringify(diagA.requests));
  const diagB=B.root.panelDiagnostics();
  const paintReq=diagB.requests.find(r=>r.action==='paint');
  assert(paintReq.outcome==='resolved'&&paintReq.phase==='replied'&&paintReq.acked_at>=paintReq.issued_at,'paint diag: '+JSON.stringify(paintReq));
  return {live:diagA.requests.map(r=>[r.action,r.phase,r.outcome]),held:diagB.requests.map(r=>[r.action,r.phase,r.outcome]),events:diagA.events.map(e=>e.event)};
}],
['queued_before_load',async()=>{
  const C=make('queued',htmlBasic('go'));
  const c1=C.root.panelCall({action:'snapshot'});
  const first=C.root.panelDiagnostics().pending[0];
  assert(first&&first.phase==='awaiting_frame','request issued before frame init should await the frame: '+JSON.stringify(first));
  C.update(state());
  const reply=await withTimeout(c1,3000,'queued snapshot');
  assert(reply.ready===false&&reply.controls.length===1,'queued snapshot should be answered as soon as the frame initialises');
  await withTimeout(C.update(state()),3000,'second update');
  await until(()=>C.root.panelReady===true,1500,'ready after state');
  const req=C.root.panelDiagnostics().requests[0];
  assert(req.outcome==='resolved'&&req.phase==='replied'&&req.acknowledged===true,'queued request diag: '+JSON.stringify(req));
  return {issued_phase:first.phase,settled:req.outcome,elapsed_ms:req.elapsed_ms};
}],
['hidden_cancels_and_recovers',async()=>{
  const D=make('folded',htmlHold('go'));
  await withTimeout(D.update(state()),4000,'fold initial update');
  const t0=performance.now();
  const d1=D.root.panelCall({action:'paint'});
  await until(()=>{const p=D.root.panelDiagnostics().pending[0];return p&&p.acknowledged===true},1000,'paint acknowledged');
  D.holder.hidden=true;
  const err=await rejection(d1,'paint rejected on hide');
  assert(err.code==='panel_hidden','expected panel_hidden, got '+err.code+' '+err.message);
  assert(/Panel hidden: "folded"/.test(err.message),'message should name panel: '+err.message);
  assert(performance.now()-t0<900,'hide should cancel before the 1500ms budget, took '+(performance.now()-t0));
  assert(err.request&&err.request.id===1&&err.request.action==='paint','error.request diag: '+JSON.stringify(err.request));
  let diag=D.root.panelDiagnostics();
  assert(diag.pending.length===0,'pending should be empty after hide');
  assert(diag.requests[0].outcome==='hidden','request outcome should be hidden: '+diag.requests[0].outcome);
  const hiddenEvent=diag.events.filter(e=>e.event==='hidden').pop();
  assert(hiddenEvent&&/hidden|display:none|visibility/.test(hiddenEvent.cause||''),'hidden event cause: '+JSON.stringify(hiddenEvent));
  const t1=performance.now();
  const immediate=await rejection(D.root.panelCall({action:'snapshot'}),'hidden immediate rejection',1000);
  const immediateMs=Math.round(performance.now()-t1);
  assert(immediate.code==='panel_hidden'&&immediateMs<200,'hidden call must reject immediately without waiting: '+immediateMs);
  await sleep(1650);
  diag=D.root.panelDiagnostics();
  assert(diag.events.every(e=>e.event!=='timeout')&&diag.requests[0].outcome==='hidden','cleared timer must not fire later: '+JSON.stringify(diag.requests.map(r=>[r.id,r.outcome])));
  // A late answer to a cancelled request must not touch current metadata or signal a paint.
  const beforePaint=D.root.panelDiagnostics().painted_count;
  D.root.panelControls=[{id:'sentinel'}];D.root.panelReady=false;
  release(D.root);
  await until(()=>D.root.panelDiagnostics().events.some(e=>e.event==='late_reply'&&e.id===1),1200,'late reply observed');
  let afterLate=D.root.panelDiagnostics();
  assert(afterLate.pending.length===0,'late reply must not create or settle pending work');
  assert(afterLate.painted_count===beforePaint,'late reply must not signal painted: '+afterLate.painted_count+' vs '+beforePaint);
  assert(D.root.panelControls.length===1&&D.root.panelControls[0].id==='sentinel'&&D.root.panelReady===false,'late reply must not overwrite metadata: '+JSON.stringify({ready:D.root.panelReady,controls:D.root.panelControls}));
  assert(afterLate.events.some(e=>e.event==='late_reply'&&e.id===1&&e.ignored===true),'late reply should be recorded as ignored');
  // A current unsolicited state push (no request id) still updates metadata and signals paint.
  await withTimeout(D.update(state()),3000,'state push while hidden');
  await until(()=>D.root.panelDiagnostics().painted_count===beforePaint+1,800,'current state push signals paint');
  assert(D.root.panelReady===true&&D.root.panelControls.some(c=>c.id==='go'),'current state push should still update metadata: '+JSON.stringify({ready:D.root.panelReady,controls:D.root.panelControls}).slice(0,300));
  D.holder.hidden=false;
  await sleep(250);
  const back=await withTimeout(D.root.panelCall({action:'snapshot'}),2000,'snapshot after unhide');
  assert(back.controls.length===1,'panel should recover after unhide');
  return {cancel_ms:Math.round(err.request.elapsed_ms),immediate_ms:immediateMs,events:D.root.panelDiagnostics().events.map(e=>e.event)};
}],
['unmount_remount_latest_state',async()=>{
  const E=make('mounted',htmlValueHold('out'));
  await withTimeout(E.update(JSON.stringify({data:{text:'first'},invalid:{}})),4000,'mount update');
  const s1=await withTimeout(E.root.panelCall({action:'snapshot'}),2000,'initial snapshot');
  assert(String(s1.controls.find(c=>c.id==='out').value)==='first','initial value should be first');
  const e1=E.root.panelCall({action:'paint'});
  await until(()=>{const p=E.root.panelDiagnostics().pending[0];return p&&p.acknowledged===true},1000,'paint acknowledged');
  E.root.remove();
  const err=await rejection(e1,'unmount cancellation');
  assert(err.code==='panel_unmounted'&&/Panel unmounted: "mounted"/.test(err.message),'expected panel_unmounted, got '+err.code+' '+err.message);
  const gone=await rejection(E.root.panelCall({action:'snapshot'}),'detached call rejection',1000);
  assert(gone.code==='panel_unmounted','detached root must reject immediately: '+gone.code);
  E.root.panelReady=false;E.root.panelControls=[];
  E.holder.append(E.root);
  const e2=E.root.panelCall({action:'snapshot'});
  const s2=await withTimeout(e2,4000,'snapshot after remount');
  const back=s2.controls.find(c=>c.id==='out');
  assert(back&&String(back.value)==='first','remounted panel should receive the latest state automatically, got '+JSON.stringify(back));
  await withTimeout(E.update(JSON.stringify({data:{text:'second'},invalid:{}})),4000,'update after remount');
  const s3=await withTimeout(E.root.panelCall({action:'snapshot'}),2000,'snapshot after second state');
  assert(String(s3.controls.find(c=>c.id==='out').value)==='second','new channel should carry fresh state');
  let diag=E.root.panelDiagnostics();
  assert(diag.events.filter(e=>e.event==='frame_loaded').length>=2,'iframe should reload and re-init: '+JSON.stringify(diag.events));
  assert(diag.requests.find(r=>r.action==='paint').outcome==='unmounted','paint request should end as unmounted: '+JSON.stringify(diag.requests.map(r=>[r.id,r.action,r.outcome])));
  assert(diag.requests.slice(-2).every(r=>r.outcome==='resolved'&&r.action==='snapshot'),'post-remount requests should resolve on the new channel: '+JSON.stringify(diag.requests.map(r=>[r.id,r.action,r.outcome])));
  assert(diag.state==='visible'&&diag.events.filter(e=>e.event==='mounted').length>=2&&diag.events.filter(e=>e.event==='shown').length>=2,'remount should restore lifecycle registration: '+JSON.stringify(diag.events));
  E.holder.hidden=true;
  await until(()=>E.root.panelDiagnostics().state==='hidden',800,'hidden after remount');
  E.holder.hidden=false;
  await until(()=>E.root.panelDiagnostics().state==='visible',800,'visible after remount');
  diag=E.root.panelDiagnostics();
  assert(diag.events.filter(e=>e.event==='hidden').length>=1,'remounted panel should observe later folds: '+JSON.stringify(diag.events));
  return {value_after_remount:String(back.value),value_after_update:String(s3.controls.find(c=>c.id==='out').value),events:diag.events.map(e=>e.event)};
}],
['target_replaced_concurrency',async()=>{
  const F1=make('left',htmlHold('go')),F2=make('right',htmlHold('go'));
  await withTimeout(Promise.all([F1.update(state()),F2.update(state())]),4000,'pair updates');
  const f1=F1.root.panelCall({action:'paint'}),f2=F2.root.panelCall({action:'paint'});
  await until(()=>F1.root.panelDiagnostics().pending[0]&&F1.root.panelDiagnostics().pending[0].acknowledged&&F2.root.panelDiagnostics().pending[0]&&F2.root.panelDiagnostics().pending[0].acknowledged,1500,'both paints acknowledged');
  F1.root.remove();
  const err=await rejection(f1,'left paint on removal');
  assert(err.code==='panel_unmounted','left should be unmounted: '+err.code);
  let rightDiag=F2.root.panelDiagnostics();
  assert(rightDiag.pending.length===1&&rightDiag.pending[0].action==='paint','other panel pending must stay intact: '+JSON.stringify(rightDiag.pending));
  release(F2.root);
  const ok2=await withTimeout(f2,3000,'right paint after release');
  assert(ok2.viewport&&ok2.viewport.length===2,'right panel should still resolve');
  const replacement=make('left',htmlBasic('go'),F1.holder);
  await withTimeout(replacement.update(state()),4000,'replacement update');
  const fresh=await withTimeout(replacement.root.panelCall({action:'snapshot'}),2000,'replacement snapshot');
  assert(fresh.controls.length===1&&fresh.controls[0].id==='go','replacement panel should work independently');
  assert(F1.root!==replacement.root&&F1.root.panelDiagnostics().state==='unmounted','old target stays unmounted');
  return {left:err.code,right:rightDiag.requests.map(r=>[r.action,r.outcome]),replacement:fresh.controls.map(c=>c.id)};
}],
['true_timeout_processing_and_late_reply',async()=>{
  const H=make('stuck',htmlHold('go'));
  await withTimeout(H.update(state()),4000,'stuck update');
  const t0=performance.now();
  const h1=H.root.panelCall({action:'paint'});
  const err=await rejection(h1,'processing timeout',4000);
  const elapsed=performance.now()-t0;
  assert(err.code==='panel_timeout','expected panel_timeout, got '+err.code+' '+err.message);
  assert(/^Panel timeout: "stuck" request #1 action=paint after \d+ms in phase processing \(acknowledged=true, frame_loaded=true, mounted=true, visible=true/.test(err.message),'diagnostic text: '+err.message);
  assert(elapsed>=1400&&elapsed<2300,'timeout budget should stay about 1500ms, measured '+elapsed);
  let diag=H.root.panelDiagnostics();
  const r1=diag.requests[0];
  assert(r1.outcome==='timeout'&&r1.phase==='processing'&&r1.acknowledged===true,'timeout diag: '+JSON.stringify(r1));
  assert(diag.requests.filter(r=>r.action==='paint').length===1,'timeout must not auto-retry');
  assert(diag.pending.length===0,'timed-out request must leave pending');
  const beforePaint=H.root.panelDiagnostics().painted_count;
  H.root.panelControls=[{id:'sentinel'}];H.root.panelReady=false;
  release(H.root);
  await until(()=>H.root.panelDiagnostics().events.some(e=>e.event==='late_reply'&&e.id===1),1500,'late reply after timeout');
  let lateDiag=H.root.panelDiagnostics();
  assert(lateDiag.events.some(e=>e.event==='late_reply'&&e.id===1&&e.ignored===true),'late reply should be recorded ignored');
  assert(lateDiag.painted_count===beforePaint,'late reply after timeout must not signal painted: '+lateDiag.painted_count+' vs '+beforePaint);
  assert(H.root.panelControls.length===1&&H.root.panelControls[0].id==='sentinel'&&H.root.panelReady===false,'late reply after timeout must not overwrite metadata: '+JSON.stringify({ready:H.root.panelReady,controls:H.root.panelControls}).slice(0,240));
  const h2=await withTimeout(H.root.panelCall({action:'snapshot'}),2500,'snapshot after timeout');
  assert(h2.controls.length===1&&h2.controls[0].id==='go','later request should resolve normally with current controls: '+JSON.stringify(h2.controls).slice(0,200));
  diag=H.root.panelDiagnostics();
  assert(diag.requests.find(r=>r.id===2).outcome==='resolved','second request should be resolved separately');
  assert(diag.painted_count===beforePaint+1&&H.root.panelReady===true&&H.root.panelControls[0].id==='go','a matched current reply still updates metadata/paint: '+JSON.stringify({count:diag.painted_count,ready:H.root.panelReady}));
  return {elapsed_ms:Math.round(elapsed),message:err.message,late:diag.events.filter(e=>e.event==='late_reply'),requests:diag.requests.map(r=>[r.id,r.action,r.outcome,r.phase])};
}],
['true_timeout_dispatched',async()=>{
  const busy=make('busy',htmlBusyState('go',3500));
  const updating=busy.update(state());
  await sleep(1250);
  const t0=performance.now();
  const b1=busy.root.panelCall({action:'snapshot'});
  const err=await rejection(b1,'dispatched timeout',4000);
  const elapsed=performance.now()-t0;
  assert(err.code==='panel_timeout'&&/phase dispatched \(acknowledged=false, frame_loaded=true/.test(err.message),'diagnostic text: '+err.message);
  assert(elapsed>=1400&&elapsed<2300,'timeout should stay about 1500ms, measured '+elapsed);
  const diag=busy.root.panelDiagnostics();
  assert(diag.requests[0].outcome==='timeout'&&diag.requests[0].phase==='dispatched'&&diag.requests[0].acknowledged===false,'dispatched diag: '+JSON.stringify(diag.requests[0]));
  await withTimeout(updating,5000,'busy update resolves late');
  await until(()=>busy.root.panelDiagnostics().events.some(e=>e.event==='late_reply'&&e.id===1),1500,'late ack/reply after busy loop');
  await until(()=>busy.root.panelReady===true,1000,'ready after busy loop');
  const b2=await withTimeout(busy.root.panelCall({action:'snapshot'}),2500,'snapshot after busy loop');
  assert(b2.controls.length===1,'panel should work after the stall');
  return {elapsed_ms:Math.round(elapsed),message:err.message,events:busy.root.panelDiagnostics().events.map(e=>e.event)};
}],
['true_timeout_awaiting_frame',async()=>{
  const loading=make('loading',htmlBusyLoad('go',2500));
  const t0=performance.now();
  const l1=loading.root.panelCall({action:'snapshot'});
  const first=loading.root.panelDiagnostics().pending[0];
  assert(first&&first.phase==='awaiting_frame','request should be queued awaiting the frame');
  const err=await rejection(l1,'awaiting_frame timeout',4000);
  const elapsed=performance.now()-t0;
  assert(err.code==='panel_timeout'&&/phase awaiting_frame \(acknowledged=false, frame_loaded=false/.test(err.message),'diagnostic text: '+err.message);
  assert(elapsed>=1400&&elapsed<2300,'timeout should stay about 1500ms, measured '+elapsed);
  const diag=loading.root.panelDiagnostics();
  assert(diag.requests[0].outcome==='timeout'&&diag.requests[0].phase==='awaiting_frame','awaiting_frame diag: '+JSON.stringify(diag.requests[0]));
  await withTimeout(loading.update(state()),5000,'update after slow load');
  await until(()=>loading.root.panelReady===true,1500,'ready after slow load');
  const l2=await withTimeout(loading.root.panelCall({action:'snapshot'}),2500,'snapshot after slow load');
  assert(l2.controls.length===1,'frame should be usable after slow load');
  return {elapsed_ms:Math.round(elapsed),message:err.message};
}],
['repeated_mount_unmount_releases_watchers',async()=>{
  const baseWatchers=panelWatchers.size,baseListeners=window.__paletteListeners();
  const cycles=[];
  for(let i=0;i<4;i++){
    const holder=document.createElement('div');stage.append(holder);
    const [root,update]=customPanel(holder,{name:'cycle-'+i,mode:'fill',html:htmlHold('go')});
    await withTimeout(update(state()),4000,'cycle update '+i);
    await until(()=>root.panelReady===true,1500,'cycle ready '+i);
    const mountedWatchers=panelWatchers.size,mountedListeners=window.__paletteListeners();
    assert(mountedWatchers===baseWatchers+1,'one mounted panel should register exactly one watcher, got '+mountedWatchers+' vs base '+baseWatchers);
    assert(mountedListeners===baseListeners+1,'mounted panel should add one palettechange listener, got '+mountedListeners+' vs base '+baseListeners);
    const pending=root.panelCall({action:'paint'});
    await until(()=>{const p=root.panelDiagnostics().pending[0];return p&&p.acknowledged===true},1000,'cycle paint acknowledged '+i);
    root.remove();
    const err=await rejection(pending,'cycle cancellation '+i);
    assert(err.code==='panel_unmounted','cycle '+i+' should cancel as unmounted: '+err.code);
    const afterWatchers=panelWatchers.size,afterListeners=window.__paletteListeners();
    assert(afterWatchers===baseWatchers,'unmounted panel must leave the watcher registry: '+afterWatchers+' vs base '+baseWatchers);
    assert(afterListeners===baseListeners,'unmounted panel must remove its palettechange listener: '+afterListeners+' vs base '+baseListeners);
    cycles.push({i,watchers_after:[afterWatchers],listeners_after:afterListeners});
    holder.remove();
  }
  return {baseWatchers,baseListeners,cycles};
}],
['closed_window_cancels',async()=>{
  const G=make('closing',htmlHold('go'));
  await withTimeout(G.update(state()),4000,'closing update');
  const g1=G.root.panelCall({action:'paint'});
  await until(()=>{const p=G.root.panelDiagnostics().pending[0];return p&&p.acknowledged===true},1000,'closing paint acknowledged');
  window.dispatchEvent(new PageTransitionEvent('pagehide'));
  const err=await rejection(g1,'pagehide cancellation');
  assert(err.code==='panel_closed'&&/^Panel closed: "closing" request #1 action=paint/.test(err.message),'expected panel_closed: '+err.code+' '+err.message);
  let diag=G.root.panelDiagnostics();
  assert(diag.pending.length===0&&diag.requests[0].outcome==='closed','closed outcome: '+JSON.stringify(diag.requests[0]));
  await sleep(1650);
  diag=G.root.panelDiagnostics();
  assert(diag.events.every(e=>e.event!=='timeout')&&diag.requests[0].outcome==='closed','timer must be cleared on close');
  return {message:err.message,events:diag.events.map(e=>e.event)};
}]
];
for(const [name,fn] of scenarios){
  const started=performance.now();
  try{const evidence=await fn();results[name]={pass:true,ms:Math.round(performance.now()-started),evidence}}
  catch(error){results[name]={pass:false,ms:Math.round(performance.now()-started),error:String(error&&error.stack||error)}}
}
window.__result={ok:Object.values(results).every(item=>item.pass),scenarios:results};
window.__done=true;
})();
</script>
"""

CDP_CLIENT = r'''
const port=process.argv[2], url=process.argv[3], limit=Number(process.argv[4]||60000);
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const list=await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();
let page=list.find(t=>t.type==='page');
if(!page){console.error('no page target');process.exit(2)}
const ws=new WebSocket(page.webSocketDebuggerUrl);
await new Promise((res,rej)=>{ws.onopen=res;ws.onerror=rej});
let seq=0;const pending=new Map();
ws.onmessage=ev=>{try{const m=JSON.parse(ev.data);if(m.id&&pending.has(m.id)){pending.get(m.id)(m);pending.delete(m.id)}}catch{}};
const send=(method,params={})=>new Promise(res=>{const id=++seq;pending.set(id,res);ws.send(JSON.stringify({id,method,params}))});
await send('Page.enable');
await send('Page.navigate',{url});
const started=Date.now();let result=null;
while(Date.now()-started<limit){
  await sleep(150);
  const r=await send('Runtime.evaluate',{expression:'window.__done===true?JSON.stringify(window.__result):null',returnByValue:true});
  const v=r.result&&r.result.result&&r.result.result.value;
  if(v){result=JSON.parse(v);break}
}
if(result===null){console.error('TIMEOUT waiting for harness');process.exit(3)}
console.log(JSON.stringify(result));
ws.close();process.exit(0);
'''


def run_browser_lifecycle(kit_web, out, work, only=None):
    """Real Chrome: load candidate panels.js with stubs and run the lifecycle scenarios over CDP."""
    chrome, node = which_chrome(), which_node()
    if not chrome or not node:
        return {"ok": False, "skipped": True, "reason": "Chrome/Edge or node not found"}
    panels = (Path(kit_web) / "panels.js").read_text(encoding="utf8")
    if "</script" in panels.replace("<\\/script", ""):
        raise AssertionError("panels.js contains an unescaped closing script tag")
    html = HARNESS_HEAD + panels + HARNESS_TAIL
    page = Path(work) / "panels-lifecycle.html"
    page.write_text(html, encoding="utf8")
    client = Path(work) / "cdp_client.mjs"
    client.write_text(CDP_CLIENT, encoding="utf8")
    port = free_port()
    profile = Path(work) / "chrome-profile"
    proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run",
                             "--no-default-browser-check", "--disable-extensions",
                             "--user-data-dir=" + str(profile),
                             "--remote-debugging-port=" + str(port), "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    started = time.monotonic()
    try:
        deadline = started + 20
        while True:
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % port, timeout=1) as response:
                    targets = json.loads(response.read().decode("utf8"))
                if any(item.get("type") == "page" for item in targets):
                    break
            except Exception:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError("Chrome DevTools endpoint did not become ready")
            time.sleep(0.2)
        url = page.resolve().as_uri()
        finished = subprocess.run([node, str(client), str(port), url, "90000"], capture_output=True, timeout=120)
        stdout = finished.stdout.decode("utf8", "replace")
        stderr = finished.stderr.decode("utf8", "replace")
        try:
            result = json.loads(stdout.strip().splitlines()[-1])
        except Exception:
            result = {"ok": False, "error": "CDP client failed", "rc": finished.returncode,
                      "stdout": stdout[-2000:], "stderr": stderr[-2000:]}
        result["seconds"] = round(time.monotonic() - started, 2)
        result["chrome"] = chrome
        result["profile"] = "temporary"
        (out / "browser-lifecycle.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
        return result
    finally:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=20)
        except Exception:
            proc.kill()
        time.sleep(0.3)


def assert_ok(name, condition, detail=""):
    if not condition:
        raise AssertionError(name + (": " + detail if detail else ""))


def check_measurements_shape(report, label):
    assert_ok(label + " no usability/advice", "usability" not in report and "advice" not in report, str([k for k in report if k in ("usability", "advice")]))
    measurements = report.get("measurements")
    assert_ok(label + " measurements", isinstance(measurements, dict), "missing measurements")
    assert_ok(label + " version", measurements.get("version") == 1, str(measurements.get("version")))
    assert_ok(label + " no summary", "summary" not in measurements, str(sorted(measurements)))
    items = measurements.get("items")
    assert_ok(label + " items", isinstance(items, list), type(items).__name__)
    required = {"id", "component", "region", "code", "reason_code", "reason", "recoverable", "size", "effective", "required"}
    forbidden = {"grade", "blocking", "suggestion", "summary"}
    for item in items:
        missing = required - set(item)
        assert_ok(label + " item keys", not missing, item.get("id", "?") + " missing " + str(sorted(missing)))
        assert_ok(label + " item forbidden", not (forbidden & set(item)), item.get("id", "?") + " carries " + str(sorted(forbidden & set(item))))
        assert_ok(label + " item id", isinstance(item["id"], str) and item["id"] != "", str(item.get("id")))
        assert_ok(label + " recoverable", item["recoverable"] is None or isinstance(item["recoverable"], bool), item["id"])
        assert_ok(label + " size", set(("width", "height")) <= set(item["size"]), item["id"])
        assert_ok(label + " required", set(("min_width", "min_height", "preferred_width", "preferred_height", "source")) <= set(item["required"]), item["id"])
        assert_ok(label + " required.source enum", item["required"]["source"] in ("declared", "derived", "explicit", "content", "default", "unknown"), item["id"] + " " + str(item["required"]["source"]))
        assert_ok(label + " code objective", isinstance(item["code"], str) and not item["code"].endswith(("_normal", "_quality_risk", "_unusable", "_uncovered")), item["code"])
        assert_ok(label + " reason_code objective", item["reason_code"] != "explicit_override", item["id"])
    return measurements


def measurement_disposition(item):
    code = item.get("code", "")
    # Preferred shortfalls stay measurements only. Data areas with at least one
    # complete visible row/line warn on a height-only below-minimum shortfall;
    # width collapse, no visible row/line, collapsed or obscured are hard errors.
    if code == "table_area_below_min":
        effective = item.get("effective") or {}
        required = item.get("required") or {}
        min_width = required.get("min_width")
        if min_width is not None and effective.get("width", 0) < min_width - 0.5:
            return "issue"
        return "warning"
    if code.endswith(("_below_min", "_no_visible_row", "_collapsed", "_obscured")):
        return "issue"
    if code.endswith(("_not_rendered", "_not_ready", "_clipped", "_covered_by_ancestor", "_offscreen_or_scrolled", "_unverified")):
        return "unverified"
    return "measure"


def assert_measurement_mirrors(report, label):
    """Below-minimum items mirror into issues (height-only visible-row data areas warn; preferred shortfalls stay measurements only), evidence gaps into unverified."""
    measurements = report["measurements"]
    items = measurements["items"]
    issues = [item for item in report.get("issues", []) if item.get("measurement")]
    warnings = [item for item in report.get("warnings", []) if item.get("measurement")]
    expect_issues = [c for c in items if measurement_disposition(c) == "issue"]
    expect_warnings = [c for c in items if measurement_disposition(c) == "warning"]
    expect_unverified = [c for c in items if measurement_disposition(c) == "unverified"]
    assert_ok(label + " issues mirror", sorted(i["id"] for i in issues) == sorted(c["id"] for c in expect_issues),
              str([i["id"] for i in issues]) + " vs " + str([c["id"] for c in expect_issues]))
    assert_ok(label + " warnings mirror", sorted(w["id"] for w in warnings) == sorted(c["id"] for c in expect_warnings),
              str([w["id"] for w in warnings]) + " vs " + str([c["id"] for c in expect_warnings]))
    unverified_codes = {(r.get("panel"), r.get("code")) for r in report.get("unverified_reasons", []) if r.get("code")}
    for item in expect_unverified:
        assert_ok(label + " unverified mirror", (item["id"], item["code"]) in unverified_codes, item["id"] + " " + item["code"])
    for issue in issues:
        assert_ok(label + " issue shape", isinstance(issue.get("at"), list) and len(issue["at"]) == 4 and measurement_disposition(issue) == "issue", str(issue)[:300])
    for warning in warnings:
        assert_ok(label + " warning shape", isinstance(warning.get("at"), list) and len(warning["at"]) == 4 and measurement_disposition(warning) == "warning", str(warning)[:300])


CLEAN_APP = r'''from corig import App, ui
app = App("B3 synth", language="zh-CN", theme="dark", theme_switch=False)
history = app.series({"a": "V", "b": "V"}, capacity=20000)
for i in range(1000):
    history.append(i * 0.01, a=2.0, b=3.0)
chart = history.view(name="chart", tail=5.0)
class Model:
    def __init__(self):
        self.samples = [{"id": i, "name": "row %d" % i, "value": i * 1.5} for i in range(20)]
    def state(self):
        return {"rows": self.samples}
    def close(self):
        pass
model = Model()
app.add("model", model)
gain = ui.number("Gain", name="gain", value=1.0, min=0, max=10, step=0.1)
kp = ui.number("Kp", name="kp", value=2.0)
mode = ui.select("Mode", choices={"a": "Alpha", "b": "Beta"}, name="mode", value="a")
note = ui.text("Note", name="note", value="hello")
title = ui.value("State", name="state", value="idle")
table = ui.table(model, "rows", {"id": "ID", "name": "Name", "value": "Value"}, name="records", row_key="id", tools=False, search=False, height=230)
left = ui.column(ui.group("Parameters", gain, kp, mode, note))
right = ui.column(ui.group("Records", table))
content = ui.workspace(center=chart, left=left, right=right, toolbar=ui.toolbar(title), bottom=ui.statusbar(title), left_width=230, right_width=420)
app.show(content)
app.run()
'''

NEGATIVE_APP = r'''from corig import App, ui
app = App("B3 negative", language="zh-CN", theme="dark", theme_switch=False)
class Model:
    def __init__(self):
        self.samples = [{"id": i, "name": "row %d" % i, "value": i} for i in range(20)]
    def state(self):
        return {"rows": self.samples}
    def close(self):
        pass
model = Model()
app.add("model", model)
note = ui.text("Note", name="tiny_note", width=40)
bad_table = ui.table(model, "rows", {"id": "ID", "name": "Name", "value": "Value"}, name="short_table", row_key="id", tools=False, search=False, height=44)
app.show(ui.column(ui.group("Bad", note, bad_table)))
app.run()
'''

MINI_APP = r'''from corig import App, ui
app = App("B3 mini", language="zh-CN", theme="dark", theme_switch=False)
history = app.series({"a": "V"}, capacity=20000)
for i in range(1000):
    history.append(i * 0.01, a=2.0)
mini = history.view(name="mini", tail=5.0, height=140)
volt = ui.value("Voltage", name="volt", value="12.6 V")
amp = ui.value("Current", name="amp", value="1.25 A")
temp = ui.value("Temp", name="temp", value="36.5 C")
wafer = ui.custom(html="<div data-corig-id=\"chip\">custom panel</div>", name="wafer", height=180)
app.show(ui.column(ui.row(volt, amp, temp), mini, ui.group("Custom", wafer)))
app.run()
'''

TIMEOUT_APP = r'''from corig import App, ui
app = App("B4 stall", language="zh-CN", theme="dark", theme_switch=False)
HTML = r"""<div data-corig-id="go">Go</div><script>(function(){window.__h=0;window.addEventListener('corig',function once(){window.removeEventListener('corig',once);window.requestAnimationFrame=function(cb){window.__h++;return 1};});})()<""" + "/script>"
panel = ui.custom(html=HTML, name="held", height=240)
app.show(ui.column(panel))
app.run()
'''


class AppSession:
    """Own hidden test applications and always stop them."""
    def __init__(self, exe, env, work, out):
        self.exe, self.env, self.work, self.out = exe, env, work, out
        self.started = []

    def start(self, case):
        result = cli(self.exe, self.env, ["run", str(case), "--hidden"], self.work, timeout=90)
        assert_ok("start " + Path(case).name, result["rc"] == 0 and isinstance(result["data"], dict) and result["data"].get("app"), result["stdout"][-500:] + result["stderr"][-500:])
        app = result["data"]["app"]
        self.started.append(app)
        return app

    def stop(self, app):
        if app in self.started:
            self.started.remove(app)
            try:
                cli(self.exe, self.env, ["stop", "--app", app], self.work, timeout=30)
            except Exception:
                pass

    def stop_all(self):
        for app in list(self.started):
            self.stop(app)


def save(out, name, value):
    (out / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")


def run_b3(out, work, exe, env):
    session = AppSession(exe, env, work, out)
    details = {}
    try:
        clean = write_case(work, "b3-clean", CLEAN_APP, '[app]\nname = "B3 synth"\n\n[appearance]\nlanguage = "zh-CN"\ntheme = "dark"\ntheme_switch = false\n')
        app = session.start(clean)
        tree = cli(exe, env, ["ui", "tree", "--app", app, "--size", "1440x900", "--full"], work, timeout=60)
        assert_ok("clean tree rc", tree["rc"] == 0 and isinstance(tree["data"], dict), tree["stdout"][-500:] + tree["stderr"][-500:])
        report = tree["data"]
        save(out, "b3-clean-tree.json", report)
        measurements = check_measurements_shape(report, "clean")
        assert_measurement_mirrors(report, "clean")
        checks = measurements["items"]
        assert_ok("clean has no below-minimum items", not [c for c in checks if measurement_disposition(c) == "issue"], json.dumps([c for c in checks if measurement_disposition(c) == "issue"])[:800])
        assert_ok("clean issues empty", not report.get("issues"), str(report.get("issues"))[:500])
        ws = next(c for c in checks if c["component"] == "workspace" and c["region"] == "center")
        assert_ok("clean workspace center measured", ws["code"] == "workspace_center_measured" and ws["reason_code"] in ("measured_ok", "no_requirement") and ws["effective"]["width"] >= ws["required"]["min_width"] - 0.5, json.dumps(ws)[:400])
        assert_ok("workspace consumed layout fields", isinstance(ws["required"]["min_width"], (int, float)) and ws["required"]["source"] in ("explicit", "content", "default"), str(ws["required"]))
        plot = next(c for c in checks if c["component"] == "plot" and c["id"] == "chart")
        assert_ok("clean plot measured", plot["code"] == "plot_area_measured" and plot["effective"]["width"] > 0 and plot["effective"]["height"] > 0, json.dumps(plot)[:400])
        assert_ok("plot area excludes toolbar", plot["effective"]["width"] <= plot["effective"]["svg_width"] and plot["effective"]["height"] < plot["effective"]["svg_height"], str(plot["effective"]))
        for name in ("gain", "kp", "note", "mode"):
            row = next(c for c in checks if c["id"] == name)
            assert_ok("clean input measured " + name, row["code"] == "input_area_measured" and row["effective"]["width"] >= row["required"]["min_width"] - 0.5, json.dumps(row)[:400])
        table = next(c for c in checks if c["id"] == "records")
        assert_ok("clean table measured", table["code"] in ("table_area_measured", "table_area_below_preferred", "table_area_below_min") and table["effective"]["visible_rows"] > 0, json.dumps(table)[:400])
        composite = [c for c in checks if c["region"] == "panel_action"]
        assert_ok("clean composite actions measured", len(composite) >= 1 and all(c["code"] == "composite_action_measured" and c["reason_code"] == "measured_ok" for c in composite), json.dumps(composite)[:400])
        policy_seen = 0
        panel_names = set(report.get("panel_diagnostics", {}))
        for control in report["controls"]:
            if control.get("navigation"):
                continue
            if any(str(control.get("id", "")).startswith(name + ".") for name in panel_names):
                continue  # sandboxed composite fields are not controls.js policy nodes
            state = control.get("business_state")
            assert_ok("business_state object", isinstance(state, dict), str(control.get("id")))
            for key in ("visible", "enabled", "readonly"):
                if key in state:
                    assert_ok("business_state bool " + key, isinstance(state[key], bool), str(control.get("id")))
            if "reason" in state:
                assert_ok("business_state reason", isinstance(state["reason"], str), str(control.get("id")))
            if "tone" in state:
                assert_ok("business_state tone", isinstance(state["tone"], str), str(control.get("id")))
            if state:
                policy_seen += 1
        assert_ok("business_state published for policy controls", policy_seen >= 1, "no non-empty business_state in tree")
        details["business_state_samples"] = [[c.get("id"), c.get("business_state")] for c in report["controls"] if c.get("business_state")][:4]
        report_diag = report.get("panel_diagnostics", {})
        assert_ok("panel_diagnostics chart", "chart" in report_diag and report_diag["chart"].get("state") == "visible", str(list(report_diag)))
        assert_ok("panel_diagnostics painted counter", isinstance(report_diag["chart"].get("painted_count"), int), str(report_diag["chart"].get("painted_count")))
        details["clean"] = {"items": len(checks), "issue_items": [c["id"] for c in checks if measurement_disposition(c) == "issue"], "warning_items": [c["id"] for c in checks if measurement_disposition(c) == "warning"]}

        negative = write_case(work, "b3-negative", NEGATIVE_APP, '[app]\nname = "B3 negative"\n\n[appearance]\nlanguage = "zh-CN"\ntheme = "dark"\ntheme_switch = false\n')
        app = session.start(negative)
        tree = cli(exe, env, ["ui", "tree", "--app", app, "--full"], work, timeout=60)
        assert_ok("negative tree rc", tree["rc"] == 0 and isinstance(tree["data"], dict), tree["stdout"][-500:] + tree["stderr"][-500:])
        report = tree["data"]
        save(out, "b3-negative-tree.json", report)
        measurements = check_measurements_shape(report, "negative")
        assert_measurement_mirrors(report, "negative")
        checks = measurements["items"]
        tiny = next(c for c in checks if c["id"] == "tiny_note")
        short = next(c for c in checks if c["id"] == "short_table")
        assert_ok("tiny input below minimum", tiny["code"] == "input_area_below_min" and tiny["reason_code"] == "below_min" and tiny["component"] == "input" and tiny["effective"]["width"] < tiny["required"]["min_width"], json.dumps(tiny)[:500])
        assert_ok("short table no visible row", short["code"] == "table_area_no_visible_row" and short["reason_code"] == "no_visible_data_row" and short["effective"]["visible_rows"] == 0 and short["effective"]["rows"] == 20, json.dumps(short)[:500])
        issue_codes = {(item["code"], item["id"]) for item in report.get("issues", [])}
        assert_ok("negative issues mirror", {("input_area_below_min", "tiny_note"), ("table_area_no_visible_row", "short_table")} <= issue_codes, str(sorted(issue_codes)))
        details["negative"] = {"checks": {c["id"]: [c["code"], c["reason_code"]] for c in checks}}

        mini = write_case(work, "b3-mini", MINI_APP, '[app]\nname = "B3 mini"\n\n[appearance]\nlanguage = "zh-CN"\ntheme = "dark"\ntheme_switch = false\n')
        app = session.start(mini)
        tree = cli(exe, env, ["ui", "tree", "--app", app, "--full"], work, timeout=60)
        assert_ok("mini tree rc", tree["rc"] == 0 and isinstance(tree["data"], dict), tree["stdout"][-500:] + tree["stderr"][-500:])
        report = tree["data"]
        save(out, "b3-mini-tree.json", report)
        measurements = check_measurements_shape(report, "mini")
        assert_measurement_mirrors(report, "mini")
        assert_ok("mini no issue/warning items", not [c for c in measurements["items"] if measurement_disposition(c) in ("issue", "warning")], json.dumps([c for c in measurements["items"] if measurement_disposition(c) in ("issue", "warning")], ensure_ascii=False)[:500])
        plot = next(c for c in measurements["items"] if c["component"] == "plot" and c["id"] == "mini")
        assert_ok("explicit mini plot measured", plot["code"] in ("plot_area_measured", "plot_area_empty_data", "plot_area_below_preferred") and plot["effective"]["width"] > 0 and plot["reason_code"] in ("measured_ok", "no_requirement", "empty_data", "below_preferred"), json.dumps(plot)[:500])
        assert_ok("mini issues empty", not report.get("issues"), str(report.get("issues"))[:400])
        details["mini"] = {"items": len(measurements["items"]), "plot": [plot["code"], plot["reason_code"], plot["effective"]["width"], plot["effective"]["height"]]}
        return details
    finally:
        session.stop_all()


def run_timeout(out, work, exe, env):
    session = AppSession(exe, env, work, out)
    try:
        case = write_case(work, "b4-timeout", TIMEOUT_APP, '[app]\nname = "B4 stall"\n\n[appearance]\nlanguage = "zh-CN"\ntheme = "dark"\ntheme_switch = false\n')
        app = session.start(case)
        normal = cli(exe, env, ["ui", "tree", "--app", app, "--full"], work, timeout=60)
        assert_ok("stalled panel normal tree works", normal["rc"] == 0 and isinstance(normal["data"], dict), normal["stdout"][-400:] + normal["stderr"][-400:])
        save(out, "b4-timeout-normal-tree.json", normal["data"])
        check_measurements_shape(normal["data"], "timeout-normal")
        diag = normal["data"].get("panel_diagnostics", {}).get("held", {})
        assert_ok("stalled panel diagnostics present", diag.get("state") == "visible" and isinstance(diag.get("painted_count"), int), json.dumps(diag)[:300])
        started = time.monotonic()
        timed = cli(exe, env, ["ui", "tree", "--app", app, "--size", "1000x700"], work, timeout=60)
        elapsed = time.monotonic() - started
        parsed_error = None
        for stream in (timed["stdout"], timed["stderr"]):
            try:
                candidate = json.loads(stream)
            except Exception:
                continue
            if isinstance(candidate, dict) and candidate.get("error"):
                parsed_error = candidate["error"]
                break
        text = (parsed_error or "") + "\n" + timed["stdout"] + "\n" + timed["stderr"]
        save(out, "b4-timeout-size-tree.json", {"rc": timed["rc"], "seconds": round(elapsed, 2), "error": parsed_error, "stdout": timed["stdout"][-4000:], "stderr": timed["stderr"][-4000:]})
        assert_ok("stalled paint reports timeout", timed["rc"] != 0 and "Panel timeout" in text, text[-500:])
        assert_ok("timeout names panel request action", 'Panel timeout: "held"' in text and "request #" in text and "action=paint" in text, text[-500:])
        assert_ok("timeout names phase", "phase processing" in text and "acknowledged=true" in text and "mounted=true" in text, text[-500:])
        import re
        match = re.search(r"after (\d+)ms", text)
        assert_ok("timeout reports elapsed", bool(match) and 1300 <= int(match.group(1)) <= 3200, text[-400:])
        assert_ok("timeout is a real wait", 1.2 <= elapsed <= 4.5, str(elapsed))
        after = cli(exe, env, ["ui", "tree", "--app", app, "--full"], work, timeout=60)
        assert_ok("tree still readable after timeout", after["rc"] == 0 and isinstance(after["data"], dict), after["stdout"][-300:] + after["stderr"][-300:])
        diag = after["data"].get("panel_diagnostics", {}).get("held", {})
        requests = diag.get("requests", [])
        assert_ok("timeout request recorded", any(r.get("action") == "paint" and r.get("outcome") == "timeout" and r.get("phase") == "processing" and r.get("acknowledged") is True for r in requests), json.dumps(requests)[:600])
        assert_ok("timeout not retried automatically", len([r for r in requests if r.get("action") == "paint" and r.get("outcome") == "timeout"]) == 1, str([(r.get("id"), r.get("action"), r.get("outcome")) for r in requests]))
        save(out, "b4-timeout-after-tree.json", after["data"])
        return {"elapsed_s": round(elapsed, 2), "message": match and match.group(0), "requests": [[r.get("id"), r.get("action"), r.get("outcome"), r.get("phase")] for r in requests]}
    finally:
        session.stop_all()


def run_fixture(out, work, exe, env, fixture):
    if not fixture:
        return {"skipped": True, "reason": "no --motor-fixture supplied"}
    fixture = Path(fixture).resolve()
    if not (fixture / "main.py").is_file():
        raise AssertionError("motor fixture directory has no main.py: " + str(fixture))
    outcomes = []
    for size in ("739x540", "740x540"):
        for attempt in range(2):
            result = cli(exe, env, ["verify", str(fixture), "--size", size, "--fresh"], work, timeout=120)
            data = result["data"] if isinstance(result["data"], dict) else {}
            name = "b4-fixture-" + size + "-" + str(attempt + 1) + ".json"
            save(out, name, {"rc": result["rc"], "data": data, "stderr": result["stderr"][-2000:]})
            text = result["stdout"] + "\n" + result["stderr"]
            assert_ok("fixture rc " + size, result["rc"] == 0 and isinstance(data, dict), text[-500:])
            assert_ok("fixture verdict " + size, data.get("ok") is True and data.get("failed") == 0 and data.get("errors_count") == 0 and not data.get("errors"), json.dumps({k: data.get(k) for k in ("verdict", "failed", "errors", "errors_count")})[:500])
            assert_ok("fixture no timeout " + size, "Panel timeout" not in text and "panel_timeout" not in json.dumps(data.get("issue_types", {})), text[-300:])
            outcomes.append({"size": size, "attempt": attempt + 1, "verdict": data.get("verdict"), "issue_count": data.get("issue_count"), "unverified_count": data.get("unverified_count"), "unverified": data.get("unverified", [])[:8], "warnings": [w.get("code") for w in (data.get("reports") or [{}])[0].get("warnings", [])][:6]})
    return outcomes


DOM_TEST_TAIL = r"""
</script>
<script>
(async()=>{
const results={};
const scenarios=[];
const assert=(ok,msg)=>{if(!ok)throw Error(msg)};
const main=document.getElementById('main');
const fresh=html=>{main.innerHTML=html;void main.offsetWidth};
const audit=(nodes,options)=>{const issues=[],warnings=[],unverified=[];const report=auditMeasurements(issues,warnings,(name,reasons)=>{unverified.push({name,reasons})},nodes||[],options);return {report,issues,warnings,unverified}};
const panelHtml=(id,left,width,height)=>'<div class="custom" id="'+id+'" data-name="'+id+'" data-mode="fill" style="display:block;position:absolute;left:'+left+'px;top:0;width:'+width+'px;height:'+height+'px"><iframe style="display:block;border:0;width:100%;height:100%"></iframe></div>';
const fakePanel=(id,regions)=>{const panel=document.getElementById(id);panel.panelCall=()=>Promise.resolve({});panel.panelControls=[];panel.panelRegions=regions;return panel};
scenarios.push(['workspace_center_below_min_issue',async()=>{
  fresh('<div class="workspace" data-name="tight" data-center-width="120" data-center-height="80" data-center-min-width="320" data-center-min-height="220" data-center-preferred-width="520" data-center-preferred-height="320" data-center-width-source="content" data-center-height-source="content" style="display:block;width:800px;height:500px"><div class="region" data-role="center" style="display:block;width:420px;height:300px">center</div><div class="region" data-role="left" data-region-state="collapsed" style="width:30px;height:30px"></div><button data-region-toggle="left" aria-expanded="false" style="display:block;width:64px;height:28px">Channels</button></div>');
  const {report,issues,warnings}=audit([]);
  const ws=report.items.find(c=>c.component==='workspace');
  assert(ws,'missing workspace item');
  assert(ws.code==='workspace_center_below_min'&&ws.reason_code==='below_min'&&!('grade' in ws)&&!('blocking' in ws)&&!('suggestion' in ws),'unexpected '+JSON.stringify(ws).slice(0,400));
  assert(ws.required.source==='content'&&ws.required.min_width===320&&ws.required.min_height===220,'required '+JSON.stringify(ws.required));
  assert(ws.effective.width===120&&ws.effective.height===80,'effective '+JSON.stringify(ws.effective));
  assert(ws.recoverable===true,'recovery entry should be detected: '+ws.recoverable);
  assert(issues.some(i=>i.code==='workspace_center_below_min'&&i.id==='tight.center'&&i.measurement===true&&Array.isArray(i.at)&&i.at.length===4),'issue mirror missing '+JSON.stringify(issues).slice(0,300));
  assert(warnings.length===0,'below-min must be issue only '+JSON.stringify(warnings).slice(0,300));
  return {check:[ws.code,ws.reason_code],effective:ws.effective,required:ws.required,recoverable:ws.recoverable,issues:issues.map(i=>i.code)};
}]);
scenarios.push(['workspace_explicit_same_fact_issue',async()=>{
  fresh('<div class="workspace" data-name="forced" data-center-width="200" data-center-height="150" data-center-min-width="320" data-center-min-height="220" data-center-preferred-width="520" data-center-preferred-height="320" data-center-width-source="explicit" data-center-height-source="explicit" style="display:block;width:800px;height:500px"><div class="region" data-role="center" style="display:block;width:420px;height:300px">center</div></div>');
  const {report,issues,warnings}=audit([]);
  const ws=report.items.find(c=>c.component==='workspace');
  assert(ws.code==='workspace_center_below_min'&&ws.reason_code==='below_min','unexpected '+JSON.stringify(ws).slice(0,400));
  assert(ws.required.source==='explicit','required source '+ws.required.source);
  assert(issues.some(i=>i.code==='workspace_center_below_min'&&i.measurement===true)&&warnings.length===0,'explicit narrow size is the same fact as implicit: issue only');
  return {check:[ws.code,ws.reason_code],required:ws.required};
}]);
scenarios.push(['plot_area_collapsed_small_svg',async()=>{
  fresh(panelHtml('tinyplot',0,120,70));
  const panel=fakePanel('tinyplot',[{kind:'plot',id:'plot',size:{width:120,height:70},svg:{width:100,height:40},toolbar_height:0,output_height:0,axis:false,groups:[],drawn:false,effective:{x:0,y:0,width:0,height:0}}]);
  const {report,issues,warnings}=audit([panel]);
  const plot=report.items.find(c=>c.component==='plot');
  assert(plot&&plot.code==='plot_area_collapsed'&&plot.reason_code==='below_min','unexpected '+JSON.stringify(plot).slice(0,400));
  assert(plot.effective.svg_width===100&&plot.effective.svg_height===40,'effective '+JSON.stringify(plot.effective));
  assert(plot.required.source==='derived'&&plot.required.min_height>0,'required '+JSON.stringify(plot.required));
  assert(issues.some(i=>i.code==='plot_area_collapsed'&&i.id==='tinyplot'&&i.measurement===true),'issue mirror missing '+JSON.stringify(issues).slice(0,300));
  return {check:[plot.code,plot.reason_code],effective:plot.effective,required:plot.required,reason:plot.reason};
}]);
scenarios.push(['plot_area_empty_data_measured',async()=>{
  fresh(panelHtml('emptyplot',0,400,300));
  const panel=fakePanel('emptyplot',[{kind:'plot',id:'plot',size:{width:400,height:300},svg:{width:277,height:150},toolbar_height:0,output_height:0,axis:false,groups:[],drawn:false,effective:{x:0,y:0,width:0,height:0}}]);
  const {report,issues,warnings}=audit([panel]);
  const plot=report.items.find(c=>c.component==='plot');
  assert(plot.code==='plot_area_empty_data'&&plot.reason_code==='empty_data'&&!('grade' in plot)&&!('blocking' in plot),'unexpected '+JSON.stringify(plot).slice(0,400));
  assert(issues.length===0&&warnings.length===0,'empty-data plot with valid surface is measurement only');
  return {check:[plot.code,plot.reason_code],reason:plot.reason};
}]);
// Deterministic first-frame race: a zero-width plot report must be retried, then measured from
// the fresh report. A forever-stuck report stays unresolved after exactly the bounded attempts.
const plotRegions=(w,h,drawable)=>[{kind:'plot',id:'plot',size:{width:600,height:360},svg:{width:w,height:h},toolbar_height:28,output_height:32,axis:h>0,groups:h>0?[{unit:'V',x:0,y:0,width:w,height:h}]:[],drawn:drawable,effective:drawable?{x:0,y:0,width:w,height:h}:{x:0,y:0,width:0,height:0}}];
scenarios.push(['plot_first_report_zero_recovers',async()=>{
  fresh(panelHtml('raceplot',0,600,360));
  const panel=fakePanel('raceplot',plotRegions(0,312,false));
  panel.panelViewport=[600,360];
  let paints=0;
  panel.panelCall=async cmd=>{if(cmd.action==='paint'){paints++;if(paints===2)panel.panelRegions=plotRegions(560,300,true)}return {}};
  const pending=await settleMeasurementPaints(undefined,[panel]);
  const {report,issues,warnings}=audit([panel],{pendingPanels:pending});
  const plot=report.items.find(c=>c.component==='plot'&&c.id==='raceplot');
  assert(pending.size===0&&paints===2,'expected recovery by second paint, got pending='+pending.size+' paints='+paints+' '+JSON.stringify(plot).slice(0,320));
  assert(plot&&plot.code==='plot_area_measured'&&plot.reason_code==='measured_ok','recovered plot '+JSON.stringify(plot).slice(0,420));
  assert(plot.effective.svg_width===560&&plot.effective.svg_height===300&&plot.effective.groups===1,'fresh metrics '+JSON.stringify(plot.effective));
  assert(issues.length===0&&warnings.length===0,'fresh normal report must not block/warn '+JSON.stringify({issues,warnings}).slice(0,300));
  return {check:[plot.code,plot.reason_code],first_svg:'0×312',final_svg:[plot.effective.svg_width,plot.effective.svg_height],paints,items:report.items.length};
}])
scenarios.push(['plot_never_ready_bounded_not_ready',async()=>{
  fresh(panelHtml('stuckplot',0,600,360));
  const panel=fakePanel('stuckplot',plotRegions(0,312,false));
  panel.panelViewport=[600,360];
  let paints=0;
  panel.panelCall=async cmd=>{if(cmd.action==='paint')paints++;return {}};
  const started=performance.now();
  const pending=await settleMeasurementPaints(undefined,[panel]);
  const elapsed=Math.round(performance.now()-started);
  assert(pending.has(panel)&&paints===4,'bounded paint attempts: pending='+pending.has(panel)+' paints='+paints);
  assert(elapsed<5000,'wait must be bounded, elapsed='+elapsed+'ms');
  const {report,issues,warnings,unverified}=audit([panel],{pendingPanels:pending});
  const plot=report.items.find(c=>c.component==='plot'&&c.id==='stuckplot');
  assert(plot&&plot.code==='plot_area_not_ready'&&plot.reason_code==='not_ready'&&!('grade' in plot),'stuck plot '+JSON.stringify(plot).slice(0,500));
  assert(!('summary' in report)&&report.version===1&&report.items.length===1,'measurements envelope '+JSON.stringify(report).slice(0,300));
  assert(issues.length===0&&warnings.length===0&&unverified.length===1&&unverified[0].reasons[0].code==='plot_area_not_ready'&&unverified[0].reasons[0].reason==='uncovered','mirrors '+JSON.stringify({issues,warnings,unverified}).slice(0,420));
  assert(plot.detail.repaint_budget_ms===1500&&plot.detail.reported_viewport.join('x')==='600x360','diagnostics '+JSON.stringify(plot.detail));
  return {check:[plot.code,plot.reason_code],paints,elapsed_ms:elapsed,detail:plot.detail};
}])
scenarios.push(['plot_stale_viewport_report_recovers',async()=>{
  fresh(panelHtml('staleplot',0,600,360));
  const panel=fakePanel('staleplot',plotRegions(280,160,true));
  panel.panelViewport=[320,200];
  let paints=0;
  panel.panelCall=async cmd=>{if(cmd.action==='paint'){paints++;if(paints===2){panel.panelViewport=[600,360];panel.panelRegions=plotRegions(560,300,true)}}return {}};
  const pending=await settleMeasurementPaints(undefined,[panel]);
  const {report,issues,warnings}=audit([panel],{pendingPanels:pending});
  const plot=report.items.find(c=>c.component==='plot'&&c.id==='staleplot');
  assert(pending.size===0&&paints===2,'stale viewport must be repainted, pending='+pending.size+' paints='+paints);
  assert(plot&&plot.code==='plot_area_measured'&&plot.reason_code==='measured_ok'&&plot.effective.svg_width===560,'recovered stale viewport '+JSON.stringify(plot).slice(0,420));
  assert(issues.length===0&&warnings.length===0,'stale report should clear without findings');
  return {check:[plot.code,plot.reason_code],first_viewport:'320×200',final_svg:[plot.effective.svg_width,plot.effective.svg_height],paints};
}])
scenarios.push(['workspace_center_hidden_unverified',async()=>{
  fresh('<div class="workspace" data-name="folded" data-center-width="0" data-center-height="0" data-center-min-width="320" data-center-min-height="220" data-center-preferred-width="520" data-center-preferred-height="320" data-center-width-source="content" data-center-height-source="content" style="display:block;width:800px;height:500px"><div class="region" data-role="center" style="display:none;width:420px;height:300px">center</div><button data-region-toggle="left" aria-expanded="false" style="display:block;width:64px;height:28px">Channels</button></div>');
  const {report,issues,warnings,unverified}=audit([]);
  const ws=report.items.find(c=>c.component==='workspace');
  assert(ws,'missing workspace item');
  assert(ws.code==='workspace_center_not_rendered'&&ws.reason_code==='center_hidden'&&ws.recoverable===true,'unexpected '+JSON.stringify(ws).slice(0,400));
  assert(!('grade' in ws)&&!('blocking' in ws)&&!('suggestion' in ws),'graded fields must be absent');
  assert(issues.length===0&&warnings.length===0&&unverified.length===1&&unverified[0].reasons[0].code==='workspace_center_not_rendered','unverified mirror '+JSON.stringify({issues,warnings,unverified}).slice(0,400));
  return {check:[ws.code,ws.reason_code],recoverable:ws.recoverable};
}]);
scenarios.push(['workspace_below_preferred_measured_only',async()=>{
  fresh('<div class="workspace" data-name="roomy" data-center-width="400" data-center-height="300" data-center-min-width="320" data-center-min-height="220" data-center-preferred-width="520" data-center-preferred-height="320" data-center-width-source="content" data-center-height-source="content" style="display:block;width:800px;height:500px"><div class="region" data-role="center" style="display:block;width:420px;height:300px">center</div></div>');
  const {report,issues,warnings}=audit([]);
  const ws=report.items.find(c=>c.component==='workspace');
  assert(ws&&ws.code==='workspace_center_below_preferred'&&ws.reason_code==='below_preferred','unexpected '+JSON.stringify(ws).slice(0,400));
  assert(issues.length===0&&warnings.length===0,'below-preferred must stay in measurements only (no mirrors): '+JSON.stringify({issues,warnings}).slice(0,300));
  return {check:[ws.code,ws.reason_code]};
}]);
scenarios.push(['tiny_input_below_min_issue',async()=>{
  fresh('<div class="row" data-name="tiny" style="display:block;width:300px;height:40px"><div class="editor"><input style="display:block;width:10px;height:20px;padding:0;border:0" value="x"></div></div>');
  const {report,issues,warnings}=audit([document.querySelector('[data-name=tiny]')]);
  const item=report.items.find(c=>c.id==='tiny');
  assert(item,'missing input item '+JSON.stringify(report.items).slice(0,300));
  assert(item.code==='input_area_below_min'&&item.reason_code==='below_min','unexpected '+JSON.stringify(item).slice(0,400));
  assert(item.effective.width<item.required.min_width,'effective '+JSON.stringify(item.effective)+' required '+JSON.stringify(item.required));
  assert(issues.some(i=>i.code==='input_area_below_min'&&i.id==='tiny'&&i.measurement===true),'issue mirror '+JSON.stringify(issues).slice(0,300));
  return {check:[item.code,item.reason_code],effective:item.effective,required:item.required};
}]);
scenarios.push(['table_no_visible_row_issue',async()=>{
  fresh('<div class="data" data-kind="table" data-name="shorty" style="display:block;width:300px;height:60px"><div class="data-list" style="display:block;height:30px;overflow:hidden"><table><tr><th>H</th></tr><tr><td>r1</td></tr><tr><td>r2</td></tr></table></div></div>');
  const {report,issues,warnings}=audit([document.querySelector('[data-name=shorty]')]);
  const item=report.items.find(c=>c.id==='shorty');
  assert(item,'missing table item '+JSON.stringify(report.items).slice(0,400));
  assert(item.code==='table_area_no_visible_row'&&item.reason_code==='no_visible_data_row'&&item.effective.visible_rows===0,'unexpected '+JSON.stringify(item).slice(0,500));
  assert(issues.some(i=>i.code==='table_area_no_visible_row'&&i.id==='shorty'&&i.measurement===true),'issue mirror '+JSON.stringify(issues).slice(0,300));
  return {check:[item.code,item.reason_code],effective:item.effective};
}]);
scenarios.push(['table_below_min_visible_row_warning',async()=>{
  fresh('<div class="data" data-kind="table" data-name="roomytable" style="--corig-content-min-width:100px;--corig-content-min-height:140px;display:block;width:300px;height:120px"><div class="data-list" style="display:block;height:90px;overflow:hidden"><table><tr><th>H</th></tr><tr><td>r1</td></tr><tr><td>r2</td></tr><tr><td>r3</td></tr><tr><td>r4</td></tr><tr><td>r5</td></tr><tr><td>r6</td></tr></table></div></div>');
  const {report,issues,warnings}=audit([document.querySelector('[data-name=roomytable]')]);
  const item=report.items.find(c=>c.id==='roomytable');
  assert(item,'missing table item '+JSON.stringify(report.items).slice(0,400));
  assert(item.code==='table_area_below_min'&&item.reason_code==='below_min'&&item.effective.visible_rows>=1&&item.effective.height<item.required.min_height,'unexpected '+JSON.stringify(item).slice(0,500));
  assert(issues.length===0&&warnings.some(w=>w.code==='table_area_below_min'&&w.id==='roomytable'&&w.measurement===true&&Array.isArray(w.at)&&w.at.length===4),'visible rows below declared min must warn only '+JSON.stringify({issues,warnings}).slice(0,400));
  return {check:[item.code,item.reason_code],effective:item.effective,required:item.required};
}]);
scenarios.push(['log_below_min_visible_lines_warning',async()=>{
  fresh('<div class="data" data-kind="log" data-name="roomylog" style="--corig-content-min-width:100px;--corig-content-min-height:140px;display:block;width:300px;height:90px"><div class="data-list" style="display:block;height:64px;overflow:hidden"><div>line one</div><div>line two</div><div>line three</div><div>line four</div><div>line five</div><div>line six</div></div></div>');
  const {report,issues,warnings}=audit([document.querySelector('[data-name=roomylog]')]);
  const item=report.items.find(c=>c.id==='roomylog');
  assert(item,'missing log item '+JSON.stringify(report.items).slice(0,400));
  assert(item.code==='table_area_below_min'&&item.reason_code==='below_min'&&item.effective.visible_lines>=1&&item.effective.height<item.required.min_height,'unexpected '+JSON.stringify(item).slice(0,500));
  assert(issues.length===0&&warnings.some(w=>w.code==='table_area_below_min'&&w.id==='roomylog'&&w.measurement===true),'visible lines below declared min must warn only '+JSON.stringify({issues,warnings}).slice(0,400));
  return {check:[item.code,item.reason_code],effective:item.effective,required:item.required};
}]);
scenarios.push(['editor_cramp_below_preferred_measured_only',async()=>{
  fresh('<div class="row" data-name="crampednote" style="display:block;width:300px;height:40px"><div class="editor"><input style="display:block;width:18px;height:20px;padding:0;border:0" value="xy"></div></div>');
  const {report,issues,warnings}=audit([document.querySelector('[data-name=crampednote]')]);
  const item=report.items.find(c=>c.id==='crampednote');
  assert(item,'missing input item '+JSON.stringify(report.items).slice(0,300));
  assert(item.code==='input_area_below_preferred'&&item.reason_code==='below_preferred'&&item.effective.width>=item.required.min_width&&item.effective.width<item.required.preferred_width,'unexpected '+JSON.stringify(item).slice(0,500));
  assert(issues.length===0&&warnings.length===0,'preferred shortfall must not mirror: '+JSON.stringify({issues,warnings}).slice(0,300));
  return {check:[item.code,item.reason_code],effective:item.effective,required:item.required};
}]);
scenarios.push(['host_plot_below_preferred_measured_only',async()=>{
  fresh('<div class="scope" data-name="hostplot" style="--corig-content-min-width:200px;--corig-content-min-height:150px;--corig-content-preferred-width:500px;--corig-content-preferred-height:300px;display:block;width:340px;height:240px"><div class="plot-body"><canvas style="display:block;width:320px;height:220px"></canvas></div></div>');
  const {report,issues,warnings}=audit([]);
  const item=report.items.find(c=>c.id==='hostplot');
  assert(item,'missing host plot item '+JSON.stringify(report.items).slice(0,400));
  assert(item.code==='plot_area_below_preferred'&&item.reason_code==='below_preferred'&&item.effective.width<item.required.preferred_width,'unexpected '+JSON.stringify(item).slice(0,500));
  assert(issues.length===0&&warnings.length===0,'host plot preferred shortfall must not mirror');
  return {check:[item.code,item.reason_code],effective:item.effective,required:item.required};
}]);
scenarios.push(['panel_viewport_below_preferred_measured_only',async()=>{
  fresh(panelHtml('vpbody',0,480,280));
  const panel=fakePanel('vpbody',[]);
  const {report,issues,warnings}=audit([panel]);
  const item=report.items.find(c=>c.region==='panel_viewport');
  assert(item,'missing panel viewport item '+JSON.stringify(report.items).slice(0,500));
  assert(item.code==='panel_viewport_below_preferred'&&item.reason_code==='below_preferred','unexpected '+JSON.stringify(item).slice(0,500));
  assert(issues.length===0&&warnings.length===0,'panel viewport preferred shortfall must not mirror');
  return {check:[item.code,item.reason_code],effective:item.effective,required:item.required};
}]);
scenarios.push(['panel_plot_below_preferred_measured_only',async()=>{
  fresh(panelHtml('panelpref',0,480,280));
  const panel=fakePanel('panelpref',[{kind:'plot',id:'plot',size:{width:430,height:220},svg:{width:430,height:220},toolbar_height:28,output_height:32,axis:true,groups:[{unit:'V'}],drawn:true,effective:{x:0,y:28,width:430,height:220}}]);
  const {report,issues,warnings}=audit([panel]);
  const item=report.items.find(c=>c.component==='plot'&&c.id==='panelpref');
  assert(item,'missing panel plot item '+JSON.stringify(report.items).slice(0,500));
  assert(item.code==='plot_area_below_preferred'&&item.reason_code==='below_preferred'&&item.effective.width<item.required.preferred_width,'unexpected '+JSON.stringify(item).slice(0,500));
  assert(issues.length===0&&warnings.length===0,'panel plot preferred shortfall must not mirror');
  return {check:[item.code,item.reason_code],effective:item.effective,required:item.required};
}]);
scenarios.push(['table_width_collapse_issue',async()=>{
  fresh('<div class="data" data-kind="table" data-name="narrowtable" style="--corig-content-min-width:500px;--corig-content-min-height:140px;display:block;width:300px;height:120px"><div class="data-list" style="display:block;height:90px;overflow:hidden"><table><tr><th>H</th></tr><tr><td>r1</td></tr><tr><td>r2</td></tr><tr><td>r3</td></tr><tr><td>r4</td></tr><tr><td>r5</td></tr><tr><td>r6</td></tr></table></div></div>');
  const {report,issues,warnings}=audit([document.querySelector('[data-name=narrowtable]')]);
  const item=report.items.find(c=>c.id==='narrowtable');
  assert(item,'missing table item '+JSON.stringify(report.items).slice(0,400));
  assert(item.code==='table_area_below_min'&&item.reason_code==='below_min'&&item.effective.visible_rows>=1&&item.effective.width<item.required.min_width,'unexpected '+JSON.stringify(item).slice(0,500));
  assert(issues.some(i=>i.code==='table_area_below_min'&&i.id==='narrowtable'&&i.measurement===true)&&warnings.length===0,'width collapse must stay an issue even with visible rows');
  return {check:[item.code,item.reason_code],effective:item.effective,required:item.required};
}]);
scenarios.push(['table_obscured_issue',async()=>{
  fresh('<div style="position:relative;display:block;width:300px;height:120px"><div class="data" data-kind="table" data-name="coveredtable" style="display:block;width:300px;height:120px"><div class="data-list" style="display:block;height:90px;overflow:hidden"><table><tr><th>H</th></tr><tr><td>r1</td></tr><tr><td>r2</td></tr><tr><td>r3</td></tr><tr><td>r4</td></tr><tr><td>r5</td></tr><tr><td>r6</td></tr></table></div></div><div style="position:absolute;left:0;top:0;width:300px;height:120px;background:#333"></div></div>');
  const {report,issues,warnings}=audit([document.querySelector('[data-name=coveredtable]')]);
  const item=report.items.find(c=>c.id==='coveredtable');
  assert(item,'missing table item '+JSON.stringify(report.items).slice(0,400));
  assert(item.code==='table_area_obscured'&&item.reason_code==='obscured'&&item.effective.visible_rows>=1,'unexpected '+JSON.stringify(item).slice(0,500));
  assert(issues.some(i=>i.code==='table_area_obscured'&&i.id==='coveredtable'&&i.measurement===true)&&warnings.length===0,'real occlusion must stay an issue even with visible rows');
  return {check:[item.code,item.reason_code],effective:item.effective,reason:item.reason};
}]);
for(const [name,fn] of scenarios){
  try{results[name]={pass:true,evidence:await fn()}}
  catch(error){results[name]={pass:false,error:String(error&&error.stack||error)}}
}
window.__result={ok:Object.values(results).every(item=>item.pass),scenarios:results};
window.__done=true;
})();
</script>
"""


def run_measurements_dom(kit_web, out, work):
    """Controlled synthetic DOM: auditMeasurements must flag real squeeze with data-center-* fields.

    Uses the candidate web/inspection.js unchanged in headless Chrome on a synthetic page
    (no project names or answers): workspace center below minimum (content and explicit
    provenance are the same fact), below preferred as a warning, hidden center as
    unverified, tiny input and short table (no visible row) as issues, a below-minimum
    table/log with visible rows as warnings only, a plot whose SVG is below the
    renderer minimum, and an empty-data plot whose reserved surface is large enough.
    """
    chrome, node = which_chrome(), which_node()
    if not chrome or not node:
        return {"skipped": True, "reason": "Chrome/Edge or node not found"}
    code = (Path(kit_web) / "inspection.js").read_text(encoding="utf8")
    if "</script" in code.replace("<\\/script", ""):
        raise AssertionError("inspection.js contains an unescaped closing script tag")
    head = r"""<!doctype html><meta charset="utf-8"><style>
html,body{margin:0}
main{display:block;position:relative;width:900px;height:600px;overflow:hidden}
.custom iframe{display:block;border:0;width:100%;height:100%}
.custom[data-mode=fill]{--corig-content-min-width:320px;--corig-content-min-height:220px;--corig-content-preferred-width:520px;--corig-content-preferred-height:320px}
</style><main id="main"></main>
<script>function hiddenBy(){return null}</script>
<script>
"""
    html = head + code + DOM_TEST_TAIL
    page = Path(work) / "measurements-dom.html"
    page.write_text(html, encoding="utf8")
    client = Path(work) / "cdp_client_dom.mjs"
    client.write_text(CDP_CLIENT, encoding="utf8")
    port = free_port()
    profile = Path(work) / "chrome-dom-profile"
    proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run",
                             "--no-default-browser-check", "--disable-extensions",
                             "--user-data-dir=" + str(profile),
                             "--remote-debugging-port=" + str(port), "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    started = time.monotonic()
    try:
        deadline = started + 20
        while True:
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % port, timeout=1) as response:
                    targets = json.loads(response.read().decode("utf8"))
                if any(item.get("type") == "page" for item in targets):
                    break
            except Exception:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError("Chrome DevTools endpoint did not become ready (DOM harness)")
            time.sleep(0.2)
        finished = subprocess.run([node, str(client), str(port), page.resolve().as_uri(), "40000"], capture_output=True, timeout=60)
        stdout = finished.stdout.decode("utf8", "replace")
        stderr = finished.stderr.decode("utf8", "replace")
        try:
            result = json.loads(stdout.strip().splitlines()[-1])
        except Exception:
            result = {"ok": False, "error": "CDP client failed", "rc": finished.returncode, "stdout": stdout[-2000:], "stderr": stderr[-2000:]}
        result["seconds"] = round(time.monotonic() - started, 2)
        (out / "measurements-dom.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
        return result
    finally:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=20)
        except Exception:
            proc.kill()
        time.sleep(0.3)


OVERFLOW_APP = r'''from corig import App, ui
status = ui.value("Probe events", name="probe_status", value="initial")
actions = []
for index in range(1, 13):
    button = ui.button("Integration command %02d" % index, name="probe_action_%02d" % index)
    def clicked(number=index):
        status.update("invoked:%02d" % number)
    button.on_click(clicked)
    actions.append(button)
app = App("B5 overflow", theme="light", language="en-US",
          window=ui.window(width=1100, height=720, min_width=320, min_height=200))
app.show(ui.column(ui.toolbar(*actions), ui.metrics(status)))
app.run()
'''

WORKSPACES_APP = r'''from corig import App, ui
app = App("B5 workspaces", language="zh-CN", theme="dark", theme_switch=False)
a = ui.value("A center", name="a_center", value="A")
b = ui.value("B center", name="b_center", value="B")
wa = ui.workspace(name="ws_a", center=a, left=ui.group("Left A", ui.button("LA", name="la")), right=ui.group("Right A", ui.button("RA", name="ra")), left_width=220, right_width=220, breakpoints=(320, 400))
wb = ui.workspace(name="ws_b", center=b, left=ui.group("Left B", ui.button("LB", name="lb")), right=ui.group("Right B", ui.button("RB", name="rb")), left_width=220, right_width=220, right_open=False, breakpoints=(320, 400))
app.show(ui.column(wa, wb))
app.run()
'''


# Original 002 serial assistant, copied verbatim from the authorized Lab fixture (never edited).
ORIGINAL_SERIAL_APP = r'''from corig import App, ui
from corig.resources.serial import Serial
from corig.traffic import Loopback, Terminal

app = App("串口助手", language="zh-CN", theme="dark", theme_switch=False)

# 真实模式连真实串口；预览/验证用回环模拟，不在启动时自动打开端口。
port = Serial(simulation=Loopback() if app.mode != "live" else None)
model = Terminal(port)
model.rx.configure(mode="text", codec="utf-8")
model.tx.configure(mode="text", codec="utf-8", ending="\r\n")

app.show(ui.terminal(port, model=model))
app.run()
'''


def run_composites(out, work, exe, env):
    """B5 real-DOM composite targets: iframe ui.plot, responsive overflow menu and keyboard workspace toggles."""
    session = AppSession(exe, env, work, out)
    details = {}

    def tree(app, *extra):
        result = cli(exe, env, ["ui", "tree", "--app", app, "--full", *extra], work, timeout=60)
        assert_ok("composite tree rc", result["rc"] == 0 and isinstance(result["data"], dict), result["stdout"][-400:] + result["stderr"][-400:])
        report = result["data"]
        assert_unique(report, "real tree")
        return report

    def assert_unique(report, label):
        values = report.get("composites", [])
        ids = [item.get("id") for item in values]
        missing = [index for index, value in enumerate(ids) if not isinstance(value, str) or not value]
        dupes = sorted({value for value in ids if ids.count(value) > 1})
        assert_ok(label + " composite ids present", bool(values) and not missing, str(missing)[:200])
        assert_ok(label + " composite ids unique", not dupes, "rows=%d unique=%d duplicates=%s" % (len(ids), len(set(ids)), dupes))

    def row(report, target):
        rows = [item for item in report.get("composites", []) if item.get("id") == target]
        assert_ok("unique composite " + target, len(rows) == 1, str([r.get("id") for r in report.get("composites", []) if target.split(":")[-1] in r.get("id", "")])[:300])
        return rows[0]

    def action(app, *args):
        result = cli(exe, env, ["ui", *args, "--app", app], work, timeout=60)
        return result

    try:
        overflow = write_case(work, "b5-overflow", OVERFLOW_APP, '[app]\nname = "B5 overflow"\n\n[appearance]\nlanguage = "en-US"\ntheme = "light"\ntheme_switch = false\n')
        app = session.start(overflow)
        view = tree(app, "--size", "1280x900")
        save(out, "b5-overflow-1280x900.json", view)
        trigger = "composite:overflow:toolbar:more"
        row(view, trigger)
        assert_ok("overflow trigger available", row(view, trigger)["available"] is True and row(view, trigger)["kind"] == "button", json.dumps(row(view, trigger))[:300])
        hidden = [c for c in view["composites"] if c.get("component") == "overflow" and str(c.get("slot", "")).startswith("probe_action_")]
        assert_ok("overflow items exposed", len(hidden) >= 5, str([c["id"] for c in hidden]))
        assert_ok("overflow hidden items reachable", all((not c["visible"]) and c["reachable"] and c["available"] for c in hidden if c["slot"] in ("probe_action_06", "probe_action_07")), json.dumps(hidden[:3])[:400])
        clicked = action(app, "click", trigger)
        assert_ok("click overflow trigger", clicked["rc"] == 0 and clicked["data"].get("ok") is True, clicked["stdout"][-300:] + clicked["stderr"][-300:])
        opened = tree(app)
        save(out, "b5-overflow-open.json", opened)
        assert_ok("overflow opened state", row(opened, trigger)["state"]["expanded"] is True and row(opened, trigger)["visible"] is True, json.dumps(row(opened, trigger))[:300])
        item = "composite:overflow:toolbar:probe_action_06"
        assert_ok("menu item visible after opening", row(opened, item)["visible"] is True and row(opened, item)["available"] is True, json.dumps(row(opened, item))[:300])
        invoked = action(app, "click", item)
        assert_ok("click visible menu item", invoked["rc"] == 0 and invoked["data"].get("ok") is True, invoked["stdout"][-300:] + invoked["stderr"][-300:])
        after = tree(app)
        status = next(c for c in after["controls"] if c["id"] == "probe_status")
        assert_ok("menu item executed real action", status.get("value") == "invoked:06", str(status.get("value")))
        assert_ok("menu closed after action", row(after, trigger)["state"]["expanded"] is False, json.dumps(row(after, trigger))[:200])
        narrow = tree(app, "--size", "520x400")
        def narrow_hidden(report):
            return [c for c in report["composites"] if c.get("component") == "overflow" and str(c.get("slot", "")).startswith("probe_action_") and not c.get("visible")]
        hidden_narrow = narrow_hidden(narrow)
        # rigOverflow re-layout runs in an animation frame after resize; give it a bounded next-frame read.
        for _ in range(4):
            if hidden_narrow:
                break
            time.sleep(0.15)
            narrow = tree(app)
            hidden_narrow = narrow_hidden(narrow)
        save(out, "b5-overflow-520x400.json", narrow)
        assert_ok("narrow overflow exposes hidden actions", len(hidden_narrow) >= 1 and all(c["reachable"] and c["available"] for c in hidden_narrow), json.dumps(hidden_narrow)[:300])
        picked = hidden_narrow[0]
        direct = action(app, "click", picked["id"])
        assert_ok("direct click hidden menu item", direct["rc"] == 0 and direct["data"].get("ok") is True, direct["stdout"][-400:] + direct["stderr"][-400:])
        after_direct = tree(app)
        status = next(c for c in after_direct["controls"] if c["id"] == "probe_status")
        expected = "invoked:" + picked["slot"].split("_")[-1]
        assert_ok("direct hidden menu item executed real action", status.get("value") == expected, str(status.get("value")) + " expected " + expected)
        details["overflow"] = {"trigger": trigger, "hidden_1280": [c["id"] for c in hidden], "executed": ["invoked:06", expected]}

        workspaces = write_case(work, "b5-workspaces", WORKSPACES_APP, '[app]\nname = "B5 workspaces"\n\n[appearance]\nlanguage = "zh-CN"\ntheme = "dark"\ntheme_switch = false\n')
        app = session.start(workspaces)
        view = tree(app, "--size", "1200x800")
        save(out, "b5-workspaces-tree.json", view)
        ta, tb = "composite:workspace:ws_a:region.left.toggle", "composite:workspace:ws_b:region.right.toggle"
        for target in (ta, tb):
            r = row(view, target)
            assert_ok("workspace toggle supports click+key", [a.get("name") for a in r.get("actions", [])] == ["click", "key"] or {"click", "key"} <= {a.get("name") for a in r["actions"]}, json.dumps(r)[:350])
        assert row(view, ta)["state"]["expanded"] is True and row(view, tb)["state"]["expanded"] is False
        for args, expected in ((("click", ta), (False, False)), (("key", tb, "Enter"), (False, True)), (("key", tb, "Space"), (False, False))):
            result = action(app, *args)
            assert_ok("workspace action " + str(args), result["rc"] == 0 and result["data"].get("ok") is True, result["stdout"][-300:] + result["stderr"][-300:])
            view = tree(app)
            save(out, "b5-workspaces-" + str(args[0]) + "-" + str(args[-1]).replace(":", "_") + ".json", view)
            actual = (row(view, ta)["state"]["expanded"], row(view, tb)["state"]["expanded"])
            assert_ok("workspace state " + str(args), actual == expected, str(actual) + " expected " + str(expected))
        bad = action(app, "key", tb, "Tab")
        assert_ok("invalid workspace key rejected", bad["rc"] != 0 and "composite.invalid_arguments" in (bad["stdout"] + bad["stderr"]), (bad["stdout"] + bad["stderr"])[-300:])
        details["workspace_keyboard"] = {"click": [False, False], "Enter": [False, True], "Space": [False, False], "isolated": True}

        plot = write_case(work, "b5-plot", CLEAN_APP, '[app]\nname = "B3 synth"\n\n[appearance]\nlanguage = "zh-CN"\ntheme = "dark"\ntheme_switch = false\n')
        app = session.start(plot)
        view = tree(app, "--size", "1440x900")
        save(out, "b5-plot-tree.json", view)
        rows = [c for c in view["composites"] if c.get("component") == "plot"]
        ids = {c["id"]: c for c in rows}
        for needed in ("composite:plot:chart.plot:channel-a", "composite:plot:chart.plot:channel-b", "composite:plot:chart.plot:pause", "composite:plot:chart.plot:reset", "composite:plot:chart.plot:more"):
            assert_ok("real plot composite " + needed, needed in ids, str(sorted(ids))[:500])
        channel = ids["composite:plot:chart.plot:channel-a"]
        pause = ids["composite:plot:chart.plot:pause"]
        assert_ok("plot composites from real iframe", channel["visible"] and channel["available"] and channel["state"]["pressed"] is True and pause["state"]["paused"] is False, json.dumps([channel["state"], pause["state"]]))
        result = action(app, "click", channel["id"])
        assert_ok("click plot channel", result["rc"] == 0 and result["data"].get("ok") is True, result["stdout"][-300:] + result["stderr"][-300:])
        view = tree(app)
        assert_ok("plot channel state changed", row(view, channel["id"])["state"]["pressed"] is False, json.dumps(row(view, channel["id"])["state"]))
        result = action(app, "click", pause["id"])
        assert_ok("click plot pause", result["rc"] == 0 and result["data"].get("ok") is True, result["stdout"][-300:] + result["stderr"][-300:])
        view = tree(app)
        save(out, "b5-plot-after-click.json", view)
        assert_ok("plot pause state changed", row(view, pause["id"])["state"]["paused"] is True, json.dumps(row(view, pause["id"])["state"]))
        details["plot"] = {"rows": len(rows), "ids": sorted(ids)[:12], "channel_pressed": [True, False], "paused": [False, True]}

        # Regression for the original serial assistant: two toolbars both carry the page-level
        # workspace name. They must stay two distinct, explainable overflow composites at every
        # width; never dedupe by dropping a real second trigger or merging distinct owners.
        serial = write_case(work, "b5-original-serial", ORIGINAL_SERIAL_APP, '[app]\nname = "串口助手"\n\n[appearance]\nlanguage = "zh-CN"\ntheme = "dark"\ntheme_switch = false\n')
        app = session.start(serial)
        serial_details = {}
        expected_overflow = {"composite:overflow:terminal.filters:more", "composite:overflow:toolbar:more"}
        for size in ("1024x720", "1440x900"):
            view = tree(app, "--size", size)
            save(out, "b5-original-serial-" + size + ".json", view)
            ids = [item["id"] for item in view["composites"]]
            overflow = [item for item in view["composites"] if item.get("component") == "overflow" and item.get("slot") == "more"]
            assert_ok("serial real tree rows equal unique " + size, len(ids) == len(set(ids)) and len(ids) >= 17, "%d rows %d unique" % (len(ids), len(set(ids))))
            assert_ok("serial exposes both distinct real more triggers " + size, {item["id"] for item in overflow} == expected_overflow and len(overflow) == 2, str([(item.get("id"), item.get("owner")) for item in overflow]))
            assert_ok("serial keeps its own owner per toolbar " + size, all(item.get("owner") in ("terminal.filters", "toolbar") for item in overflow), str([(item.get("id"), item.get("owner")) for item in overflow]))
            explained = {}
            for target in sorted(expected_overflow):
                result = action(app, "explain", target)
                assert_ok("explain " + target + " " + size, result["rc"] == 0 and isinstance(result["data"], dict), (result["stdout"] + result["stderr"])[-350:])
                info = result["data"]
                assert_ok("explain returns the requested composite " + target, info.get("id") == target, json.dumps(info)[:260])
                explained[target] = {"visible": info.get("visible"), "reachable": info.get("reachable"), "disabled_reason": info.get("disabled_reason")}
            serial_details[size] = {"rows": len(ids), "unique": len(set(ids)), "overflow": sorted(expected_overflow), "explained": explained}
        # At 600px the toolbar genuinely overflows while terminal filters still fit. Its trigger
        # must toggle its own menu; the other same-labelled trigger must not be aliased to it.
        view = tree(app, "--size", "600x600")
        save(out, "b5-original-serial-600x600.json", view)
        ids = [item["id"] for item in view["composites"]]
        overflow = [item for item in view["composites"] if item.get("component") == "overflow" and item.get("slot") == "more"]
        assert_ok("serial narrow keeps both distinct triggers", len(ids) == len(set(ids)) and {item["id"] for item in overflow} == expected_overflow and len(overflow) == 2, str([(item.get("id"), item.get("visible")) for item in overflow]))
        assert_ok("serial narrow only overflowing toolbar is clickable", [(item["id"], item["visible"], item["available"]) for item in overflow if item.get("available")] == [("composite:overflow:toolbar:more", True, True)], str([(item.get("id"), item.get("visible"), item.get("available"), item.get("disabled_reason")) for item in overflow]))
        clicked = action(app, "click", "composite:overflow:toolbar:more")
        assert_ok("serial toolbar more real click opens its own menu", clicked["rc"] == 0 and clicked["data"].get("ok") is True, (clicked["stdout"] + clicked["stderr"])[-350:])
        opened = tree(app)
        save(out, "b5-original-serial-600x600-open.json", opened)
        assert_ok("serial toolbar more expanded after click", row(opened, "composite:overflow:toolbar:more")["state"]["expanded"] is True and row(opened, "composite:overflow:toolbar:more")["visible"] is True, json.dumps(row(opened, "composite:overflow:toolbar:more"))[:300])
        assert_ok("serial other more remains closed and distinct", row(opened, "composite:overflow:terminal.filters:more")["state"]["expanded"] is False and row(opened, "composite:overflow:terminal.filters:more")["available"] is False, json.dumps(row(opened, "composite:overflow:terminal.filters:more"))[:300])
        moved = [item for item in opened["composites"] if item.get("component") == "overflow" and item.get("owner") == "toolbar" and item.get("slot") != "more" and item.get("visible")]
        assert_ok("serial toolbar overflow menu shows its moved controls", len(moved) >= 1 and all(item["id"].startswith("composite:overflow:toolbar:") for item in moved), str([(item["id"], item["visible"]) for item in moved])[:350])
        closed = action(app, "click", "composite:overflow:toolbar:more")
        assert_ok("serial toolbar more closes again", closed["rc"] == 0 and closed["data"].get("ok") is True, (closed["stdout"] + closed["stderr"])[-350:])
        after = tree(app)
        assert_ok("serial toolbar more collapsed after second click", row(after, "composite:overflow:toolbar:more")["state"]["expanded"] is False, json.dumps(row(after, "composite:overflow:toolbar:more"))[:300])
        serial_details["600x600"] = {"rows": len(ids), "unique": len(set(ids)), "overflow": sorted(expected_overflow), "opened": [item["id"] for item in moved], "expanded": [True, False]}
        details["original_serial"] = serial_details
        return details
    finally:
        session.stop_all()


KEYBOARD_PREFIX = r'''<!doctype html><meta charset="utf-8"><style>
html,body{margin:0;height:100%}main{display:block;height:100vh;width:100vw}
.layout.workspace{display:grid;height:100%;grid-template-columns:auto minmax(0,1fr) auto;}
.region[data-role=left],.region[data-role=right]{display:block;min-width:0;overflow:auto}.region[data-role=center]{display:block;min-width:0;overflow:auto}
</style><main></main>
<script>
var nodes=[];
function add(parent,tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;parent.append(e);return e}
function style(el,s){}
function styleParts(el,s){}
function disclosure(button,body,id,kind){button.dataset.navigation=id;button.dataset.kind=kind;body.disclosure=button}
const memory={};
function remember(key,value){if(value===undefined)return memory[key];memory[key]=value}
function px(x){return Number.isFinite(Number(x))?Number(x)+'px':x}
const rigUI={resolve:v=>String(v??''),t:k=>k,glyph:g=>null,
 action:(el,glyph,label,tip)=>{el.setAttribute('aria-label',label||'');el.title=label||''},
 bind:(el,text,attr)=>{if(attr)el.setAttribute(attr,text);else el.textContent=text}};
</script><script>
'''

KEYBOARD_TAIL = r'''
</script><script>
window.__keys=[];window.__ready=false;
try{
const s={kind:'workspace',name:'harness_ws',navigation:'harness_ws',left_width:'220',right_width:'220',left_min_width:'190',right_min_width:'190',breakpoints:'320,400',density:'standard'};
const main=document.querySelector('main');
const root=layout(main,s,new URLSearchParams());
root.style.height='100%';
const left=document.createElement('div');left.className='region';left.dataset.role='left';left.style.width='220px';left.textContent='Left content';
const center=document.createElement('div');center.className='region';center.dataset.role='center';center.textContent='Center content';
const right=document.createElement('div');right.className='region';right.dataset.role='right';right.style.width='220px';right.textContent='Right content';
root.append(left,center,right);
root.addEventListener('keydown',e=>window.__keys.push({key:e.key,trusted:e.isTrusted,target:e.target.dataset&&e.target.dataset.regionToggle}),true);
root.finish();
}catch(error){window.__keyError=String(error&&error.stack||error)}
window.__ready=true;
</script>
'''

CDP_KEY_CLIENT = r'''
const port=process.argv[2], url=process.argv[3];
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const list=await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();
const page=list.find(t=>t.type==='page');
const ws=new WebSocket(page.webSocketDebuggerUrl);
await new Promise((res,rej)=>{ws.onopen=res;ws.onerror=rej});
let seq=0;const pending=new Map();
ws.onmessage=ev=>{const m=JSON.parse(ev.data);if(m.id&&pending.has(m.id)){pending.get(m.id)(m);pending.delete(m.id)}};
const send=(method,params={})=>new Promise(res=>{const id=++seq;pending.set(id,res);ws.send(JSON.stringify({id,method,params}))});
const evaluate=async expr=>{const r=await send('Runtime.evaluate',{expression:expr,returnByValue:true,awaitPromise:true});return r.result&&r.result.result?r.result.result.value:null};
await send('Page.enable');await send('Page.navigate',{url});
let ready=false;
for(let i=0;i<100;i++){await sleep(100);if(await evaluate('window.__ready===true')){ready=true;break}}
if(!ready)throw Error('keyboard harness page not ready');
const out={init:JSON.parse(await evaluate("JSON.stringify({buttons:[...document.querySelectorAll('[data-region-toggle]')].map(b=>({nav:b.dataset.navigation,expanded:b.getAttribute('aria-expanded'),disabled:b.disabled})),error:window.__keyError||''})"))};
if(out.init.error)throw Error(out.init.error);
const sel="document.querySelector('[data-region-toggle=left]')";
out.focus=JSON.parse(await evaluate("(()=>{const b="+sel+";b.focus();return JSON.stringify({active:document.activeElement===b,expanded:b.getAttribute('aria-expanded')})})()"));
const press=async(key,code,vk,text)=>{await send('Input.dispatchKeyEvent',{type:'keyDown',key,code,windowsVirtualKeyCode:vk,nativeVirtualKeyCode:vk,...(text!==undefined?{text}:{})});await send('Input.dispatchKeyEvent',{type:'keyUp',key,code,windowsVirtualKeyCode:vk,nativeVirtualKeyCode:vk});await sleep(180)};
const snapshot=async()=>JSON.parse(await evaluate("(()=>{const b="+sel+";const regionId=b.getAttribute('aria-controls');const region=regionId?document.getElementById(regionId):null;return JSON.stringify({expanded:b.getAttribute('aria-expanded'),active:document.activeElement===b,regionState:region?region.dataset.regionState:null,hidden:region?region.hidden:null})})()"));
await press('Enter','Enter',13,'\r');out.afterEnter=await snapshot();
await press(' ','Space',32,' ');out.afterSpace=await snapshot();
await press('Enter','Enter',13,'\r');out.afterEnterAgain=await snapshot();
out.keys=JSON.parse(await evaluate('JSON.stringify(window.__keys)'));
console.log(JSON.stringify(out));ws.close();process.exit(0);
'''


def run_keyboard_cdp(kit_web, out, work):
    """Real Chrome DevTools key events (not dispatchEvent) on a workspace built by the candidate layout.js.

    The Ui runtime's sync/controls/theme helpers are minimal stubs; layout.js itself is the real candidate
    file and owns the toggle buttons, their aria-expanded state and the Enter/Space keydown handler.
    """
    chrome, node = which_chrome(), which_node()
    if not chrome or not node:
        return {"skipped": True, "reason": "Chrome/Edge or node not found"}
    layout_js = (Path(kit_web) / "layout.js").read_text(encoding="utf8")
    if "</script" in layout_js.replace("<\\/script", ""):
        raise AssertionError("layout.js contains an unescaped closing script tag")
    page = Path(work) / "layout-keyboard.html"
    page.write_text(KEYBOARD_PREFIX + layout_js + KEYBOARD_TAIL, encoding="utf8")
    client = Path(work) / "cdp_key_client.mjs"
    client.write_text(CDP_KEY_CLIENT, encoding="utf8")
    port = free_port()
    profile = Path(work) / "chrome-key-profile"
    proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run",
                             "--no-default-browser-check", "--disable-extensions",
                             "--user-data-dir=" + str(profile), "--remote-debugging-port=" + str(port), "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 20
        while True:
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % port, timeout=1) as response:
                    targets = json.loads(response.read().decode("utf8"))
                if any(item.get("type") == "page" for item in targets):
                    break
            except Exception:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError("Chrome DevTools endpoint did not become ready (keyboard harness)")
            time.sleep(0.2)
        finished = subprocess.run([node, str(client), str(port), page.resolve().as_uri()], capture_output=True, timeout=45)
        stdout = finished.stdout.decode("utf8", "replace")
        stderr = finished.stderr.decode("utf8", "replace")
        try:
            result = json.loads(stdout.strip().splitlines()[-1])
        except Exception:
            result = {"error": "CDP key client failed", "rc": finished.returncode, "stdout": stdout[-1500:], "stderr": stderr[-1500:]}
        (out / "keyboard-chrome-cdp.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
        return result
    finally:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=20)
        except Exception:
            proc.kill()
        time.sleep(0.3)


HIT_TEST_PREFIX = r'''<!doctype html><meta charset="utf-8"><style>
html,body{margin:0}
.custom{display:block;width:320px;height:200px}
.custom iframe{display:block;border:0;width:100%;height:100%}
.hostpanel{position:absolute;left:0;top:0;width:200px;height:160px;z-index:1000}
.hostpanel iframe{display:block;border:0;width:100%;height:100%}
#stage{position:absolute;left:0;top:400px;width:320px;height:200px}
</style><main><div class="hostpanel" id="hostpanel"><iframe id="hostframe"></iframe></div></main>
<div id="stage"></div>
<script>
var nodes=[];
function add(parent,tag,cls,text){const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;parent.append(el);return el}
function send(){}
function gesture(){}
function hiddenBy(){return null}
</script><script>
'''

HIT_TEST_TAIL = r'''
</script><script>
(async()=>{
const results={};
const stage=document.getElementById('stage'),hostPanel=document.getElementById('hostpanel');
hostPanel.dataset.name='hostpanel';
// Same bounds; only the containing block changes. A real clip must still be reported.
stage.style.top="180px";
for(const position of ['static','relative']){
  stage.innerHTML=`<div style="position:relative"><div style="overflow:hidden;height:20px;position:${position}"><div style="position:absolute;top:40px;width:60px;height:22px"><span style="display:block;height:100%"></span></div></div></div>`;
  const target=stage.querySelector('span'),box=target.getBoundingClientRect();
  const region=visibleRegion(target);
  results['absolute_'+position]={height:region.visible.height,hit:document.elementFromPoint(box.left+5,box.top+5)===target};
}
stage.replaceChildren();stage.style.removeProperty("top");
const cases={
 doc_scroll_skipped:['<style>html,body{margin:0}body{height:1400px}button{position:absolute;top:1100px;left:10px;width:160px;height:30px}</style><button data-corig-id="deep">Deep</button>','deep'],
 hidden_in_scrollable_document:['<style>html,body{margin:0}body{height:1400px}.clip{overflow:hidden;height:60px;width:240px;margin-top:160px;position:relative}.clip button{position:absolute;top:100px;left:10px;width:160px;height:30px}</style><div class="clip"><button data-corig-id="hidden-by-clip">Hidden</button></div>','hidden-by-clip'],
 internal_auto_scroll_skipped:['<style>html,body{margin:0}.scroll{overflow:auto;height:60px;width:240px;margin-top:10px}.pad{height:100px}.scroll button{display:block;width:160px;height:30px}</style><div class="scroll"><div class="pad"></div><button data-corig-id="scrollable">Scroll</button></div>','scrollable'],
 transient_menu_skipped:['<style>html,body{margin:0}button{position:absolute;left:10px;top:10px;width:160px;height:30px}.plot-more-menu{position:fixed;left:0;top:0;width:220px;height:120px;z-index:99;background:#ddd}</style><button data-corig-id="menu-covered">Menu</button><div class="plot-more-menu"></div>','menu-covered'],
 transient_tooltip_skipped:['<style>html,body{margin:0}button{position:absolute;left:10px;top:10px;width:160px;height:30px}.rig-tip{position:fixed;left:0;top:0;width:220px;height:120px;z-index:99;background:#ddd}</style><button data-corig-id="tip-covered">Tip</button><div class="rig-tip"></div>','tip-covered'],
 ancestor_no_scroll_uncovered:['<style>html,body{margin:0}.wrap{position:relative;background:#eee;width:240px;height:80px;margin-top:10px}.wrap button{position:absolute;left:10px;top:10px;width:160px;height:30px;pointer-events:none}</style><div class="wrap"><button data-corig-id="ancestor-hit">Ancestor</button></div>','ancestor-hit'],
 real_overlay_obscured:['<style>html,body{margin:0}button{position:absolute;left:10px;top:10px;width:160px;height:30px}.cover{position:fixed;left:0;top:0;width:220px;height:120px;z-index:99;background:#333}</style><button data-corig-id="occluded">Occluded</button><div class="cover"></div>','occluded']
};
for(const [name,[html,buttonId]] of Object.entries(cases)){
  try{
    stage.innerHTML='';nodes=[];
    const [root,update]=customPanel(stage,{name:'probe-'+name,mode:'fill',html});
    await update(JSON.stringify({data:{},invalid:{}}));
    await root.panelCall({action:'snapshot'});
    const fields=root.panelControls.slice();
    const field=fields.find(f=>f.id===buttonId);
    hostPanel.panelCall=()=>Promise.resolve({});
    hostPanel.panelControls=fields;
    hostPanel.panelRegions=[];
    nodes=[hostPanel];
    const issues=[],warnings=[],unv=[];
    const report=auditMeasurements(issues,warnings,(n,rs)=>unv.push({n,rs}),nodes);
    const check=report.items.find(c=>c.id==='hostpanel.'+buttonId);
    results[name]={field:field&&{hit:field.hit,scroll_clipped:field.scroll_clipped||false,clip_clipped:field.clip_clipped||false,clip_by:field.clip_by||'',transient_covered:field.transient_covered||false,covered_by_ancestor:field.covered_by_ancestor||'',obscured_by:field.obscured_by||''},check:check?{code:check.code,reason_code:check.reason_code}:null,issues:issues.filter(i=>i.component==='custom_panel').map(i=>i.code+':'+i.id)};
  }catch(error){results[name]={error:String(error&&error.stack||error)}}
}
window.__result=results;window.__done=true;
})();
</script>
'''


def run_hit_classification(kit_web, out, work):
    """Controlled Chrome DOM: clipping priority (internal hidden > document scroll), transient overlays, ancestors, real overlays."""
    chrome, node = which_chrome(), which_node()
    if not chrome or not node:
        return {"skipped": True, "reason": "Chrome/Edge or node not found"}
    kit_web = Path(kit_web)
    panels = (kit_web / "panels.js").read_text(encoding="utf8")
    inspection = (kit_web / "inspection.js").read_text(encoding="utf8")
    for name, source in (("panels.js", panels), ("inspection.js", inspection)):
        if "</script" in source.replace("<\\/script", ""):
            raise AssertionError(name + " contains an unescaped closing script tag")
    html = HIT_TEST_PREFIX + panels + "</script><script>\n" + inspection + HIT_TEST_TAIL
    page = Path(work) / "hit-classification.html"
    page.write_text(html, encoding="utf8")
    client = Path(work) / "cdp_hit_client.mjs"
    client.write_text(CDP_CLIENT, encoding="utf8")
    port = free_port()
    profile = Path(work) / "chrome-hit-profile"
    proc = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-first-run",
                             "--no-default-browser-check", "--disable-extensions",
                             "--user-data-dir=" + str(profile), "--remote-debugging-port=" + str(port), "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 20
        while True:
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % port, timeout=1) as response:
                    targets = json.loads(response.read().decode("utf8"))
                if any(item.get("type") == "page" for item in targets):
                    break
            except Exception:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError("Chrome DevTools endpoint did not become ready (hit classification)")
            time.sleep(0.2)
        finished = subprocess.run([node, str(client), str(port), page.resolve().as_uri(), "30000"], capture_output=True, timeout=45)
        stdout = finished.stdout.decode("utf8", "replace")
        stderr = finished.stderr.decode("utf8", "replace")
        try:
            result = json.loads(stdout.strip().splitlines()[-1])
        except Exception:
            result = {"error": "CDP hit client failed", "rc": finished.returncode, "stdout": stdout[-1500:], "stderr": stderr[-1500:]}
        (out / "hit-classification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
        return result
    finally:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=20)
        except Exception:
            proc.kill()
        time.sleep(0.3)


def main():
    args = parse_args()
    kit = Path(args.kit).resolve()
    exe = kit / "corig.exe"
    if not exe.is_file():
        print(json.dumps({"ok": False, "error": "Missing candidate executable: " + str(exe)}))
        return 2
    out = ROLE / "test-runs" / args.label
    out.mkdir(parents=True, exist_ok=True)
    (ROLE / "tmp").mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="vt-", dir=ROLE / "tmp"))
    env = make_env(work / "state")
    only = {part.strip() for part in args.only.split(",") if part.strip()}

    def wanted(name):
        return not only or name in only

    results = {}

    def section(name, fn):
        started = time.monotonic()
        try:
            value = fn()
            results[name] = {"ok": True, "seconds": round(time.monotonic() - started, 2), "details": value}
        except Exception as error:
            import traceback
            trace = traceback.format_exc()
            results[name] = {"ok": False, "seconds": round(time.monotonic() - started, 2), "error": str(error), "trace": trace[-6000:]}
            (out / (name + "-failure.txt")).write_text(trace, encoding="utf8")

    try:
        if wanted("lifecycle"):
            def lifecycle():
                result = run_browser_lifecycle(kit / "web", out, work)
                assert_ok("browser lifecycle all pass", result.get("ok") is True, json.dumps({k: v.get("pass") for k, v in result.get("scenarios", {}).items()}) + " " + str(result.get("error", "")) + " " + str(result.get("stderr", ""))[:300])
                return {k: {"pass": v.get("pass"), "ms": v.get("ms")} for k, v in result["scenarios"].items()}
            section("lifecycle", lifecycle)
        if wanted("b3"):
            def b3_section():
                details = run_b3(out, work, exe, env)
                dom = run_measurements_dom(kit / "web", out, work)
                assert_ok("measurements DOM positive cases", dom.get("ok") is True, json.dumps({k: v.get("pass") for k, v in dom.get("scenarios", {}).items()}) + " " + str(dom.get("error", "")) + " " + str(dom.get("stderr", ""))[:300])
                details["dom_positive"] = {k: {"pass": v.get("pass"), "evidence": v.get("evidence")} for k, v in dom["scenarios"].items()}
                return details
            section("b3", b3_section)
        if wanted("composites"):
            section("composites", lambda: run_composites(out, work, exe, env))
        if wanted("hitdom"):
            def hit_section():
                result = run_hit_classification(kit / "web", out, work)
                assert_ok("hit classification ran", "error" not in result, json.dumps(result)[:500])
                for name, item in result.items():
                    assert_ok("hit case ran " + name, "error" not in item, item.get("error", "")[:300])
                for position, height in (("static", 22), ("relative", 0)):
                    c = result["absolute_" + position]
                    assert_ok("absolute clip chain " + position, c["height"] == height and c["hit"] == bool(height), json.dumps(c))
                c = result["doc_scroll_skipped"]
                assert_ok("document scroll below fold is ordinary scroll", c["field"]["scroll_clipped"] is True and c["field"]["clip_clipped"] is False and c["check"] is None, json.dumps(c))
                c = result["hidden_in_scrollable_document"]
                assert_ok("internal hidden clip wins over scrollable document", c["field"]["clip_clipped"] is True and c["field"]["scroll_clipped"] is False and "overflow:hidden" in c["field"]["clip_by"] and c["check"] and c["check"]["code"] == "composite_action_clipped" and c["check"]["reason_code"] == "clipped", json.dumps(c))
                c = result["internal_auto_scroll_skipped"]
                assert_ok("internal auto scroll is ordinary scroll", c["field"]["scroll_clipped"] is True and c["field"]["clip_clipped"] is False and c["check"] is None, json.dumps(c))
                for name in ("transient_menu_skipped", "transient_tooltip_skipped"):
                    c = result[name]
                    assert_ok(name + " transient overlay skipped", c["field"]["transient_covered"] is True and c["field"]["obscured_by"] == "" and c["check"] is None, json.dumps(c))
                c = result["ancestor_no_scroll_uncovered"]
                assert_ok("ancestor hit without scroll is uncovered not obscured", bool(c["field"]["covered_by_ancestor"]) and c["field"]["obscured_by"] == "" and c["check"] and c["check"]["code"] == "composite_action_covered_by_ancestor" and c["check"]["reason_code"] == "covered_by_ancestor", json.dumps(c))
                c = result["real_overlay_obscured"]
                assert_ok("unrelated real overlay stays obscured issue", c["field"]["obscured_by"] == "div" and c["check"] and c["check"]["code"] == "composite_action_obscured" and c["check"]["reason_code"] == "obscured" and "composite_action_obscured:hostpanel.occluded" in c["issues"], json.dumps(c))
                return result
            section("hitdom", hit_section)
        if wanted("keyboard"):
            def keyboard_section():
                result = run_keyboard_cdp(kit / "web", out, work)
                assert_ok("keyboard harness result", "error" not in result, json.dumps(result)[:500])
                assert_ok("keyboard init", result["init"]["buttons"] and result["init"]["buttons"][0]["expanded"] == "false", json.dumps(result["init"]))
                assert_ok("keyboard focus", result["focus"]["active"] is True and result["focus"]["expanded"] == "false", json.dumps(result["focus"]))
                assert_ok("keyboard Enter expands", result["afterEnter"]["expanded"] == "true" and result["afterEnter"]["active"] is True and result["afterEnter"]["regionState"] in ("expanded", "temporary") and result["afterEnter"]["hidden"] is False, json.dumps(result["afterEnter"]))
                assert_ok("keyboard Space collapses", result["afterSpace"]["expanded"] == "false" and result["afterSpace"]["active"] is True, json.dumps(result["afterSpace"]))
                assert_ok("keyboard Enter restores", result["afterEnterAgain"]["expanded"] == "true" and result["afterEnterAgain"]["active"] is True, json.dumps(result["afterEnterAgain"]))
                trusted = [e for e in result["keys"] if e["trusted"] and e["target"] == "left"]
                assert_ok("keyboard events are trusted browser events", [e["key"] for e in trusted] == ["Enter", " ", "Enter"], json.dumps(result["keys"]))
                return {"focus_active": result["focus"]["active"], "expanded": [result["init"]["buttons"][0]["expanded"], result["afterEnter"]["expanded"], result["afterSpace"]["expanded"], result["afterEnterAgain"]["expanded"]], "trusted_keys": [e["key"] for e in trusted]}
            section("keyboard", keyboard_section)
        if wanted("timeout"):
            section("timeout", lambda: run_timeout(out, work, exe, env))
        if wanted("fixture"):
            section("fixture", lambda: run_fixture(out, work, exe, env, args.motor_fixture))
    finally:
        summary = {"ok": all(item["ok"] for item in results.values()) and bool(results), "kit": str(kit),
                   "label": args.label, "finished": time.strftime("%Y-%m-%d %H:%M:%S"), "results": results}
        save(out, "result.json", summary)
        print(json.dumps({"ok": summary["ok"], "out": str(out),
                          "sections": {k: {"ok": v["ok"], "seconds": v["seconds"], "error": v.get("error")} for k, v in results.items()}},
                         ensure_ascii=False))
        if not args.keep_work:
            shutil.rmtree(work, ignore_errors=True)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
