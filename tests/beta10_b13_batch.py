"""Beta 10 final rework P0-3: ParameterGrid/ParameterBatch transport consistency matrix.

Independent spies assert actual transport target, exact values, call count and order for
stable plans, reentrant callbacks, dynamic fields, partial failures/retry and async transport.
Run from the repository root: python -B tests/beta10_b13_batch.py
"""
import copy
import inspect
import json
import os
from pathlib import Path
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sdk = ROOT / 'sdk'
sys.path.insert(0, str(sdk))
TMP = tempfile.TemporaryDirectory(prefix='b13-batch-')
for key in ('CORIG_PREVIEW','CORIG_DEMO','CORIG_REPLAY','CORIG_EXERCISE','CORIG_HIDDEN','CORIG_APP_ID','CORIG_SECRET','CORIG_PROFILE'):
    os.environ.pop(key, None)
os.environ.update(CORIG_DATA=str(Path(TMP.name) / 'data'), CORIG_SCOPE='b13-batch',
                  USERPROFILE=str(Path(TMP.name) / 'user'), LOCALAPPDATA=str(Path(TMP.name) / 'profile'))

from corig import App, ui

RESULTS = {}
EVENTS = []


def expect_error(fragment, call, error_type=ValueError):
    try:
        call()
    except error_type as exc:
        assert fragment in str(exc), (fragment, str(exc))
        return exc
    raise AssertionError('Expected %s containing %r' % (error_type.__name__, fragment))


def make_grid(target, events, device=None, *, write=None, fields=None, source=None):
    device = device if device is not None else {'speed': 0.0, 'ratio': 0.0}
    def read(keys):
        events.append({'target': target, 'op': 'read', 'keys': tuple(keys)})
        return {k: device[k] for k in keys}
    def default_write(changes):
        events.append({'target': target, 'op': 'write', 'values': copy.deepcopy(dict(changes))})
        if write is not None:
            return write(changes)
        device.update(changes)
        return {k: device[k] for k in changes}
    if source is not None:
        fields = []
    else:
        fields = fields or [ui.number('Speed', name='speed', value=device.get('speed', 0.0), min=0, max=100),
                            ui.number('Ratio', name='ratio', value=device.get('ratio', 0.0), min=0, max=10)]
    return ui.ParameterGrid(fields, read, default_write, source=source), device


def writes(events):
    return [(e['target'], e['values']) for e in events if e['op'] == 'write']


def rows_by_target(batch):
    return {row['target']: row for row in batch.state()['rows']}


def check(name, fn):
    try:
        fn()
    except Exception as exc:
        RESULTS[name] = {'status': 'failed', 'error': type(exc).__name__ + ': ' + str(exc)}
    else:
        RESULTS[name] = {'status': 'passed'}


def test_exact_four():
    # S1 normal fixed target simple usage
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    assert batch.preview(['A', 'B']) == {'A': {'speed': 1.0}, 'B': {'speed': 2.0}}
    assert batch.preview_valid()
    batch.commit()
    assert writes(events) == [('A', {'speed': 1.0}), ('B', {'speed': 2.0})], writes(events)
    assert da == {'speed': 1.0, 'ratio': 0.0} and db == {'speed': 2.0, 'ratio': 0.0}
    assert [r['status'] for r in batch.state()['rows']] == ['confirmed', 'confirmed']

    # S2 A callback edits B to 42; only A may be sent and B must be expired/stale.
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    batch.preview(['A', 'B'])
    original = a.submit
    def aw(changes):
        b.edit('speed', 42.0)
        return original(changes)
    a.submit = aw
    batch.commit()
    assert writes(events) == [('A', {'speed': 1.0})], writes(events)
    assert db['speed'] == 0.0 and b.actual == {}
    rows = rows_by_target(batch)
    assert rows['A']['status'] == 'confirmed' and rows['B']['status'] == 'stale', rows
    assert rows['B']['error'] == 'Draft changed since preview' and rows['B']['ticket'] is None and not rows['B']['pending']
    assert b.state()['changes'] == {'speed': 42.0}

    # S3 A callback invalidates B, then rebuilds the identical value draft; old ticket cannot send.
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    preview_ticket = b.ticket
    batch.preview(['A', 'B'])
    original = a.submit
    def aw2(changes):
        b.invalidate()
        b.edit('speed', 2.0)
        return original(changes)
    a.submit = aw2
    batch.commit()
    assert writes(events) == [('A', {'speed': 1.0})], writes(events)
    assert b.ticket == preview_ticket + 1 and b.actual == {} and db['speed'] == 0.0
    row = rows_by_target(batch)['B']
    assert row['status'] == 'stale' and row['error'] == 'Transaction changed', row
    assert row['ticket'] is None and not row['pending'] and not row['acknowledged']
    assert b.state()['changes'] == {'speed': 2.0}

    # S4 A callback removes B from live bound selection; B must not be written.
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    selected = ['A', 'B']
    batch = ui.ParameterBatch({'A': a, 'B': b}, selection=lambda: selected)
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    batch.preview()
    original = a.submit
    def aw3(changes):
        selected[:] = ['A']
        return original(changes)
    a.submit = aw3
    batch.commit()
    assert writes(events) == [('A', {'speed': 1.0})], writes(events)
    assert db['speed'] == 0.0 and b.actual == {}
    row = rows_by_target(batch)['B']
    assert row['status'] == 'stale' and row['error'] == 'Selection changed since preview', row
    assert row['pending'] is False and row['acknowledged'] is False and row['ticket'] is None


