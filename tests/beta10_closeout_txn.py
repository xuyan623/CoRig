# Beta10 closeout R1-R3+F1 source-level verification (verifies repository sdk source, NOT a candidate package).
# Run from repository root: python -B tests/beta10_closeout_txn.py
# Every case records the real transport callback log (target/context/value) and asserts order and counts.
import copy
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/'sdk'))
from corig import ui
RESULTS={}
def make(label,log):
    dev={'speed':0.0,'ratio':0.0}
    grid=ui.ParameterGrid([ui.number('Speed',name='speed',value=0.0,min=0,max=100),ui.number('Ratio',name='ratio',value=0.0,min=0,max=10)],lambda keys:{k:dev[k] for k in keys},None)
    def write(changes,grid=grid,label=label,dev=dev):
        log.append({'target':label,'context':grid.context,'values':copy.deepcopy(dict(changes))})
        dev.update(changes); return {k:dev[k] for k in changes}
    grid.submit=write
    return grid,dev
def pair(selection=None):
    log=[]; a,da=make('A',log); b,db=make('B',log)
    batch=ui.ParameterBatch({'A':a,'B':b},selection=selection) if selection else ui.ParameterBatch({'A':a,'B':b})
    a.edit('speed',1.0); b.edit('speed',2.0); batch.preview(['A','B']) if not selection else batch.preview()
    return log,a,b,da,db,batch
def wlist(log): return [(e['target'],e['context'],e['values']) for e in log]
def rows(batch): return {r['target']:r for r in batch.state()['rows']}
def expect(fragment,fn,exc=ValueError):
    try: fn()
    except exc as e:
        assert fragment in str(e),(fragment,str(e)); return e
    raise AssertionError('expected '+exc.__name__+' containing '+fragment)
def check(name,fn):
    try: fn()
    except Exception as e: RESULTS[name]={'status':'failed','error':type(e).__name__+': '+str(e)}
    else: RESULTS[name]={'status':'passed'}
# ---------- R1: snapshot is the only authority ----------
def r1_1():
    log,a,b,da,db,batch=pair(); batch.plan['B']['speed']=42.0
    assert batch.plan=={'A':{'speed':1.0},'B':{'speed':2.0}},batch.plan
    assert 'preview_tickets' not in batch.__dict__
    assert batch.preview_valid()
    batch.commit(); assert wlist(log)==[('A','A',{'speed':1.0}),('B','B',{'speed':2.0})],wlist(log)
    try: batch.plan={}
    except AttributeError: pass
    else: raise AssertionError('plan assignment must raise AttributeError')
def r1_2():
    log,a,b,da,db,batch=pair(); b.edit('speed',42.0)
    assert not batch.preview_valid()
    expect('Draft changed',lambda:batch.commit()); assert log==[] and db['speed']==0.0
def r1_3():
    log,a,b,da,db,batch=pair(); batch.plan['B']['speed']=42.0; b.edit('speed',42.0)
    assert not batch.preview_valid()
    expect('Draft changed',lambda:batch.commit())
    assert log==[] and all(e['values'].get('speed')!=42.0 for e in log)
def r1_4():
    log=[]; a,da=make('A',log); b,db=make('B',log); batch=ui.ParameterBatch({'A':a,'B':b})
    a.edit('speed',1.0); b.edit('speed',2.0); frozen=batch.preview(['A','B']); frozen['B']['speed']=99.0; frozen['A']={'speed':5.0}
    assert batch.plan=={'A':{'speed':1.0},'B':{'speed':2.0}}
    batch.commit(); assert wlist(log)==[('A','A',{'speed':1.0}),('B','B',{'speed':2.0})],wlist(log)
def r1_5():
    log,a,b,da,db,batch=pair(); orig=a.submit
    def aw(changes): batch.plan['B']['speed']=42.0; return orig(changes)
    a.submit=aw; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0}),('B','B',{'speed':2.0})],wlist(log)
    assert [rows(batch)[k]['status'] for k in ('A','B')]==['confirmed','confirmed']
def r1_6():
    log,a,b,da,db,batch=pair(); orig=a.submit
    def aw(changes): batch.plan['B']['speed']=42.0; b.edit('speed',42.0); return orig(changes)
    a.submit=aw; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})],wlist(log)
    r=rows(batch)['B']; assert r['status']=='stale' and r['error']=='Draft changed since preview' and db['speed']==0.0,r
# ---------- R2: authorize callbacks, final recheck, batch order ----------
def r2_cancel_enabled():
    # F1裁定 (per-target send): cancel found in B's authorization after A was sent
    # records B not_sent and stops; it no longer aborts the whole batch with zero
    # sends. First-target cancel still aborts unsent (F1 cancel-first-target case).
    log,a,b,da,db,batch=pair(); done={'v':False}
    def en():
        if not done['v']: done['v']=True; batch.cancel_preview()
        return True
    b.fields['speed'].enabled=en
    batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})],wlist(log)
    r=rows(batch)['B']; assert r['status']=='not_sent' and r['error']=='Preview cancelled' and db['speed']==0.0,r
def r2_cancel_visible():
    # F1裁定: same per-target semantics as cancel-in-enabled (see r2_cancel_enabled).
    log,a,b,da,db,batch=pair(); done={'v':False}
    def vis():
        if not done['v']: done['v']=True; batch.cancel_preview()
        return True
    b.fields['speed'].visible=vis
    batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})],wlist(log)
    r=rows(batch)['B']; assert r['status']=='not_sent' and r['error']=='Preview cancelled' and db['speed']==0.0,r
def r2_clear_selection():
    selected=['A','B']; log,a,b,da,db,batch=pair(selection=lambda:selected); done={'v':False}
    def en():
        if not done['v']: done['v']=True; selected[:]=[]
        return True
    b.fields['speed'].enabled=en
    # F1裁定: selection cleared during B's authorization is caught by the fresh
    # capture after B's check; A already sent, B is stale, commit does not raise.
    batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})],wlist(log)
    r=rows(batch)['B']; assert r['status']=='stale' and r['error']=='Selection changed since preview' and db['speed']==0.0,r
