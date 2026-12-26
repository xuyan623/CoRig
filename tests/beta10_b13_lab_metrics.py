"""Offline P0-4 regression: pause accounting, final-source attribution, recovery and skill evidence."""
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from contextlib import closing
from unittest import mock, TestCase, main

HERE=Path(__file__).resolve().parent
LAB=HERE/"lab"
if str(LAB) not in sys.path:sys.path.insert(0,str(LAB))
import candidate, metrics, run

BASE=1_000_000
ROOT=Path(__file__).resolve().parents[1]
(ROOT/"build/tmp").mkdir(parents=True,exist_ok=True)


def insert_tool(connection,session,name,state,created,updated):
    connection.execute("INSERT INTO session_part VALUES (?,?,?,?,?)",
        (session,"tool",json.dumps(dict(name=name,state=state),ensure_ascii=False),created,updated))


def database():
    con=sqlite3.connect(":memory:")
    con.execute("CREATE TABLE session_message(session_id TEXT, type TEXT, data TEXT)")
    con.execute("CREATE TABLE session_part(session_id TEXT, type TEXT, data TEXT, time_created INTEGER, time_updated INTEGER)")
    return con


def passed(digest,verdict="passed"):
    ok=verdict=="passed"
    return json.dumps(dict(ok=True,verdict=verdict,source_sha256=digest,reviewed=1,
        reports=[dict(ok=True,verdict=verdict,pages=1,source_sha256=digest)],
        report_mode="full",starter=False,coverage="complete" if ok else "partial",complete=ok,
        execution_ok=True,state_trusted=True,failed=0,failures=[],errors=[],errors_count=0,
        unverified=[] if ok else ["main_chart"],
        unverified_reasons=[] if ok else [dict(panel="main_chart",reason="obscured",detail="covered")],
        not_covered=[],issue_count=0,issue_types={},failed_reports=0,failed_pages=0,failed_stages=0,
        coverage_layers=dict(business="verified" if ok else "uncovered",data_export="uncovered"),
        next_step=None if ok else "Inspect unverified_reasons/not_covered or rerun with a wider scope"))


def shell(con,session,command,output,start,finish,exit_code=0,truncated=False):
    meta=dict(exit=exit_code)
    if truncated:meta["truncated"]=True
    insert_tool(con,session,"shell",dict(status="completed",input=dict(command=command),metadata=meta,
                                         content=[dict(text=output)]),BASE+round((start-1000)*1000),BASE+round((finish-1000)*1000))


def kit_at(root):
    (root/".codex-plugin").mkdir(parents=True,exist_ok=True)
    (root/".codex-plugin/plugin.json").write_text("{}","utf8")
    (root/"VERSION").write_text("9.9.9","ascii")
    (root/"corig.exe").write_bytes(b"offline-kit-fixture")
    (root/"skills/corig-app").mkdir(parents=True,exist_ok=True)
    (root/"skills/corig-app/SKILL.md").write_text("# corig-app\n","utf8")
    return candidate.fingerprint(root)


def workspace_at(root,projects):
    space=root/"workspace"
    for name,source in projects.items():
        folder=space/name
        folder.mkdir(parents=True)
        (folder/"main.py").write_text(source,"utf8")
    return space


def digest_of(space,name):
    hasher=metrics._source_hash()
    assert hasher is not None
    return hasher(space/name/"main.py")