def test_preview_stable_snapshot():
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('ratio', 2.5)
    frozen = batch.preview(['A', 'B'])
    frozen['A']['speed'] = 99.0
    assert batch.plan == {'A': {'speed': 1.0}, 'B': {'ratio': 2.5}}
    assert batch.state()['rows'][0]['values'] == {'speed': 1.0}
    # Mutation of either a field value or field set expires the plan before any transport.
    a.edit('speed', 1.5)
    assert not batch.preview_valid()
    expect_error('Draft changed', lambda: batch.commit())
    assert events == [] and batch.state()['rows'] == []
    a.edit('speed', 1.0)
    expect_error('Preview before commit', lambda: batch.commit())
    assert events == []

    # Adding or removing fields in a dynamic source invalidates the frozen field set.
    for change in ('remove', 'add', 'reset'):
        events[:] = []
        live = [ui.number('Speed', name='speed', value=0.0, min=0, max=100)]
        b, db = make_grid('B', events, source=lambda: list(live), fields=[ui.number('Speed', name='speed', value=0.0, min=0, max=100)])
        b.fields.clear(); b.sync()
        a, da = make_grid('A', events)
        batch = ui.ParameterBatch({'A': a, 'B': b})
        a.edit('speed', 1.0); b.edit('speed', 2.0)
        batch.preview(['A', 'B'])
        if change == 'remove':
            live[:] = []
        elif change == 'add':
            live[:] = [ui.number('Speed', name='speed', value=0.0, min=0, max=100),
                       ui.number('Ratio', name='ratio', value=0.0, min=0, max=10)]
        else:
            # Same field set and same restored value is still valid only without a ticket change.
            b.reset()
        assert not batch.preview_valid()
        expect_error('Draft changed' if change == 'reset' else 'Fields changed', lambda: batch.commit())
        assert events == [], (change, events)

    # Field-set change on B detected at per-target recheck after A was already sent.
    events = []
    live = [ui.number('Speed', name='speed', value=0.0, min=0, max=100),
            ui.number('Ratio', name='ratio', value=0.0, min=0, max=10)]
    b, db = make_grid('B', events, source=lambda: list(live), fields=[])
    b.fields.clear(); b.sync()
    a, da = make_grid('A', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    batch.preview(['A', 'B'])
    original = a.submit
    def aw(changes):
        live[:] = [ui.number('Speed', name='speed', value=0.0, min=0, max=100)]
        return original(changes)
    a.submit = aw
    batch.commit()
    assert writes(events) == [('A', {'speed': 1.0})], writes(events)
    row = rows_by_target(batch)['B']
    assert row['status'] == 'stale' and row['error'] == 'Fields changed since preview', row

    # Rebuilding the same names/types/values without changing ticket or draft is a valid plan.
    events = []
    live = [ui.number('Speed', name='speed', value=0.0, min=0, max=100)]
    b, db = make_grid('B', events, source=lambda: list(live), fields=[])
    b.fields.clear(); b.sync()
    a, da = make_grid('A', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    batch.preview(['A', 'B'])
    original = a.submit
    def aw_same(changes):
        live[:] = [ui.number('Speed', name='speed', value=0.0, min=0, max=100)]
        return original(changes)
    a.submit = aw_same
    batch.commit()
    assert writes(events) == [('A', {'speed': 1.0}), ('B', {'speed': 2.0})], writes(events)
    assert [r['status'] for r in batch.state()['rows']] == ['confirmed', 'confirmed']

    # Busy transaction, context switch and changed ticket each reject the whole preview cleanly.
    for kind in ('context', 'ticket', 'busy'):
        events[:] = []
        a, da = make_grid('A', events); b, db = make_grid('B', events)
        batch = ui.ParameterBatch({'A': a, 'B': b})
        a.edit('speed', 1.0); b.edit('ratio', 2.0)
        batch.preview(['A', 'B'])
        if kind == 'context':
            b.bind('C')
            fragment = 'Target changed'
        elif kind == 'ticket':
            b.invalidate(); b.edit('ratio', 2.0)
            fragment = 'Transaction changed'
        else:
            b.submit = lambda changes: None
            b.write()  # external transaction pending on B
            events.clear()
            fragment = 'Target changed or busy'
        assert not batch.preview_valid()
        expect_error(fragment, lambda: batch.commit())
        assert events == [], (kind, events)

    # A rejected replacement preview never leaves the older plan committable.
    events[:] = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('ratio', 2.0)
    batch.preview(['A', 'B'])
    b.reset()
    expect_error('Select targets', lambda: batch.preview(['A', 'B']))
    assert batch.plan == {} and not batch.preview_valid()
    expect_error('Preview before commit', lambda: batch.commit())
    assert events == []


def test_selection_and_binding_boundaries():
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    selected = ['A', 'B']
    batch = ui.ParameterBatch({'A': a, 'B': b}, selection=lambda: selected)
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    assert batch.preview() == {'A': {'speed': 1.0}, 'B': {'speed': 2.0}}
    assert batch.preview_valid() and batch.preview_valid(names=['A', 'B'])
    selected.append('C')
    assert not batch.preview_valid() and not batch.preview_valid(names=['A', 'B'])
    expect_error('Selection changed', lambda: batch.commit())
    assert events == [] and batch.plan == {}

    # Mutable legacy names collection is guarded against in-place edits.
    events[:] = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    names = ['A', 'B']
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    batch.preview(names)
    names[:] = ['B']
    assert not batch.preview_valid()
    expect_error('Selection changed', lambda: batch.commit())
    assert events == []

    # Caller replacing an external variable is unknowable to a fixed unbound batch; passing
    # current names catches it. Dynamic callers must bind selection or an equivalent live callable.
    events[:] = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    external = ['A', 'B']
    batch.preview(external)
    external = ['B']
    assert batch.preview_valid()  # no live binding exists to observe the rebound variable
    assert not batch.preview_valid(names=external)
    expect_error('Selection changed', lambda: batch.commit(names=external))
    assert events == [] and batch.plan == {}
    # Fixed target simple usage with current explicit names succeeds.
    events[:] = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    batch.preview(['A', 'B']); batch.commit(names=['A', 'B'])
    assert writes(events) == [('A', {'speed': 1.0}), ('B', {'speed': 2.0})]


def test_callback_mutations_and_reentrancy():
    # A callback edits B draft value; no unconfirmed value enters transport (repeats baseline P1).
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 15.0); b.edit('ratio', 2.5)
    batch.preview(['A', 'B'])
    original = a.submit
    def aw(changes):
        b.edit('ratio', 4.4)
        return original(changes)
    a.submit = aw
    batch.commit()
    assert writes(events) == [('A', {'speed': 15.0})], writes(events)
    rows = rows_by_target(batch)
    assert rows['B']['status'] == 'stale' and rows['B']['error'] == 'Draft changed since preview'
    assert db['ratio'] == 0.0

    # A callback adds a new dynamic draft field on B; no new field may be sent.
    events = []
    live = [ui.number('Ratio', name='ratio', value=0.0, min=0, max=10)]
    b, db = make_grid('B', events, source=lambda: list(live), fields=[])
    b.fields.clear(); b.sync()
    a, da = make_grid('A', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 15.0); b.edit('ratio', 2.5)
    batch.preview(['A', 'B'])
    original = a.submit
    def aw_dyn(changes):
        live[:] = [ui.number('Ratio', name='ratio', value=0.0, min=0, max=10),
                   ui.number('Torque', name='torque', value=0.0, min=0, max=50)]
        b.sync(); b.edit('torque', 9.0)
        return original(changes)
    a.submit = aw_dyn
    batch.commit()
    assert writes(events) == [('A', {'speed': 15.0})], writes(events)
    row = rows_by_target(batch)['B']
    assert row['status'] == 'stale' and row['error'] == 'Fields changed since preview', row
    assert db.get('torque', 0.0) == 0.0

    # A callback starts an asynchronous transaction on B: B is busy, outer batch sends nothing more.
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    batch.preview(['A', 'B'])
    original = a.submit
    def aw_other(changes):
        def pending_b(values):
            events.append({'target': 'B', 'op': 'write', 'values': dict(values)})
            return None
        b.submit = pending_b
        b.edit('speed', 7.0)
        b.write()  # other transaction started from A callback, transport spy records once
        return original(changes)
    a.submit = aw_other
    batch.commit()
    # B's callback write enters transport before A's own spy logs its returned write.
    assert writes(events) == [('B', {'speed': 7.0}), ('A', {'speed': 1.0})], writes(events)
    rows = rows_by_target(batch)
    assert rows['A']['status'] == 'confirmed'
    assert rows['B']['status'] == 'stale' and rows['B']['error'] == 'Target changed or busy', rows['B']
    assert rows['B']['pending'] is False and rows['B']['acknowledged'] is False and rows['B']['ticket'] is None
    assert b.transaction is not None and b.actual == {}
    assert len([e for e in events if e['target'] == 'B' and e['op'] == 'write']) == 1

    # A callback starts and completes another B transaction: exactly one B write (the callback's).
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    batch.preview(['A', 'B'])
    original = a.submit
    def aw_sync_other(changes):
        b.edit('speed', 7.0)
        b.write()
        return original(changes)
    a.submit = aw_sync_other
    batch.commit()
    assert writes(events) == [('B', {'speed': 7.0}), ('A', {'speed': 1.0})], writes(events)
    row = rows_by_target(batch)['B']
    assert row['status'] == 'stale' and row['error'] == 'Transaction changed' and row['actual'] == {'speed': 7.0}
    assert db['speed'] == 7.0

    # A callback invalidates B ticket then restores identical plan value without extra edit.
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    batch.preview(['A', 'B'])
    original = a.submit
    def aw_inv(changes):
        b.invalidate(); b.edit('speed', 2.0)
        return original(changes)
    a.submit = aw_inv
    batch.commit()
    assert writes(events) == [('A', {'speed': 1.0})]
    assert rows_by_target(batch)['B']['status'] == 'stale'

    # Reentrant commit is rejected without clearing the outer plan and without duplicate sends.
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    batch.preview(['A', 'B'])
    nested = []
    original = a.submit
    def aw_re(changes):
        try: batch.commit()
        except Exception as exc: nested.append(type(exc).__name__ + ': ' + str(exc))
        try: batch.preview(['A', 'B'])
        except Exception as exc: nested.append(type(exc).__name__ + ': ' + str(exc))
        return original(changes)
    a.submit = aw_re
    batch.commit()
    assert nested == ['ValueError: Batch commit already in progress', 'ValueError: Batch commit already in progress'], nested
    assert writes(events) == [('A', {'speed': 1.0}), ('B', {'speed': 2.0})], writes(events)
    assert [r['status'] for r in batch.state()['rows']] == ['confirmed', 'confirmed']
    assert batch.plan == {'A': {'speed': 1.0}, 'B': {'speed': 2.0}}

    # Uncaught reentrant commit fails only the invoking target; the other independent target sends once.
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    batch.preview(['A', 'B'])
    original = a.submit
    def aw_raise(changes):
        result = original(changes)  # physical write reached transport before reentrant failure
        batch.commit()
        return result
    a.submit = aw_raise
    batch.commit()
    assert writes(events) == [('A', {'speed': 1.0}), ('B', {'speed': 2.0})], writes(events)
    rows = rows_by_target(batch)
    assert rows['A']['status'] == 'failed' and 'Batch commit already in progress' in rows['A']['error'], rows['A']
    assert rows['B']['status'] == 'confirmed'

    # cancel_preview from first callback stops every later unsent target and keeps sent evidence.
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events); c, dc = make_grid('C', events)
    batch = ui.ParameterBatch({'A': a, 'B': b, 'C': c})
    a.edit('speed', 1.0); b.edit('speed', 2.0); c.edit('speed', 3.0)
    batch.preview(['A', 'B', 'C'])
    original = a.submit
    def aw_cancel(changes):
        batch.cancel_preview()
        return original(changes)
    a.submit = aw_cancel
    batch.commit()
    assert writes(events) == [('A', {'speed': 1.0})], writes(events)
    rows = rows_by_target(batch)
    assert rows['A']['status'] == 'confirmed'
    assert rows['B']['status'] == 'not_sent' and rows['B']['error'] == 'Preview cancelled'
    assert rows['C']['status'] == 'not_sent' and rows['C']['error'] == 'Preview cancelled'
    assert rows['B']['pending'] is False and rows['C']['ticket'] is None
    assert db['speed'] == 0.0 and dc['speed'] == 0.0
    assert not batch.preview_valid()
    expect_error('Preview before commit', lambda: batch.commit())
    expect_error('Nothing to retry', lambda: batch.commit(retry=True))
    assert writes(events) == [('A', {'speed': 1.0})]

    # Queries never consume a valid plan and never write.
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('ratio', 2.5)
    batch.preview(['A', 'B'])
    before = copy.deepcopy(batch.plan)
    for _ in range(3):
        assert batch.preview_valid()
        assert [r['status'] for r in batch.state()['rows']] == ['preview', 'preview']
        a.state(); b.state()
    assert batch.plan == before and events == []
    b.edit('ratio', 4.4)
    assert not batch.preview_valid()  # false query neither clears plan nor writes
    assert batch.plan == before and events == []
    b.edit('ratio', 2.5)
    assert batch.preview_valid() and batch.plan == before
    batch.commit()
    assert writes(events) == [('A', {'speed': 1.0}), ('B', {'ratio': 2.5})]
    # cancel_preview after sent history is a no-op preserving state, never writes.
    rows_before = copy.deepcopy(batch.state())
    batch.cancel_preview()
    assert batch.state() == rows_before and writes(events) == [('A', {'speed': 1.0}), ('B', {'ratio': 2.5})]