def r2_invalidate():
    log,a,b,da,db,batch=pair(); done={'v':False}
    def en():
        if not done['v']: done['v']=True; b.invalidate()
        return True
    b.fields['speed'].enabled=en; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})],wlist(log)
    r=rows(batch)['B']; assert r['status']=='stale' and r['error']=='Transaction changed' and r['actual']=={} and db['speed']==0.0,r
def r2_bind():
    log,a,b,da,db,batch=pair(); done={'v':False}
    def en():
        if not done['v']: done['v']=True; b.bind('C')
        return True
    b.fields['speed'].enabled=en; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})] and b.context=='C',wlist(log)
    r=rows(batch)['B']; assert r['status']=='stale' and r['error']=='Target changed or busy',r
def r2_rebind_same_name():
    log,a,b,da,db,batch=pair(); done={'v':False}
    def en():
        if not done['v']: done['v']=True; b.bind('C'); b.bind('B')
        return True
    b.fields['speed'].enabled=en; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})] and b.context=='B',wlist(log)
    r=rows(batch)['B']; assert r['status']=='stale' and r['error']=='Transaction changed',r
def r2_edit_in_enabled():
    log,a,b,da,db,batch=pair(); done={'v':False}
    def en():
        if not done['v']: done['v']=True; b.edit('speed',42.0)
        return True
    b.fields['speed'].enabled=en; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})],wlist(log)
    r=rows(batch)['B']; assert r['status']=='stale' and r['error']=='Draft changed since preview' and db['speed']==0.0,r
def r2_reentrant():
    log,a,b,da,db,batch=pair(); done={'v':False}; nested=[]
    def en():
        if not done['v']:
            done['v']=True
            for fn in (lambda:batch.commit(),lambda:batch.preview(['A','B'])):
                try: fn()
                except Exception as e: nested.append(type(e).__name__+': '+str(e))
        return True
    b.fields['speed'].enabled=en; batch.commit()
    assert nested==['ValueError: Batch commit already in progress','ValueError: Batch commit already in progress'],nested
    assert wlist(log)==[('A','A',{'speed':1.0}),('B','B',{'speed':2.0})],wlist(log)
def r2_visible_throws():
    log,a,b,da,db,batch=pair()
    def vis(): raise RuntimeError('visible boom')
    b.fields['speed'].visible=vis
    assert batch.preview_valid() is False
    batch.commit(); assert wlist(log)==[('A','A',{'speed':1.0})],wlist(log)
    r=rows(batch)['B']; assert r['status']=='failed' and 'visible boom' in r['error'] and 'visible boom' in r['failures']['speed'] and db['speed']==0.0,r
    b.fields['speed'].visible=True; batch.commit(retry=True)
    assert wlist(log)==[('A','A',{'speed':1.0}),('B','B',{'speed':2.0})],wlist(log)
    assert rows(batch)['B']['status']=='confirmed'
def r2_enabled_throws():
    log,a,b,da,db,batch=pair()
    def en(): raise RuntimeError('enabled boom')
    b.fields['speed'].enabled=en; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})],wlist(log)
    r=rows(batch)['B']; assert r['status']=='failed' and 'enabled boom' in r['error'] and db['speed']==0.0,r
def r2_standalone_final():
    log=[]; b,db=make('B',log); b.bind('B'); b.edit('speed',2.0); done={'v':False}
    def en():
        if not done['v']: done['v']=True; b.invalidate()
        return True
    b.fields['speed'].enabled=en
    e=expect('Transaction changed',lambda:b.commit_confirmed('B',b.ticket,{'speed':2.0},fields={k:type(f) for k,f in b.fields.items()}),ui._ConfirmedPlanError)
    assert e.stale is True and log==[]
def r2_standalone_visible_throws():
    log=[]; b,db=make('B',log); b.bind('B'); b.edit('speed',2.0)
    def vis(): raise RuntimeError('visible boom')
    b.fields['speed'].visible=vis
    e=expect('visible boom',lambda:b.commit_confirmed('B',b.ticket,{'speed':2.0}),ui._ConfirmedPlanError)
    assert e.stale is False and log==[] and b.transaction is None
def r2_missing_visible_key():
    log=[]; b,db=make('B',log); b.bind('B'); b.edit('speed',2.0)
    b.fields['speed'].flags=lambda:{'enabled':True,'readonly':False,'reason':''}
    b.commit_confirmed('B',b.ticket,{'speed':2.0})
    assert wlist(log)==[('B','B',{'speed':2.0})] and b.actual=={'speed':2.0},wlist(log)
def r2_repeat_commit():
    log,a,b,da,db,batch=pair(); batch.commit()
    expect('Preview before',lambda:batch.commit())
    expect('Nothing to retry',lambda:batch.commit(retry=True))
    assert wlist(log)==[('A','A',{'speed':1.0}),('B','B',{'speed':2.0})],wlist(log)
# ---------- R3: transact origin identity ----------
def single(transport):
    log=[]; dev={'speed':0.0}
    grid=ui.ParameterGrid([ui.number('Speed',name='speed',value=0.0,min=0,max=100)],lambda keys:{k:dev[k] for k in keys},None)
    def submit(values):
        log.append({'context':grid.context,'values':copy.deepcopy(dict(values))}); return transport(grid,values,log)
    grid.submit=submit; grid.bind('B'); grid.edit('speed',1.0)
    return grid,log
def nested_handler(mode,nested,seen):
    def t(grid,values,log):
        if not seen['done']:
            seen['done']=True; grid.bind('C'); grid.edit('speed',float(nested)); grid.write(); seen['ticket']=grid.ticket
            if mode=='raise': raise ConnectionError('old link lost')
            return {'speed':1.0}
        return None
    return t
