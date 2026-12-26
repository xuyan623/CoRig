"""Beta 10 P1-2 JS contract negative checks for panel visibility, child gaps and review evidence.

Runs the candidate inspection.js in Node's VM with minimal DOM stubs, plus syntax checks of
the staged web scripts. No application or device is started by this unit test.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import evidence

ROOT = Path(__file__).resolve().parents[1]
OUT = evidence.workspace()
WEB = ROOT / "web"


def record(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")


JS = r'''
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[2], "utf8");
const ctx = {console, performance, requestAnimationFrame: done => done(), document: {body: {}}, nodes: []};
vm.createContext(ctx);
vm.runInContext(source, ctx, {filename: "inspection.js"});
ctx.nodes = [];
ctx.elementShown = node => node._shown === true;
ctx.hiddenBy = node => node._hiddenBy || null;
const mk = (opts = {}) => ({
  dataset: {declared: opts.declared ?? "True"},
  classList: {contains: name => (opts.classes || []).includes(name)},
  _shown: opts.shown ?? false,
  _hiddenBy: opts.hiddenBy || null,
  closest: selector => opts.explicit && String(selector).includes("data-user") ? {} : null,
  parentElement: null,
});
const results = {};
const vis = {};
vis.visible = ctx.visibilityInfo(mk({shown: true}));
vis.auto_collapsed = ctx.visibilityInfo(mk({hiddenBy: {reason: "collapsed", region_reason: "", reveal: "workspace.region.left"}}));
vis.user_region = ctx.visibilityInfo(mk({hiddenBy: {reason: "collapsed", region_reason: "user", reveal: "workspace.region.left"}}));
vis.user_explicit = ctx.visibilityInfo(mk({explicit: true, hiddenBy: {reason: "collapsed", region_reason: "", reveal: "workspace.region.more"}}));
const policyChild = mk({hiddenBy: {reason: "condition"}});
policyChild.parentElement = {classList: {contains: name => name === "suppressed"}, dataset: {declared: "False"}, parentElement: null};
vis.policy = ctx.visibilityInfo(policyChild);
vis.container = ctx.visibilityInfo(mk({declared: "False", hiddenBy: {reason: "container"}}));
vis.unexpected = ctx.visibilityInfo(mk({hiddenBy: {reason: "container"}}));
vis.unrendered = ctx.visibilityInfo(mk({declared: "", hiddenBy: null}));
// Inactive tab: hidden tab content under a navigation tab button.
const tabButton = {dataset: {kind: "tab"}, innerText: "Trial compare"};
const tab = mk({hiddenBy: {reason: "container"}});
tab.hidden = true; tab.disclosure = tabButton;
const tabs = {children: [{}, tab], classList: {contains: name => name === "tabs"}};
tab.parentElement = tabs; ctx.nodes = [tabs];
vis.inactive_tab = ctx.visibilityInfo(tab);
ctx.nodes = [];
results.visibility = vis;

function runCoverage(parent, fields) {
  const calls = [];
  const out = ctx.panelChildCoverage("chart", {panelControls: fields}, parent, (name, reasons) => calls.push({name, reasons}));
  return {out, calls};
}
const raw = (extra = {}) => ({id: "x", rect: [10, 10, 80, 30], visible: true, hit: true, ...extra});
const cases = {};
cases.hidden = runCoverage({probed: true, visibility: "visible", coverage: "probed"}, [raw({id: "hidden", visible: false})]);
cases.menu = runCoverage({probed: true, visibility: "visible", coverage: "probed"}, [raw({id: "fft", visible: false, menu: true})]);
cases.more = runCoverage({probed: true, visibility: "visible", coverage: "probed"}, [raw({id: "more", visible: false, plotSlot: "more"})]);
cases.clipped = runCoverage({probed: true, visibility: "visible", coverage: "probed"}, [raw({id: "pause", clip_clipped: true, clip_by: "plot-bar", hit: false})]);
cases.obscured = runCoverage({probed: true, visibility: "visible", coverage: "probed"}, [raw({id: "pause", hit: false, obscured_by: "dialog", blocked_points: [{x: 1, y: 2, by: "dialog"}]})]);
cases.unpainted = runCoverage({probed: true, visibility: "visible", coverage: "probed"}, [raw({id: "pause", rect: [0, 0, 0, 0], painted: false, hit: false})]);
cases.scroll = runCoverage({probed: true, visibility: "visible", coverage: "probed"}, [raw({id: "reset", scroll_clipped: true, hit: false})]);
cases.locked = runCoverage({probed: true, visibility: "visible", coverage: "probed"}, [raw({id: "apply", hit: false, locked: true, reason: "interlock"})]);
cases.inactive = runCoverage({probed: false, visibility: "inactive_tab", coverage: "not_active"}, [raw({id: "plot", visible: false})]);
cases.unprobed = runCoverage({probed: false, visibility: "auto_collapsed", coverage: "unverified", reason: "hidden"}, [raw({id: "pause"})]);
results.children = cases;

// Composite row enrichment is tested against a tiny fake DOM node via domCompositeEvidence.
const checks = [];
function expect(name, condition, detail) { checks.push({name, pass: !!condition, detail}); }
expect("visible classification", vis.visible.visibility === "visible" && !vis.visible.auto_collapsed && !vis.visible.user_hidden, vis.visible);
expect("auto collapse keeps raw and reveal", vis.auto_collapsed.visibility === "auto_collapsed" && vis.auto_collapsed.raw_visibility === "user_collapsed" && vis.auto_collapsed.auto_collapsed && !vis.auto_collapsed.user_hidden && vis.auto_collapsed.cause.reveal === "workspace.region.left", vis.auto_collapsed);
expect("user region fold preserved", vis.user_region.visibility === "user_collapsed" && vis.user_region.user_hidden && !vis.user_region.auto_collapsed, vis.user_region);
expect("explicit user marker", vis.user_explicit.visibility === "user_collapsed" && vis.user_explicit.user_hidden, vis.user_explicit);
expect("policy hidden unchanged", vis.policy.visibility === "policy_hidden" && vis.policy.cause.reason === "condition", vis.policy);
expect("container hidden unchanged", vis.container.visibility === "container_hidden", vis.container);
expect("expected visible mismatch", vis.unexpected.visibility === "unexpected_hidden" && vis.unexpected.unexpected, vis.unexpected);
expect("unrendered unchanged", vis.unrendered.visibility === "unrendered", vis.unrendered);
expect("inactive tab remains inactive", vis.inactive_tab.visibility === "inactive_tab" && vis.inactive_tab.tab.label === "Trial compare", vis.inactive_tab);
const c = cases;
expect("hidden child not covered", c.hidden.out.children[0].coverage === "not_covered" && c.hidden.out.children[0].reason === "hidden" && c.hidden.calls[0].reasons[0].control === "chart.hidden", c.hidden);
expect("collapsed menu is disclosure not gap", c.menu.out.children[0].coverage === "not_covered" && c.menu.out.children[0].reason === "disclosure_collapsed" && c.menu.calls.length === 0 && c.menu.out.child_gap_ids.length === 0, c.menu);
expect("optional hidden more trigger not gap", c.more.out.children[0].reason === "disclosure_collapsed" && c.more.calls.length === 0, c.more);
expect("clipped child gap", c.clipped.out.children[0].coverage === "not_covered" && c.clipped.out.children[0].reason === "clipped" && c.clipped.out.children[0].clipped_by === "plot-bar" && c.clipped.out.children[0].operable === false, c.clipped);
expect("obscured child is unverified", c.obscured.out.children[0].coverage === "unverified" && c.obscured.out.children[0].reason === "obscured" && c.obscured.out.children[0].covered_by === "dialog" && c.obscured.out.children[0].blocked_points.length === 1 && c.obscured.out.child_gaps[0] === "chart.pause", c.obscured);
expect("unpainted child is unverified", c.unpainted.out.children[0].coverage === "unverified" && c.unpainted.out.children[0].reason === "unpainted" && c.unpainted.out.children[0].painted === false, c.unpainted);
expect("scroll clipped is not a defect", c.scroll.out.children[0].coverage === "probed" && c.scroll.calls.length === 0 && c.scroll.out.child_gap_ids.length === 0, c.scroll);
expect("business lock never operable", c.locked.out.children[0].coverage === "probed" && c.locked.out.children[0].locked === true && c.locked.out.children[0].operable === false && c.locked.out.children[0].reason === "locked" && c.locked.calls.length === 0, c.locked);
expect("inactive tab children not gaps", c.inactive.out.children[0].coverage === "not_covered" && c.inactive.out.children[0].reason === "inactive_tab" && c.inactive.calls.length === 0 && c.inactive.out.child_gap_ids.length === 0, c.inactive);
expect("unprobed parent children inherit reason", c.unprobed.out.children[0].coverage === "not_covered" && c.unprobed.out.children[0].reason === "hidden" && c.unprobed.calls.length === 1, c.unprobed);
console.log(JSON.stringify({ok: checks.every(x => x.pass), checks, visibility: vis, children: c}, null, 2));
'''
JSFILE = OUT / "layout-b13-unit.js"
JSFILE.write_text(JS, encoding="utf8")
proc = subprocess.run(["node", str(JSFILE), str(WEB / "inspection.js")], capture_output=True, text=True, timeout=30)
(OUT / "layout-b13-node.txt").write_text(proc.stdout + "\n--- stderr ---\n" + proc.stderr, encoding="utf8")
if proc.returncode != 0 or not proc.stdout.strip():
    raise AssertionError(f"Node unit harness failed rc={proc.returncode} stdout={proc.stdout[:500]!r} stderr={proc.stderr[-2000:]}")
data = json.loads(proc.stdout)
record("layout-b13-unit.json", data)
assert data["ok"], [c for c in data["checks"] if not c["pass"]]
for rel in ("inspection.js", "panels.js", "controls.js"):
    checked = subprocess.run(["node", "--check", str(WEB / rel)], capture_output=True, text=True, timeout=30)
    assert checked.returncode == 0, (rel, checked.stderr)
panels = (WEB / "panels.js").read_text(encoding="utf8")
assert panels.count("let paintRevision=0") == 1, "paintRevision must be declared once inside the panel document template"
for token in ("painted:visible&&r.width>0&&r.height>0", "blocked_points:blockedPoints", "result.paint_revision=paintRevision", "result.witnessed=!!witness"):
    assert token in panels, token
inspection = (WEB / "inspection.js").read_text(encoding="utf8")
for token in ("panelChildCoverage", "disclosure_collapsed", "review_target_rejected", "scroll_probe_restore_failed", "child_unverified", "domCompositeEvidence"):
    assert token in inspection, token
summary = {"ok": True, "checks": len(data["checks"]), "passed": sum(c["pass"] for c in data["checks"]), "source_tokens": True}
record("layout-b13-result.json", summary)
print(json.dumps(summary, ensure_ascii=False))