def test_auth_and_callback_failures_retry():
    # Authorization/visibility is rechecked per target after A already sent; failure is recorded, no transport.
    for check_mode, fragment in (('enabled', 'disabled'), ('visible', 'Hidden parameter'), ('readonly', 'readonly')):
        events = []
        a, da = make_grid('A', events); b, db = make_grid('B', events)
        batch = ui.ParameterBatch({'A': a, 'B': b})
        a.edit('speed', 1.0); b.edit('speed', 2.0)
        if check_mode == 'enabled':
            b.fields['speed'].enabled = False
            b.fields['speed'].disabled_reason = 'interlock active'
            fragment = 'interlock active'
        elif check_mode == 'visible':
            b.fields['speed'].visible = False
        else:
            b.fields['speed'].readonly = True
        batch.preview(['A', 'B'])
        batch.commit()
        assert writes(events) == [('A', {'speed': 1.0})], (check_mode, writes(events))
        row = rows_by_target(batch)['B']
        assert row['status'] == 'failed' and row['ticket'] is None and row['pending'] is False, row
        assert fragment in row['error'], (check_mode, row['error'])
        assert set(row['failures']) == {'speed'} and db['speed'] == 0.0
        # Restore permission and explicit retry sends only the failed planned field.
        b.fields['speed'].enabled = True; b.fields['speed'].disabled_reason = ''
        b.fields['speed'].visible = True; b.fields['speed'].readonly = False
        batch.commit(retry=True)
        assert writes(events) == [('A', {'speed': 1.0}), ('B', {'speed': 2.0})], (check_mode, writes(events))
        assert [r['status'] for r in batch.state()['rows']] == ['confirmed', 'confirmed']

    # Whole-batch preflight flags target stale when disabled? No: authorization is per-target
    # before transact, first target auth failure still lets independent second target commit.
    events = []
    a, da = make_grid('A', events); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    a.fields['speed'].enabled = False; a.fields['speed'].disabled_reason = 'A locked'
    batch.preview(['A', 'B'])
    batch.commit()
    assert writes(events) == [('B', {'speed': 2.0})], writes(events)
    rows = rows_by_target(batch)
    assert rows['A']['status'] == 'failed' and 'A locked' in rows['A']['error']
    assert rows['B']['status'] == 'confirmed' and da['speed'] == 0.0 and db['speed'] == 2.0
    a.fields['speed'].enabled = True
    batch.commit(retry=True)
    assert writes(events) == [('B', {'speed': 2.0}), ('A', {'speed': 1.0})], writes(events)
    assert rows_by_target(batch)['A']['status'] == 'confirmed'

    # Transport exception on A still allows B once; retry only failed A with exact confirmed values.
    events = []
    failures = {'A': True, 'B': False}
    def wa(changes):
        if failures['A']: raise ConnectionError('motor A offline')
        da.update(changes); return {k: da[k] for k in changes}
    a, da = make_grid('A', events, write=wa); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 11.0); a.edit('ratio', 2.5); b.edit('speed', 22.0)
    batch.preview(['A', 'B'])
    batch.commit()
    assert writes(events) == [('A', {'speed': 11.0, 'ratio': 2.5}), ('B', {'speed': 22.0})], writes(events)
    rows = rows_by_target(batch)
    assert rows['A']['status'] == 'failed' and rows['A']['error'] == 'motor A offline' and set(rows['A']['failures']) == {'speed', 'ratio'}
    assert rows['B']['status'] == 'confirmed' and db['speed'] == 22.0
    assert len([e for e in events if e['target'] == 'B' and e['op'] == 'write']) == 1
    failures['A'] = False
    batch.commit(retry=True)
    assert writes(events) == [('A', {'speed': 11.0, 'ratio': 2.5}), ('B', {'speed': 22.0}), ('A', {'speed': 11.0, 'ratio': 2.5})], writes(events)
    assert [r['status'] for r in batch.state()['rows']] == ['confirmed', 'confirmed']
    expect_error('Nothing to retry', lambda: batch.commit(retry=True))
    assert len(writes(events)) == 3

    # Partial readback mismatch keeps successful physical field, retries only failed field.
    events = []
    a, da = make_grid('A', events)
    original = a.submit
    state = {'stale': True}
    def wa_mismatch(changes):
        events.append({'target': 'A', 'op': 'write', 'values': dict(changes)})
        if state['stale']:
            return {'speed': changes['speed'], 'ratio': 1.5}
        da.update(changes)
        return {k: da[k] for k in changes}
    a.submit = wa_mismatch
    batch = ui.ParameterBatch({'A': a})
    a.edit('speed', 16.0); a.edit('ratio', 3.0)
    batch.preview(['A'])
    # Per-target readback failure is recorded by commit (other independent targets continue).
    batch.commit()
    assert writes(events) == [('A', {'speed': 16.0, 'ratio': 3.0})], writes(events)
    row = rows_by_target(batch)['A']
    assert row['status'] == 'failed' and 'Readback failed' in row['error']
    assert row['actual'] == {'speed': 16.0, 'ratio': 1.5}, row
    assert row['failures'] == {'ratio': 'Readback mismatch'}, row
    assert a.state()['changes'] == {'ratio': 3.0}
    state['stale'] = False
    batch.commit(retry=True)
    assert writes(events) == [('A', {'speed': 16.0, 'ratio': 3.0}), ('A', {'ratio': 3.0})], writes(events)
    row = rows_by_target(batch)['A']
    assert row['status'] == 'confirmed' and row['actual'] == {'speed': 16.0, 'ratio': 3.0}, row

    # Retry must reject a changed failed draft without sending it; restoring exact plan allows retry.
    events = []
    failures = {'A': True}
    def wa2(changes):
        if failures['A']: raise ConnectionError('offline')
        da.update(changes); return {k: da[k] for k in changes}
    a, da = make_grid('A', events, write=wa2)
    batch = ui.ParameterBatch({'A': a})
    a.edit('speed', 5.0); a.edit('ratio', 2.0)
    batch.preview(['A'])
    batch.commit()
    assert writes(events) == [('A', {'speed': 5.0, 'ratio': 2.0})]
    a.edit('speed', 99.0)
    expect_error('Draft changed', lambda: batch.commit(retry=True))
    assert writes(events) == [('A', {'speed': 5.0, 'ratio': 2.0})], writes(events)
    a.edit('speed', 5.0)
    failures['A'] = False
    batch.commit(retry=True)
    assert writes(events) == [('A', {'speed': 5.0, 'ratio': 2.0}), ('A', {'speed': 5.0, 'ratio': 2.0})], writes(events)
    assert rows_by_target(batch)['A']['status'] == 'confirmed'

    # New draft on an already confirmed target is not resent and does not block retrying A.
    events = []
    failures = {'A': True}
    def wa3(changes):
        if failures['A']: raise ConnectionError('A offline')
        da.update(changes); return {k: da[k] for k in changes}
    a, da = make_grid('A', events, write=wa3); b, db = make_grid('B', events)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 5.0); b.edit('speed', 2.0)
    batch.preview(['A', 'B'])
    batch.commit()
    assert writes(events) == [('A', {'speed': 5.0}), ('B', {'speed': 2.0})]
    b.edit('speed', 9.0)  # new draft on already successful target
    failures['A'] = False
    batch.commit(retry=True)
    assert writes(events) == [('A', {'speed': 5.0}), ('B', {'speed': 2.0}), ('A', {'speed': 5.0})], writes(events)
    rows = rows_by_target(batch)
    assert rows['A']['status'] == 'confirmed' and rows['B']['status'] == 'confirmed'
    assert db['speed'] == 2.0 and b.state()['changes'] == {'speed': 9.0}

    # New selection or changed ticket/context rejects retry before sending any failed target.
    for kind in ('selection', 'ticket', 'context'):
        events[:] = []
        fail = {'A': True}
        def wx(changes):
            if fail['A']: raise ConnectionError('A offline')
            da.update(changes); return {k: da[k] for k in changes}
        a, da = make_grid('A', events, write=wx); b, db = make_grid('B', events)
        selected = ['A', 'B']
        batch = ui.ParameterBatch({'A': a, 'B': b}, selection=lambda: selected)
        a.edit('speed', 5.0); b.edit('speed', 2.0)
        batch.preview(); batch.commit()
        before = list(writes(events))
        fail['A'] = False
        if kind == 'selection': selected[:] = ['B']
        elif kind == 'ticket': a.invalidate(); a.edit('speed', 5.0)
        else: a.bind('Z')
        try:
            batch.commit(retry=True)
        except ValueError as exc:
            assert any(part in str(exc) for part in ('Selection changed', 'Transaction changed', 'Target changed')), (kind, str(exc))
        else:
            raise AssertionError('retry should reject ' + kind)
        assert writes(events) == before, (kind, writes(events), before)