def r3a_same_value():
    seen={'done':False}; grid,log=single(nested_handler('pending',1,seen)); grid.write()
    assert grid.context=='C' and grid.transaction is not None and grid.ticket==seen['ticket']
    assert grid.actual=={} and grid.failures=={} and grid.acknowledged is False,(grid.actual,grid.failures)
    assert [(e['context'],e['values']) for e in log]==[('B',{'speed':1.0}),('C',{'speed':1.0})],log
    assert grid.resolve(seen['ticket'],{'speed':1.0}) is True and grid.actual=={'speed':1.0} and grid.transaction is None
    assert grid.resolve(seen['ticket'],{'speed':9.0}) is False and grid.actual=={'speed':1.0}
def r3b_nested5_old1():
    seen={'done':False}; grid,log=single(nested_handler('pending',5,seen)); grid.write()
    assert grid.transaction is not None and grid.actual=={} and grid.failures=={},(grid.actual,grid.failures)
    assert [(e['context'],e['values']) for e in log]==[('B',{'speed':1.0}),('C',{'speed':5.0})],log
    assert grid.resolve(seen['ticket'],{'speed':5.0}) is True and grid.actual=={'speed':5.0} and grid.transaction is None
def r3c_old_raises():
    seen={'done':False}; grid,log=single(nested_handler('raise',5,seen))
    expect('old link lost',lambda:grid.write(),ConnectionError)
    assert grid.transaction is not None and grid.ticket==seen['ticket'] and grid.actual=={} and grid.failures=={},(grid.actual,grid.failures)
    assert grid.resolve(seen['ticket'],{'speed':5.0}) is True and grid.actual=={'speed':5.0}
def r3d_resolve_inside():
    def t(grid,values,log): grid.resolve(grid.ticket,{'speed':1.0}); return {'speed':2.0}
    grid,log=single(t); grid.write()
    assert grid.actual=={'speed':1.0} and grid.failures=={} and grid.transaction is None,(grid.actual,grid.failures)
def r3e_cancel_inside():
    def t(grid,values,log): grid.cancel('user stop',grid.ticket); return {'speed':1.0}
    grid,log=single(t); grid.write()
    assert grid.actual=={} and grid.failures=={'speed':'user stop'} and grid.transaction is None,(grid.actual,grid.failures)
def r3f_sync_exception():
    def t(grid,values,log): raise ConnectionError('link down')
    grid,log=single(t); ticket=grid.ticket
    expect('link down',lambda:grid.write(),ConnectionError)
    assert grid.transaction is None and grid.failures=={'speed':'link down'} and grid.ticket==ticket+1
def r3g_late_and_duplicate():
    mode={'pending':False}
    def t(grid,values,log): return None if mode['pending'] else {k:values[k] for k in values}
    grid,log=single(t); grid.write(); old=grid.ticket; assert grid.actual=={'speed':1.0}
    mode['pending']=True; grid.edit('speed',2.0); grid.write(); new=grid.ticket
    assert grid.resolve(old,{'speed':2.0}) is False and grid.transaction is not None and grid.actual=={'speed':1.0}
    assert grid.acknowledge(old) is False and grid.acknowledged is False
    assert grid.resolve(new,{'speed':2.0}) is True and grid.actual=={'speed':2.0} and grid.transaction is None
    assert grid.resolve(new,{'speed':2.0}) is False and grid.actual=={'speed':2.0}
def r3h_params_apply_reply():
    field=ui.number('Speed',name='speed',value=0.0,min=0,max=100); seen={'n':0}; bank=None
    def submit(values):
        seen['n']+=1
        if seen['n']==1:
            bank.invalidate(); field.set_state(7.0); bank.apply(); seen['ticket']=bank.ticket; return {'speed':1.0}
        return None
    bank=ui.Parameters(field,apply=submit); field.set_state(1.0); bank.apply()
    assert bank.pending=={'speed':7.0} and bank.confirmed is None and bank.error=='' and bank.ticket==seen['ticket'],(bank.confirmed,bank.pending,bank.error)
    assert bank.confirm({'speed':7.0},seen['ticket']) is True and bank.confirmed=={'speed':7.0} and bank.pending is None
def r3i_params_apply_exception():
    field=ui.number('Speed',name='speed',value=0.0,min=0,max=100); seen={'n':0,'ticket':None}; bank=None
    def submit(values):
        seen['n']+=1
        if seen['n']==1:
            bank.invalidate(); field.set_state(7.0); bank.apply(); seen['ticket']=bank.ticket; raise RuntimeError('old apply failed')
        return None
    bank=ui.Parameters(field,apply=submit); field.set_state(1.0)
    expect('old apply failed',lambda:bank.apply(),RuntimeError)
    assert bank.pending=={'speed':7.0} and bank.error=='' and bank.ticket==seen['ticket'],(bank.pending,bank.error,bank.ticket)
    assert bank.confirm({'speed':7.0},seen['ticket']) is True and bank.confirmed=={'speed':7.0} and bank.pending is None
def r2_selection_cleared_in_changes():
    # F1裁定 rework: per-target send syncs A first, so the clearing is armed
    # before commit and happens in A's own sync phase; the scope capture right
    # after that sync catches it before any send. The old whole-batch version
    # armed the clear from B's pre-authorization, which no longer runs before A.
    log=[]; underlying=['A','B']; armed={'v':False}; done={'v':False}
    fieldA=ui.number('Speed',name='speed',value=0.0,min=0,max=100); fieldB=ui.number('Speed',name='speed',value=0.0,min=0,max=100)
    devA={'speed':0.0}; devB={'speed':0.0}
    def srcA():
        if armed['v'] and not done['v']: done['v']=True; underlying[:]=[]
        return [fieldA]
    def srcB(): return [fieldB]
    def mk(field,dev,label,src):
        grid=ui.ParameterGrid([],lambda keys:{k:dev[k] for k in keys},None,source=src)
        def write(changes,grid=grid,label=label,dev=dev):
            log.append({'target':label,'context':grid.context,'values':copy.deepcopy(dict(changes))}); dev.update(changes); return {k:dev[k] for k in changes}
        grid.submit=write; return grid
    ga=mk(fieldA,devA,'A',srcA); gb=mk(fieldB,devB,'B',srcB)
    batch=ui.ParameterBatch({'A':ga,'B':gb},selection=lambda:list(underlying))
    ga.edit('speed',1.0); gb.edit('speed',2.0); batch.preview(); armed['v']=True
    expect('Selection changed',lambda:batch.commit())
    assert log==[] and batch.plan=={},(wlist(log),batch.plan)
