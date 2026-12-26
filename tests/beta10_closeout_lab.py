# Beta10 closeout F2 regression: Lab attribution consumes SDK coverage_layers.
#
# Layers source (no hand-written layers passed off as SDK output): every
# receipt below is produced by sdk.verification.result.coverage(row) plus
# coverage_layers([dict(layers=...)], request_complete=True), i.e. the real
# SDK producers. The only exception is legacy_verified, which rewrites a
# covered business/data token from asserted to verified AFTER SDK generation:
# SDK coverage() emits asserted for covered business/data today, while
# verified is the legacy token in the same COVERAGE_ASSERTED set. That
# rewrite is disclosed here and in sdk_receipt, never claimed as SDK output.
#
# Rules pinned: business and data share asserted|verified eligibility;
# interaction uses executed; data_verified is bound to final digest, last-edit
# order and scope like business_verified; multi-entry events aggregate per
# layer (a later screenshot never erases a lit layer, a later same-scope
# failed layer downgrades it and evidence_status says so).
import json
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from unittest import TestCase, main

HERE = Path(__file__).resolve().parent
LAB = HERE / 'lab'
ROOT = Path(__file__).resolve().parents[1]
if str(LAB) not in sys.path: sys.path.insert(0, str(LAB))
if str(ROOT / 'sdk') not in sys.path: sys.path.insert(0, str(ROOT / 'sdk'))
import candidate, metrics
from verification.result import COVERAGE_ASSERTED, COVERAGE_POSITIVE, coverage, coverage_layers, summarize
from types import SimpleNamespace

BASE = 1_000_000
(ROOT / 'build/tmp').mkdir(parents=True, exist_ok=True)
REAL_EVIDENCE = ROOT / 'build/verification/b10-final-rework/evidence/P0-1'


def database():
    con = sqlite3.connect(':memory:')
    con.execute('CREATE TABLE session_message(session_id TEXT, type TEXT, data TEXT)')
    con.execute('CREATE TABLE session_part(session_id TEXT, type TEXT, data TEXT, time_created INTEGER, time_updated INTEGER)')
    return con


def insert_tool(connection, session, name, state, created, updated):
    connection.execute('INSERT INTO session_part VALUES (?,?,?,?,?)',
        (session, 'tool', json.dumps(dict(name=name, state=state), ensure_ascii=False), created, updated))


def sdk_receipt(digest, actions=(), failed_layers=(), legacy_verified=(), with_layers=True):
    # Real SDK production only: coverage() per-report layers, then
    # coverage_layers() request overlay. legacy_verified rewrites tokens
    # after generation (see header) for legacy-producer vocabulary coverage.
    row = dict(pages=1, output='shot.png', stage='layout', verdict='passed',
               steps=[dict(step=i + 1, action=a) for i, a in enumerate(actions)])
    child_layers = coverage(row)
    overlay = coverage_layers([dict(layers=child_layers)], request_complete=True,
                              failed_layers=failed_layers)
    for layer in legacy_verified:
        overlay[layer] = 'verified'
        child_layers[{'data_export': 'data'}.get(layer, layer)] = 'verified'
    child = dict(ok=True, verdict='passed', pages=1, source_sha256=digest)
    if with_layers: child['coverage_layers'] = child_layers
    doc = dict(ok=True, verdict='passed', source_sha256=digest, reviewed=1,
        reports=[child], report_mode='full', starter=False,
        coverage='complete', complete=True,
        execution_ok=True, state_trusted=True, failed=0, failures=[], errors=[], errors_count=0,
        unverified=[], unverified_reasons=[], not_covered=[], issue_count=0, issue_types={},
        failed_reports=0, failed_pages=0, failed_stages=0,
        next_step=None)
    if with_layers: doc['coverage_layers'] = overlay
    return json.dumps(doc, ensure_ascii=False)


def shell(con, session, command, output, start, finish, exit_code=0, truncated=False):
    meta = dict(exit=exit_code)
    if truncated: meta['truncated'] = True
    insert_tool(con, session, 'shell', dict(status='completed', input=dict(command=command), metadata=meta,
                                         content=[dict(text=output)]), BASE + round((start - 1000) * 1000), BASE + round((finish - 1000) * 1000))


def workspace_at(root, projects):
    space = root / 'workspace'
    for name, source in projects.items():
        folder = space / name; folder.mkdir(parents=True); (folder / 'main.py').write_text(source, 'utf8')
    return space