def test_cancel_during_retry_and_missing_sent_record():
    events = []
    calls = {'A': 0, 'B': 0}
    def wa(changes):
        calls['A'] += 1
        if calls['A'] == 1: raise ConnectionError('first A fail')
        if calls['A'] == 2: batch.cancel_preview()
        da.update(changes); return {k: da[k] for k in changes}
    def wb(changes):
        calls['B'] += 1
        if calls['B'] == 1: raise ConnectionError('first B fail')
        db.update(changes); return {k: db[k] for k in changes}
    a, da = make_grid('A', events, write=wa); b, db = make_grid('B', events, write=wb)
    batch = ui.ParameterBatch({'A': a, 'B': b})
    a.edit('speed', 1.0); b.edit('speed', 2.0)
    batch.preview(['A', 'B'])
    batch.commit()
    assert writes(events) == [('A', {'speed': 1.0}), ('B', {'speed': 2.0})]
    rows = rows_by_target(batch)
    assert rows['A']['status'] == 'failed' and rows['B']['status'] == 'failed'
    # On retry A resends once and cancels; B was already sent before, so it is not resent now.
    batch.commit(retry=True)
    assert writes(events) == [('A', {'speed': 1.0}), ('B', {'speed': 2.0}), ('A', {'speed': 1.0})], writes(events)
    rows = rows_by_target(batch)
    assert rows['A']['status'] == 'confirmed', rows['A']
    assert rows['B']['status'] == 'failed' and calls['B'] == 1, rows['B']
    assert da['speed'] == 1.0 and db['speed'] == 0.0