# ---------- F1: two-pass authorization, per-target send, no _already_checked bypass ----------
# Sequence pins for selection-call counts below: a retry commit calls selection at
# (1) _preflight _check_scope, (2) per-target _scope_capture, (3) fresh _scope_capture
# after _check_confirmed (the last selection call before transact). First-commit
# cancel-after-A-transport arms on the next selection call, which is (2) for B.
def _codex(kind):
    log,a,b,da,db,batch=pair(); orig=a.submit; perm={'ok':True}
    def aw(changes):
        if kind=='enabled': b.fields['speed'].enabled=False
        elif kind=='visible': b.fields['speed'].visible=False
        elif kind=='readonly': b.fields['speed'].readonly=True
        else: perm['ok']=False
        return orig(changes)
    if kind=='dynamic': b.fields['speed'].enabled=lambda:perm['ok']
    a.submit=aw; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})],(kind,wlist(log))
    assert db['speed']==0.0,(kind,db)
    return rows(batch)['B']
def f1_codex_enabled():
    r=_codex('enabled'); assert r['status']=='failed' and r['error']=='Action unavailable in current state' and 'Action unavailable' in r['failures']['speed'],r
def f1_codex_visible():
    r=_codex('visible'); assert r['status']=='failed' and r['error']=='Hidden parameter' and r['failures']['speed']=='Hidden parameter',r
def f1_codex_readonly():
    r=_codex('readonly'); assert r['status']=='failed' and r['error']=='Parameter is readonly' and r['failures']['speed']=='Parameter is readonly',r
def f1_codex_dynamic():
    r=_codex('dynamic'); assert r['status']=='failed' and r['error']=='Action unavailable in current state',r
def f1_codex_authorize_phase():
    log,a,b,da,db,batch=pair(); done={'v':False}
    def enA():
        if not done['v']: done['v']=True; b.fields['speed'].enabled=False
        return True
    a.fields['speed'].enabled=enA; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})] and db['speed']==0.0,wlist(log)
    r=rows(batch)['B']; assert r['status']=='failed' and r['error']=='Action unavailable in current state',r
def f1_b_recovery():
    log,a,b,da,db,batch=pair(); b.fields['speed'].enabled=False; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})] and rows(batch)['B']['status']=='failed',wlist(log)
    b.fields['speed'].enabled=True; batch.commit(retry=True)
    assert wlist(log)==[('A','A',{'speed':1.0}),('B','B',{'speed':2.0})],wlist(log)
    assert [rows(batch)[k]['status'] for k in ('A','B')]==['confirmed','confirmed']
def _triple():
    log=[]; grids={}; devs={}
    for label,val in (('A',1.0),('B',2.0),('C',3.0)):
        g,dev=make(label,log); grids[label]=g; devs[label]=dev
    batch=ui.ParameterBatch(grids)  # bind() in the constructor would wipe earlier edits
    for label,val in (('A',1.0),('B',2.0),('C',3.0)): grids[label].edit('speed',val)
    batch.preview(['A','B','C'])
    return log,grids,devs,batch
def f1_three_middle_disabled():
    # V4b: a middle target rejected on its own authorization does not stop later targets.
    log,g,dev,batch=_triple(); orig=g['A'].submit
    def aw(changes): g['B'].fields['speed'].enabled=False; return orig(changes)
    g['A'].submit=aw; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0}),('C','C',{'speed':3.0})],wlist(log)
    r=rows(batch)['B']; assert r['status']=='failed' and dev['B']['speed']==0.0,r
    assert rows(batch)['C']['status']=='confirmed'
def f1_three_middle_invalidate():
    # V4b stale variant: invalidating the middle target itself makes only it stale.
    log,g,dev,batch=_triple(); orig=g['A'].submit
    def aw(changes): g['B'].invalidate(); return orig(changes)
    g['A'].submit=aw; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0}),('C','C',{'speed':3.0})],wlist(log)
    r=rows(batch)['B']; assert r['status']=='stale' and r['error']=='Transaction changed' and r['actual']=={} and dev['B']['speed']==0.0,r
def f1_single_gain_sets_speed_readonly():
    log=[]; g,dev=make('G',log); g.bind('G'); g.edit('speed',1.0); g.edit('ratio',2.0); done={'v':False}
    def en():
        if not done['v']: done['v']=True; g.fields['speed'].readonly=True
        return True
    g.fields['ratio'].enabled=en
    e=expect('Authorization changed since preview: speed',lambda:g.write(),ui._ConfirmedPlanError)
    assert e.stale is True and log==[] and g.transaction is None and dev=={'speed':0.0,'ratio':0.0},(e.stale,log,dev)
def f1_external_var():
    log=[]; dev={'speed':0.0,'gain':0.0}; ext={'ok':True}; armed={'v':False}; done={'v':False}
    gf=ui.number('Gain',name='gain',value=0.0,min=0,max=100); sf=ui.number('Speed',name='speed',value=0.0,min=0,max=100)
    g=ui.ParameterGrid([gf,sf],lambda keys:{k:dev[k] for k in keys},None); g.bind('G')
    def write(changes): log.append(copy.deepcopy(dict(changes))); dev.update(changes); return dict(changes)
    g.submit=write; g.edit('gain',2.0); g.edit('speed',1.0)
    def enSpeed():
        if armed['v'] and not done['v']: done['v']=True; ext['ok']=False
        return True
    gf.enabled=lambda:ext['ok']; sf.enabled=enSpeed; armed['v']=True
    e=expect('Authorization changed since preview: gain',lambda:g.commit_confirmed('G',g.ticket,{'gain':2.0,'speed':1.0}),ui._ConfirmedPlanError)
    assert e.stale is True and log==[] and dev=={'speed':0.0,'gain':0.0},(e.stale,log)
