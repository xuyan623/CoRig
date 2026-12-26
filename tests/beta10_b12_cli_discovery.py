"""Beta 10 B7/B9 regression tests: compact discovery, errors, steps encodings.

Run: python tests/beta10_b12_cli_discovery.py [CANDIDATE_KIT]
The kit is a disposable copy of dist/CoRig with current source swapped in; tests
never install, update a real application, start a model or touch dist/CoRig.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
DEFAULT=ROOT/"build/verification/beta10-b12-r0/cli-discovery/kit"
KIT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 and not sys.argv[1].startswith("-") else Path(os.environ.get("CORIG_TEST_KIT",DEFAULT)).resolve()
if len(sys.argv)>1 and not sys.argv[1].startswith("-"):sys.argv.pop(1)
SDK=KIT/"sdk"
sys.path.insert(0,str(SDK))
NAMES=["ui.row","ui.select","ui.table","HistoryChart","Series","ParameterBatch","SecondaryWindow","Terminal"]
# Inputs are generated here (no dependency on cli-discovery evidence files).
_plain=json.dumps([["state","note.value","正常"],["set","gain","3"],["state","gain.value",3.0]],ensure_ascii=False,indent=2).encode("utf8")
_special=json.dumps([["state","note.value","正常"],["set","note","??"],["state","note.value","??"],["set","note","a�b"],["state","note.value","a�b"]],ensure_ascii=False).encode("utf8")
FIXTURE_STEPS={"steps_plain.json":_plain,"steps_bom.json":b"\xef\xbb\xbf"+_plain,"steps_special.json":_special,
 "steps_bad_utf8.json":b'[["state","note.value","\xe7\xa1"]]',"steps_gbk.json":json.dumps([["state","note.value","确定"]],ensure_ascii=False).encode("gbk"),"steps_utf16.json":json.dumps(["确定"]).encode("utf-16")}


def clean_env(home):
    env={key:value for key,value in os.environ.items() if not key.startswith("CORIG_")}
    for name,sub in (("LOCALAPPDATA","local"),("APPDATA","roaming"),("TEMP","temp"),("TMP","temp")):
        p=home/"env"/sub;p.mkdir(parents=True,exist_ok=True);env[name]=str(p)
    env["PYTHONUTF8"]="1"
    return env


class DiscoveryContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix="corig-b12-discovery-",ignore_cleanup_errors=True)
        cls.home=Path(cls.tmp.name);cls.env=clean_env(cls.home);cls.exe=KIT/"corig.exe"

    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    def run_cli(self,*args,input=None):
        p=subprocess.run([str(self.exe),*map(str,args)],input=input,capture_output=True,env=self.env,cwd=self.home)
        return p,p.stdout.decode("utf8")

    def test_discovery_projection(self):
        names=["ui.select","ui.plot","ui.row"]
        p,text=self.run_cli("describe",*names,"--targets","--summary-only","--slice","1","1")
        self.assertEqual(p.returncode,0,p.stderr)
        row=json.loads(text)
        self.assertEqual((row["total"],row["remaining"],row["start"]),(3,1,1))
        self.assertIn("single plot",row["items"][0]["targets"])
        self.assertLess(len(p.stdout),2048)
        p,text=self.run_cli("describe",*names,"--slice","0","0")
        self.assertNotEqual(p.returncode,0)

    def test_brief_guide_compact_multi_target_contract(self):
        p,text=self.run_cli("describe",*NAMES,"--brief","--guide")
        self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(p.stderr,b"")
        rows=json.loads(text);self.assertIsInstance(rows,list)
        self.assertEqual([r["name"] for r in rows],["row","select","table","HistoryChart","series.Series","ParameterBatch","SecondaryWindow","Terminal"])
        self.assertLess(len(text),22000,"compact answer must stay bounded")
        for row in rows:
            for key in ("name","imports","signature","guide","guide_kind"):
                self.assertIn(key,row)
                self.assertIsNotNone(row[key])
            self.assertNotIn("style",row);self.assertNotIn("interaction",row)
            self.assertLess(len(json.dumps(row,ensure_ascii=False)),4500)
        by={r["name"]:r for r in rows}
        self.assertIn("CSS pixel",by["row"]["units"]);self.assertIn("1fr",json.dumps(by["row"]))
        self.assertIn("ValueError",json.dumps(by["row"]["conditions"]))
        self.assertIn("callable",json.dumps(by["select"]["choices"]));self.assertIn("on_change",by["select"]["events"])
        self.assertIn("on_selection",by["table"]["events"]);self.assertIn("row_key",by["table"]["choices"])
        state=by["HistoryChart"]["state_access"];self.assertIn("mutation",state);self.assertIn("channels(keys)",state["mutation"])
        self.assertIn("omitted",state);self.assertTrue(by["HistoryChart"]["guide_kind"]=="fragment")
        self.assertIn("replace=True",by["series.Series"]["behavior"])
        self.assertIn("commit(retry=True)",by["ParameterBatch"]["lifecycle"])
        self.assertIn("active_hidden",by["SecondaryWindow"]["lifecycle"])
        self.assertIn("TerminalBuffer",by["Terminal"]["behavior"])

    def test_brief_only_and_deep_detail(self):
        p,text=self.run_cli("describe","HistoryChart","ui.row","--brief")
        self.assertEqual(p.returncode,0,p.stderr);rows=json.loads(text)
        self.assertEqual(rows[0]["name"],"HistoryChart")
        for row in rows:
            self.assertNotIn("guide",row);self.assertNotIn("guide_kind",row);self.assertNotIn("style",row)
        self.assertNotIn("help",rows[1]) # absent empty field is omitted
        p,text=self.run_cli("describe","HistoryChart","--brief","--state_access")
        brief=json.loads(text)[0]["state_access"];self.assertIn("mutation",brief)
        p,text=self.run_cli("describe","HistoryChart","--brief","--guide")
        compact=json.loads(text)[0]["state_access"];self.assertIn("omitted",compact);self.assertIn("mutation",compact)
        p,text=self.run_cli("describe","HistoryChart","--brief","--state_access")
        deep=json.loads(text)[0]["state_access"];self.assertIn("properties",deep);self.assertNotIn("omitted",deep)
        p,text=self.run_cli("describe","ui.row","--guide")
        row=json.loads(text)[0];self.assertEqual(row["guide_kind"],"recipe");self.assertIn("app.run()",row["guide"]);self.assertIn("limitations",row)
        p,text=self.run_cli("describe","ui.row","--brief","--guide")
        row=json.loads(text)[0];self.assertEqual(row["guide_kind"],"fragment");self.assertNotIn("app.run()",row["guide"])
        p,text=self.run_cli("describe","ui.row","--contract")
        full=json.loads(text)[0];self.assertIn("style",full);self.assertIn("interaction",full)

    def test_dedup_order_unknown_isolation(self):
        p,text=self.run_cli("describe","Series","series.Series","ui.row","row","notAThing","ui.row","terminal_nope")
        rows=json.loads(text)
        self.assertEqual([r["name"] for r in rows if "error" not in r],["series.Series","row"])
        invalid=[r for r in rows if r.get("error")=="unknown"];self.assertEqual(len(invalid),2)
        self.assertTrue(all("suggestions" in r for r in invalid));self.assertEqual(len(rows),4)
        self.assertTrue(any("terminal" in item.casefold() for item in rows[-1]["suggestions"]))


    def test_internal_navigation_actions_are_transport_not_user_verbs(self):
        from wire import UI_ACTIONS, INTERNAL_UI_ACTIONS, parse
        self.assertEqual(INTERNAL_UI_ACTIONS,("__navigation","__navigate"))
        self.assertTrue(all(not verb.startswith("__") for verb in UI_ACTIONS))
        for action in INTERNAL_UI_ACTIONS:
            cmd=parse(["ui",action,"--include-hidden"])
            self.assertEqual(cmd["action"],action)
            self.assertEqual(cmd["op"],"ui")
            self.assertTrue(cmd["include_hidden"])
        cmd=parse(["ui","__navigate","mode","detail"]);self.assertEqual((cmd["target"],cmd["value"]),("mode","detail"))
        from wire import CliError
        with self.assertRaises(CliError) as caught:parse(["ui","__not_a_transport_action","x"])
        self.assertEqual(caught.exception.code,"unknown_ui_action");self.assertFalse(any(v.startswith("__") for v in caught.exception.allowed))


class CliErrors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix="corig-b12-errors-",ignore_cleanup_errors=True)
        cls.home=Path(cls.tmp.name);cls.env=clean_env(cls.home);cls.exe=KIT/"corig.exe"
        cls.app_file=cls.home/"fixture_controls.py"
        cls.app_file.write_text('from corig import App, ui\napp=App("B9 controls",theme_switch=False)\n'
            'gain=ui.number("Gain",name="gain",value=2.0,min=0,max=10)\n'
            'mode=ui.select("Mode",{"auto":"Auto","step":"Step"},name="mode")\n'
            'note=ui.text("备注",name="note",value="正常")\n'
            'start=ui.button("Start",name="start")\n'
            'app.show(ui.column(gain,mode,note,start))\napp.run()\n',"utf8")
        p=subprocess.run([str(cls.exe),"run",str(cls.app_file),"--hidden"],capture_output=True,env=cls.env,cwd=cls.home,timeout=35)
        assert p.returncode==0,(p.stdout,p.stderr)
        cls.app=json.loads(p.stdout)["app"]

    @classmethod
    def tearDownClass(cls):
        subprocess.run([str(cls.exe),"stop","--app",cls.app],capture_output=True,env=cls.env,cwd=cls.home,timeout=15)
        cls.tmp.cleanup()

    def run_cli(self,*args,input=None,cwd=None,timeout=40):
        return subprocess.run([str(self.exe),*map(str,args)],input=input,capture_output=True,env=self.env,cwd=cwd or self.home,timeout=timeout)

    def cli_error(self,*args):
        p=self.run_cli(*args);self.assertEqual(p.stdout,b"","error stdout must stay pure")
        self.assertFalse(p.stderr.startswith(b"usage:"),p.stderr[:300])
        return p,json.loads(p.stderr.decode("utf-8"))

    def verify(self,steps_bytes,*,steps_arg="-",cwd=None):
        p=self.run_cli("verify",self.app_file,"--steps",steps_arg,"--size","960x540",input=steps_bytes if steps_arg=="-" else None,cwd=cwd)
        self.assertTrue(p.stdout);self.assertFalse(p.stderr.decode()[:20].startswith("usage:"))
        return p,json.loads(p.stdout.decode("utf-8-sig"))

    def test_offline_tree_vs_live_instance_and_unknown_verbs(self):
        p,e=self.cli_error("ui","tree","project")
        self.assertEqual(e["code"],"requires_running_instance");self.assertEqual(e["object"],"project")
        self.assertEqual(e["missing"],["--app ID of a running instance"]);self.assertTrue({"action","option","allowed","missing","correction"}<=set(e))
        self.assertIn("--app",e["error"]);self.assertIn("corig ui review project --quick",e["correction"])
        p,e=self.cli_error("ui","review","--app",self.app)
        self.assertEqual(e["code"],"offline_action_with_instance");self.assertIn("project path",e["missing"][0])
        p,e=self.cli_error("ui","capture","project","--app",self.app)
        self.assertEqual(e["code"],"offline_action_with_instance")
        p,e=self.cli_error("ui","capture","project")
        self.assertEqual(e["code"],"missing_output");self.assertEqual(e["option"],"--output")
        # Packaged native dispatch explains unknown verbs from the actual control kind.
        p,e=self.cli_error("ui","set_value","gain","3","--app",self.app)
        self.assertEqual(e["code"],"unknown_ui_action");self.assertEqual(e["object"],"gain");self.assertEqual(e["kind"],"number");self.assertEqual(e["app"],self.app)
        self.assertEqual(e["action"],"set_value");self.assertIn("set",e["allowed"]);self.assertNotIn("click",e["allowed"]);self.assertNotIn("set_value",e["allowed"])
        self.assertEqual(e["correction"],f"corig ui explain gain --app {self.app}");self.assertIn("missing",e)
        p,e=self.cli_error("ui","set_value","start","1","--app",self.app)
        self.assertEqual(e["code"],"unknown_ui_action");self.assertEqual(e["kind"],"button");self.assertIn("click",e["allowed"]);self.assertNotIn("set",e["allowed"]);self.assertNotIn("set_value",e["allowed"])
        p,e=self.cli_error("ui","set_value","mode","step","--app",self.app)
        self.assertEqual(e["code"],"unknown_ui_action");self.assertEqual(e["kind"],"select");self.assertTrue({"set","select"}<=set(e["allowed"]));self.assertNotIn("click",e["allowed"]);self.assertNotIn("set_value",e["allowed"])
        p,e=self.cli_error("ui","set_value","--app",self.app)
        self.assertEqual(e["code"],"unknown_ui_action");self.assertEqual(e["object"],"set_value");self.assertTrue({"tree","check","set","click"}<=set(e["allowed"]));self.assertEqual(e["correction"],f"corig ui tree --app {self.app}")
        p,e=self.cli_error("ui","set_value","composite:nope","x","--app",self.app)
        self.assertEqual(e["code"],"unknown_control");self.assertEqual(e["object"],"composite:nope");self.assertEqual(e["app"],self.app)
        self.assertIn(f"corig ui tree --app {self.app}",e["allowed"]);self.assertIn(f"corig ui explain CONTROL_ID --app {self.app}",e["allowed"]);self.assertIn("corig list",e["allowed"]);self.assertEqual(e["correction"],f"corig ui tree --app {self.app}")
        self.assertIn("gain",e["available"]);self.assertIn("suggestions",e)
        p,e=self.cli_error("ui","click","no_such_control","--app",self.app)
        self.assertEqual(e["code"],"ui_action_failed");self.assertEqual(e["object"],"no_such_control")
        self.assertEqual(e["correction"],f"corig ui explain no_such_control --app {self.app}");self.assertEqual(e["app"],self.app);self.assertNotIn("INSTANCE_ID",json.dumps(e));self.assertIn("allowed",e)
        p=self.run_cli("ui","set","gain","3","--app",self.app);self.assertEqual(p.returncode,0,p.stderr);self.assertTrue(json.loads(p.stdout)["ok"])
        p=self.run_cli("ui","tree","--app",self.app);self.assertEqual(p.returncode,0,p.stderr);self.assertFalse(p.stderr)
        tree=json.loads(p.stdout);self.assertIn("gain",[c["id"] for c in tree["controls"]])
        p=self.run_cli("ui","tree","project",cwd=self.home);self.assertNotEqual(p.returncode,0)
        p=self.run_cli("ui","tree","project");self.assertEqual(p.returncode,1)

    def test_invalid_instance_and_composite_target(self):
        p,e=self.cli_error("status","--app","ffffffffffffffff")
        self.assertEqual(e["code"],"instance_not_found");self.assertEqual(e["object"],"ffffffffffffffff")
        self.assertEqual(e["option"],"--app");self.assertIn("corig list",e["allowed"]);self.assertIn("missing",e)
        p,e=self.cli_error("status","--app","not-hex")
        self.assertEqual(e["code"],"invalid_instance_id");self.assertEqual(e["object"],"not-hex")
        p,e=self.cli_error("status","--app",self.app,"--app",self.app)
        self.assertEqual(e["code"],"duplicate_instance_selector")
        p,e=self.cli_error("ui","click","composite:nope","--app",self.app)
        self.assertEqual(e["code"],"composite_unregistered_target");self.assertIn("composite.unregistered_target",e["error"])
        self.assertEqual(e["object"],"composite:nope");self.assertIn("allowed",e);self.assertIn("missing",e);self.assertIn("correction",e)
        self.assertIn("composite:nope",e["correction"])
        p=self.run_cli("observe","--app","ffffffffffffffff");self.assertEqual(p.returncode,1);self.assertEqual(p.stdout,b"")
        self.assertEqual(json.loads(p.stderr)["code"],"instance_not_found")

    def test_pages_all_traverses_native_internal_navigation(self):
        project=self.home/"navigation_pages";project.mkdir()
        entry=project/"main.py"
        entry.write_text('from corig import App, ui\n'
            'app=App("B9 navigation",theme_switch=False,window=ui.window(width=960,height=540))\n'
            'mode=ui.segmented("Mode",{"overview":"Overview","detail":"Detail"},name="mode",value="overview")\n'
            'a=ui.value("Overview value",name="overview_value",value="overview")\n'
            'b=ui.value("Detail value",name="detail_value",value="detail")\n'
            'pages=ui.modes({"overview":ui.column(a,ui.text("Memo",name="overview_note",value="正常")),'
            '"detail":ui.column(b,ui.text("Memo",name="detail_note",value="详情"))},current=lambda:mode.value)\n'
            'app.show(ui.column(mode,pages))\napp.run()\n',"utf8")
        # Native CORIG_SCOPE-unset fast channel and the scoped/development CLI route
        # must both forward traversal's internal navigation verbs.
        for label,scope in (("native",None),("scoped","b9-navigation-regression")):
            env=dict(self.env)
            if scope:env["CORIG_SCOPE"]=scope
            else:env.pop("CORIG_SCOPE",None)
            output=self.home/("navigation_review_"+label)
            p=subprocess.run([str(self.exe),"verify",str(entry),"--fresh","--pages","all","--size","960x540","--output",str(output)],capture_output=True,env=env,cwd=self.home,timeout=60)
            self.assertEqual(p.returncode,0,(label,p.stderr.decode("utf8","replace")[:1500]))
            self.assertFalse(p.stderr.decode("utf8","replace").startswith("usage:"));result=json.loads(p.stdout.decode("utf-8"))
            self.assertTrue(result["ok"],(label,result.get("failures")));self.assertEqual(result["failures"],[]);self.assertEqual(result.get("errors"),[])
            self.assertEqual(result["verdict"],"passed");self.assertEqual(result.get("errors_count",0),0)
            self.assertNotIn("Unknown ui action",json.dumps(result));self.assertFalse(result.get("unverified"),(label,result.get("unverified_reasons")))
            self.assertLess(len(p.stdout),4096)
            self.assertNotIn("usability",result)
            self.assertNotIn("advice",result)
            for child in result["reports"]:
                self.assertNotIn("panel_diagnostics",child)
            detail=subprocess.run([str(self.exe),"verify",str(entry),"--evidence",str(output),"--details"],
                                  capture_output=True,env=env,cwd=self.home,timeout=30)
            self.assertEqual(detail.returncode,0,detail.stdout[:400])
            full=json.loads(detail.stdout)
            self.assertEqual(full["executed"],0)
            self.assertIn("measurements",full)
            self.assertNotIn("usability",full)
            self.assertNotIn("advice",full)
            self.assertNotIn("business_complete",full.get("coverage_layers",{}))
            short=subprocess.run([str(self.exe),"verify",str(entry),"--evidence",str(output),"--summary-only"],
                                 capture_output=True,env=env,cwd=self.home,timeout=30)
            self.assertEqual(short.returncode,0,short.stdout[:400])
            proof=json.loads(short.stdout)
            self.assertEqual(proof["reports"],[])
            self.assertEqual(proof["report_mode"],"issues")
            self.assertLess(len(short.stdout),2048)
            self.assertEqual(proof["source_sha256"],full["source_sha256"])
            for key in ("verdict","complete","failed","issue_count","source_sha256","unverified","not_covered"):
                self.assertEqual(result[key],full[key])
            pages={page["id"]:page for page in result.get("visited_pages",[]) if isinstance(page,dict)}
            self.assertTrue(any(page.get("kind")=="mode" and page.get("label")=="detail" for page in pages.values()),(label,pages))
            self.assertGreaterEqual(result["reports"][0]["pages"],3)
        p=self.run_cli("ui","set_value","--app",self.app);self.assertNotIn("__navigation",p.stderr.decode("utf8"))

    def test_long_steps_keep_an_index_and_complete_evidence(self):
        raw=json.dumps([["state","note.value","正常"]]*30).encode()
        p,proof=self.verify(raw)
        self.assertEqual(p.returncode,0,p.stdout[:350])
        child=proof["reports"][0]
        self.assertEqual(child["steps_count"],30)
        self.assertEqual(len(child["steps"]),3)
        self.assertIn("--details",child["steps_detail"])
        p=self.run_cli("verify",self.app_file,"--evidence",proof["evidence"],"--details")
        detail=json.loads(p.stdout)
        self.assertEqual(detail["executed"],0)
        self.assertEqual(len(detail["reports"][0]["steps"]),30)

    def test_steps_utf8_bom_deep_and_relative_path(self):
        for name in ("steps_plain.json","steps_bom.json"):
            raw=FIXTURE_STEPS[name];fixture_file=self.home/name;fixture_file.write_bytes(raw)
            p,x=self.verify(raw);self.assertEqual(p.returncode,0,x.get("failures") or x.get("error_info"));self.assertEqual(x["verdict"],"passed")
            p,x=self.verify(None,steps_arg=fixture_file);self.assertEqual(p.returncode,0,x.get("failures") or x.get("error_info"));self.assertEqual(x["verdict"],"passed")
        p,x=self.verify(None,steps_arg="no_such_steps.json",cwd=self.home)
        self.assertEqual(p.returncode,1);info=x["error_info"];self.assertEqual(info["code"],"steps_read_error")
        self.assertEqual(info["base"],str(self.home));self.assertEqual(Path(info["resolved"]),self.home.resolve()/"no_such_steps.json")
        self.assertIn(str(self.home),x["failures"][0]["error"]);self.assertIn("resolved to",x["failures"][0]["error"])
        special=FIXTURE_STEPS["steps_special.json"]
        p,x=self.verify(special);self.assertEqual(p.returncode,0,(x.get("failures"),x.get("error_info")));self.assertEqual(x["verdict"],"passed")
        # The same literal bytes passed as a FILE must be accepted as well.
        special_file=self.home/"special.json";special_file.write_bytes(special)
        p,x=self.verify(None,steps_arg=special_file);self.assertEqual(p.returncode,0,x.get("failures") or x.get("error_info"));self.assertEqual(x["verdict"],"passed")

    def test_steps_encoding_and_unknown_action(self):
        cases=[("steps_bad_utf8.json",{"steps_decode_error","steps_encoding_mismatch"}),("steps_gbk.json",{"steps_encoding_mismatch"}),("steps_utf16.json",{"steps_input_not_utf8"})]
        for name,codes in cases:
            p,x=self.verify(FIXTURE_STEPS[name]);self.assertEqual(p.returncode,1)
            info=x["error_info"];self.assertIn(info["code"],codes);message=x["failures"][0]["error"];self.assertIn("utf-8",message.casefold());self.assertIn("no steps were run",message.casefold())
            self.assertEqual(x["failures"][0]["code"],info["code"]);self.assertEqual(x["verdict"],"failed")
            self.assertNotIn("steps_sha256",x.get("reports",[{}])[0]) # rejected before staging
        unknown=json.dumps([["set_value","gain",3]]).encode("utf8")
        p,x=self.verify(unknown);self.assertEqual(p.returncode,1);info=x["error_info"]
        self.assertEqual(info["code"],"steps_invalid_steps");self.assertIn("unknown action 'set_value'",x["failures"][0]["error"])
        p,x=self.verify(b"[NaN]");self.assertEqual(x["error_info"]["code"],"steps_invalid_steps");self.assertIn("non-finite",x["failures"][0]["error"])
        p=self.run_cli("verify",self.app_file,"--steps","missing.json");self.assertEqual(p.returncode,1)
        p=self.run_cli("verify",self.app_file,"--steps","missing.json","--size","960x540")
        self.assertEqual(p.returncode,1);self.assertEqual(json.loads(p.stdout)["error_info"]["code"],"steps_read_error")


@unittest.skipUnless(os.name=="nt","PowerShell entry checks run on Windows")
class CompositeNativeDiagnostics(unittest.TestCase):
    """P1: real built-in composite targets through native CR6 and scoped CLI routes."""
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix="corig-b12-composite-",ignore_cleanup_errors=True)
        cls.home=Path(cls.tmp.name);cls.exe=KIT/"corig.exe"
        cls.fixture=cls.home/"composite_fixture.py"
        cls.fixture.write_text('from corig import App, ui\n'
            'from corig.resources.serial import Serial\n'
            'from corig.traffic import Loopback, Terminal\n'
            'app=App("B9 composite diagnostics",theme_switch=False)\n'
            'port=Serial(simulation=Loopback() if app.mode!="live" else None)\n'
            'model=Terminal(port)\n'
            'model.rx.configure(mode="text",codec="utf-8")\n'
            'model.tx.configure(mode="text",codec="utf-8",ending="\\r\\n")\n'
            'app.show(ui.terminal(port,model=model))\napp.run()\n',"utf8")
        cls.routes=[]
        for label,scope in (("native",None),("scoped","b9-composite-diagnostics")):
            env=clean_env(cls.home/label)
            if scope:env["CORIG_SCOPE"]=scope
            proc=subprocess.run([str(cls.exe),"run",str(cls.fixture),"--hidden","--demo","--offline-key","b9-"+label],capture_output=True,env=env,cwd=cls.home,timeout=40)
            assert proc.returncode==0,(label,proc.stdout,proc.stderr)
            cls.routes.append((label,env,json.loads(proc.stdout)["app"]))

    @classmethod
    def tearDownClass(cls):
        for label,env,app in cls.routes:
            subprocess.run([str(cls.exe),"stop","--app",app],capture_output=True,env=env,cwd=cls.home,timeout=15)
        cls.tmp.cleanup()

    def run_cli(self,env,*args):
        return subprocess.run([str(self.exe),*map(str,args)],capture_output=True,env=env,cwd=self.home,timeout=40)

    def tree(self,env,app):
        proc=self.run_cli(env,"ui","tree","--app",app);self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertEqual(proc.stderr,b"");return json.loads(proc.stdout)

    def test_tree_projection(self):
        for label,env,app in self.routes:
            with self.subTest(route=label):
                full=self.tree(env,app)
                part=self.run_cli(env,"ui","tree","--app",app,"--summary-only","--slice","0","1")
                self.assertEqual(part.returncode,0,part.stdout[:500])
                rows=json.loads(part.stdout)["composites"]
                self.assertEqual(rows["total"],len(full["composites"]))
                self.assertEqual(rows["items"][0]["id"],full["composites"][0]["id"])

    def test_unknown_verb_uses_actual_composite_actions_both_routes(self):
        from wire import UI_ACTIONS
        for label,env,app in self.routes:
            with self.subTest(route=label):
                before=self.tree(env,app);rows={row["id"]:row for row in before["composites"]}
                self.assertGreaterEqual(len(rows),10)
                self.assertTrue({"composite:serial:port:connect","composite:terminal:terminal:message","composite:serial:port:status"}<=set(rows),list(rows))
                for target in ("composite:serial:port:connect","composite:terminal:terminal:message","composite:serial:port:status"):
                    actions=[]
                    for item in rows[target].get("actions",[]):
                        name=item if isinstance(item,str) else item.get("name")
                        if isinstance(name,str) and name not in actions:actions.append(name)
                    actions.extend(name for name in ("explain","reveal") if name not in actions)
                    proc=self.run_cli(env,"ui","set_value",target,"sentinel","--app",app)
                    self.assertEqual(proc.returncode,1,(label,target,proc.stderr[:500]));self.assertEqual(proc.stdout,b"")
                    self.assertFalse(proc.stderr.startswith(b"usage:"));error=json.loads(proc.stderr.decode("utf8"))
                    self.assertEqual(error["code"],"unknown_ui_action");self.assertEqual(error["object"],target)
                    self.assertEqual(error["allowed"],actions);self.assertEqual(error["app"],app)
                    self.assertEqual(error["action"],"set_value");self.assertNotIn("set_value",error["allowed"])
                    self.assertNotIn("__navigation",error["allowed"]);self.assertNotIn("__navigate",error["allowed"])
                    self.assertNotEqual(error["allowed"],list(UI_ACTIONS))
                    self.assertEqual(error["correction"],f"corig ui explain {target} --app {app}")
                    self.assertNotIn("INSTANCE_ID",json.dumps(error));self.assertEqual(error.get("component"),rows[target].get("component"));self.assertEqual(error.get("slot"),rows[target].get("slot"))
                proc=self.run_cli(env,"ui","set_value","composite:nope","x","--app",app)
                self.assertEqual(proc.returncode,1);self.assertEqual(proc.stdout,b"");missing=json.loads(proc.stderr.decode("utf8"))
                self.assertEqual(missing["code"],"unknown_control");self.assertEqual(missing["object"],"composite:nope");self.assertEqual(missing["app"],app)
                self.assertEqual(missing["correction"],f"corig ui tree --app {app}")
                self.assertTrue(any("composite:serial:port:connect" in item for item in missing["available"]));self.assertTrue(missing["suggestions"])
                after=self.tree(env,app)
                self.assertEqual(after["revision"],before["revision"]);self.assertEqual(after["controls"],before["controls"]);self.assertEqual(after["composites"],before["composites"])

    def test_prefixed_composite_errors_are_normalized_to_exact_codes(self):
        from wire import serialize, UI_ACTIONS
        # Browser/WebView wraps native errors with "Error: "; the nested code is authoritative.
        target="composite:parameter_grid:probe_grid:row:voltage:value"
        raw="Error: composite.invalid_arguments: "+target+": Invalid input"
        meta,data=serialize({"op":"ui","action":"set","target":target},{"error":raw})
        self.assertEqual(meta[:1],b"!");self.assertIsNone(data);diag=json.loads(meta[1:].decode("utf8"))
        self.assertEqual(diag["code"],"composite_invalid_arguments");self.assertEqual(diag["object"],target)
        self.assertEqual(diag["error"],"composite.invalid_arguments: "+target+": Invalid input")
        self.assertEqual(diag["action"],"set");self.assertEqual(diag["composite_error"],"invalid_arguments")
        self.assertEqual(diag["allowed"],["corig ui tree --app INSTANCE_ID"]);self.assertNotEqual(diag["allowed"],list(UI_ACTIONS))
        self.assertEqual(diag["missing"],["a valid input value for this composite action"])
        self.assertEqual(diag["correction"],"corig ui explain "+target+" --app INSTANCE_ID")
        # A structured generic envelope still yields the precise composite code and keeps real context.
        real="0123456789abcdef"
        meta,_=serialize({"op":"ui","action":"set","target":target},{"error":raw,"code":"ui_action_failed","object":target,"allowed":[f"corig ui tree --app {real}"],"correction":f"corig ui tree --app {real}","app":real,"action":"set","missing":[]})
        diag=json.loads(meta[1:].decode("utf8"));self.assertEqual(diag["code"],"composite_invalid_arguments");self.assertEqual(diag["object"],target)
        self.assertEqual(diag["allowed"],[f"corig ui tree --app {real}"]);self.assertEqual(diag["app"],real);self.assertEqual(diag["missing"],["a valid input value for this composite action"])
        target="composite:serial:port:connect"
        meta,_=serialize({"op":"ui","action":"set","target":target},{"error":"Error: composite.unsupported_action: "+target+": supported: click"})
        diag=json.loads(meta[1:].decode("utf8"));self.assertEqual(diag["code"],"composite_unsupported_action");self.assertEqual(diag["object"],target);self.assertEqual(diag["allowed"],["click","explain","reveal"])
        for label,env,app in self.routes:
            with self.subTest(route=label):
                before=self.tree(env,app);target="composite:serial:port:baudrate"
                proc=self.run_cli(env,"ui","set",target,"not-a-number","--app",app)
                self.assertEqual(proc.returncode,1,(label,proc.stderr[:500]));self.assertEqual(proc.stdout,b"");self.assertFalse(proc.stderr.startswith(b"usage:"))
                diag=json.loads(proc.stderr.decode("utf8"));self.assertEqual(diag["code"],"composite_invalid_arguments")
                self.assertEqual(diag["object"],target);self.assertEqual(diag["app"],app);self.assertEqual(diag["action"],"set")
                self.assertEqual(diag["error"],"composite.invalid_arguments: "+target+": Invalid input")
                self.assertTrue(diag["error"].startswith("composite.invalid_arguments:"));self.assertFalse(diag["error"].startswith("Error:"))
                self.assertEqual(diag["allowed"],[f"corig ui tree --app {app}"]);self.assertNotEqual(diag["allowed"],list(UI_ACTIONS))
                self.assertEqual(diag["missing"],["a valid input value for this composite action"])
                self.assertEqual(diag["correction"],f"corig ui explain {target} --app {app}")
                self.assertNotIn("INSTANCE_ID",json.dumps(diag));after=self.tree(env,app)
                self.assertEqual(after["revision"],before["revision"]);self.assertEqual(after["controls"],before["controls"]);self.assertEqual(after["composites"],before["composites"])


class PowerShellSteps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix="corig-b12-ps-",ignore_cleanup_errors=True)
        cls.home=Path(cls.tmp.name);cls.env=clean_env(cls.home);cls.exe=KIT/"corig.exe"
        cls.app_file=cls.home/"fixture_controls.py"
        cls.app_file.write_text('from corig import App, ui\napp=App("B9 PowerShell",theme_switch=False)\n'
            'gain=ui.number("Gain",name="gain",value=2.0,min=0,max=10)\n'
            'note=ui.text("备注",name="note",value="正常")\napp.show(ui.column(gain,note))\napp.run()\n',"utf8")
        cls.shells=[p for p in (shutil.which("powershell.exe"),shutil.which("pwsh")) if p]
        assert len(cls.shells)>=1,"no PowerShell host found"

    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    def ps_run(self,shell,raw):
        """Actual PowerShell host launches CLI with raw stdin redirected from bytes."""
        self.__class__.counter=getattr(self.__class__,"counter",0)+1
        stem=f"in-{self.__class__.counter}"
        src=self.home/(stem+".bin");src.write_bytes(raw)
        out=self.home/(stem+".out");err=self.home/(stem+".err")
        args=f'verify "{self.app_file}" --steps - --size 960x540'
        script=("$ErrorActionPreference='Stop';"
          f"$p=Start-Process -FilePath '{self.exe}' -ArgumentList '{args}' -RedirectStandardInput '{src}' -RedirectStandardOutput '{out}' -RedirectStandardError '{err}' -Wait -PassThru -NoNewWindow;"
          f"$o=[IO.File]::ReadAllText('{out}',[Text.Encoding]::UTF8);$e=[IO.File]::ReadAllText('{err}',[Text.Encoding]::UTF8);"
          "[Console]::Out.Write($o);[Console]::Error.Write($e);exit $p.ExitCode")
        return subprocess.run([shell,"-NoProfile","-NonInteractive","-Command",script],capture_output=True,env=self.env,cwd=self.home,timeout=60)

    def pipeline(self,shell,path):
        script=("$ErrorActionPreference='Stop';$enc=New-Object System.Text.UTF8Encoding($false);"
                "$OutputEncoding=$enc;[Console]::OutputEncoding=$enc;"
                f"$out=Get-Content -Raw -Encoding UTF8 -LiteralPath '{path}' | & '{self.exe}' verify '{self.app_file}' --steps - --size 960x540;"
                "$code=$LASTEXITCODE;[Console]::Out.Write(($out -join [Environment]::NewLine));exit $code")
        return subprocess.run([shell,"-NoProfile","-NonInteractive","-Command",script],capture_output=True,env=self.env,cwd=self.home,timeout=60)

    def test_powershell_pipeline_and_raw_encodings(self):
        plain=FIXTURE_STEPS["steps_plain.json"];bom=FIXTURE_STEPS["steps_bom.json"]
        bad=FIXTURE_STEPS["steps_bad_utf8.json"];special=FIXTURE_STEPS["steps_special.json"]
        plain_path=self.home/"pipeline_steps.json";plain_path.write_bytes(plain)
        for shell in self.shells:
            with self.subTest(shell=Path(shell).name):
                p=self.pipeline(shell,plain_path)
                self.assertEqual(p.returncode,0,(shell,p.stdout[:300],p.stderr[:700]))
                result=json.loads(p.stdout.decode("utf-8-sig"));self.assertEqual(result["verdict"],"passed")
                for raw in (plain,bom,special):
                    p=self.ps_run(shell,raw);self.assertEqual(p.returncode,0,(shell,p.stdout[:500],p.stderr[:900]))
                    result=json.loads(p.stdout.decode("utf-8-sig"));self.assertEqual(result["verdict"],"passed")
                p=self.ps_run(shell,bad);self.assertEqual(p.returncode,1,(shell,p.stdout[:200],p.stderr[:400]))
                result=json.loads(p.stdout.decode("utf-8-sig"))
                self.assertIn(result["error_info"]["code"],{"steps_decode_error","steps_encoding_mismatch"})
                self.assertIn("UTF-8",result["failures"][0]["error"])
                self.assertEqual(p.stderr,b"")


if __name__=="__main__":
    unittest.main(verbosity=2)