def test_source_review_and_api():
    source = inspect.getsource(ui.ParameterBatch.commit)
    assert 'grid.write(' not in source and 'retry_failed' not in source, source
    # F1: batch must re-authorize per target at send time via _check_confirmed then
    # transact directly; the former _already_checked bypass must not exist.
    assert 'grid._check_confirmed(' in source and 'grid.transact(' in source, source
    assert '_already_checked' not in source and '_already_checked' not in inspect.getsource(ui.ParameterGrid.commit_confirmed), source
    grid_source = inspect.getsource(ui.ParameterGrid.commit_confirmed)
    assert 'self.transact(' in grid_source and '_check_confirmed' in grid_source
    # Direct grid fixed-target simple usage keeps original behavior.
    events = []
    g, device = make_grid('G', events)
    g.bind('G')
    g.edit('speed', '2.5')
    g.write()
    assert writes(events) == [('G', {'speed': 2.5})]
    assert g.state()['actual'] == {'speed': 2.5} and g.state()['changes'] == {}
    # Single-key direct write remains partial: another confirmed draft is neither sent nor discarded.
    g.edit('speed', 3.0); g.edit('ratio', 4.0)
    g.write('speed')
    assert writes(events)[-1] == ('G', {'speed': 3.0}) and writes(events).count(('G', {'speed': 3.0})) == 1
    assert g.state()['actual'] == {'speed': 3.0} and g.state()['changes'] == {'ratio': 4.0}
    # Empty/duplicate targets and bad selection still reject synchronously.
    expect_error('distinct parameter grids', lambda: ui.ParameterBatch({'G': g, 'H': g}))
    expect_error('distinct parameter grids', lambda: ui.ParameterBatch({}))
    expect_error('selection must return', lambda: ui.ParameterBatch({'G': g}, selection=[]), TypeError)