def f1_params_apply_two_fields():
    sent=[]; f1=ui.number('Speed',name='speed',value=0.0,min=0,max=100); f2=ui.number('Gain',name='gain',value=0.0,min=0,max=100); done={'v':False}
    def en():
        if not done['v']: done['v']=True; f1.readonly=True
        return True
    f2.enabled=en
    def submit(values): sent.append(copy.deepcopy(dict(values))); return dict(values)
    bank=ui.Parameters(f1,f2,apply=submit); f1.set_state(1.0); f2.set_state(2.0); t0=bank.ticket
    expect('Authorization changed since preview: speed',lambda:bank.apply())
    assert sent==[] and bank.ticket==t0 and bank.pending is None and bank.confirmed is None,(sent,bank.ticket)
def f1_params_apply_own_unauthorized():
    sent=[]; f1=ui.number('Speed',name='speed',value=0.0,min=0,max=100); f2=ui.number('Gain',name='gain',value=0.0,min=0,max=100)
    f1.enabled=lambda:False
    def submit(values): sent.append(dict(values)); return dict(values)
    bank=ui.Parameters(f1,f2,apply=submit); f1.set_state(1.0); f2.set_state(2.0); t0=bank.ticket
    expect('Action unavailable in current state',lambda:bank.apply())
    assert sent==[] and bank.ticket==t0 and bank.pending is None
def f1_params_apply_dynamic_readonly():
    sent=[]; ext={'ro':False}; done={'v':False}
    f1=ui.number('Speed',name='speed',value=0.0,min=0,max=100); f2=ui.number('Gain',name='gain',value=0.0,min=0,max=100)
    f1.readonly=lambda:ext['ro']
    def en():
        if not done['v']: done['v']=True; ext['ro']=True
        return True
    f2.enabled=en
    def submit(values): sent.append(dict(values)); return dict(values)
    bank=ui.Parameters(f1,f2,apply=submit); f1.set_state(1.0); f2.set_state(2.0); t0=bank.ticket
    expect('Authorization changed since preview: speed',lambda:bank.apply())
    assert sent==[] and bank.ticket==t0 and bank.pending is None
def f1_selection_cancel_first():
    underlying=['A','B']; armed={'v':False}; log=[]; a,da=make('A',log); b,db=make('B',log)
    def sel():
        if armed['v']: armed['v']=False; batch.cancel_preview()
        return list(underlying)
    batch=ui.ParameterBatch({'A':a,'B':b},selection=sel)
    a.edit('speed',1.0); b.edit('speed',2.0); batch.preview(); orig=a.submit
    def aw(changes): armed['v']=True; return orig(changes)
    a.submit=aw; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})] and db['speed']==0.0,wlist(log)
    r=rows(batch)['B']; assert r['status']=='not_sent' and r['error']=='Preview cancelled',r
def f1_selection_cancel_retry():
    underlying=['A','B']; calls={'n':0}; armed={'v':False}
    def sel():
        if armed['v']:
            calls['n']+=1
            if calls['n']==3: batch.cancel_preview()  # last selection call before transact (fresh capture)
        return list(underlying)
    log=[]; a,da=make('A',log); b,db=make('B',log)
    batch=ui.ParameterBatch({'A':a,'B':b},selection=sel)
    a.edit('speed',1.0); b.edit('speed',2.0); batch.preview()
    def vis(): raise RuntimeError('visible boom')
    b.fields['speed'].visible=vis; batch.commit(); first=wlist(log)
    b.fields['speed'].visible=True; armed['v']=True; calls['n']=0
    expect('Preview cancelled',lambda:batch.commit(retry=True))
    assert wlist(log)==first and calls['n']==3,(wlist(log),calls)
    assert rows(batch)['B']['status']=='failed' and rows(batch)['B']['error']=='visible boom' and db['speed']==0.0
def f1_cancel_first_target():
    log,a,b,da,db,batch=pair(); done={'v':False}
    def en():
        if not done['v']: done['v']=True; batch.cancel_preview()
        return True
    a.fields['speed'].enabled=en
    expect('Preview cancelled',lambda:batch.commit())
    assert log==[] and batch.plan=={} and batch.state()['rows']==[],(log,batch.plan)
def f1_selection_live_container():
    selected=['A','B']; log,a,b,da,db,batch=pair(selection=lambda:selected); done={'v':False}
    def en():
        if not done['v']: done['v']=True; selected[:]=[]
        return True
    b.fields['speed'].enabled=en; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})] and db['speed']==0.0,wlist(log)
    r=rows(batch)['B']; assert r['status']=='stale' and r['error']=='Selection changed since preview',r
def f1_selection_new_copy():
    underlying=['A','B']; log,a,b,da,db,batch=pair(selection=lambda:list(underlying)); done={'v':False}
    def en():
        if not done['v']: done['v']=True; underlying.remove('B')
        return True
    b.fields['speed'].enabled=en; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})] and db['speed']==0.0,wlist(log)
    r=rows(batch)['B']; assert r['status']=='stale' and r['error']=='Selection changed since preview',r
def f1_same_value_switch():
    underlying=['A','B']; ext={'ok':True}; done={'v':False}
    log,a,b,da,db,batch=pair(selection=lambda:list(underlying))
    def en():
        if not done['v']: done['v']=True; ext['ok']=False; ext['ok']=True
        return ext['ok']
    b.fields['speed'].enabled=en; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0}),('B','B',{'speed':2.0})],wlist(log)
    b.bind('B'); assert b.context=='B'  # same-name bind is a no-op outside authorization too