def digest_of(space, name):
    hasher = metrics._source_hash(); assert hasher is not None
    return hasher(space / name / 'main.py')


def kit_at(root):
    (root / '.codex-plugin').mkdir(parents=True, exist_ok=True)
    (root / '.codex-plugin/plugin.json').write_text('{}', 'utf8')
    (root / 'VERSION').write_text('9.9.9', 'ascii')
    (root / 'corig.exe').write_bytes(b'offline-kit-fixture')
    (root / 'skills/corig-app').mkdir(parents=True, exist_ok=True)
    (root / 'skills/corig-app/SKILL.md').write_text('# corig-app\n', 'utf8')
    return candidate.fingerprint(root)


def edit_event(con, session, tid, name, start, finish):
    insert_tool(con, session, 'edit', dict(status='completed', input=dict(filePath='D:/Lab/lab-x/' + tid + '/' + name + '/main.py'), content=[]), BASE + round((start - 1000) * 1000), BASE + round((finish - 1000) * 1000))


class CloseoutLayerTests(TestCase):
    def run_case(self, space, projects, steps, tid='031-alpha', batch=None):
        with closing(database()) as con:
            session = 's-' + tid
            for step in steps:
                if step[0] == 'edit': edit_event(con, session, tid, step[1], step[2], step[2] + 0.5)
                else: shell(con, session, *step)
            con.commit()
            task = dict(id=tid, session=session, status='exited', launched=True, start=1000.0, end=1010.0,
                      pauses=[], sources={name: 'x' for name in projects}, workspace=str(space), arm='B')
            return metrics.measure(con, task, 60, batch=batch)

    def single(self, actions, prefix='r4-one-', **receipt_kw):
        with tempfile.TemporaryDirectory(prefix=prefix, dir=ROOT / 'build/tmp') as tmp:
            space = workspace_at(Path(tmp), {'alpha': 'A=1\n'})
            digest = digest_of(space, 'alpha')
            kw = dict(receipt_kw)
            kw.setdefault('digest_override', None)
            receipt_digest = kw.pop('digest_override') or digest
            row = self.run_case(space, ('alpha',), [
                ('edit', 'alpha', 1001.0),
                ('corig verify alpha', sdk_receipt(receipt_digest, actions, **kw), 1002.0, 1003.0)])
        return row['attribution']['projects']['alpha'], row

    def test_vocab_single_source_no_drift(self):
        # Anti-drift: Lab vocabularies must equal the SDK public constants.
        self.assertEqual(tuple(metrics.BUSINESS_COVERED_LAYERS), tuple(COVERAGE_ASSERTED))
        self.assertEqual(tuple(metrics.DATA_COVERED_LAYERS), tuple(COVERAGE_ASSERTED))
        self.assertEqual(set(metrics.COVERAGE_POSITIVE), set(COVERAGE_POSITIVE))
        self.assertIn('executed', metrics.INTERACTION_COVERED_LAYERS)
        self.assertIn('executed', COVERAGE_POSITIVE)
        self.assertIn('asserted', COVERAGE_ASSERTED)
        self.assertIn('verified', COVERAGE_ASSERTED)

    def test_asserted_business_and_data_both_verified(self):
        # Bug regression: SDK data asserted must light data_verified (was None).
        proj, row = self.single(('state', 'file'))
        self.assertEqual(proj['business_layer'], 'asserted', proj)
        self.assertEqual(proj['data_layer'], 'asserted', proj)
        self.assertIs(proj['business_verified'], True, proj)
        self.assertIs(proj['data_verified'], True, proj)
        self.assertIs(proj['interaction_verified'], False, proj)
        self.assertEqual(proj['evidence_status'], 'verified', proj)
        self.assertIsNotNone(proj['first_complete_verify_seconds'], proj)
        self.assertIsNotNone(proj['first_effective_verify_seconds'], proj)

    def test_verified_legacy_tokens_both_verified(self):
        proj, row = self.single(('state', 'file'), legacy_verified=('business', 'data_export'))
        self.assertIs(proj['business_verified'], True, proj)
        self.assertIs(proj['data_verified'], True, proj)

    def test_screenshot_only_never_verifies_any_layer(self):
        proj, row = self.single(())
        self.assertTrue(proj['verification_scope_satisfied'], proj)
        self.assertTrue(proj['final_source_digest_matches'], proj)
        self.assertEqual(proj['business_layer'], 'uncovered', proj)
        self.assertEqual(proj['data_layer'], 'uncovered', proj)
        self.assertEqual(proj['interaction_layer'], 'uncovered', proj)
        self.assertIs(proj['business_verified'], False, proj)
        self.assertIs(proj['data_verified'], False, proj)
        self.assertIs(proj['interaction_verified'], False, proj)
        self.assertEqual(proj['evidence_status'], 'business_uncovered', proj)
        self.assertIs(row['attribution']['verified_for_final_candidate'], False)

    def test_interaction_only_verifies_interaction_only(self):
        proj, row = self.single(('click',))
        self.assertIs(proj['interaction_verified'], True, proj)
        self.assertEqual(proj['interaction_layer'], 'executed', proj)
        self.assertIs(proj['business_verified'], False, proj)
        self.assertIs(proj['data_verified'], False, proj)
        self.assertEqual(proj['evidence_status'], 'business_uncovered', proj)

    def test_business_pass_data_fail_still_verifies_business(self):
        proj, row = self.single(('state',))
        self.assertIs(proj['business_verified'], True, proj)
        self.assertEqual(proj['evidence_status'], 'verified', proj)
        self.assertEqual(proj['data_layer'], 'uncovered', proj)
        self.assertIs(proj['data_verified'], False, proj)
        self.assertIs(proj['interaction_verified'], False, proj)

    def test_data_pass_business_fail_still_verifies_data(self):
        proj, row = self.single(('file',))
        self.assertIs(proj['data_verified'], True, proj)
        self.assertEqual(proj['data_layer'], 'asserted', proj)
        self.assertIs(proj['business_verified'], False, proj)
        self.assertEqual(proj['evidence_status'], 'business_uncovered', proj)

    def test_all_three_layers_pass(self):
        proj, row = self.single(('state', 'file', 'click'))
        self.assertIs(proj['business_verified'], True, proj)
        self.assertIs(proj['data_verified'], True, proj)
        self.assertIs(proj['interaction_verified'], True, proj)
        self.assertEqual(proj['evidence_status'], 'verified', proj)

    def test_multi_entry_per_layer_merge(self):
        with tempfile.TemporaryDirectory(prefix='r4-merge-', dir=ROOT / 'build/tmp') as tmp:
            space = workspace_at(Path(tmp), {'alpha': 'A=1\n'})
            digest = digest_of(space, 'alpha')
            row = self.run_case(space, ('alpha',), [
                ('edit', 'alpha', 1001.0),
                ('corig verify alpha', sdk_receipt(digest, ('state',)), 1002.0, 1003.0),
                ('corig verify alpha/sub', sdk_receipt(digest, ('file', 'click')), 1004.0, 1005.0)])
        proj = row['attribution']['projects']['alpha']
        self.assertEqual(set(proj['verification_targets']), {'alpha', 'alpha/sub'}, proj)
        self.assertIs(proj['business_verified'], True, proj)
        self.assertIs(proj['data_verified'], True, proj)
        self.assertIs(proj['interaction_verified'], True, proj)
        self.assertEqual(proj['evidence_status'], 'verified', proj)

    def test_later_screenshot_does_not_erase_lit_layers(self):
        with tempfile.TemporaryDirectory(prefix='r4-shotlater-', dir=ROOT / 'build/tmp') as tmp:
            space = workspace_at(Path(tmp), {'alpha': 'A=1\n'})
            digest = digest_of(space, 'alpha')
            row = self.run_case(space, ('alpha',), [
                ('edit', 'alpha', 1001.0),
                ('corig verify alpha', sdk_receipt(digest, ('state', 'file', 'click')), 1002.0, 1003.0),
                ('corig verify alpha/sub', sdk_receipt(digest, ()), 1004.0, 1005.0)])
        proj = row['attribution']['projects']['alpha']
        self.assertIs(proj['business_verified'], True, proj)
        self.assertIs(proj['data_verified'], True, proj)
        self.assertIs(proj['interaction_verified'], True, proj)
        self.assertEqual(proj['evidence_status'], 'verified', proj)

    def test_later_same_scope_failure_downgrades_business(self):
        with tempfile.TemporaryDirectory(prefix='r4-downgb-', dir=ROOT / 'build/tmp') as tmp:
            space = workspace_at(Path(tmp), {'alpha': 'A=1\n'})
            digest = digest_of(space, 'alpha')
            row = self.run_case(space, ('alpha',), [
                ('edit', 'alpha', 1001.0),
                ('corig verify alpha', sdk_receipt(digest, ('state', 'file', 'click')), 1002.0, 1003.0),
                ('corig verify alpha', sdk_receipt(digest, ('state', 'file', 'click'), failed_layers=('business',)), 1004.0, 1005.0)])
        proj = row['attribution']['projects']['alpha']
        self.assertIs(proj['business_verified'], False, proj)
        self.assertIs(proj['data_verified'], True, proj)
        self.assertIs(proj['interaction_verified'], True, proj)
        self.assertEqual(proj['evidence_status'], 'business_failed', proj)

    def test_later_same_scope_failure_downgrades_data_only(self):
        with tempfile.TemporaryDirectory(prefix='r4-downgd-', dir=ROOT / 'build/tmp') as tmp:
            space = workspace_at(Path(tmp), {'alpha': 'A=1\n'})
            digest = digest_of(space, 'alpha')
            row = self.run_case(space, ('alpha',), [
                ('edit', 'alpha', 1001.0),
                ('corig verify alpha', sdk_receipt(digest, ('state', 'file', 'click')), 1002.0, 1003.0),
                ('corig verify alpha', sdk_receipt(digest, ('state', 'file', 'click'), failed_layers=('data_export',)), 1004.0, 1005.0)])
        proj = row['attribution']['projects']['alpha']
        self.assertIs(proj['business_verified'], True, proj)
        self.assertIs(proj['data_verified'], False, proj)
        self.assertEqual(proj['evidence_status'], 'data_failed', proj)

    def test_later_failure_then_recovery_reverifies(self):
        with tempfile.TemporaryDirectory(prefix='r4-recover-', dir=ROOT / 'build/tmp') as tmp:
            space = workspace_at(Path(tmp), {'alpha': 'A=1\n'})
            digest = digest_of(space, 'alpha')
            row = self.run_case(space, ('alpha',), [
                ('edit', 'alpha', 1001.0),
                ('corig verify alpha', sdk_receipt(digest, ('state', 'file', 'click')), 1002.0, 1003.0),
                ('corig verify alpha', sdk_receipt(digest, ('state', 'file', 'click'), failed_layers=('business',)), 1004.0, 1005.0),
                ('corig verify alpha', sdk_receipt(digest, ('state', 'file', 'click')), 1006.0, 1007.0)])
        proj = row['attribution']['projects']['alpha']
        self.assertIs(proj['business_verified'], True, proj)
        self.assertEqual(proj['evidence_status'], 'verified', proj)

    def test_edit_after_verification_invalidates_all_layers(self):
        with tempfile.TemporaryDirectory(prefix='r4-edit-', dir=ROOT / 'build/tmp') as tmp:
            space = workspace_at(Path(tmp), {'alpha': 'A=1\n'})
            digest = digest_of(space, 'alpha')
            row = self.run_case(space, ('alpha',), [
                ('edit', 'alpha', 1001.0),
                ('corig verify alpha', sdk_receipt(digest, ('state', 'file', 'click')), 1002.0, 1003.0),
                ('edit', 'alpha', 1005.0)])
        proj = row['attribution']['projects']['alpha']
        self.assertIs(proj['business_verified'], False, proj)
        self.assertIs(proj['data_verified'], False, proj)
        self.assertIs(proj['interaction_verified'], False, proj)
        self.assertEqual(proj['evidence_status'], 'edited_after_verification', proj)
        self.assertIs(proj['last_verification_after_last_edit'], False, proj)

    def test_digest_mismatch_forces_data_false_with_priority_status(self):
        proj, row = self.single(('state', 'file', 'click'), digest_override='f' * 64)
        self.assertFalse(proj['final_source_digest_matches'], proj)
        self.assertIs(proj['business_verified'], False, proj)
        self.assertIs(proj['data_verified'], False, proj)
        self.assertIs(proj['interaction_verified'], False, proj)
        self.assertEqual(proj['evidence_status'], 'digest_mismatch', proj)

    def test_digest_mismatch_verified_token_never_mislabels_data(self):
        # Before-fix mislabel: data verified token stayed True on mismatch.
        proj, row = self.single(('state', 'file'), legacy_verified=('data_export',), digest_override='f' * 64)
        self.assertFalse(proj['final_source_digest_matches'], proj)
        self.assertIs(proj['data_verified'], False, proj)
        self.assertEqual(proj['evidence_status'], 'digest_mismatch', proj)

    def test_historical_receipt_without_layers_is_insufficient(self):
        proj, row = self.single(('state', 'file', 'click'), with_layers=False)
        self.assertIsNone(proj['business_layer'], proj)
        self.assertIsNone(proj['data_layer'], proj)
        self.assertIsNone(proj['interaction_layer'], proj)
        self.assertIsNone(proj['business_verified'], proj)
        self.assertIsNone(proj['data_verified'], proj)
        self.assertIsNone(proj['interaction_verified'], proj)
        self.assertEqual(proj['evidence_status'], 'insufficient_evidence', proj)
        self.assertIsNot(row['attribution']['verified_for_final_candidate'], True)

    def test_multi_project_isolation(self):
        with tempfile.TemporaryDirectory(prefix='r4-multi-', dir=ROOT / 'build/tmp') as tmp:
            root = Path(tmp); space = workspace_at(root, {'alpha': 'A=1\n', 'beta': 'B=2\n'})
            da, db = digest_of(space, 'alpha'), digest_of(space, 'beta')
            row = self.run_case(space, ('alpha', 'beta'), [
                ('edit', 'alpha', 1001.0), ('edit', 'beta', 1001.5),
                ('corig verify alpha', sdk_receipt(da, ('state', 'file', 'click')), 1002.0, 1003.0),
                ('corig verify beta', sdk_receipt(db, ()), 1003.5, 1004.0)], tid='032-two')
        attr = row['attribution']
        self.assertIs(attr['projects']['alpha']['business_verified'], True, attr)
        self.assertIs(attr['projects']['alpha']['data_verified'], True, attr)
        self.assertIs(attr['projects']['beta']['business_verified'], False, attr)
        self.assertIs(attr['projects']['beta']['data_verified'], False, attr)
        self.assertIs(attr['projects']['beta']['interaction_verified'], False, attr)
        self.assertEqual(attr['projects']['beta']['evidence_status'], 'business_uncovered', attr)
        self.assertFalse(attr['all_projects_verified'])
        self.assertEqual(attr['verified_projects'], ['alpha'])

    def test_candidate_mismatch_blocks_all_final_candidate_layers(self):
        with tempfile.TemporaryDirectory(prefix='r4-cand-', dir=ROOT / 'build/tmp') as tmp:
            root = Path(tmp); kit = kit_at(root / 'kit')
            space = workspace_at(root, {'alpha': 'A=1\n'})
            digest = digest_of(space, 'alpha')
            fresh = self.run_case(space, ('alpha',), [
                ('edit', 'alpha', 1001.0),
                ('corig verify alpha', sdk_receipt(digest, ('state', 'file', 'click')), 1002.0, 1003.0)], batch={'kit': kit})
            (root / 'kit' / 'VERSION').write_text('9.9.10', 'ascii')
            changed = self.run_case(space, ('alpha',), [
                ('edit', 'alpha', 1001.0),
                ('corig verify alpha', sdk_receipt(digest, ('state', 'file', 'click')), 1002.0, 1003.0)], batch={'kit': kit})
        self.assertEqual(fresh['candidate']['status'], 'verified')
        self.assertTrue(fresh['attribution']['verified_for_final_candidate'])
        self.assertEqual(changed['candidate']['status'], 'mismatch')
        self.assertIs(changed['attribution']['verified_for_final_candidate'], False)
        project=changed['attribution']['projects']['alpha']
        self.assertEqual(project['evidence_status'],'candidate_mismatch')
        self.assertTrue(all(project[layer] is False for layer in
                            ('business_verified','data_verified','interaction_verified')))

    def test_failed_sdk_receipt_revokes_same_request_only(self):
        with tempfile.TemporaryDirectory(prefix='r4-fail-', dir=ROOT / 'build/tmp') as tmp:
            root=Path(tmp)
            space=workspace_at(root,{'alpha':'A=1\n'})
            kit={'kit':kit_at(root/'kit')}
            digest=digest_of(space,'alpha')
            command='corig verify alpha --steps checked.json'
            good=sdk_receipt(digest,('state','file','click'))
            initial=(command,good,1001.0,1002.0)
            for stage in ('business','interaction'):
                failed=summarize([dict(verdict='failed',pages=1,stage=stage,output='shot.png',
                                       source_sha256=digest,failed=1)],digest,SimpleNamespace())
                negative=(command,json.dumps(failed),1003.0,1004.0,1)
                for steps,expected in (
                    ([initial,negative],False),
                    ([initial,(command,negative[1]+'\nExit code: 1',1003.0,1004.0,1)],False),
                    ([initial,('corig verify alpha --steps other.json',*negative[1:])],True),
                    ([initial,negative,(command,good,1005.0,1006.0)],True),
                    ([initial,(command,negative[1][:-1],1003.0,1004.0,1)],True),
                    ([initial,(command,json.dumps(dict(failed,reports=[])),1003.0,1004.0,1)],True),
                ):
                    report=self.run_case(space,('alpha',),steps,batch=kit)['attribution']
                    self.assertIs(report['verified_for_final_candidate'],expected,report)
                project=self.run_case(space,('alpha',),[initial,negative],batch=kit)['attribution']['projects']['alpha']
                self.assertIs(project[stage+'_verified'],False,project)

    def test_truncated_receipt_never_proves_any_layer(self):
        # Same cut-receipt shape as beta10_b13_lab_metrics RecoveryTests.
        with tempfile.TemporaryDirectory(prefix='r4-trunc-', dir=ROOT / 'build/tmp') as tmp:
            space = workspace_at(Path(tmp), {'alpha': 'A=1\n'})
            digest = digest_of(space, 'alpha')
            cut = sdk_receipt(digest, ('state', 'file', 'click'))[:120]
            with closing(database()) as con:
                session = 's-trunc'
                edit_event(con, session, '033-alpha', 'alpha', 1001.0, 1001.5)
                shell(con, session, 'corig verify alpha', cut, 1002.0, 1003.0, truncated=True)
                con.commit()
                row = metrics.measure(con, dict(id='033-alpha', session=session, status='exited', launched=True,
                    start=1000.0, end=1010.0, pauses=[], sources={'alpha': 'x'}, workspace=str(space), arm='B'), 60)
        proj = row['attribution']['projects']['alpha']
        self.assertIsNot(proj['business_verified'], True, proj)
        self.assertIsNot(proj['data_verified'], True, proj)
        self.assertIsNot(proj['interaction_verified'], True, proj)
        self.assertIn('truncated_shell', row['unverified'])