def test_async_transport():
    app = App('b13 batch async')
    try:
        def connected(name, timeout=5):
            events = []
            device = {'speed': 0.0, 'ratio': 0.0}
            field = ui.number('Speed', name='speed', value=0.0, min=0, max=100)
            g = ui.ParameterGrid([field], None, None)
            g.bind(name)
            def send(token, operation, payload):
                events.append({'target': name, 'op': operation, 'token': token, 'values': copy.deepcopy(payload)})
            bridge = g.connect(app, send, timeout=timeout)
            return g, bridge, events, device

        # Delayed ACK/readback out of order, duplicate old reply ignored, exact write count.
        a, ab, ea, da = connected('A')
        b, bb, eb, db = connected('B')
        batch = ui.ParameterBatch({'A': a, 'B': b})
        a.edit('speed', 1.0); b.edit('speed', 2.0)
        batch.preview(['A', 'B'])
        batch.commit()
        w = [(e['target'], e['op'], e['values']) for e in ea + eb if e['op'] == 'write']
        assert w == [('A', 'write', {'speed': 1.0}), ('B', 'write', {'speed': 2.0})], w
        token_a = next(e['token'] for e in ea if e['op'] == 'write')
        token_b = next(e['token'] for e in eb if e['op'] == 'write')
        rows = rows_by_target(batch)
        assert rows['A']['status'] == 'pending' and rows['A']['ticket'] == a.ticket and rows['A']['pending'] is True
        assert rows['B']['status'] == 'pending' and rows['B']['acknowledged'] is False
        assert a.actual == {} and b.actual == {}
        # ACK only marks transport acknowledgement, never actual device confirmation.
        ab.acknowledge(token_a); app._drain()
        rows = rows_by_target(batch)
        assert rows['A']['status'] == 'pending' and rows['A']['acknowledged'] is True and rows['A']['actual'] == {}
        assert rows['B']['status'] == 'pending' and rows['B']['acknowledged'] is False
        # B readback arrives first; A remains pending.
        bb.resolve(token_b, {'speed': 2.0}); app._drain()
        rows = rows_by_target(batch)
        assert rows['B']['status'] == 'confirmed' and rows['B']['actual'] == {'speed': 2.0} and rows['B']['pending'] is False
        assert rows['A']['status'] == 'pending' and rows['A']['pending'] is True
        # Retry while any old transaction is pending is rejected with zero new writes.
        expect_error('Target changed or busy', lambda: batch.commit(retry=True))
        assert len(ea + eb) == 2
        # Late A readback resolves original row; duplicate/late reply and ACK are ignored.
        ab.resolve(token_a, {'speed': 1.0}); app._drain()
        rows = rows_by_target(batch)
        assert rows['A']['status'] == 'confirmed' and rows['A']['acknowledged'] is False
        assert rows['A']['actual'] == {'speed': 1.0} and da['speed'] == 0.0
        ab.resolve(token_a, {'speed': 99.0}); app._drain()
        ab.acknowledge(token_a); app._drain()
        assert rows_by_target(batch)['A']['actual'] == {'speed': 1.0}
        assert rows_by_target(batch)['A']['status'] == 'confirmed'
        assert len(ea + eb) == 2

        # Timeout after transport send: recorded failed once, no auto/explicit old-ticket resend.
        c, cb, ec, dc = connected('C', timeout=0.05)
        batch_c = ui.ParameterBatch({'C': c})
        c.edit('speed', 5.0); batch_c.preview(['C']); batch_c.commit()
        assert [(e['target'], e['values']) for e in ec if e['op'] == 'write'] == [('C', {'speed': 5.0})]
        deadline = time.monotonic() + 2.0
        while c.transaction is not None and time.monotonic() < deadline:
            app._drain(); time.sleep(0.002)
        app._drain()
        assert c.transaction is None, c.transaction
        row = rows_by_target(batch_c)['C']
        assert row['status'] == 'failed' and 'Readback timeout' in row['error'], row
        assert row['pending'] is False and row['acknowledged'] is False and c.actual == {}
        expect_error('Transaction changed', lambda: batch_c.commit(retry=True))
        assert len([e for e in ec if e['op'] == 'write']) == 1
        assert len([e for e in ec if e['op'] == 'read']) == 0

        # Disconnect/invalidate pending: stale, old token cannot resolve or confirm, retry does not send.
        d, dbridge, ed, dd = connected('D', timeout=5)
        batch_d = ui.ParameterBatch({'D': d})
        d.edit('speed', 6.0); batch_d.preview(['D']); batch_d.commit()
        token_d = next(e['token'] for e in ed if e['op'] == 'write')
        assert rows_by_target(batch_d)['D']['status'] == 'pending'
        d.invalidate()
        row = rows_by_target(batch_d)['D']
        assert row['status'] == 'stale' and row['pending'] is False and row['acknowledged'] is False, row
        dbridge.resolve(token_d, {'speed': 6.0}); app._drain()
        assert d.actual == {} and rows_by_target(batch_d)['D']['status'] == 'stale'
        try: batch_d.commit(retry=True)
        except ValueError as exc: assert 'Transaction changed' in str(exc), str(exc)
        else: raise AssertionError('disconnected old transaction must not retry')
        assert len([e for e in ed if e['op'] == 'write']) == 1

        # Old-ticket ACK/readback arriving after a fresh preview/commit on the same grid is ignored.
        e, ebridge, ee, de = connected('E', timeout=5)
        batch_e = ui.ParameterBatch({'E': e})
        e.edit('speed', 1.0); batch_e.preview(['E']); batch_e.commit()
        token_old = next(x['token'] for x in ee if x['op'] == 'write')
        e.invalidate()
        e.edit('speed', 2.0); batch_e.preview(['E']); batch_e.commit()
        written = [x for x in ee if x['op'] == 'write']
        assert [x['values'] for x in written] == [{'speed': 1.0}, {'speed': 2.0}], written
        token_new = written[-1]['token']
        assert token_old != token_new
        ebridge.acknowledge(token_old); app._drain()
        row = rows_by_target(batch_e)['E']
        assert row['status'] == 'pending' and row['acknowledged'] is False, row
        ebridge.resolve(token_old, {'speed': 999.0}); app._drain()
        assert rows_by_target(batch_e)['E']['status'] == 'pending' and e.actual == {}
        ebridge.resolve(token_new, {'speed': 2.0}); app._drain()
        row = rows_by_target(batch_e)['E']
        assert row['status'] == 'confirmed' and row['actual'] == {'speed': 2.0}, row
        assert len([x for x in ee if x['op'] == 'write']) == 2

        # Synchronous send failure from broken link: exactly one attempt, failed row, retry explicit.
        broken = {'link': False}
        f_events = []
        field = ui.number('Speed', name='speed', value=0.0, min=0, max=100)
        f = ui.ParameterGrid([field], None, None); f.bind('F')
        def send_f(token, operation, payload):
            f_events.append((operation, copy.deepcopy(payload)))
            if broken['link']: raise ConnectionError('link down')
        fb = f.connect(app, send_f, timeout=5)
        batch_f = ui.ParameterBatch({'F': f})
        f.edit('speed', 8.0); batch_f.preview(['F'])
        broken['link'] = True
        batch_f.commit()
        row = rows_by_target(batch_f)['F']
        assert row['status'] == 'failed' and 'link down' in row['error'] and row['failures'] == {'speed': 'link down'}, row
        assert [e for e in f_events if e[0] == 'write'] == [('write', {'speed': 8.0})]
        broken['link'] = False
        batch_f.commit(retry=True)
        assert [e for e in f_events if e[0] == 'write'] == [('write', {'speed': 8.0}), ('write', {'speed': 8.0})]
        token_f = None
        assert rows_by_target(batch_f)['F']['status'] == 'pending'
        # cleanup pending connected transactions before app shutdown
        for bridge, token in ((fb, None),):
            bridge.close()
    finally:
        app._shutdown_jobs()
        app._drain()