def f1_bind_same_name_in_auth():
    log,a,b,da,db,batch=pair(); done={'v':False}
    def en():
        if not done['v']: done['v']=True; b.bind('B')
        return True
    b.fields['speed'].enabled=en; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0}),('B','B',{'speed':2.0})] and b.context=='B',wlist(log)
def f1_single_bind_during_auth():
    log=[]; g,dev=make('G',log); g.bind('G'); g.edit('speed',2.0); done={'v':False}
    def en():
        if not done['v']: done['v']=True; g.bind('C')
        return True
    g.fields['speed'].enabled=en
    # bind during authorize: use the ticket/context captured before the callback runs
    ticket0=g.ticket; ctx0=g.context
    e=expect('Target changed or busy',lambda:g.commit_confirmed(ctx0,ticket0,{'speed':2.0}),ui._ConfirmedPlanError)
    assert e.stale is True and g.context=='C' and log==[],(e.stale,log)
def f1_fields_change_during_auth():
    for mode in ('add','remove','replace'):
        log=[]; dev={'speed':0.0}; holder={}
        sf=ui.number('Speed',name='speed',value=0.0,min=0,max=100); holder['fields']=[sf]
        def src(holder=holder): return list(holder['fields'])
        g=ui.ParameterGrid([],lambda keys:{k:dev[k] for k in keys},None,source=src); g.bind('G')
        def write(changes,g=g,log=log,dev=dev): log.append(dict(changes)); dev.update(changes); return dict(changes)
        g.submit=write; g.edit('speed',1.0); done={'v':False}
        def en(done=done,holder=holder,sf=sf,mode=mode):
            if not done['v']:
                done['v']=True
                if mode=='add': holder['fields']=[sf,ui.number('Gain',name='gain',value=0.0,min=0,max=100)]
                elif mode=='remove': holder['fields']=[]
                else: holder['fields']=[ui.text('Speed',name='speed',value='x')]
            return True
        sf.enabled=en; ctx=g.context; tk=g.ticket; snap={k:type(f) for k,f in g.fields.items()}
        e=expect('Fields changed since preview',lambda g=g,ctx=ctx,tk=tk,snap=snap:g.commit_confirmed(ctx,tk,{'speed':1.0},fields=snap),ui._ConfirmedPlanError)
        assert e.stale is True and log==[],(mode,e.stale,log)
def f1_auth_transient_raises():
    log=[]; g,dev=make('G',log); g.bind('G'); g.edit('speed',2.0); calls={'n':0}
    def vis():
        calls['n']+=1
        if calls['n']==1: raise RuntimeError('transient boom')
        return True
    g.fields['speed'].visible=vis; ctx=g.context; tk=g.ticket
    e=expect('Authorization changed since preview: speed',lambda:g.commit_confirmed(ctx,tk,{'speed':2.0}),ui._ConfirmedPlanError)
    assert e.stale is True and log==[] and calls['n']>=2,(e.stale,calls)
def f1_missing_visible_enabled_reject():
    # V3c pin: missing visible reads visible, but enabled=False still rejects stale=False in both passes.
    log=[]; g,dev=make('G',log); g.bind('G'); g.edit('speed',2.0)
    g.fields['speed'].flags=lambda:{'enabled':False,'readonly':False,'reason':'no-entry'}
    ctx=g.context; tk=g.ticket
    e=expect('no-entry',lambda:g.commit_confirmed(ctx,tk,{'speed':2.0}),ui._ConfirmedPlanError)
    assert e.stale is False and log==[],(e.stale,log)
def f1_dynamic_readonly_single():
    log=[]; g,dev=make('G',log); g.bind('G'); g.edit('speed',1.0); g.edit('ratio',2.0)
    ext={'ro':False}; done={'v':False}; g.fields['speed'].readonly=lambda:ext['ro']
    def en():
        if not done['v']: done['v']=True; ext['ro']=True
        return True
    g.fields['ratio'].enabled=en; ctx=g.context; tk=g.ticket
    e=expect('Authorization changed since preview: speed',lambda:g.commit_confirmed(ctx,tk,{'speed':1.0,'ratio':2.0}),ui._ConfirmedPlanError)
    assert e.stale is True and log==[],(e.stale,log)
def f1_sync_reentrant():
    log=[]; underlying=['A','B']; armed={'v':False}; done={'v':False}; nested=[]
    fieldA=ui.number('Speed',name='speed',value=0.0,min=0,max=100); devA={'speed':0.0}; devB={'speed':0.0}
    def srcA():
        if armed['v'] and not done['v']:
            done['v']=True
            for fn in (lambda:batch.commit(),lambda:batch.preview(['A','B'])):
                try: fn()
                except Exception as e: nested.append(type(e).__name__+': '+str(e))
        return [fieldA]
    ga=ui.ParameterGrid([],lambda keys:{k:devA[k] for k in keys},None,source=srcA)
    def wa(changes): log.append({'target':'A','context':ga.context,'values':copy.deepcopy(dict(changes))}); devA.update(changes); return dict(changes)
    ga.submit=wa
    gb,db=make('B',log)
    batch=ui.ParameterBatch({'A':ga,'B':gb})
    ga.edit('speed',1.0); gb.edit('speed',2.0); batch.preview(['A','B']); armed['v']=True; batch.commit()
    assert nested==['ValueError: Batch commit already in progress']*2,nested
    assert wlist(log)==[('A','A',{'speed':1.0}),('B','B',{'speed':2.0})],wlist(log)