class RealReceiptReplayTests(TestCase):
    def test_real_final_fifth_receipts_business_uncovered(self):
        names = ('hy1', 'hy2', 'hy3', 'hy4', 'muse2', 'muse3', 'muse5', 'muse6')
        projects = REAL_EVIDENCE / 'projects'
        for name in names:
            text = (REAL_EVIDENCE / 'final-fifth-real' / (name + '-default') / 'stdout.json').read_text('utf8')
            doc = json.loads(text)
            self.assertEqual(doc['coverage_layers']['business'], 'uncovered', (name, doc['coverage_layers']))
            tid = '001-' + name; session = 's-' + name
            with closing(database()) as con:
                insert_tool(con, session, 'edit', dict(status='completed', input=dict(filePath='D:/Lab/lab-x/' + tid + '/' + name + '/main.py'), content=[]), BASE + 1000, BASE + 2000)
                insert_tool(con, session, 'shell', dict(status='completed', input=dict(command='corig verify ' + name), metadata=dict(exit=0), content=[dict(text=text)]), BASE + 3000, BASE + 4000)
                con.commit()
                row = metrics.measure(con, dict(id=tid, session=session, status='exited', launched=True, start=1000.0, end=1010.0, pauses=[], sources={name: 'x'}, workspace=str(projects)), 60)
            proj = row['attribution']['projects'][name]
            self.assertIs(proj['business_verified'], False, (name, proj))
            self.assertNotEqual(proj['evidence_status'], 'verified', (name, proj))
            self.assertEqual(proj['business_layer'], 'uncovered', (name, proj))
            self.assertEqual(proj['data_layer'], 'uncovered', (name, proj))
            self.assertIs(proj['data_verified'], False, (name, proj))
            self.assertIsNot(proj['interaction_verified'], True, (name, proj))
            if doc['verdict'] == 'passed':
                self.assertEqual(proj['evidence_status'], 'business_uncovered', (name, proj))


if __name__ == '__main__':
    main(verbosity=2)