def test_unsent_plan_state_live_validation():
    # Unsent plan reports stale immediately when its frozen draft no longer matches live grid state.
    events = []
    g, dg = make_grid('G', events)
    batch = ui.ParameterBatch({'G': g})
    g.read_rows()
    assert g.actual == {'speed': 0.0, 'ratio': 0.0}
    g.edit('speed', 20.0)
    assert batch.preview(['G']) == {'G': {'speed': 20.0}}
    row = rows_by_target(batch)['G']
    assert row['status'] == 'preview' and row['values'] == {'speed': 20.0} and row['ticket'] is None, row
    g.edit('speed', 31.0)
    assert batch.preview_valid() is False
    first = rows_by_target(batch)['G']
    second = rows_by_target(batch)['G']
    assert first['status'] == 'stale' and first['error'] == 'Draft changed since preview', first
    assert first['values'] == {'speed': 20.0} and first['ticket'] is None and not first['pending'] and not first['acknowledged'], first
    assert second['status'] == 'stale' and batch.plan, 'state queries must not consume the plan'
    assert writes(events) == [], writes(events)
    expect_error('Draft changed since preview', lambda: batch.commit())
    assert batch.plan == {} and batch.state()['rows'] == [] and writes(events) == []
    assert g.actual == {'speed': 0.0, 'ratio': 0.0} and g.changes() == {'speed': 31.0}

    # Dynamic field-set addition invalidates the unsent plan even at the same display value.
    live = [ui.number('Speed', name='speed', value=0.0, min=0, max=100)]
    dev = {'speed': 0.0}
    def read_live(keys):
        return {k: dev[k] for k in keys}
    def write_live(changes):
        events.append({'target': 'D', 'op': 'write', 'values': dict(changes)})
        dev.update(changes); return {k: dev[k] for k in changes}
    d = ui.ParameterGrid([], read_live, write_live, source=lambda: list(live))
    dbatch = ui.ParameterBatch({'D': d})
    d.edit('speed', 9.0); dbatch.preview(['D'])
    live.append(ui.number('Ratio', name='ratio', value=0.0, min=0, max=100))
    assert not dbatch.preview_valid()
    row = rows_by_target(dbatch)['D']
    assert row['status'] == 'stale' and row['error'] == 'Fields changed since preview' and row['ticket'] is None, row
    assert writes(events) == []

    # Ticket/context invalidation also reflects in unsent row state without writing.
    for mutate, fragment in ((lambda grid: grid.invalidate(), 'Transaction changed'),
                             (lambda grid: grid.bind('other'), 'Target changed or busy')):
        events = []
        gg, _ = make_grid('G', events)
        b = ui.ParameterBatch({'G': gg})
        gg.edit('speed', 7.0); b.preview(['G'])
        mutate(gg)
        row = rows_by_target(b)['G']
        assert row['status'] == 'stale' and row['error'] == fragment and row['ticket'] is None, row
        assert not b.preview_valid() and writes(events) == []

    # Bound selection removed after preview marks unsent rows stale with reason; commit rejects and clears.
    events = []
    a, _ = make_grid('A', events); b, _ = make_grid('B', events)
    selected = ['A', 'B']
    bound = ui.ParameterBatch({'A': a, 'B': b}, selection=lambda: selected)
    a.edit('speed', 1.0); b.edit('speed', 2.0); bound.preview()
    selected[:] = ['A']
    assert not bound.preview_valid()
    for row in bound.state()['rows']:
        assert row['status'] == 'stale' and row['error'] == 'Selection changed since preview', row
        assert row['ticket'] is None and not row['pending'] and not row['acknowledged'], row
    assert writes(events) == []
    expect_error('Selection changed since preview', lambda: bound.commit())
    assert bound.state()['rows'] == [] and writes(events) == []

    # Permission loss makes unsent plan invalid/stale; explicit commit records retryable pre-send failure.
    events = []
    p, dp = make_grid('P', events)
    pb = ui.ParameterBatch({'P': p})
    p.edit('speed', 4.0); pb.preview(['P'])
    p.fields['speed'].enabled = False; p.fields['speed'].disabled_reason = 'locked by test'
    assert pb.preview_valid() is False
    row = rows_by_target(pb)['P']
    assert row['status'] == 'stale' and row['error'] == 'locked by test' and row['ticket'] is None, row
    assert writes(events) == []
    p.fields['speed'].enabled = True
    assert pb.preview_valid() is True and rows_by_target(pb)['P']['status'] == 'preview'
    p.fields['speed'].enabled = False
    pb.commit()
    row = rows_by_target(pb)['P']
    assert row['status'] == 'failed' and row['error'] == 'locked by test' and row['ticket'] is None, row
    assert writes(events) == []
    p.fields['speed'].enabled = True
    pb.commit(retry=True)
    assert writes(events) == [('P', {'speed': 4.0})], writes(events)
    assert dp['speed'] == 4.0 and rows_by_target(pb)['P']['status'] == 'confirmed'