def f1_retry_auth_invalid():
    log,a,b,da,db,batch=pair(); b.edit('ratio',3.0); batch.preview(['A','B'])
    def boom(): raise RuntimeError('gain boom')
    b.fields['ratio'].enabled=boom; batch.commit(); first=wlist(log); done={'v':False}
    assert first==[('A','A',{'speed':1.0})] and rows(batch)['B']['status']=='failed',first
    def en():
        if not done['v']: done['v']=True; b.fields['speed'].readonly=True
        return True
    b.fields['ratio'].enabled=en; batch.commit(retry=True)
    assert wlist(log)==first and db['speed']==0.0 and db['ratio']==0.0,wlist(log)
    r=rows(batch)['B']; assert r['status']=='stale' and r['error']=='Authorization changed since preview: speed' and rows(batch)['A']['status']=='confirmed',r
def f1_retry_selection_changed():
    selected=['A','B']; log,a,b,da,db,batch=pair(selection=lambda:selected)
    def vis(): raise RuntimeError('visible boom')
    b.fields['speed'].visible=vis; batch.commit(); first=wlist(log)
    b.fields['speed'].visible=True; done={'v':False}
    def en():
        if not done['v']: done['v']=True; selected[:]=[]
        return True
    b.fields['speed'].enabled=en
    expect('Selection changed',lambda:batch.commit(retry=True))
    assert wlist(log)==first and db['speed']==0.0,(wlist(log),first)
def f1_partial_success_not_resent():
    log,g,dev,batch=_triple(); g['B'].fields['speed'].enabled=False; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0}),('C','C',{'speed':3.0})] and rows(batch)['B']['status']=='failed',wlist(log)
    g['B'].fields['speed'].enabled=True; batch.commit(retry=True)
    assert wlist(log)==[('A','A',{'speed':1.0}),('C','C',{'speed':3.0}),('B','B',{'speed':2.0})],wlist(log)
    assert all(rows(batch)[k]['status']=='confirmed' for k in ('A','B','C'))
    expect('Nothing to retry',lambda:batch.commit(retry=True))
    assert len(log)==3,wlist(log)
def f1_old_reply_isolation():
    log=[]; dev={'speed':0.0}; mode={'pending':True}; g=None
    def submit(values):
        log.append((g.context,copy.deepcopy(dict(values))))
        if mode['pending']: return None
        dev.update(values); return dict(values)
    g=ui.ParameterGrid([ui.number('Speed',name='speed',value=0.0,min=0,max=100)],lambda keys:{k:dev[k] for k in keys},None)
    g.submit=submit; g.bind('B'); g.edit('speed',1.0); g.write(); old=g.ticket
    assert g.transaction is not None and g.actual=={}
    mode['pending']=False; g.invalidate(); g.edit('speed',2.0); g.write()
    assert g.actual=={'speed':2.0} and g.resolve(old,{'speed':9.0}) is False and g.actual=={'speed':2.0},(g.actual,log)
    assert log==[('B',{'speed':1.0}),('B',{'speed':2.0})],log
def f1_params_success_then_auth_change():
    sent=[]; f1=ui.number('Speed',name='speed',value=0.0,min=0,max=100); f2=ui.number('Gain',name='gain',value=0.0,min=0,max=100)
    def submit(values): sent.append(copy.deepcopy(dict(values))); return dict(values)
    bank=ui.Parameters(f1,f2,apply=submit); f1.set_state(1.0); f2.set_state(2.0); bank.apply()
    assert sent==[{'speed':1.0,'gain':2.0}] and bank.confirmed=={'speed':1.0,'gain':2.0} and bank.ticket==1,sent
    done={'v':False}
    def en():
        if not done['v']: done['v']=True; f1.readonly=True
        return True
    f2.enabled=en; f1.set_state(5.0); f2.set_state(6.0)
    expect('Authorization changed since preview: speed',lambda:bank.apply())
    assert sent==[{'speed':1.0,'gain':2.0}] and bank.confirmed=={'speed':1.0,'gain':2.0} and bank.ticket==1 and bank.pending is None,(sent,bank.confirmed)
def f1_field_replace_callable_batch():
    log,a,b,da,db,batch=pair(); done={'v':False}
    def en():
        if not done['v']:
            done['v']=True; nf=ui.number('Speed',name='speed',value=2.0,min=0,max=100); nf.enabled=lambda:False; b.fields['speed']=nf
        return True
    b.fields['speed'].enabled=en; batch.commit()
    assert wlist(log)==[('A','A',{'speed':1.0})],wlist(log)
    r=rows(batch)['B']; assert r['status']=='stale' and 'Fields changed' in r['error'] and db['speed']==0.0,r
def f1_params_field_replace_callable():
    sent=[]; f1=ui.number('Speed',name='speed',value=0.0,min=0,max=100); f2=ui.number('Gain',name='gain',value=0.0,min=0,max=100)
    def submit(values): sent.append(copy.deepcopy(dict(values))); return dict(values)
    bank=ui.Parameters(f1,f2,apply=submit); f1.set_state(1.0); f2.set_state(2.0); done={'v':False}
    def en():
        if not done['v']:
            done['v']=True; nf=ui.number('Speed',name='speed',value=5.0,min=0,max=100); nf.enabled=lambda:False; bank.fields['speed']=nf
        return True
    f2.enabled=en
    expect('Fields changed since preview',lambda:bank.apply())
    assert sent==[] and bank.pending is None and bank.ticket==0,(sent,bank.pending,bank.ticket)