class PauseAccountingTests(TestCase):
    def test_timeout_budget_across_overlap_adjacent_and_unresumed_pauses(self):
        # Nested/overlapping pauses count once: active 20s is reached at 1035 wall.
        self.assertEqual(metrics.pause_deadline(1000,1100,20,[(1005,1015),(1008,1012),(1020,1025)]),1035)
        # A pause straddling the deadline freezes the remaining budget until resume.
        self.assertEqual(metrics.pause_deadline(1000,1100,15,[(1005,1020)]),1030)
        # Adjacent pauses are one continuous window: 1000+20 -> +10 = 1030.
        self.assertEqual(metrics.pause_deadline(1000,1100,20,[(1005,1010),(1010,1015)]),1030)
        # A pause beginning exactly when the active budget expires cannot extend it.
        self.assertEqual(metrics.pause_deadline(1000,1100,10,[(1010,1020)]),1010)
        # An un-resumed pause freezes the timer until exit; it never expires before exit.
        self.assertEqual(metrics.pause_deadline(1000,1050,20,[(1010,None)]),1050)
        # Pause starting after the natural deadline is irrelevant.
        self.assertEqual(metrics.pause_deadline(1000,1100,5,[(1020,1030)]),1005)
        # Unrecorded pause telemetry leaves the legacy natural deadline, never invents deductions.
        self.assertEqual(metrics.pause_deadline(1000,1100,20,[]),1020)
        # Adjacent/touching tool intervals merge; overlapping pauses are deducted once.
        self.assertEqual(metrics.active_ms([(0,100),(100,200),(150,250)],[(50,75),(60,90)]),210)
        self.assertEqual(metrics.active_ms([(0,100),(50,100)],[(25,50)]),75)
        # Malformed pause telemetry is unknown, never treated as an empty pause list.
        for malformed in ([None],[[1000]],[[1000,"bad"]],[[1002,1001]],[[True,1005]]):
            self.assertIsNone(metrics.recorded_pauses(dict(pauses=malformed)))

    def test_natural_and_effective_timeline_fields_across_multiple_pauses(self):
        paused=[(1001.0,1001.5),(1002.5,1003.5),(1007.0,1008.0)]
        with tempfile.TemporaryDirectory(prefix="p04-timeline-",dir=ROOT/"build/tmp") as tmp:
            root=Path(tmp);kit=kit_at(root/"kit")
            space=workspace_at(root,{"alpha":"print('final')\n"})
            digest=digest_of(space,"alpha")
            with closing(database()) as con:
                session="timeline"
                insert_tool(con,session,"edit",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/001-alpha/alpha/main.py"),content=[]),BASE+1700,BASE+2000)
                insert_tool(con,session,"read",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/001-alpha/notes.txt"),content=[dict(text="x")]),BASE+2200,BASE+4600)
                insert_tool(con,session,"read",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/001-alpha/other.txt"),content=[dict(text="y")]),BASE+2800,BASE+4200)
                shell(con,session,"corig run alpha/main.py",json.dumps(dict(app="0123456789abcdef")),1003.8,1005.2)
                insert_tool(con,session,"edit",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/001-alpha/alpha/main.py"),content=[]),BASE+5400,BASE+5800)
                shell(con,session,"corig verify alpha",passed(digest),1005.9,1006.3)
                shell(con,session,"corig verify alpha",passed(digest),1006.8,1008.6)
                shell(con,session,"corig capture --app 0123456789abcdef --output shot.png",
                      json.dumps(dict(path="shot.png")),1008.8,1009.0)
                for created,first in ((BASE+100,BASE+400),(BASE+1200,BASE+2000)):
                    con.execute("INSERT INTO session_message VALUES (?,?,?)",(session,"assistant",json.dumps(dict(
                        model=dict(providerID="opencode-go",id="m"),time=dict(created=created,firstToken=first,completed=first+100)))))
                con.commit()
                task=dict(id="001-alpha",session=session,status="exited",launched=True,start=1000.0,end=1010.0,
                          pauses=paused,sources={"alpha":"x"},workspace=str(space),arm="B")
                row=metrics.measure(con,task,60,batch={"kit":kit})
        self.assertEqual((row["wall_seconds"],row["natural_seconds"],row["seconds"]),(10.0,10.0,7.5))
        self.assertEqual(row["pause_evidence"],"recorded")
        self.assertEqual((row["first_code_seconds"],row["natural_first_code_seconds"]),(1.5,2.0))
        self.assertEqual((row["first_run_seconds"],row["natural_first_run_seconds"]),(3.7,5.2))
        self.assertEqual((row["last_business_edit_seconds"],row["natural_last_business_edit_seconds"]),(4.3,5.8))
        self.assertEqual((row["first_complete_verify_seconds"],row["natural_first_complete_verify_seconds"]),(4.8,6.3))
        self.assertEqual((row["last_complete_verify_seconds"],row["natural_last_complete_verify_seconds"]),(6.1,8.6))
        self.assertEqual((row["last_capture_seconds"],row["natural_last_capture_seconds"]),(6.5,9.0))
        self.assertEqual(row["capture_before_last_edit"],False)
        self.assertEqual((row["verify_shell_ms"],row["natural_verify_shell_ms"]),(1200,2200))
        self.assertEqual((row["ttft_ms"],row["natural_ttft_ms"]),(800,1100))
        interval_ms=[(1001700,1002000),(1002200,1004600),(1002800,1004200),(1003800,1005200),
                     (1005400,1005800),(1005900,1006300),(1006800,1008600),(1008800,1009000)]
        pause_ms=[(1001000,1001500),(1002500,1003500),(1007000,1008000)]
        self.assertEqual(row["natural_tool_wall_ms"],metrics.union_ms(interval_ms))
        self.assertEqual(row["tool_wall_ms"],metrics.active_ms(interval_ms,pause_ms))
        self.assertGreater(row["natural_tool_wall_ms"],row["tool_wall_ms"])
        self.assertTrue(row["attribution"]["evidence"]=="sufficient",row["attribution"])
        alpha=row["attribution"]["projects"]["alpha"]
        self.assertTrue(alpha["business_verified"] and alpha["verification_after_last_edit"]
                        and alpha["final_source_digest_matches"] and alpha["verification_scope_satisfied"])
        self.assertEqual((alpha["first_effective_verify_seconds"],alpha["last_effective_verify_seconds"]),(4.8,6.1))
        self.assertEqual((row["first_effective_verify_seconds"],row["last_effective_verify_seconds"]),(4.8,6.1))

    def test_timeout_excludes_tools_completed_after_effective_deadline(self):
        with closing(database()) as con:
            session="cutoff"
            # Pause 1005..1025; budget 20s expires at wall 1040, before task end 1050.
            insert_tool(con,session,"edit",dict(status="completed",
                input=dict(filePath="D:/Lab/lab-x/001-alpha/alpha/main.py"),content=[]),BASE+2000,BASE+3000)
            # Starts before deadline but completes after it; must not be counted as captured evidence.
            shell(con,session,"corig verify .",passed("a"*64),1038.0,1040.5)
            insert_tool(con,session,"read",dict(status="completed",
                input=dict(filePath="D:/Lab/lab-x/001-alpha/alpha/a.txt"),content=[dict(text="x")]),BASE+39000,BASE+41000)
            con.commit()
            row=metrics.measure(con,dict(id="001-alpha",session=session,status="timeout",launched=True,
                start=1000.0,end=1050.0,pauses=[[1005.0,1025.0]],sources={"alpha":"x"}),20)
        self.assertEqual(row["first_code_seconds"],3.0)
        self.assertEqual(row["verify_run"],0)
        self.assertEqual(row["verify_complete"],0)
        self.assertIsNone(row["last_complete_verify_seconds"])
        self.assertEqual(row["tools"],1)
        self.assertIn("last_complete_verify_seconds",row["unverified"])

    def test_unresumed_pause_keeps_active_time_frozen_without_fake_total(self):
        with closing(database()) as con:
            session="interrupted"
            insert_tool(con,session,"edit",dict(status="completed",
                input=dict(filePath="D:/Lab/lab-x/001-alpha/alpha/main.py"),content=[]),BASE+1000,BASE+2000)
            insert_tool(con,session,"read",dict(status="completed",
                input=dict(filePath="D:/Lab/lab-x/001-alpha/alpha/a.txt"),content=[dict(text="x")]),BASE+11000,BASE+40000)
            con.commit()
            row=metrics.measure(con,dict(id="001-alpha",session=session,status="interrupted",launched=True,
                start=1000.0,end=1050.0,pauses=[[1010.0,None]],sources={"alpha":"x"}),60)
        self.assertEqual(row["wall_seconds"],50.0)
        self.assertEqual(row["natural_seconds"],50.0)
        self.assertEqual(row["seconds"],10.0)
        self.assertEqual(row["first_code_seconds"],2.0)
        self.assertGreater(row["natural_tool_wall_ms"],row["tool_wall_ms"])
        self.assertEqual(row["tool_wall_ms"],1000)
        self.assertTrue(all("alpha"==name or name=="." for name in row["attribution"]["projects"]))

    def test_missing_pause_evidence_preserves_legacy_values_but_marks_effective_unknown(self):
        with closing(database()) as con:
            session="legacy"
            insert_tool(con,session,"edit",dict(status="completed",
                input=dict(filePath="D:/Lab/lab-x/001-alpha/alpha/main.py"),content=[]),BASE+1000,BASE+2000)
            shell(con,session,"corig verify .",passed("b"*64),1003.0,1005.0)
            con.commit()
            legacy=metrics.measure(con,dict(id="001-alpha",session=session,status="exited",launched=True,
                start=1000.0,end=1010.0,sources={"alpha":"x"}),60)
        self.assertEqual(legacy["pause_evidence"],"missing")
        self.assertEqual(legacy["wall_seconds"],10.0)
        self.assertEqual(legacy["last_complete_verify_seconds"],5.0)
        self.assertEqual(legacy["natural_last_complete_verify_seconds"],5.0)
        self.assertEqual(legacy["verify_shell_ms"],legacy["natural_verify_shell_ms"])
        self.assertTrue({"pause_evidence","last_complete_verify_seconds","seconds","ttft_ms","tool_wall_ms","verify_shell_ms"}<=set(legacy["unverified"]))
        self.assertIsNone(legacy["last_effective_verify_seconds"])
        # Attribution never invents a final digest or effective time for this historical batch.
        alpha=legacy["attribution"]["projects"]["alpha"]
        self.assertIsNone(alpha["final_source_sha256"])
        self.assertIsNone(alpha["last_effective_verify_seconds"])
        self.assertEqual(alpha["evidence_status"],"insufficient_evidence")


class AttributionTests(TestCase):
    def test_multiproject_each_owner_and_live_candidate_identity(self):
        with tempfile.TemporaryDirectory(prefix="p04-owners-",dir=ROOT/"build/tmp") as tmp:
            root=Path(tmp);kit=kit_at(root/"kit")
            space=workspace_at(root,{"alpha":"print('alpha final')\n","beta":"print('beta final')\n"})
            da,db=digest_of(space,"alpha"),digest_of(space,"beta")
            with closing(database()) as con:
                session="owners"
                insert_tool(con,session,"edit",dict(status="completed",input=dict(filePath="D:/Lab/lab-x/020-two/alpha/main.py"),content=[]),BASE+1000,BASE+2000)
                shell(con,session,"corig verify alpha",passed(da),1003.0,1004.0)
                insert_tool(con,session,"edit",dict(status="completed",input=dict(filePath="D:/Lab/lab-x/020-two/beta/main.py"),content=[]),BASE+5000,BASE+6000)
                shell(con,session,"corig verify beta",passed(db),1007.0,1008.0)
                con.commit()
                row=metrics.measure(con,dict(id="020-two",session=session,status="exited",launched=True,
                    start=1000.0,end=1010.0,pauses=[],sources={"alpha":"x","beta":"y"},workspace=str(space),arm="B"),60,
                    batch={"kit":kit})
        attr=row["attribution"]
        self.assertEqual(row["candidate"]["status"],"verified")
        self.assertEqual(attr["verified_projects"],["alpha","beta"])
        self.assertEqual(attr["unverified_projects"],[])
        self.assertTrue(attr["all_projects_verified"])
        self.assertTrue(attr["verified_for_final_candidate"])
        self.assertEqual(attr["evidence"],"sufficient")
        for name,digest in (("alpha",da),("beta",db)):
            project=attr["projects"][name]
            self.assertEqual(project["final_source_sha256"],digest)
            self.assertTrue(project["final_source_digest_matches"])
            self.assertTrue(project["verification_after_last_edit"])
            self.assertTrue(project["verification_scope_satisfied"])
            self.assertTrue(project["business_verified"])
        self.assertEqual((row["first_effective_verify_seconds"],row["last_effective_verify_seconds"]),(4.0,8.0))

    def test_alpha_verified_never_proves_beta(self):
        with tempfile.TemporaryDirectory(prefix="p04-cross-",dir=ROOT/"build/tmp") as tmp:
            root=Path(tmp);kit=kit_at(root/"kit")
            space=workspace_at(root,{"alpha":"print('a')\n","beta":"print('b new')\n"})
            da,db=digest_of(space,"alpha"),digest_of(space,"beta")
            with closing(database()) as con:
                session="cross"
                insert_tool(con,session,"edit",dict(status="completed",input=dict(filePath="D:/Lab/lab-x/021-two/alpha/main.py"),content=[]),BASE+1000,BASE+2000)
                shell(con,session,"corig verify alpha",passed(da),1003.0,1004.0)
                shell(con,session,"corig verify beta",passed(db),1004.0,1005.0)
                insert_tool(con,session,"edit",dict(status="completed",input=dict(filePath="D:/Lab/lab-x/021-two/beta/main.py"),content=[]),BASE+6000,BASE+7000)
                con.commit()
                row=metrics.measure(con,dict(id="021-two",session=session,status="exited",launched=True,
                    start=1000.0,end=1010.0,pauses=[],sources={"alpha":"x","beta":"y"},workspace=str(space),arm="B"),60,
                    batch={"kit":kit})
        attr=row["attribution"]
        self.assertEqual(attr["verified_projects"],["alpha"])
        self.assertEqual(attr["unverified_projects"],["beta"])
        self.assertEqual(attr["projects"]["alpha"]["evidence_status"],"verified")
        beta=attr["projects"]["beta"]
        self.assertIs(beta["verification_after_last_edit"],False)
        self.assertIs(beta["final_source_digest_matches"],True)
        self.assertIs(beta["verification_scope_satisfied"],True)
        self.assertIs(beta["business_verified"],False)
        self.assertEqual(beta["evidence_status"],"edited_after_verification")
        self.assertIs(attr["all_projects_verified"],False)
        self.assertIs(attr["verified_for_final_candidate"],False)
        self.assertEqual(attr["evidence"],"insufficient")

    def test_timing_digest_scope_and_business_verified_are_separate(self):
        with tempfile.TemporaryDirectory(prefix="p04-distinct-",dir=ROOT/"build/tmp") as tmp:
            root=Path(tmp);kit=kit_at(root/"kit")
            space=workspace_at(root,{"alpha":"print('a')\n","beta":"print('b')\n","gamma":"print('g')\n"})
            da,db,dg=digest_of(space,"alpha"),digest_of(space,"beta"),digest_of(space,"gamma")
            stale="f"*64
            with closing(database()) as con:
                session="distinct"
                for name in ("alpha","beta","gamma"):
                    insert_tool(con,session,"edit",dict(status="completed",
                        input=dict(filePath=f"D:/Lab/lab-x/022-three/{name}/main.py"),content=[]),BASE+1000,BASE+2000)
                # alpha: after edit, full scope, wrong final digest.
                shell(con,session,"corig verify alpha",passed(stale),1003.0,1004.0)
                # beta: matching final digest and scope, but verification started before the last edit.
                shell(con,session,"corig verify beta",passed(db),1004.0,1005.0)
                insert_tool(con,session,"edit",dict(status="completed",
                    input=dict(filePath="D:/Lab/lab-x/022-three/beta/main.py"),content=[]),BASE+5500,BASE+6000)
                # gamma: after edit and matching digest, but only a partial-scope receipt.
                shell(con,session,"corig verify gamma",passed(dg,"partial"),1007.0,1008.0)
                con.commit()
                row=metrics.measure(con,dict(id="022-three",session=session,status="exited",launched=True,
                    start=1000.0,end=1010.0,pauses=[],sources={"alpha":"x","beta":"y","gamma":"z"},
                    workspace=str(space),arm="B"),60,batch={"kit":kit})
        projects=row["attribution"]["projects"]
        alpha=projects["alpha"]
        self.assertEqual((alpha["verification_after_last_edit"],alpha["final_source_digest_matches"],
                          alpha["verification_scope_satisfied"],alpha["business_verified"],alpha["evidence_status"]),
                         (True,False,True,False,"digest_mismatch"))
        beta=projects["beta"]
        self.assertEqual((beta["verification_after_last_edit"],beta["final_source_digest_matches"],
                          beta["verification_scope_satisfied"],beta["business_verified"],beta["evidence_status"]),
                         (False,True,True,False,"edited_after_verification"))
        gamma=projects["gamma"]
        self.assertEqual((gamma["verification_after_last_edit"],gamma["final_source_digest_matches"],
                          gamma["verification_scope_satisfied"],gamma["business_verified"],gamma["evidence_status"]),
                         (True,True,False,False,"scope_not_satisfied"))
        self.assertEqual(row["attribution"]["verified_projects"],[])
        self.assertIs(row["attribution"]["all_projects_verified"],False)
        self.assertIs(row["attribution"]["verified_for_final_candidate"],False)
        self.assertIsNone(row["last_effective_verify_seconds"])

    def test_stale_candidate_and_absent_workspace_cannot_prove_final(self):
        with tempfile.TemporaryDirectory(prefix="p04-stale-",dir=ROOT/"build/tmp") as tmp:
            root=Path(tmp);kit=kit_at(root/"kit")
            space=workspace_at(root,{"alpha":"print('final')\n"})
            digest=digest_of(space,"alpha")
            with closing(database()) as con:
                session="stale"
                insert_tool(con,session,"edit",dict(status="completed",input=dict(filePath="D:/Lab/lab-x/023-alpha/alpha/main.py"),content=[]),BASE+1000,BASE+1500)
                shell(con,session,"corig verify alpha",passed(digest),1002.0,1003.0)
                con.commit()
                task=dict(id="023-alpha",session=session,status="exited",launched=True,start=1000.0,end=1010.0,
                    pauses=[],sources={"alpha":"x"},workspace=str(space),arm="B")
                fresh=metrics.measure(con,task,60,batch={"kit":kit})
                without=metrics.measure(con,task,60)
                (root/"kit"/"VERSION").write_text("9.9.10","ascii")
                changed=metrics.measure(con,task,60,batch={"kit":kit})
        self.assertEqual(fresh["candidate"]["status"],"verified")
        self.assertTrue(fresh["attribution"]["verified_for_final_candidate"])
        self.assertEqual(without["candidate"]["status"],"unverified")
        self.assertTrue(without["attribution"]["projects"]["alpha"]["business_verified"])
        self.assertIsNone(without["attribution"]["verified_for_final_candidate"])
        self.assertEqual(without["attribution"]["evidence"],"insufficient")
        self.assertEqual(changed["candidate"]["status"],"mismatch")
        self.assertFalse(changed["attribution"]["all_projects_verified"])
        self.assertEqual(changed["attribution"]["projects"]["alpha"]["evidence_status"],"candidate_mismatch")
        self.assertIs(changed["attribution"]["verified_for_final_candidate"],False)
        self.assertEqual(changed["attribution"]["evidence"],"insufficient")

    def test_root_target_cannot_cover_multiple_projects(self):
        with tempfile.TemporaryDirectory(prefix="p04-dot-",dir=ROOT/"build/tmp") as tmp:
            root=Path(tmp);kit=kit_at(root/"kit")
            space=workspace_at(root,{"alpha":"print('a')\n","beta":"print('b')\n"})
            da=digest_of(space,"alpha")
            with closing(database()) as con:
                session="dot"
                insert_tool(con,session,"edit",dict(status="completed",input=dict(filePath="D:/Lab/lab-x/024-two/alpha/main.py"),content=[]),BASE+1000,BASE+1500)
                insert_tool(con,session,"edit",dict(status="completed",input=dict(filePath="D:/Lab/lab-x/024-two/beta/main.py"),content=[]),BASE+1600,BASE+1900)
                shell(con,session,"corig verify .",passed(da),1002.0,1003.0)
                con.commit()
                row=metrics.measure(con,dict(id="024-two",session=session,status="exited",launched=True,
                    start=1000.0,end=1010.0,pauses=[],sources={"alpha":"x","beta":"y"},workspace=str(space),arm="B"),60,
                    batch={"kit":kit})
        attr=row["attribution"]
        self.assertEqual(attr["verified_projects"],[])
        self.assertFalse(attr["projects"]["alpha"]["business_verified"])
        self.assertFalse(attr["projects"]["beta"]["business_verified"])
        self.assertEqual(attr["projects"]["."]["evidence_status"],"insufficient_evidence")
        self.assertIsNot(attr["verified_for_final_candidate"],True)


class RecoveryTests(TestCase):
    def test_exact_spool_recovery_and_counterexamples(self):
        with tempfile.TemporaryDirectory(prefix="p04-spool-",dir=ROOT/"build/tmp") as tmp:
            root=Path(tmp);shell_root=root/"opencode"/"shell";spool=shell_root/"workspace"/"sh_fixture.out"
            spool.parent.mkdir(parents=True)
            full=json.dumps(dict(ok=True,verdict="partial",items=list(range(100))))+"\r\n"
            spool.write_bytes(full.encode("utf8"))
            output=full[:80]+f"\n\n[part of line 1 of 1 cut (1 KB); full output saved to {spool}]\n\n"+full[-80:]
            self.assertEqual(metrics.recover_shell(output,shell_root),full.rstrip())
            self.assertEqual(metrics.recover_shell(output+"Exit code: 1",shell_root),full.rstrip())
            self.assertIsNone(metrics.recover_shell(output,root/"elsewhere"))
            # Missing spool.
            spool.unlink()
            self.assertIsNone(metrics.recover_shell(output,shell_root))
            # Recreated spool with changed content must not match both boundaries.
            spool.write_text(full[:-20]+"tampered-signature!!"+"\r\n","utf8")
            self.assertIsNone(metrics.recover_shell(output,shell_root))
            # Spool outside the bounded root is never read.
            outside=root/"other"/"sh_fixture.out";outside.parent.mkdir();outside.write_text(full,"utf8")
            foreign=full[:80]+f"\n\n[part of line 1 of 1 cut (1 KB); full output saved to {outside}]\n\n"+full[-80:]
            self.assertIsNone(metrics.recover_shell(foreign,shell_root))
            # Invalid spool basename is rejected before file I/O.
            bad=full[:80]+f"\n\n[part of line 1 of 1 cut (1 KB); full output saved to {spool.parent/'sh_bad-name.out'}]\n\n"+full[-80:]
            self.assertIsNone(metrics.recover_shell(bad,shell_root))

    def test_recovered_corrupt_receipt_missing_spool_and_multicommand_mix_never_prove(self):
        with tempfile.TemporaryDirectory(prefix="p04-spool-db-",dir=ROOT/"build/tmp") as tmp:
            root=Path(tmp);shell_root=root/"opencode"/"shell";spool=shell_root/"workspace"/"sh_fixture.out"
            spool.parent.mkdir(parents=True)
            fake_db=root/"opencode"/"opencode.db"
            good=passed("a"*64)
            full=good+"\n"  # bounded raw spool, exact bytes
            spool.write_bytes(full.encode("utf8"))
            cut=full[:80]+f"\n\n[part of line 1 of 1 cut (1 KB); full output saved to {spool}]\n\n"+full[-80:]
            with closing(database()) as con:
                session="spool"
                shell(con,session,"corig verify .",cut,1002.0,1003.0,truncated=True)
                con.commit()
                with mock.patch.object(candidate,"database",return_value=fake_db):
                    recovered=metrics.measure(con,dict(id="030-alpha",session=session,status="exited",launched=True,
                        start=1000.0,end=1010.0,pauses=[],sources={"alpha":"x"}),60)
            self.assertEqual(recovered["spool_recovered"],1)
            self.assertEqual(recovered["verify_complete"],1)
            self.assertEqual(recovered["last_complete_verify_seconds"],3.0)
            # Corrupt receipt body (spool exists but is not a closed JSON proof).
            corrupt=good[:120]
            spool.write_bytes(corrupt.encode("utf8"))
            cut2=corrupt[:70]+f"\n\n[part of line 1 of 1 cut (1 KB); full output saved to {spool}]\n\n"+corrupt[-70:]
            with closing(database()) as con:
                session="corrupt"
                shell(con,session,"corig verify .",cut2,1002.0,1003.0,truncated=True)
                con.commit()
                with mock.patch.object(candidate,"database",return_value=fake_db):
                    damaged=metrics.measure(con,dict(id="030-alpha",session=session,status="exited",launched=True,
                        start=1000.0,end=1010.0,pauses=[],sources={"alpha":"x"}),60)
            self.assertEqual(damaged["verify_complete"],0)
            self.assertIsNone(damaged["last_complete_verify_seconds"])
            self.assertEqual(damaged["spool_recovered"],1)
            # Missing spool: the truncation marker names a file that does not exist.
            spool.unlink()
            with closing(database()) as con:
                session="missing"
                shell(con,session,"corig verify .",cut,1002.0,1003.0,truncated=True)
                con.commit()
                with mock.patch.object(candidate,"database",return_value=fake_db):
                    missing=metrics.measure(con,dict(id="030-alpha",session=session,status="exited",launched=True,
                        start=1000.0,end=1010.0,pauses=[],sources={"alpha":"x"}),60)
            self.assertEqual(missing["spool_missing"],1)
            self.assertEqual(missing["verify_complete"],0)
            self.assertIn("truncated_shell",missing["unverified"])
            # Mixed verify + run in one shell: one receipt must not be attributed to either command.
            with closing(database()) as con:
                session="mixed"
                insert_tool(con,session,"edit",dict(status="completed",input=dict(filePath="D:/Lab/lab-x/030-alpha/alpha/main.py"),content=[]),BASE+1000,BASE+1500)
                shell(con,session,"corig verify . && corig run main.py",full,1002.0,1003.0,truncated=False)
                con.commit()
                mixed=metrics.measure(con,dict(id="030-alpha",session=session,status="exited",launched=True,
                    start=1000.0,end=1010.0,pauses=[],sources={"alpha":"x"}),60)
            self.assertEqual(mixed["verify_run"],2)
            self.assertEqual(mixed["verify_complete"],0)
            self.assertIsNone(mixed["last_complete_verify_seconds"])
            self.assertIsNone(mixed["first_run_seconds"])
            # Two verify commands but only one receipt cannot be paired one-to-one.
            with closing(database()) as con:
                session="short"
                insert_tool(con,session,"edit",dict(status="completed",input=dict(filePath="D:/Lab/lab-x/030-alpha/alpha/main.py"),content=[]),BASE+1000,BASE+1500)
                shell(con,session,"corig verify .; corig verify alpha",good+"\n",1002.0,1003.0)
                con.commit()
                short=metrics.measure(con,dict(id="030-alpha",session=session,status="exited",launched=True,
                    start=1000.0,end=1010.0,pauses=[],sources={"alpha":"x"}),60)
            self.assertEqual(short["verify_run"],2)
            self.assertEqual(short["verify_complete"],0)
            self.assertEqual(short["unknown_failures"],0)
            # Two verify commands and two top-level receipts pair in order.
            with closing(database()) as con:
                session="paired"
                insert_tool(con,session,"edit",dict(status="completed",input=dict(filePath="D:/Lab/lab-x/030-alpha/alpha/main.py"),content=[]),BASE+1000,BASE+1500)
                shell(con,session,"corig verify .; corig verify alpha",good+"\n"+passed("b"*64)+"\n",1002.0,1003.0)
                con.commit()
                paired=metrics.measure(con,dict(id="030-alpha",session=session,status="exited",launched=True,
                    start=1000.0,end=1010.0,pauses=[],sources={"alpha":"x"}),60)
            self.assertEqual(paired["verify_run"],2)
            self.assertEqual(paired["verify_complete"],2)


class SkillEvidenceTests(TestCase):
    def test_self_report_and_file_read_are_not_skill_execution(self):
        with closing(database()) as con:
            session="skillread"
            con.execute("INSERT INTO session_part VALUES (?,?,?,?,?)",(session,"text",
                json.dumps(dict(text="已加载并使用 corig-quick 技能，执行完成。"),ensure_ascii=False),BASE+100,BASE+100))
            insert_tool(con,session,"read",dict(status="completed",
                input=dict(filePath="D:/Lab/lab-x/031-alpha/.opencode/skills/corig-quick/SKILL.md"),
                content=[dict(text="# corig-quick\n说明")]),BASE+1000,BASE+1500)
            con.commit()
            row=metrics.measure(con,dict(id="031-alpha",session=session,status="exited",launched=True,
                start=1000.0,end=1010.0,pauses=[],sources={"alpha":"x"},arm="B"),60)
        self.assertFalse(row["skill_invoked"])
        self.assertEqual(row["skill_tool_calls"],0)
        self.assertTrue(row["skill_file_read"])
        self.assertEqual(row["skill_file_reads"],1)
        self.assertEqual(row["skill_evidence_missing"],1)
        self.assertNotIn("contaminated",row)
        self.assertIsNone(row["skill_used"])
        self.assertEqual(row["skill_usage"],"not_assessed")
        self.assertIn("skill_used",row["unverified"])
        self.assertEqual(row["skill_sources"],[])

    def test_only_completed_skill_tool_establishes_invocation_never_use(self):
        with closing(database()) as con:
            session="skillcall"
            origin="D:/Lab/lab-x/031-alpha/.opencode/skills/corig-quick"
            insert_tool(con,session,"skill",dict(status="error",input=dict(id="corig-quick"),
                content=[dict(text="failed")]),BASE+1000,BASE+1200)
            insert_tool(con,session,"read",dict(status="completed",
                input=dict(filePath=origin+"/SKILL.md"),content=[dict(text="# skill")]),BASE+1300,BASE+1600)
            insert_tool(con,session,"skill",dict(status="completed",input=dict(id="corig-quick"),
                content=[dict(text=f"Base directory for this skill: {origin}\n\ninstructions")]),BASE+2000,BASE+2500)
            con.commit()
            row=metrics.measure(con,dict(id="031-alpha",session=session,status="exited",launched=True,
                start=1000.0,end=1010.0,pauses=[],sources={"alpha":"x"},arm="B"),60)
        self.assertEqual(row["skill_tool_calls"],1)
        self.assertTrue(row["skill_invoked"])
        self.assertEqual(row["skill_file_reads"],1)
        self.assertEqual(row["skill_sources"],[origin])
        self.assertNotIn("skill_evidence_missing",row)
        self.assertNotIn("contaminated",row)
        # Even an actual invocation is not proof of successful task use; keep it unassessed.
        self.assertIsNone(row["skill_used"])
        self.assertEqual(row["skill_usage"],"not_assessed")
        self.assertIn("skill_used",row["unverified"])

    def test_foreign_skill_origin_is_contamination_not_use(self):
        with closing(database()) as con:
            session="foreign"
            origin="D:/Users/me/.config/opencode/skills/corig-quick"
            insert_tool(con,session,"skill",dict(status="completed",input=dict(id="corig-quick"),
                content=[dict(text=f"Base directory for this skill: {origin}")]),BASE+1000,BASE+1300)
            con.commit()
            row=metrics.measure(con,dict(id="031-alpha",session=session,status="exited",launched=True,
                start=1000.0,end=1010.0,pauses=[],sources={"alpha":"x"},arm="B"),60)
        self.assertEqual(row.get("contaminated",0),1)
        self.assertTrue(row["skill_invoked"])
        self.assertIsNone(row["skill_used"])
        self.assertEqual(row["skill_usage"],"not_assessed")


if __name__=="__main__":
    main(verbosity=2)