def test_toolbar_identity_mounting():
    # Same object cannot occupy two mount slots: primary-primary, secondary-secondary or across layers.
    primary = ui.button('Run', name='run'); extra = ui.button('Extra', name='extra')
    expect_error('Mount a toolbar control once', lambda: ui.toolbar(primary, primary))
    expect_error('Mount a toolbar control once', lambda: ui.toolbar(primary, secondary=[extra, extra]))
    expect_error('Mount a toolbar control once', lambda: ui.toolbar(primary, secondary=[primary]))
    expect_error('Mount a toolbar control once', lambda: ui.toolbar(primary, primary, secondary=[extra]))
    # Distinct objects (even with the same control name) still mount; window/name scope owns that check.
    other = ui.button('Other', name='run'); third = ui.button('Third', name='extra')
    bar = ui.toolbar(primary, other, secondary=[extra, third])
    assert bar.kind == 'toolbar' and bar.children[0] is primary and bar.children[1] is other, bar.children
    adaptive = bar.children[2]
    assert adaptive.kind == 'adaptive' and adaptive.children == (extra, third), adaptive.children
    # A single primary or secondary occurrence is unaffected, including secondary-only toolbars.
    only = ui.toolbar(secondary=[extra])
    assert only.kind == 'toolbar' and len(only.children) == 1 and only.children[0].children == (extra,)
    assert ui.toolbar(primary).children == (primary,)

test_functions = [
    ('exact_four', test_exact_four),
    ('preview_stable_snapshot', test_preview_stable_snapshot),
    ('selection_and_binding_boundaries', test_selection_and_binding_boundaries),
    ('callback_mutations_and_reentrancy', test_callback_mutations_and_reentrancy),
    ('auth_and_callback_failures_retry', test_auth_and_callback_failures_retry),
    ('cancel_during_retry', test_cancel_during_retry_and_missing_sent_record),
    ('source_review_and_api', test_source_review_and_api),
    ('toolbar_identity_mounting', test_toolbar_identity_mounting),
    ('unsent_plan_state_live_validation', test_unsent_plan_state_live_validation),
    ('async_transport', test_async_transport),
]
for _name, _fn in test_functions: check(_name, _fn)
failed = [k for k, v in RESULTS.items() if v['status'] != 'passed']
print(json.dumps({'suite': 'beta10_b13_batch', 'total': len(RESULTS), 'passed': len(RESULTS) - len(failed),
                  'failed': failed, 'checks': RESULTS}, ensure_ascii=False, indent=2))
TMP.cleanup()
if failed: raise SystemExit(1)