for _name,_fn in [('R1-1 plan mutation ignored',r1_1),('R1-2 draft edit detected',r1_2),('R1-3 plan and draft both 42',r1_3),('R1-4 preview return copy',r1_4),('R1-5 A callback plan only',r1_5),('R1-6 A callback plan and draft',r1_6),('R2 cancel in enabled',r2_cancel_enabled),('R2 cancel in visible',r2_cancel_visible),('R2 clear selection',r2_clear_selection),('R2 invalidate in enabled',r2_invalidate),('R2 bind C in enabled',r2_bind),('R2 rebind same name',r2_rebind_same_name),('R2 edit draft in enabled',r2_edit_in_enabled),('R2 reentrant commit',r2_reentrant),('R2 visible throws',r2_visible_throws),('R2 enabled throws',r2_enabled_throws),('R2 standalone final recheck',r2_standalone_final),('R2 standalone visible throws',r2_standalone_visible_throws),('R2 missing visible key',r2_missing_visible_key),('R2 repeat commit',r2_repeat_commit),('R3a nested same value',r3a_same_value),('R3b nested 5 old 1',r3b_nested5_old1),('R3c old raises',r3c_old_raises),('R3d resolve inside callback',r3d_resolve_inside),('R3e cancel inside callback',r3e_cancel_inside),('R3f sync exception cleanup',r3f_sync_exception),('R3g late and duplicate replies',r3g_late_and_duplicate),('R3h Parameters.apply captured reply',r3h_params_apply_reply),('R3i Parameters.apply captured exception',r3i_params_apply_exception),('R2 selection cleared during changes',r2_selection_cleared_in_changes),('f1_codex_enabled',f1_codex_enabled),('f1_codex_visible',f1_codex_visible),('f1_codex_readonly',f1_codex_readonly),('f1_codex_dynamic',f1_codex_dynamic),('f1_codex_authorize_phase',f1_codex_authorize_phase),('f1_b_recovery',f1_b_recovery),('f1_three_middle_disabled',f1_three_middle_disabled),('f1_three_middle_invalidate',f1_three_middle_invalidate),('f1_single_gain_sets_speed_readonly',f1_single_gain_sets_speed_readonly),('f1_external_var',f1_external_var),('f1_params_apply_two_fields',f1_params_apply_two_fields),('f1_params_apply_own_unauthorized',f1_params_apply_own_unauthorized),('f1_params_apply_dynamic_readonly',f1_params_apply_dynamic_readonly),('f1_selection_cancel_first',f1_selection_cancel_first),('f1_selection_cancel_retry',f1_selection_cancel_retry),('f1_cancel_first_target',f1_cancel_first_target),('f1_selection_live_container',f1_selection_live_container),('f1_selection_new_copy',f1_selection_new_copy),('f1_same_value_switch',f1_same_value_switch),('f1_bind_same_name_in_auth',f1_bind_same_name_in_auth),('f1_single_bind_during_auth',f1_single_bind_during_auth),('f1_fields_change_during_auth',f1_fields_change_during_auth),('f1_auth_transient_raises',f1_auth_transient_raises),('f1_missing_visible_enabled_reject',f1_missing_visible_enabled_reject),('f1_dynamic_readonly_single',f1_dynamic_readonly_single),('f1_sync_reentrant',f1_sync_reentrant),('f1_retry_auth_invalid',f1_retry_auth_invalid),('f1_retry_selection_changed',f1_retry_selection_changed),('f1_partial_success_not_resent',f1_partial_success_not_resent),('f1_old_reply_isolation',f1_old_reply_isolation),('f1_params_success_then_auth_change',f1_params_success_then_auth_change),('f1_field_replace_callable_batch',f1_field_replace_callable_batch),('f1_params_field_replace_callable',f1_params_field_replace_callable)]: check(_name,_fn)
def late_selection_permission(attribute, denied, retry):
    """Keep selection names stable while the last lookup revokes B's write."""
    armed=False
    def selection():
        if armed:
            setattr(b.fields['speed'],attribute,lambda: denied)
        return ['A','B']
    log,a,b,_,db,batch=pair(selection)
    if retry:
        b.fields['speed'].enabled=False
        batch.commit()
        assert wlist(log)==[('A','A',{'speed':1.0})]
    def enabled():
        nonlocal armed
        armed=True
        return True
    b.fields['speed'].enabled=enabled
    batch.commit(retry=retry)
    assert wlist(log)==[('A','A',{'speed':1.0})] and db['speed']==0.0,log
    assert rows(batch)['B']['status']=='failed'


def last_source_sync_permission(mode):
    """Revoke policy during source sync after the first authorization."""
    log=[]
    grid,device=make('G',log)
    batch=ui.ParameterBatch({'G':grid})
    grid.edit('speed',1.0)
    batch.preview(['G'])
    if mode=='retry':
        grid.fields['speed'].enabled=False
        batch.commit()
    policy={'observed':False,'allowed':True}
    def enabled():
        policy['observed']=True
        return policy['allowed']
    def source():
        if policy['observed']:
            policy['allowed']=False
        return list(grid.fields.values())
    grid.fields['speed'].enabled=enabled
    grid.source=source
    if mode=='single':
        expect('Action unavailable',grid.write)
    else:
        batch.commit(retry=mode=='retry')
        assert rows(batch)['G']['status']=='failed'
    assert not log and device['speed']==0.0,log


def parameters_parse_revokes_permission():
    """Validation may execute user code before a whole-bank transport."""
    sent=[]
    field=ui.number('Speed',name='speed',value=0,min=0,max=100)
    bank=ui.Parameters(field,apply=sent.append)
    field.set_state(2)
    parse=field.parse
    def validate(value):
        field.enabled=lambda:False
        return parse(value)
    field.parse=validate
    expect('Action unavailable',bank.apply)
    assert sent==[] and bank.pending is None and bank.ticket==0


for _attr,_deny in (('enabled',False),('visible',False),('readonly',True)):
    for _retry in (False,True):
        check(f'F1 final selection {_attr} retry={_retry}',lambda:late_selection_permission(_attr,_deny,_retry))
for _mode in ('single','batch','retry'):
    check(f'F1 final source synchronization {_mode}',lambda:last_source_sync_permission(_mode))
check('F1 Parameters validation revokes permission',parameters_parse_revokes_permission)
for _name,_r in RESULTS.items(): print(_name+': '+_r['status']+(' | '+_r.get('error','') if _r['status']=='failed' else ''))
_failed=[k for k,v in RESULTS.items() if v['status']=='failed']
print('SUMMARY passed=%d failed=%d total=%d'% (len(RESULTS)-len(_failed),len(_failed),len(RESULTS)))
sys.exit(1 if _failed else 0)
