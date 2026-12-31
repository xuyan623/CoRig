"""Exercise real workspace setup without starting a model or submitting a prompt."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace

import run
import sys
import subprocess
import tomllib



def check_policy_gate(policy):
    """A registry being populated may wait; a changed task policy must never pass."""
    from permissions import policy_loaded
    def loaded(rows):
        return policy_loaded([dict(id="build",permissions=rows)],policy)
    allow=dict(action="*",resource="*",effect="allow")
    assert not policy_loaded([],policy) and not loaded([allow])
    assert loaded([allow,*policy,policy[0]])
    for altered in (policy[:-1], [policy[0],*reversed(policy[1:])], [*policy,allow],
                    [*policy,dict(allow,effect="ask")]):
        try:
            loaded(altered)
        except ValueError:
            continue
        raise AssertionError("Unexpected build permissions accepted")


def rejected(args):
    """Invalid choices must fail before allocating a batch."""
    try:
        run.create(args)
    except SystemExit:
        return
    raise AssertionError(args)


def insert_tool(connection,session,name,state,created,updated):
    payload=dict(name=name,state=state)
    connection.execute("INSERT INTO session_part VALUES (?,?,?,?,?)",
                       (session,"tool",json.dumps(payload,ensure_ascii=False),created,updated))


with TemporaryDirectory(prefix="corig-lab-",dir=Path(__file__).resolve().parents[2]/"build/tmp") as tmp:
    root = Path(tmp)
    args = SimpleNamespace(tasks=run.HERE/"tasks.toml", only=None, repeat=1, root=root/"all")
    all_rows = json.loads((run.create(args)/"tasks.json").read_text("utf8"))["tasks"]
    rejected(SimpleNamespace(**vars(args),black_box=True))
    assert run.DEFAULT_JOBS == 8 and run.MAX_JOBS == 16
    assert len(all_rows) == 22 and sum(not t["profile"] for t in all_rows)==6
    assert {t["profile"] for t in all_rows} == {"","quick","tool","portable","product"}
    assert sum(bool(t["sources"]) for t in all_rows)==3
    catalog=[task for name in ("tasks.toml","explore.toml")
             for task in tomllib.loads((run.HERE/name).read_text("utf-8-sig"))["task"]]
    assert len(catalog)==24
    for task in catalog:
        assert not any(word in task["prompt"] for word in
                       ("CoRig","验证","截图","界面设计","响应式","宽窄","技能","测评","测试","检查","AGENTS","使用策略"))
    template=(run.HERE/"AGENTS.template.md").read_text("utf8")
    assert template.startswith("# 工作环境\n") and "\n# 使用反馈\n" in template
    assert "该限制只约束实际执行与验证，不改变或缩减产品功能要求" in template
    assert "功能要求以任务消息为准" in template
    assert not any(word in template for word in
                   ("界面","布局","截图","响应式","宽窄","策略","验证步骤","验证方法","优先复用","美观","视觉","先读","测试","检查"))
    # The default selector is frozen as real model and effort fields.
    assert run.MODEL == "opencode-go/muse-ember-1.1#max"
    assert run.resolve_model() == ("opencode-go/muse-ember-1.1", "max")
    assert run.resolve_model("acme/model#high") == ("acme/model", "high")
    assert run.resolve_model("acme/model") == ("acme/model", None)
    assert run.resolve_model(None, "low") == ("opencode-go/muse-ember-1.1", "low")
    assert run.resolve_model(run.MODEL) == ("opencode-go/muse-ember-1.1", "max")
    assert run.resolve_model("opencode-go/deepseek-v4.1-flash#max") == ("opencode-go/deepseek-v4.1-flash", "max")
    assert run.resolve_model("opencode-go/deepseek-v4.1-flash", "max") == ("opencode-go/deepseek-v4.1-flash", "max")
    for model, effort in ((run.MODEL, "low"), ("bad", None), ("acme/model#high", "low"), ("acme/model", "bad tier")):
        try:
            run.resolve_model(model, effort)
        except ValueError:
            pass
        else:
            raise AssertionError((model, effort))
    for snapshot in (dict(model=run.MODEL), dict(model="acme/model#max", effort="max"),
                     dict(model="acme/model", effort="bad tier")):
        try:
            run.frozen_selector(snapshot)
        except ValueError:
            pass
        else:
            raise AssertionError(snapshot)
    assert run.frozen_selector(dict(model="acme/model", effort="max")) == "acme/model#max"
    assert run.frozen_selector(dict(model="acme/model", effort=None)) == "acme/model"
    assert run.frozen_selector(dict(model="opencode-go/deepseek-v4.1-flash", effort="max")) == "opencode-go/deepseek-v4.1-flash#max"
    custom_args = SimpleNamespace(tasks=run.HERE/"tasks.toml", only="meter", repeat=1,
                                  root=root/"custom", model="acme/other-model#high", effort=None)
    custom = run.create(custom_args)
    custom_state = json.loads((custom/"tasks.json").read_text("utf8"))
    assert (custom_state["model"], custom_state["effort"]) == ("acme/other-model", "high")
    custom_spec = run.prepare(custom, custom_state["tasks"][0], custom_state["instructions"],
                              model=custom_state["model"], effort=custom_state["effort"])
    assert custom_spec["args"][custom_spec["args"].index("--model")+1] == "acme/other-model#high"
    assert custom_spec["args"][-1] == custom_state["tasks"][0]["prompt"]
    flash_args = SimpleNamespace(tasks=run.HERE/"tasks.toml", only="meter", repeat=1,
                                 root=root/"flash", model="opencode-go/deepseek-v4.1-flash", effort="max")
    flash_state = json.loads((run.create(flash_args)/"tasks.json").read_text("utf8"))
    assert (flash_state["model"], flash_state["effort"]) == ("opencode-go/deepseek-v4.1-flash", "max")
    # Runtime directories and per-task config stay outside every task workspace.
    probe=root/"isolated/001-meter"
    probe.mkdir(parents=True)
    probe_env=dict(os.environ)
    place=run.candidate.isolate(probe,probe_env)
    assert place==root/"isolated/.runtime/001-meter"
    assert run.candidate.isolate(probe,probe_env)==place
    for key,suffix in (("HOME","home"),("USERPROFILE","home"),("APPDATA","appdata"),
                       ("LOCALAPPDATA","localappdata"),("XDG_CONFIG_HOME","config"),
                       ("XDG_CACHE_HOME","cache"),
                       ("XDG_STATE_HOME","state"),("TMP","tmp"),("TEMP","tmp"),("TMPDIR","tmp"),
                       ("CORIG_DATA","data")):
        assert Path(probe_env[key])==place/suffix
    assert probe_env["HOMEDRIVE"]+probe_env["HOMEPATH"]==str(place/"home")
    assert probe_env["PYTHONDONTWRITEBYTECODE"]=="1"
    assert not (probe/".opencode").exists()
    rejected(SimpleNamespace(tasks=run.HERE/"tasks.toml", only="meter", repeat=1,
                             root=root/"invalid-model", model="acme/other#high", effort="low"))
    assert not (root/"invalid-model").exists()
    # Two tasks repeated must rotate arm order in later rounds, not repeat the same order.
    sample = [dict(id="001-scope", prompt="a"), dict(id="002-csv", prompt="b")] * 2
    scheduled = run.schedule_comparison(sample, 2)
    assert [t["arm"] for t in scheduled] == list("ABCBCABCACAB")
    assert len({t["session"] for t in scheduled}) == 12
    for task_id in ("scope", "csv"):
        for round_number in (1, 2):
            arms = [t["arm"] for t in scheduled if t["id"].endswith("-"+task_id) and t["repeat"] == round_number]
            assert sorted(arms) == ["A", "B", "C"]
    assert [t["arm"] for t in scheduled if t["repeat"] == 2 and t["id"].endswith("-scope")] != ["A", "B", "C"]
    combined=next(t for t in all_rows if t["id"].endswith("-combine"))
    assert set(combined["sources"])=={"thermometer","supply"}
    args.root = root/"selected"
    for args.only in ("", "serial,serial", "missing", "serial,"):
        rejected(args)
    assert not args.root.exists()
    args.only, args.repeat = "scope, csv", 2
    batch = run.create(args)
    state = json.loads((batch/"tasks.json").read_text("utf8"))
    tasks = state["tasks"]
    assert [t["id"] for t in tasks] == ["001-scope","002-csv","003-scope","004-csv"]
    assert len({t["session"] for t in tasks}) == 4
    previous = os.environ.get("CORIG_SCOPE")
    for task in (tasks[0], tasks[2]):
        spec = run.prepare(batch, task, state["instructions"])
        assert spec["env"]["CORIG_SCOPE"] == task["session"]
        assert "--standalone" in spec["args"] and spec["args"][-1] == task["prompt"]
        assert spec["args"][spec["args"].index("--model")+1] == run.MODEL
        instructions=(spec["cwd"]/"AGENTS.md").read_text("utf8")
        assert "指定技能：corig。" in instructions and "CoRig profile: tool" in instructions
        runtime = spec["cwd"].parent/".runtime"/spec["cwd"].name
        assert runtime.is_dir() and all((runtime/area).is_dir() for area in
                                        ("home","appdata","localappdata","config","cache","state","tmp","data"))
        for key,suffix in (("HOME","home"),("USERPROFILE","home"),("APPDATA","appdata"),
                           ("LOCALAPPDATA","localappdata"),("XDG_CONFIG_HOME","config"),
                           ("XDG_CACHE_HOME","cache"),("XDG_STATE_HOME","state"),
                           ("TMP","tmp"),("TEMP","tmp"),("TMPDIR","tmp"),("CORIG_DATA","data")):
            assert Path(spec["env"][key])==runtime/suffix
        assert spec["env"]["HOMEDRIVE"]+spec["env"]["HOMEPATH"]==str(runtime/"home")
        assert spec["env"]["PYTHONDONTWRITEBYTECODE"]=="1"
        assert not any((spec["cwd"]/".opencode"/name).exists() for name in ("data","home","config"))
        policy = json.loads((spec["cwd"]/"opencode.json").read_text("utf8"))["permissions"]
        assert dict(action="edit",resource="AGENTS.md",effect="deny") in policy
        workspace = spec["cwd"].resolve().as_posix()
        allow_workspace = dict(action="edit",resource=workspace+"/*",effect="allow")
        check_policy_gate(policy)
        assert allow_workspace in policy and dict(action="edit",resource="?:/*",effect="deny") in policy
        for tail in ("/AGENTS.md","/*/AGENTS.md","/opencode.json*","/.opencode/*","/*/.opencode/*"):
            assert dict(action="edit",resource=workspace+tail,effect="deny") in policy
        assert policy.index(allow_workspace) < policy.index(dict(action="edit",resource=workspace+"/AGENTS.md",effect="deny"))
        assert dict(action="shell",resource="python -c*",effect="deny") in policy
        assert not any(row["action"]=="shell" and row["effect"]=="allow"
                       and row["resource"] in ("*","git *","powershell *","cmd *") for row in policy)
    assert os.environ.get("CORIG_SCOPE") == previous
    args.tasks, args.only, args.root = run.HERE/"explore.toml", None, root/"explore"
    batch = run.create(args)
    state = json.loads((batch/"tasks.json").read_text("utf8"))
    spec = run.prepare(batch, state["tasks"][0], state["instructions"])
    assert (spec["cwd"]/"AGENTS.md").read_text("utf8").strip() == state["instructions"]+"\n\n指定技能：corig。"
    runtime = spec["cwd"].parent/".runtime"/spec["cwd"].name
    for key,suffix in (("HOME","home"),("USERPROFILE","home"),("APPDATA","appdata"),
                       ("LOCALAPPDATA","localappdata"),("XDG_CONFIG_HOME","config"),
                       ("XDG_CACHE_HOME","cache"),("XDG_STATE_HOME","state"),
                       ("TMP","tmp"),("TEMP","tmp"),("TMPDIR","tmp"),("CORIG_DATA","data")):
        assert Path(spec["env"][key])==runtime/suffix
    assert spec["env"]["HOMEDRIVE"]+spec["env"]["HOMEPATH"]==str(runtime/"home")
    assert not any((spec["cwd"]/".opencode"/name).exists() for name in ("data","home","config"))
    # A finished, unlocked batch moves as a unit. A queued one remains available.
    run.archive(args.root)
    assert batch.is_dir()
    state["tasks"]=[dict(status="exited")]
    run.save(batch,state)
    with (batch/".lock").open("a+b") as lock:
        assert run.acquire(lock)
        run.archive(args.root)
        assert batch.is_dir()
    run.archive(args.root)
    assert not batch.exists() and (args.root/"archive"/batch.name/"tasks.json").is_file()
    # Retirement is opt-in, cannot follow external IDs or links, and protects the latest.
    from retire import retire
    from zipfile import ZipFile
    old=root/"archive/lab-20260101-000000"
    new=root/"archive/lab-20260102-000000"
    for path in (old,new):
        task=path/"001-test"
        task.mkdir(parents=True)
        (path/".lock").touch()
        (task/"main.py").write_text("print(42)")
        (task/"data.csv").write_bytes(b"real data")
        run.save(path,dict(tasks=[dict(id="001-test",status="exited")]))
    for relative, content in (("data/cache/browser/EBWebView/data_0",b"cache"),
                              ("data/cache/verification/hash/v-1/manifest.json",b'{"verdict":"passed"}'),
                              ("data/temp/probe.csv",b"a,b"),
                              ("home/.cache/opencode/opencode-pty.exe",b"binary"),
                              ("home/.local/state/opencode/pty/id/service.json",b"{}")):
        item=old/"001-test/.opencode"/relative
        item.parent.mkdir(parents=True,exist_ok=True)
        item.write_bytes(content)
    try:retire(new,True)
    except ValueError:pass
    else:raise AssertionError("Removed latest batch")
    assert not retire(old)["retired"] and (old/"001-test/main.py").exists()
    with (old/".lock").open("r+b") as lock:
        assert run.acquire(lock)
        try:retire(old,True)
        except ValueError:pass
        else:raise AssertionError("Removed locked batch")
    assert retire(old,True)["retired"] and not (old/"001-test").exists()
    with ZipFile(old/"sources.zip") as saved:
        assert saved.read("001-test/data.csv")==b"real data"
        assert saved.read("001-test/main.py")==b"print(42)"
        assert saved.read("001-test/.opencode/data/cache/verification/hash/v-1/manifest.json")==b'{"verdict":"passed"}'
        assert saved.read("001-test/.opencode/data/temp/probe.csv")==b"a,b"
        assert not any("cache/browser/" in name or "home/.cache/" in name or "home/.local/state/" in name
                       for name in saved.namelist())
    if len(sys.argv)>1:
        args.root=root/"candidate"
        args.tasks, args.only, args.repeat=run.HERE/"tasks.toml","combine,repair",1
        args.kit=Path(sys.argv[1])
        batch=run.create(args)
        state=json.loads((batch/"tasks.json").read_text("utf8"))
        spec=run.prepare(batch,state["tasks"][0],state["instructions"],state["kit"])
        runtime=spec["cwd"].parent/".runtime"/spec["cwd"].name
        assert Path(spec["env"]["XDG_CONFIG_HOME"])==runtime/"config"
        assert Path(spec["env"]["CORIG_DATA"])==runtime/"data"
        assert not (spec["cwd"]/".opencode/data").exists() and not (spec["cwd"]/".opencode/home").exists()
        assert (spec["cwd"]/".opencode/skills/corig/references/routes/tool.md").exists()
        installed=spec["cwd"]/".opencode/skills"
        assert state["tasks"][0]["discovered"]["sha256"]==run.candidate.baseline(args.kit/"skills")
        for file in (args.kit/"skills").rglob("*.md"):
            assert file.read_bytes()==(installed/file.relative_to(args.kit/"skills")).read_bytes()
        # The toolchain changes through the environment, never through extra coaching.
        assert (spec["cwd"]/"AGENTS.md").read_text("utf8").strip()==state["instructions"]+"\n\n指定技能：corig。"
        repair=run.prepare(batch,state["tasks"][1],state["instructions"],state["kit"])
        for task,settings in zip(state["tasks"],(spec,repair),strict=True):
            folder=settings["cwd"]
            for name, code in task["sources"].items():
                entry=folder/name/"main.py"
                assert entry.read_text("utf8")==code
                result=subprocess.run([args.kit.resolve()/"corig.exe","verify",entry,"--size","1010x623"],
                         cwd=folder,env=settings["env"],timeout=45,capture_output=True)
                report=json.loads(result.stdout)["reports"][0]
                assert report["pages"]>0
                # The repair fixture deliberately places the stop button outside the viewport.
                if name=="bench":
                    assert result.returncode==1 and "action_offscreen" in str(report),report
                else:
                    assert result.returncode==0,report
                assert not (folder/".opencode/data").exists() and not (folder/".opencode/home").exists()
                assert (folder.parent/".runtime"/folder.name/"data/cache/verification").is_dir()
        # WebView2 may release profile files shortly after the hidden host has exited.
        import time
        time.sleep(1)
        assert spec["args"][-1]==state["tasks"][0]["prompt"]
        config=json.loads((spec["cwd"]/"opencode.json").read_text("utf8"))
        assert config["skills"]["paths"]==[str(spec["cwd"]/".opencode/skills")]
        assert [r["resource"] for r in config["permissions"] if r["action"]=="external_directory" and r["effect"]=="allow"]==[args.kit.resolve().as_posix()+"/*"]
        assert str(args.kit.resolve())==spec["env"]["PATH"].split(os.pathsep)[0]
        spec.update(args=[sys.executable,"-B","-c","import time;time.sleep(15)"])
        child=run.candidate.launch(spec)
        assert child.poll() is None
        run.freeze_jobs([child],True)
        run.freeze_jobs([child],False)
        assert run.active_elapsed(dict(start=10,pauses=[[12,14],[16,None]]),21)==4
        assert run.active_elapsed(dict(start=10,pauses=[[12,14],[14,16]]),21)==7
        assert run.active_elapsed(dict(start=10,pauses=[[12,18],[13,15]]),21)==5
        assert run.active_elapsed(dict(start=10,pauses=[[16,18],[12,14]]),21)==7
        child.job.Close()
        child.wait(5)
        assert child.poll() is not None
        try:
            run.candidate.bind(dict(state["kit"],version="wrong"),spec["cwd"],spec["env"])
        except OSError:
            pass
        else:
            raise AssertionError("Expected mismatched candidate rejection")
        args.only,args.repeat,args.compare="meter",3,spec["cwd"]/".opencode/skills"
        args.black_box=True
        compare=run.create(args)
        snap=json.loads((compare/"tasks.json").read_bytes())
        rows=snap["tasks"]
        assert "".join(t["arm"] for t in rows)=="ABCBCACAB"
        assert len({t["prompt"] for t in rows})==1
        policies=[]
        folders=[]
        for task in rows[:3]:
            child=run.prepare(compare,task,snap["instructions"],snap["kit"])
            folder=child["cwd"]
            folders.append(folder)
            assert child["args"][child["args"].index("--format")+1]=="json"
            policies.append(json.loads((folder/"opencode.json").read_bytes())["permissions"])
            assert task["black_box"] and "不读取或探查" in (folder/"AGENTS.md").read_text("utf8")
            policy=policies[-1]
            for action in ("external_directory","read","glob","grep"):
                assert {"action":action,"resource":args.kit.resolve().as_posix()+"/*","effect":"deny"} in policy
            assert not any(r["effect"]=="allow" and r["action"]=="external_directory" for r in policy)
            assert not any("shortcut" in r["resource"] for r in policy if r["action"]=="shell")
            assert len(list((folder/".opencode/skills").glob("*/SKILL.md")))==(0 if task["arm"]=="C" else 1)
            task["status"]="preparing"
            assert len(task["discovered"]["paths"])==(0 if task["arm"]=="C" else 1)
        def normalized(policy,folder):
            prefix=folder.resolve().as_posix()+"/"
            return [{**row,"resource":row["resource"].replace(prefix,"<workspace>/")} for row in policy]
        normalized_policies=[normalized(policy,folder) for policy,folder in zip(policies,folders)]
        assert normalized_policies[0]==normalized_policies[1]
        for policy,effect in zip(policies,("allow","allow","deny")):
            assert {p["resource"]:p["effect"] for p in policy if p["action"]=="skill"}=={"corig":effect,"corig-*":effect}
        assert [p for p in normalized_policies[0] if p["action"]!="skill"]==[p for p in normalized_policies[2] if p["action"]!="skill"]
        run.recover(compare,rows)
        assert all(t["status"]=="interrupted" for t in rows[:3])
    # Real read-only session queries. Neither a launched task nor an existing ID may be resubmitted.
    import sqlite3
    import metrics
    from contextlib import closing
    assert metrics.active_ms([(100,400),(200,600)],[(50,150),(300,350),(350,450)])==300
    assert metrics.active_ms([(100,110)],[(50,150)])==0
    spool=root/"shell"/"workspace"/"sh_fixture.out"
    spool.parent.mkdir(parents=True)
    full=json.dumps({"ok":True,"verdict":"partial","items":list(range(100))})
    spool.write_text(full,"utf8")
    cut=full[:80]+f"\n\n[part of line 1 of 1 cut (1 KB); full output saved to {spool}]\n\n"+full[-80:]
    assert metrics.recover_shell(cut,root/"shell")==full
    assert metrics.recover_shell(cut+"Exit code: 1",root/"shell")==full
    assert metrics.recover_shell(cut,root/"elsewhere") is None
    assert metrics.recover_shell(cut[:-2]+"xx",root/"shell") is None
    db=root/"sessions.db"
    with closing(sqlite3.connect(db)) as con:
        con.execute("CREATE TABLE session_v2(id TEXT PRIMARY KEY)")
        con.execute("INSERT INTO session_v2 VALUES ('allocated')")
        con.execute("CREATE TABLE session_message(session_id TEXT, type TEXT, data TEXT)")
        con.execute("CREATE TABLE session_part(session_id TEXT, type TEXT, data TEXT, time_created INTEGER, time_updated INTEGER)")
        con.commit()
    rows=[dict(id="absent",session="allocated",status="queued"),
          dict(id="reserved",session="new",status="preparing"),
          dict(id="sent",session="unknown",status="running")]
    run.recover(root,rows,db)
    assert [r["status"] for r in rows]==["interrupted","queued","interrupted"]
    # Preparation failures record setup time separately and never count as running seconds.
    failed=dict(status="preparing")
    started=time.time()-0.2
    run.mark_prepare_failure(failed,RuntimeError("boom"),started)
    assert failed["status"]=="error" and "start" not in failed and failed["prepare_seconds"]>=0.1
    with closing(sqlite3.connect(db)) as con:
        prep_failed=metrics.measure(con,dict(id="001-meter",session="fresh",status="error",
                                        end=time.time(),prepare_seconds=0.2),1800)
    assert prep_failed["seconds"] is None and prep_failed["prepare_seconds"]==0.2
    assert "contaminated" not in prep_failed and "skill_evidence_missing" not in prep_failed
    summary=list(metrics.comparison([prep_failed]))
    assert metrics.task_relative(r"D:\001-meter\tools\check.py","001-meter")==("tools/check.py",True)
    assert metrics.within_project("tools/check.py",{"."}) and metrics.within_project("bench/main.py",{"bench"})
    assert not metrics.within_project("inspect_lnk.py",{"bench"})
    assert metrics.target_root("bench/main.py")=="bench" and metrics.target_root("main.py")=="."
    assert summary[0]["status"]["error"]==1 and summary[0]["metrics"]=={}
    # Use the same on-disk message schema as the read-only counters.
    with closing(sqlite3.connect(db)) as con:
        probes=[("muse-max","muse-ember-1.1","max",run.DEFAULT_MODEL,"max",False),
                ("muse-high","muse-ember-1.1","high",run.DEFAULT_MODEL,"max",True),
                ("flash-max","deepseek-v4.1-flash","max","opencode-go/deepseek-v4.1-flash","max",False),
                ("flash-high","deepseek-v4.1-flash","high","opencode-go/deepseek-v4.1-flash","max",True)]
        for session,model_id,tier,requested,effort,invalid in probes:
            message=dict(model=dict(providerID="opencode-go",id=model_id,variant=tier),
                         time=dict(created=1000,firstToken=1120,completed=1200),tokens=dict(output=7))
            con.execute("INSERT INTO session_message VALUES (?,?,?)",(session,"assistant",json.dumps(message)))
            row=metrics.measure(con,dict(id="001-meter",session=session,status="exited",
                                         launched=True,pauses=[],start=1,end=2),10)
            metrics.verify_model(row,requested,effort)
            assert row["model_unverified"] is invalid and row["tokens"]["output"]==7
            assert bool(list(metrics.comparison([row])))==(not invalid)
        # A rejected provider request is not a completed project or a latency sample.
        refused=dict(model=dict(providerID="opencode-go",id="muse-ember-1.1",variant="max"),
                     time=dict(created=1000,completed=1150),finish="error",
                     error=dict(type="provider.go-limit",status=429,retryAfterMs=9000,message="omit body"))
        con.execute("INSERT INTO session_message VALUES (?,?,?)",("limit","assistant",json.dumps(refused)))
        limited=metrics.measure(con,dict(id="001-meter",session="limit",status="error",
                                         launched=True,pauses=[],start=1,end=2),10)
        assert limited["provider_errors"]==[{"type":"provider.go-limit","status":429,"retry_after_ms":9000}]
        assert "omit body" not in json.dumps(limited) and not limited["exit_normal"]
        assert limited["first_code_seconds"] is None and limited["project_acceptance"]=="not_assessed"
        assert not row["provider_errors"]
        assert not metrics.assistant_samples(con,"limit",1100)[-1]
    # Exercise dispatch with invalid source names rejected before any client process can start.
    queue=root/"stop-on-failure"
    queue.mkdir()
    tasks=[dict(id=f"00{i}-meter",session=f"queue-{i}",status="queued",black_box=True,
                sources={"../invalid":""}) for i in (1,2)]
    case=dict(tasks=tasks,model=run.DEFAULT_MODEL,effort="max",instructions="",elapsed=0)
    assert run.run(queue,case,SimpleNamespace(worker=True,jobs=1,timeout=2),fresh=True)==1
    assert [t["status"] for t in tasks]==["error","queued"]
    assert "无效起始工程名" in tasks[0]["error"] and not (queue/"002-meter").exists()
    # XDG_DATA_HOME feeds the launcher, recovery and metrics from one resolver.
    previous_xdg=os.environ.get("XDG_DATA_HOME")
    os.environ["XDG_DATA_HOME"]=str(root/"xdg")
    try:
        xdg_db=root/"xdg/opencode/opencode.db"
        assert run.candidate.database()==xdg_db
        xdg_db.parent.mkdir(parents=True)
        with closing(sqlite3.connect(xdg_db)) as con:
            con.execute("CREATE TABLE session_v2(id TEXT PRIMARY KEY)")
            con.execute("INSERT INTO session_v2 VALUES ('xdg-session')")
            con.commit()
        xdg_rows=[dict(id="001-x",session="xdg-session",status="queued")]
        run.recover(root/"xdg-batch",xdg_rows)
        assert xdg_rows[0]["status"]=="interrupted"
    finally:
        if previous_xdg is None:os.environ.pop("XDG_DATA_HOME",None)
        else:os.environ["XDG_DATA_HOME"]=previous_xdg
    # Contamination requires proven wrong skill origins; absent evidence is reported separately.
    clean=Path("D:/Lab/lab-x/001-meter/.opencode/skills/corig-quick")
    wrong="D:/Users/me/.config/opencode/skills/corig-quick"
    assert not metrics.skill_contaminated(dict(id="001-meter",arm="B"),{clean})
    assert not metrics.skill_evidence_missing(dict(id="001-meter",arm="B"),{clean})
    assert metrics.skill_evidence_missing(dict(id="001-meter",arm="B"),set())
    assert metrics.skill_evidence_missing(dict(id="001-meter",arm="B"),{"unknown"})
    assert not metrics.skill_contaminated(dict(id="001-meter",arm="B"),{"unknown"})
    assert metrics.skill_contaminated(dict(id="001-meter",arm="B"),{wrong})
    assert metrics.skill_contaminated(dict(id="001-meter",arm="C"),{wrong})
    assert not metrics.skill_contaminated(dict(id="001-meter",arm="C"),set())
    assert not metrics.skill_evidence_missing(dict(id="001-meter",arm="C"),set())
    with closing(sqlite3.connect(db)) as con:
        mixed=metrics.measure(con,dict(id="001-meter",arm="B",session="fresh",status="error",
                                  end=time.time(),launched=False),1800)
    assert mixed["skill_evidence_missing"]==1 and "contaminated" not in mixed
    assert not list(metrics.comparison([mixed]))
    from collections import Counter
    counts=Counter()
    # Count a chained command from its actual shell shape, excluding the evidence lookup.
    assert metrics.count_shell({"input":{"command":"corig check .; if ($?) { corig verify . }"}},
                               '{"pages":1}',counts,True)
    assert counts["verify_run"]==1
    failures=set()
    for command,exit_code in (("corig verify .",1),("corig check .",0),("corig verify .",0)):
        metrics.count_recovery("shell",dict(status="completed",metadata=dict(exit=exit_code)),
                               dict(command=command),failures,counts)
    assert counts["same_request_recovered"]==counts["tool_failures"]==1 and not failures
    assert not list(metrics.comparison([{"contaminated":1}]))
    measured=list(metrics.comparison([dict(id="001-meter",arm="B",status="exited",seconds=n,first_run_seconds=None)
                                      for n in (5,10,21)]))
    assert measured[0]["metrics"]["seconds"]==dict(n=3,median=10,span=16)
    assert "first_run_seconds" not in measured[0]["metrics"]
    assert measured[0]["exit_normal"]==3 and measured[0]["feedback"]["unverified"]==3
    assert measured[0]["feedback_present"]==0 and measured[0]["project_acceptance"]=="not_assessed"
    # Post-run metrics: timeline, deduplicated wall clocks, implementation reads, re-verification and feedback.
    assert metrics.union_ms([(0,100),(50,150),(200,260)])==210
    base=1_000_000
    def verified(digest,verdict="passed"):
        ok=verdict=="passed"
        return json.dumps(dict(ok=True,verdict=verdict,source_sha256=digest,reviewed=1,
            reports=[dict(ok=True,verdict=verdict,pages=1,source_sha256=digest)],report_mode="full",starter=False,
            coverage="complete" if ok else "partial",complete=ok,execution_ok=True,state_trusted=True,
            failed=0,failures=[],errors=[],errors_count=0,unverified=[] if ok else ["main_chart"],
            unverified_reasons=[] if ok else [dict(panel="main_chart",reason="obscured",detail="covered")],
            not_covered=[],issue_count=0,issue_types={},failed_reports=0,failed_pages=0,failed_stages=0,
            next_step=None if ok else "Inspect unverified_reasons/not_covered or rerun with a wider scope"))
    valid_a=verified("a"*64)
    valid_b=verified("b"*64)
    failed_verify=json.dumps(dict(ok=False,verdict="failed",source_sha256="c"*64,reviewed=1,
                                  reports=[dict(ok=False,verdict="failed",pages=0)]))
    partial_verify=verified("d"*64,"partial")
    complete_verify=verified("e"*64)
    with closing(sqlite3.connect(db)) as con:
        insert_tool(con,"timeline","read",dict(status="completed",
                    input=dict(filePath="D:/Toolkit/CoRig/sdk/cli.py"),
                    content=[dict(text="i"*100)]),base+200,base+500)
        insert_tool(con,"timeline","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/001-meter/main.py"),
                    content=[]),base+1000,base+1500)
        insert_tool(con,"timeline","read",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/001-meter/web/app.js"),
                    content=[dict(text="w"*70)]),base+1600,base+1700)
        insert_tool(con,"timeline","shell",dict(status="completed",
                    input=dict(command="corig verify ."),metadata=dict(exit=0),
                    content=[dict(text=valid_a)]),base+2000,base+4000)
        insert_tool(con,"timeline","edit",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/001-meter/main.py"),
                    content=[]),base+5000,base+6000)
        insert_tool(con,"timeline","read",dict(status="completed",
                    input=dict(filePath="D:/Toolkit/CoRig/web/theme.js"),
                    content=[dict(text="t"*50)]),base+6200,base+6500)
        insert_tool(con,"timeline","shell",dict(status="completed",
                    input=dict(command="corig verify ."),metadata=dict(exit=0),
                    content=[dict(text=valid_b)]),base+7000,base+8000)
        insert_tool(con,"timeline","shell",dict(status="completed",
                    input=dict(command="corig verify ."),metadata=dict(exit=0),
                    content=[dict(text=valid_b)]),base+8500,base+9000)
        con.execute("INSERT INTO session_part VALUES (?,?,?,?,?)",
                    ("timeline","text",json.dumps(dict(text="使用反馈：...")),base+9500,base+9500))
        for created,first,total_at in ((base+1000,base+1300,base+1500),(base+1200,base+1600,base+1800)):
            message=dict(model=dict(providerID="opencode-go",id="m"),
                         time=dict(created=created,firstToken=first,completed=total_at),tokens=dict(output=1))
            con.execute("INSERT INTO session_message VALUES (?,?,?)",("timeline","assistant",json.dumps(message)))
        con.commit()
    with closing(sqlite3.connect(db)) as con:
        timeline=metrics.measure(con,dict(id="001-meter",session="timeline",status="exited",
                                          launched=True,pauses=[],start=1000.0,end=1010.0),60)
    assert timeline["first_code_seconds"]==1.5 and timeline["first_run_seconds"]==4.0
    assert timeline["last_business_edit_seconds"]==6.0 and timeline["last_valid_verify_seconds"]==9.0
    assert timeline["business_edits"]==2 and timeline["feedback"]=="present" and timeline["unverified"]==[]
    assert timeline["ttft_ms"]==600 and timeline["tool_wall_ms"]==5700
    with closing(sqlite3.connect(db)) as con:
        paused=metrics.measure(con,dict(id="001-meter",session="timeline",status="exited",
            launched=True,start=1000.0,end=1010.0,pauses=[[1001.1,1001.3],[1002.5,1003]]),60)
    assert paused["ttft_ms"]==400 and paused["tool_wall_ms"]==5000
    assert paused["verify_shell_ms"]==timeline["verify_shell_ms"]-500
    assert timeline["impl_reads"]==2 and timeline["impl_chars"]==150 and timeline["pre_impl_chars"]==100
    assert timeline["verify_run"]==3 and timeline["same_verify_command"]==1 and timeline["same_business_reverify"]==1
    assert timeline["different_business_verify"]==1 and timeline["changed_verify_options"]==0
    assert timeline["verify_complete"]==3 and timeline["verify_partial"]==0
    assert timeline["first_complete_verify_seconds"]==4 and timeline["complete_after_last_edit"] is True
    assert paused["first_complete_verify_seconds"]==3.3
    assert timeline["last_complete_verify_seconds"]==9.0 and timeline["last_capture_seconds"] is None
    assert timeline["capture_before_last_edit"] is None and timeline["tools"]==8 and timeline["before_code"]==1
    assert timeline["exit_normal"] is True and timeline["feedback_present"] is True
    assert timeline["project_acceptance"]=="not_assessed"
    # Verification categories stay separate: new business, exact repeat, option change, modified regression.
    valid_c=verified("f"*64)
    valid_d=verified("1"*64)
    with closing(sqlite3.connect(db)) as con:
        insert_tool(con,"classify","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/001-meter/main.py"),content=[]),base+1000,base+1500)
        def verify_at(command,text,offset):
            insert_tool(con,"classify","shell",dict(status="completed",input=dict(command=command),
                        metadata=dict(exit=0),content=[dict(text=text)]),base+offset,base+offset+400)
        verify_at("corig verify .",valid_a,2000)
        verify_at("corig verify .",valid_a,3000)
        verify_at("corig verify main.py",valid_a,4000)
        verify_at("corig verify .",valid_b,5000)
        verify_at("corig verify meter/main.py",valid_c,6000)
        verify_at("corig verify meter/main.py",valid_c,7000)
        verify_at("corig verify meter/main.py",valid_d,8000)
        con.commit()
    with closing(sqlite3.connect(db)) as con:
        classified_verifies=metrics.measure(con,dict(id="001-meter",session="classify",status="exited",
                                                     launched=True,pauses=[],start=1000.0,end=1010.0),60)
    assert metrics.business_target("main.py")==metrics.business_target(".")=="."
    assert metrics.business_target("meter/main.py")==metrics.business_target("meter/")=="meter"
    assert classified_verifies["verify_run"]==7 and classified_verifies["verify_complete"]==7
    assert classified_verifies["different_business_verify"]==2
    assert classified_verifies["same_verify_command"]==2
    assert classified_verifies["changed_verify_options"]==1
    assert classified_verifies["same_business_reverify"]==2
    with closing(sqlite3.connect(db)) as con:
        insert_tool(con,"verifyfail","edit",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/001-meter/main.py"),content=[]),base+1000,base+1500)
        insert_tool(con,"verifyfail","shell",dict(status="completed",
                    input=dict(command="corig verify ."),metadata=dict(exit=1),
                    content=[dict(text=failed_verify)]),base+2000,base+2500)
        con.commit()
    with closing(sqlite3.connect(db)) as con:
        failed=metrics.measure(con,dict(id="001-meter",session="verifyfail",status="exited",
                                        launched=True,pauses=[],start=1000.0,end=1010.0),60)
    assert failed["last_valid_verify_seconds"] is None and failed["first_run_seconds"] is None
    assert failed["verify_run"]==1 and failed["shell_failed"]==1 and failed["tool_failures"]==1
    assert failed["verify_complete"]==0 and failed["verify_partial"]==0 and "verify_passed" not in failed
    assert "negative_test_failures" not in failed and failed["unknown_failures"]==1
    assert "failure_intent" in failed["unverified"] and failed["feedback"]=="unverified"
    assert failed["exit_normal"] is True and failed["feedback_present"] is False
    assert failed["project_acceptance"]=="not_assessed"
    with closing(sqlite3.connect(db)) as con:
        con.execute("INSERT INTO session_part VALUES (?,?,?,?,?)",
                    ("nofeedback","text",json.dumps(dict(text="开始")),base+100,base+100))
        insert_tool(con,"nofeedback","read",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/003-x/main.py"),
                    content=[dict(text="x")]),base+1000,base+3000)
        con.commit()
    with closing(sqlite3.connect(db)) as con:
        missing=metrics.measure(con,dict(id="003-x",session="nofeedback",status="exited",
                                         launched=True,pauses=[],start=1000.0,end=1005.0),60)
        unknown=metrics.measure(con,dict(id="003-x",session="notext",status="exited",
                                         launched=True,pauses=[],start=1000.0,end=1005.0),60)
    assert missing["feedback"]=="missing" and "feedback" not in missing["unverified"]
    assert missing["exit_normal"] is True and missing["feedback_present"] is False
    assert unknown["feedback"]=="unverified" and "feedback" in unknown["unverified"] and "ttft_ms" in unknown["unverified"]
    with closing(sqlite3.connect(db)) as con:
        insert_tool(con,"timedout","edit",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/002-repair/main.py"),content=[]),base+1500,base+2000)
        con.commit()
    with closing(sqlite3.connect(db)) as con:
        timedout=metrics.measure(con,dict(id="002-repair",session="timedout",status="timeout",
                                          launched=True,pauses=[],start=1000.0,end=1003.0),1800)
        timeout_none=metrics.measure(con,dict(id="002-repair",session="timeoutnone",status="timeout",
                                              launched=True,pauses=[],start=1000.0,end=1003.0),1800)
    assert timedout["first_code_seconds"]==2.0 and timedout["last_business_edit_seconds"]==2.0
    assert timedout["business_edits"]==1 and timedout["last_valid_verify_seconds"] is None and timedout["first_run_seconds"] is None
    assert {"first_run_seconds","last_valid_verify_seconds","feedback","ttft_ms"}<=set(timedout["unverified"])
    assert "first_code_seconds" not in timedout["unverified"] and "last_business_edit_seconds" not in timedout["unverified"]
    assert timedout["feedback"]=="unverified"
    assert timedout["exit_normal"] is False and timedout["feedback_present"] is False
    assert timeout_none["first_code_seconds"] is None and timeout_none["business_edits"]==0
    assert {"first_code_seconds","first_run_seconds","last_business_edit_seconds","last_valid_verify_seconds"}<=set(timeout_none["unverified"])
    # Capture staleness, partial vs complete verification and failure intent staying unknown.
    capture_ok=json.dumps(dict(path="shot.png",width=960,height=540))
    with closing(sqlite3.connect(db)) as con:
        insert_tool(con,"verifycapture","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/002-monitor/main.py"),content=[]),base+1000,base+1500)
        insert_tool(con,"verifycapture","shell",dict(status="completed",
                    input=dict(command="corig capture --app 0123456789abcdef --output shot.png"),
                    metadata=dict(exit=0),content=[dict(text=capture_ok)]),base+2000,base+2500)
        insert_tool(con,"verifycapture","edit",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/002-monitor/main.py"),content=[]),base+4000,base+4500)
        insert_tool(con,"verifycapture","shell",dict(status="completed",
                    input=dict(command="corig verify ."),metadata=dict(exit=0),
                    content=[dict(text=partial_verify)]),base+5000,base+5500)
        insert_tool(con,"verifycapture","shell",dict(status="completed",
                    input=dict(command="corig verify ."),metadata=dict(exit=0),
                    content=[dict(text=complete_verify)]),base+6000,base+6500)
        insert_tool(con,"verifycapture","shell",dict(status="completed",
                    input=dict(command="corig capture --output bad.png --app 0123456789abcdef"),
                    metadata=dict(exit=1),content=[dict(text=json.dumps(dict(error="busy")))]),base+7000,base+7400)
        con.execute("INSERT INTO session_part VALUES (?,?,?,?,?)",
                    ("verifycapture","text",json.dumps(dict(text="反馈")),base+8000,base+8000))
        con.commit()
    with closing(sqlite3.connect(db)) as con:
        verified=metrics.measure(con,dict(id="002-monitor",session="verifycapture",status="exited",
                                          launched=True,pauses=[],start=1000.0,end=1015.0),1800)
    assert verified["first_code_seconds"]==1.5 and verified["last_business_edit_seconds"]==4.5
    assert verified["last_capture_seconds"]==2.5 and verified["capture_before_last_edit"] is True
    assert verified["verify_partial"]==1 and verified["verify_complete"]==1
    assert verified["last_valid_verify_seconds"]==6.5 and verified["last_complete_verify_seconds"]==6.5
    assert verified["shell_failed"]==1 and verified["unknown_failures"]==1 and "failure_intent" in verified["unverified"]
    assert verified["feedback"]=="present" and "negative_test_failures" not in verified
    # Project-directory edits ignore root helpers, count real project files and flag unknown projects.
    with closing(sqlite3.connect(db)) as con:
        insert_tool(con,"projects","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/003-repair/inspect_lnk.py"),content=[]),base+100,base+500)
        insert_tool(con,"projects","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/003-repair/bench/cleanup.py"),content=[]),base+600,base+800)
        insert_tool(con,"projects","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/003-repair/bench/main.py"),content=[]),base+1000,base+1500)
        insert_tool(con,"projects","edit",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/003-repair/bench/main.py"),content=[]),base+3000,base+3500)
        insert_tool(con,"projects","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/003-repair/tools/extra.py"),content=[]),base+4000,base+4500)
        insert_tool(con,"projects","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/003-repair/bench/protocol.py"),content=[]),base+5000,base+5500)
        insert_tool(con,"lateproject","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/004-battery/inspect_lnk.py"),content=[]),base+100,base+500)
        insert_tool(con,"lateproject","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/004-battery/app/main.py"),content=[]),base+1000,base+1500)
        insert_tool(con,"lateproject","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/004-battery/cleanup.py"),content=[]),base+2000,base+2200)
        insert_tool(con,"lateproject","shell",dict(status="completed",
                    input=dict(command="corig capture --app 0123456789abcdef --output shot.png"),
                    metadata=dict(exit=0),content=[dict(text=capture_ok)]),base+3000,base+3500)
        insert_tool(con,"ambiguous","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/005-ambiguous/inspect_lnk.py"),content=[]),base+1000,base+1500)
        insert_tool(con,"roothelper","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/007-serial/inspect_lnk.py"),content=[]),base+100,base+500)
        insert_tool(con,"roothelper","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/007-serial/main.py"),content=[]),base+1000,base+1500)
        insert_tool(con,"roothelper","edit",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/007-serial/main.py"),content=[]),base+2000,base+2500)
        insert_tool(con,"roothelper","edit",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/007-serial/inspect_lnk.py"),content=[]),base+9000,base+9500)
        con.commit()
    with closing(sqlite3.connect(db)) as con:
        project=metrics.measure(con,dict(id="003-repair",session="projects",status="exited",launched=True,
                                         pauses=[],start=1000.0,end=1010.0,sources={"bench":"pass"}),60)
        paused=metrics.measure(con,dict(id="003-repair",session="projects",status="exited",launched=True,
                                         start=1000.0,end=1010.0,pauses=[[1002,1003]],sources={"bench":"pass"}),60)
        assert paused["seconds"]==9 and paused["wall_seconds"]==10 and paused["last_business_edit_seconds"]==2.5
        late=metrics.measure(con,dict(id="004-battery",session="lateproject",status="exited",launched=True,
                                      pauses=[],start=1000.0,end=1010.0),60)
        ambiguous=metrics.measure(con,dict(id="005-ambiguous",session="ambiguous",status="exited",launched=True,
                                           pauses=[],start=1000.0,end=1010.0),60)
        roothelper=metrics.measure(con,dict(id="007-serial",session="roothelper",status="exited",launched=True,
                                            pauses=[],start=1000.0,end=1010.0),60)
    assert project["first_code_seconds"]==1.5 and project["last_business_edit_seconds"]==3.5
    assert project["business_edits"]==2 and project["other_python_files"]==1
    assert "first_code_seconds" not in project["unverified"] and "last_business_edit_seconds" not in project["unverified"]
    assert late["first_code_seconds"]==1.5 and late["business_edits"]==1 and late["other_python_files"]==0
    assert late["last_capture_seconds"]==3.5 and late["capture_before_last_edit"] is False
    assert "first_code_seconds" not in late["unverified"]
    assert ambiguous["first_code_seconds"] is None and ambiguous["business_edits"]==0
    assert {"first_code_seconds","last_business_edit_seconds","business_edits"}<=set(ambiguous["unverified"])
    assert roothelper["first_code_seconds"]==1.5 and roothelper["last_business_edit_seconds"]==2.5
    assert roothelper["business_edits"]==2 and roothelper["other_python_files"]==1
    assert "first_code_seconds" not in roothelper["unverified"]
    # Evidence collected before a timeout remains available.
    with closing(sqlite3.connect(db)) as con:
        insert_tool(con,"timeoutready","write",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/006-minimal/main.py"),content=[]),base+1000,base+1500)
        insert_tool(con,"timeoutready","shell",dict(status="completed",
                    input=dict(command="corig verify ."),metadata=dict(exit=0),
                    content=[dict(text=valid_a)]),base+2000,base+3000)
        insert_tool(con,"timeoutready","shell",dict(status="completed",
                    input=dict(command="corig capture --app 0123456789abcdef --output shot.png"),
                    metadata=dict(exit=0),content=[dict(text=capture_ok)]),base+3500,base+4000)
        con.commit()
    with closing(sqlite3.connect(db)) as con:
        ready=metrics.measure(con,dict(id="006-minimal",session="timeoutready",status="timeout",
                                       launched=True,pauses=[],start=1000.0,end=1010.0),1800)
    assert ready["first_code_seconds"]==1.5 and ready["first_run_seconds"]==3.0
    assert ready["last_valid_verify_seconds"]==3.0 and ready["last_complete_verify_seconds"]==3.0
    assert ready["last_capture_seconds"]==4.0 and ready["capture_before_last_edit"] is False
    assert not {"first_code_seconds","first_run_seconds","last_business_edit_seconds",
                "last_valid_verify_seconds","last_complete_verify_seconds","last_capture_seconds"}&set(ready["unverified"])
    assert ready["verify_complete"]==1 and ready["verify_partial"]==0 and "verify_passed" not in ready
    classified=Counter()
    failures=set()
    metrics.count_recovery("shell",{"status":"completed","metadata":{"exit":1}},
                           {"command":"corig verify tmp/bad.py"},failures,classified)
    metrics.count_recovery("shell",{"status":"completed","metadata":{"exit":1}},
                           {"command":"corig verify ."},failures,classified)
    metrics.count_recovery("read",{"status":"error"},{"filePath":"missing.py"},failures,classified)
    assert "negative_test_failures" not in classified
    assert classified["unknown_failures"]==classified["tool_failures"]==3
    guarded=dict(id="001-meter",arm="B",status="exited",launched=True,seconds=5,
                 first_code_seconds=1.5,last_complete_verify_seconds=8.0,
                 ttft_ms=0,tool_wall_ms=25,unverified=["ttft_ms"])
    guarded_summary=list(metrics.comparison([guarded]))[0]["metrics"]
    assert "ttft_ms" not in guarded_summary and guarded_summary["tool_wall_ms"]==dict(n=1,median=25,span=0)
    assert guarded_summary["first_code_seconds"]==dict(n=1,median=1.5,span=0)
    assert guarded_summary["last_complete_verify_seconds"]==dict(n=1,median=8.0,span=0)
    bare=list(metrics.comparison([dict(id="001-meter",arm="B",status="exited",launched=True,seconds=5)]))[0]["metrics"]
    assert "tools" not in bare and "verify_complete" not in bare and "verify_passed" not in bare
    args.tasks = root/"invalid.toml"
    args.tasks.write_text('[[task]]\nid="bad"\nprompt="test"\nprofile="auto"\n',"utf8")
    rejected(args)
    args.tasks.write_text('[[task]]\nid="bad"\nprompt="test"\nprojects=["../external"]\n',"utf8")
    rejected(args)
print("Lab selection, snapshots, effective OpenCode policy and per-task launch settings passed. No AI run.")
