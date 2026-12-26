"""Safe multi-page discovery and unified offline verification."""
import copy
import hashlib
import json
import re
from pathlib import Path

import catalog
from runtime_ops.interaction import INTERACTIONS, validate_steps
from .result import fill_later_probes, render_result, restoration_failure


PAGE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]*$")
PUBLIC_PAGE_KEYS = ("id", "kind", "label", "via", "parent")
_BASE_IDENTITIES = {}


def _record_base_identity(o):
    """Stable project/context identity attached to every page observation."""
    target = getattr(o, "target", None)
    try:
        stamp = Path(target).stat().st_mtime_ns if target else None
    except OSError:
        stamp = None
    key = (str(target) if target else None, stamp)
    cached = _BASE_IDENTITIES.get(key)
    if cached is None:
        digest = getattr(o, "source_sha256", None)
        context = getattr(o, "context_sha256", None)
        if digest is None or context is None:
            try:
                from .evidence import source_hash, review_context
                if digest is None and target:
                    digest = source_hash(Path(target))
                if context is None:
                    context = review_context()
            except Exception:
                pass
        cached = _BASE_IDENTITIES[key] = (digest, context)
    return cached


def public_page(row):
    """Keep only compact, stable page identity fields in reports and catalogs."""
    return {key: row.get(key) for key in PUBLIC_PAGE_KEYS}


def parse_selector(raw):
    """Normalize --pages/--all-pages selectors without touching the project."""
    if raw is None:
        return None
    values = raw if isinstance(raw, (list, tuple)) else [raw]
    tokens = []
    for value in values:
        if not isinstance(value, str):
            raise ValueError("Invalid --pages selector: expected text")
        for part in value.split(","):
            token = part.strip()
            if not token:
                raise ValueError("Invalid --pages selector: empty page name")
            tokens.append(token)
    if not tokens:
        raise ValueError("Invalid --pages selector: expected 'list', 'all' or page names")
    lowered = [token.casefold() for token in tokens]
    if "list" in lowered:
        if len(tokens) != 1:
            raise ValueError("Use --pages list alone")
        return "list"
    if "all" in lowered:
        if len(tokens) != 1:
            raise ValueError("Use --pages all alone or select named pages")
        return "all"
    unique = []
    for token in tokens:
        if token not in unique:
            unique.append(token)
    return unique


def validate_options(o, *, ui=False):
    """Validate page selector combinations before any hidden process is started."""
    # verify spells the flag traverse_all; the ui parser spells it all_pages.
    if getattr(o, "traverse_all", False) or getattr(o, "all_pages", False):
        if getattr(o, "pages", None) is not None:
            raise ValueError("Choose --pages or --all-pages, not both")
        o.pages = ["all"]
        o.traverse_all = False
        o.all_pages = False
    request = parse_selector(getattr(o, "pages", None))
    o.page_request = request
    if request != "list":
        return request
    conflicts = [("output", "--output"), ("evidence", "--evidence"), ("impact", "--impact"),
                 ("declared", "--declarations"), ("copy", "--copy"), ("exercise", "--exercise"),
                 ("scenario", "--scenario"), ("replay", "--replay"), ("demo", "--demo"),
                 ("registered", "--registered"), ("offline_key", "--offline-key"),
                 ("fresh", "--fresh"), ("reuse", "--reuse")]
    found = [flag for key, flag in conflicts if getattr(o, key, None)]
    if getattr(o, "step_file", None) is not None:
        found.append("--steps")
    if found:
        raise ValueError("Use --pages list alone (optional --size/--sizes/--full/--responsive): " + ", ".join(found))
    return request


def _route_steps(value, label):
    if not isinstance(value, (list, tuple)):
        raise ValueError(f"{label} must be a JSON/TOML array of [action, target] steps")
    validate_steps(list(value), label)
    for index, step in enumerate(value, 1):
        if (len(step) > 3 or step[0] not in INTERACTIONS
                or not isinstance(step[1], str) or not step[1]):
            raise ValueError(f"{label}: step {index}: expected a nonempty target and one of {', '.join(INTERACTIONS)}")
    return value


def load_declarations(entry):
    """Read explicit [verification.pages] navigation routes without evaluating project code."""
    config = catalog.project_settings(entry.parent)
    verification = config.get("verification", {})
    if not isinstance(verification, dict):
        raise ValueError("Expected [verification] to be a table")
    pages = verification.get("pages", {})
    if not isinstance(pages, dict):
        raise ValueError("Expected [verification.pages] to be a table")
    result = []
    for name, spec in pages.items():
        if not isinstance(name, str) or not PAGE_NAME.fullmatch(name) or name.lower() in ("all", "list", "main"):
            raise ValueError("Invalid verification page name: " + str(name))
        label = name
        if isinstance(spec, (list, tuple)):
            steps, restore = spec, []
        elif isinstance(spec, dict):
            if set(spec) - {"steps", "restore", "label"}:
                raise ValueError(f"Unknown verification page option for {name}: " + ", ".join(sorted(set(spec) - {"steps", "restore", "label"})))
            if "steps" not in spec:
                raise ValueError(f"Verification page {name} requires steps")
            steps = spec["steps"]
            restore = spec.get("restore", [])
            if "label" in spec:
                if not isinstance(spec["label"], str) or not spec["label"].strip():
                    raise ValueError(f"Verification page {name} label must be nonempty text")
                label = spec["label"].strip()
        else:
            raise ValueError(f"Verification page {name} must be a steps list or table")
        route = _route_steps(steps, f"verification.pages.{name}.steps")
        if not route:
            raise ValueError(f"Verification page {name} steps cannot be empty")
        back = _route_steps(restore, f"verification.pages.{name}.restore") if restore else []
        result.append(dict(id="view:" + name, kind="view", label=label, via="declared", parent="main",
                           name=name, steps=route, restore=back))
    return result


def configure_review(o, entry):
    """Attach validated selectors and project page declarations to a review request."""
    validate_options(o, ui=(getattr(o, "op", None) == "ui"))
    if o.page_request is None:
        o.page_declarations = []
        o.page_declarations_sha256 = None
        return
    declared = load_declarations(entry)
    o.page_declarations = declared
    o.page_declarations_sha256 = hashlib.sha256(json.dumps(declared, sort_keys=True, default=str).encode()).hexdigest()


def resolve_pages(tokens, catalog_rows, declared=None):
    """Resolve exact page ids or unambiguous labels after discovery."""
    chosen = []
    for token in tokens:
        if token in catalog_rows:
            found = [token]
        else:
            low = token.casefold()
            found = [page_id for page_id, row in catalog_rows.items()
                     if str(row.get("label", "")).casefold() == low]
        if not found:
            names = ", ".join(sorted(catalog_rows))
            parents = ", ".join(f"{row['id']} ({row.get('label') or row['id']})" for row in sorted(declared or [], key=lambda row: row["id"]))
            hint = (f" If {token!r} is a tab/mode nested inside a declared route (a dynamic nested page), it is only discovered after entering its parent or with --pages all; declared pages: {parents}. Try --pages all or select the declared parent page first."
                    if parents else "")
            raise ValueError(f"Unknown verification page {token!r}; available: {names}.{hint}")
        if len(found) > 1:
            raise ValueError(f"Ambiguous verification page {token!r}: {', '.join(sorted(found))}; use a full page id")
        if found[0] not in chosen:
            chosen.append(found[0])
    return chosen


def _needed(selected, catalog_rows):
    needed = set(selected)
    for page_id in list(selected):
        seen = set()
        current = catalog_rows.get(page_id, {}).get("parent")
        while current and current not in seen:
            needed.add(current); seen.add(current)
            current = (catalog_rows.get(current) or {}).get("parent")
    return needed


class _Walker:
    """Single-factor traversal: explore one navigation branch at a time, then restore it."""

    def __init__(self, o, app, request, declared, *, selected=None, listing=False, needed=None):
        self.o = o; self.app = app; self.request = request; self.declared = declared
        self.selected = selected; self.listing = listing; self.needed = needed
        self.results = []; self.catalog = {}; self.errors = {}; self.unavailable = {}
        self.mode_initial = {}
        self.declared_by_id = {row["id"]: row for row in declared}
        self.size = self.theme = self.language = None
        self.error_log = []; self.state_broken = None; self.profiles = []; self._profile = None
        # Leading error_log entries inherited from the listing probe (named-page
        # runs only); summary() pairs formal errors against these one-to-one.
        self._inherited_error_count = 0
        self.initial_appearance = None; self._appearance_changed = False
        for row in declared:
            self._register(public_page(row))

    def _register(self, row):
        page_id = row["id"]
        if page_id not in self.catalog:
            self.catalog[page_id] = public_page(row)
        else:
            for key, value in public_page(row).items():
                if value is not None or key not in self.catalog[page_id]:
                    self.catalog[page_id][key] = value

    def _present(self, page_id):
        if self._profile is not None:
            self._profile["present"].add(page_id)

    def _broken(self, entry):
        if self.state_broken is None:
            self.state_broken = entry
        if self._profile is not None:
            self._profile["aborted"] = True

    def _error(self, page_id, phase, error, *, untrusted=False):
        detail = str(error)
        self.errors.setdefault(page_id, detail)
        entry = dict(id=page_id, page=page_id, phase=phase, detail=detail,
                     scope=dict(size=self.size, theme=self.theme, language=self.language, page=page_id),
                     untrusted=bool(untrusted))
        self.error_log.append(entry)
        if self._profile is not None:
            self._profile["errors"].append(entry)
        if untrusted:
            self._broken(entry)
        return entry

    @staticmethod
    def _route_present(steps, report):
        """Whether the first declared step addresses a visible control or tab in this observation."""
        try:
            target = steps[0][1]
        except (IndexError, TypeError, KeyError):
            return True
        for row in (report.get("controls") if isinstance(report, dict) else None) or []:
            if isinstance(row, dict) and row.get("id") == target and row.get("visible") is True:
                return True
        for tab in (report.get("tabs") if isinstance(report, dict) else None) or []:
            if isinstance(tab, dict) and (str(tab.get("id")) == str(target) or tab.get("label") == target):
                return True
        return False

    def _should_capture(self, page_id):
        if self.listing:
            return False
        if self.selected == "all":
            return True
        return page_id in (self.selected or ()) or self._under_selected_declared(page_id)

    def _under_selected_declared(self, page_id):
        """Nested pages revealed by entering a selected declared page are part of that selection."""
        if not isinstance(self.selected, list):
            return False
        declared = {page for page in self.selected if page.startswith("view:")}
        if not declared:
            return False
        seen = set(); current = page_id
        while current and current not in seen:
            seen.add(current)
            parent = (self.catalog.get(current) or {}).get("parent")
            if parent in declared:
                return True
            current = parent
        return False

    def _observe(self, page, capture, resize=False):
        options = dict(op="observe", review_panels=bool(capture), output=bool(capture))
        if resize:
            options["size"] = self.size
        report = self.request(self.app, **options)
        failure = restoration_failure(report)
        if failure:
            self._error(page["id"], "restore", failure, untrusted=True)
        return report

    def _business_path(self, page):
        chain=[];seen=set();current=page
        while isinstance(current,dict):
            page_id=current.get("id")
            if not page_id or page_id in seen:break
            seen.add(page_id)
            if current.get("kind") in ("root","tab","mode","view"):
                chain.append(str(page_id))
            parent=current.get("parent")
            current=self.catalog.get(parent) if isinstance(parent,str) else (parent if isinstance(parent,dict) else None)
        return list(reversed(chain)) or ["main"]

    def _record(self, report, page, tab_route):
        source_sha256, context_sha256 = _record_base_identity(self.o)
        from .review import record_identity
        identity=record_identity(report)
        record = dict(requested_size=self.size, revision=report["revision"], size=report["size"],
                      theme=self.theme, language=self.language, locale=report.get("locale"),
                      resolved_theme=report.get("theme"), resolved_language=report.get("language"),
                      pixel_ratio=report.get("pixel_ratio"), tabs=list(tab_route),
                      tab_labels=[tab["label"] for tab in report.get("tabs", []) if tab.get("active")],
                      issues=report["issues"],
                      warnings=report.get("warnings", []),
                      unverified=report.get("unverified", []), unverified_reasons=report.get("unverified_reasons", []),
                      not_active=report.get("not_active", []), inactive_tabs=report.get("inactive_tabs", []),
                      active_tabs=(list(report["active_tabs"]) if isinstance(report.get("active_tabs"), list)
                                   else [tab["id"] for tab in report.get("tabs", []) if tab.get("active")]),
                      panel_states=report.get("panel_states", {}), capture=report.get("capture"),
                      page=public_page(page), business_path=self._business_path(page),
                      scenario=getattr(self.o,"scenario",None), exercise=getattr(self.o,"exercise",None),
                      steps_sha256=getattr(self.o,"steps_sha256",None),
                      pages_sha256=getattr(self.o,"page_declarations_sha256",None),
                      source_sha256=source_sha256, context_sha256=context_sha256,
                      app=identity["app"],pid=identity["pid"],hwnd=identity["hwnd"],view_signature=identity["view_signature"],
                      layout_version=identity["layout_version"])
        # B3 renderer evidence is transported verbatim; verification only tallies it.
        if "measurements" in report:record["measurements"]=report["measurements"]
        if "panel_diagnostics" in report:record["panel_diagnostics"]=report["panel_diagnostics"]
        if self.o.output:
            path = self.o.output / f"{len(self.results):03d}.png"
            picture = report
            if picture.get("shows") or picture.get("activations"):
                raise ValueError("Unexpected visible window")
            path.write_bytes(picture["png"])
            record["file"] = path.name
        if self._profile is not None:
            self._profile["visited"].add(page["id"]); self._profile["present"].add(page["id"])
        self.results.append(record)
        if self.o.output and not restoration_failure(report):
            from .review import supplement_panels
            for item in supplement_panels(record,self.results,self.o.output,self.app,self.request):
                entry=self._error(item.get("id") or record["page"]["id"],item.get("phase") or "restore",
                                  item.get("detail") or "supplement probe failed",untrusted=bool(item.get("untrusted")))
                for key,value in item.items():
                    if key not in entry:entry[key]=value

    def _inventory(self):
        result = self.request(self.app, op="ui", action="__navigation")
        if not isinstance(result, dict):
            return [], []
        groups = result.get("groups") or []
        drivers = result.get("drivers") or []
        by_control = {driver.get("control"): driver for driver in drivers if isinstance(driver, dict)}
        for group in groups:
            if not isinstance(group, dict):
                continue
            keys = [key for key in group.get("keys", []) if isinstance(key, str) and key]
            driver = by_control.get(group.get("driver")) if group.get("auto") else None
            scope = driver["id"] if driver is not None else str(group.get("id", "mode"))
            if scope not in self.mode_initial:
                self.mode_initial[scope] = group.get("current")
            if driver is not None:
                for key in keys:
                    self._register(dict(id=f"{driver['id']}/{key}", kind="mode", label=key, via="builtin", parent=None))
            else:
                reason = group.get("reason") or "no_pure_mode_control"
                for key in keys:
                    page_id = f"{group.get('id', 'mode')}/{key}"
                    self._register(dict(id=page_id, kind="mode", label=key, via="builtin", parent=None))
                    self.unavailable.setdefault(page_id, f"mode is not automatically navigable ({reason})")
        return groups, drivers

    def _explore_child(self, page, enter, undo, tab_route, known_tabs, known_nav, known_drivers, observing=None, steps=None):
        self._register(page)
        page_id = page["id"]
        if page.get("kind") != "view":
            self._present(page_id)
        if self.needed is not None and page_id not in self.needed and not self._under_selected_declared(page_id):
            return
        if self.state_broken is not None:
            return
        entered = False
        phase = "enter"
        entry = None
        try:
            if enter is not None:
                enter()
            entered = True
            self._present(page_id)
            phase = "inspect"
            capture = self._should_capture(page_id)
            report = self._observe(page, capture)
            if capture:
                self._record(report, page, tab_route)
            self._visit(report, page, tab_route, known_tabs, known_nav, known_drivers)
        except Exception as error:
            # A declared route whose first target is absent from this profile is a coverage
            # gap, not a broken navigation. Never run its restore when entering failed.
            absent = (phase == "enter" and page.get("kind") == "view" and observing is not None
                      and not self._route_present(steps or [], observing))
            if not absent:
                entry = self._error(page_id, phase, error,
                                    untrusted=phase == "enter" and page.get("kind") == "view")
        finally:
            if undo is not None and entered and self.state_broken is None:
                try:
                    undo()
                except Exception as error:
                    if self.state_broken is None:
                        entry = self._error(page_id, "restore" if page.get("kind") == "view" else "exit",
                                            error, untrusted=True)
            elif (entry is not None and not entry.get("untrusted") and undo is None
                  and self.state_broken is None and page.get("kind") == "view"):
                # A declared page without restore leaves its state unconfirmed after a failed inspection.
                entry["untrusted"] = True
                self._broken(entry)

    def _visit(self, report, page, tab_route, known_tabs, known_nav, known_drivers):
        if self.state_broken is not None:
            return
        controls = report.get("controls", []) or []
        visible_controls = {row.get("id") for row in controls
                            if isinstance(row, dict) and row.get("visible") is True and row.get("id")}
        tabs = report.get("tabs", []) or []
        groups = {}
        for tab in tabs:
            if not isinstance(tab, dict) or tab.get("id") is None:
                continue
            groups.setdefault(str(tab["id"]).split(".")[0], []).append(tab)
        group_ids = frozenset(groups)
        _mode_groups, drivers = self._inventory()
        visible_drivers = [driver for driver in drivers
                           if isinstance(driver, dict) and driver.get("control") in visible_controls]
        nav_rows = [row for row in controls if isinstance(row, dict)
                    and row.get("visible") is True and row.get("navigation") and row.get("id") is not None]
        nav_ids = frozenset(str(row["id"]) for row in nav_rows)
        known_tabs_next = known_tabs | group_ids
        known_nav_next = known_nav | nav_ids
        known_drivers_next = known_drivers | frozenset(driver["id"] for driver in visible_drivers)
        for group_id in sorted(groups, key=lambda value: int(value) if value.isdigit() else value):
            if self.state_broken is not None:
                return
            if group_id in known_tabs:
                continue
            items = groups[group_id]
            active = next((tab for tab in items if tab.get("active")), None)
            if active is None:
                continue
            for tab in items:
                if self.state_broken is not None:
                    return
                if tab.get("active"):
                    continue
                tab_id = str(tab["id"])
                page_row = dict(id="tab:" + tab_id, kind="tab", label=str(tab.get("label") or tab_id),
                                via="builtin", parent=page["id"])
                enter = lambda target=tab_id: self.request(self.app, op="ui", action="select", target=target)
                undo = lambda target=str(active["id"]): self.request(self.app, op="ui", action="select", target=target)
                self._explore_child(page_row, enter, undo, [*tab_route, tab_id], known_tabs_next, known_nav_next, known_drivers_next, observing=report)
        for driver in visible_drivers:
            driver_id = driver["id"]
            if driver_id in known_drivers:
                continue
            original = driver.get("current")
            for key in driver.get("keys", []):
                if self.state_broken is not None:
                    return
                if not isinstance(key, str):
                    continue
                page_row = dict(id=f"{driver_id}/{key}", kind="mode", label=key,
                                via="builtin", parent=page["id"])
                if key == original:
                    # The current mode page is already displayed: observe and capture it as that
                    # mode page without switching to another value and back.
                    self._explore_child(page_row, None, None, tab_route, known_tabs_next, known_nav_next, known_drivers_next, observing=report)
                    continue
                enter = lambda d=driver, k=key: self.request(self.app, op="ui", action="__navigate", target=d["id"], value=k)
                undo = (lambda d=driver, k=original: self.request(self.app, op="ui", action="__navigate", target=d["id"], value=k)) if isinstance(original, str) else None
                self._explore_child(page_row, enter, undo, tab_route, known_tabs_next, known_nav_next, known_drivers_next, observing=report)
        hidden_reveals = {str(row.get("reveal")) for row in controls
                          if isinstance(row, dict) and row.get("visible") is False and row.get("reveal")}
        for row in nav_rows:
            if self.state_broken is not None:
                return
            nav_id = str(row["id"]); kind = row.get("kind")
            if nav_id in known_nav:
                continue
            if kind == "region":
                if row.get("expanded") in (True, "true", "True"):
                    continue
            elif kind == "drawer":
                if nav_id not in hidden_reveals:
                    continue
            else:
                continue
            page_row = dict(id=f"{kind}:{nav_id}", kind=kind,
                            label=str(row.get("label") or nav_id), via="builtin", parent=page["id"])
            toggle = lambda target=nav_id: self.request(self.app, op="ui", action="click", target=target)
            self._explore_child(page_row, toggle, toggle, tab_route, known_tabs_next, known_nav_next, known_drivers_next, observing=report)
        # Declared routes may run trusted callbacks. Discovery (listing/probe) only reads the
        # catalog already registered from declarations; it must never execute unselected routes.
        if page["id"] == "main" and not self.listing:
            for declared in self.declared:
                if self.state_broken is not None:
                    return
                page_id = declared["id"]
                if self.needed is not None and page_id not in self.needed:
                    continue
                page_row = public_page(declared)
                enter = lambda steps=declared["steps"]: self.request(self.app, op="ui", action="__navigate", steps=steps)
                back = declared.get("restore") or []
                undo = (lambda steps=back: self.request(self.app, op="ui", action="__navigate", steps=steps)) if back else None
                self._explore_child(page_row, enter, undo, [], known_tabs_next, known_nav_next, known_drivers_next, observing=report, steps=declared["steps"])

    def run_profile(self, size, theme, language):
        if self.state_broken is not None:
            return
        self.size, self.theme, self.language = size, theme, language
        profile = dict(scope=dict(size=size, theme=theme, language=language),
                       present=set(), visited=set(), errors=[], aborted=False)
        self.profiles.append(profile); self._profile = profile
        try:
            if theme:
                self.request(self.app, op="theme", theme=theme)
            if language:
                self.request(self.app, op="language", language=language)
            if theme or language:
                self._appearance_changed = True
            root = dict(id="main", kind="root", label="main", via="builtin", parent=None)
            self._register(root)
            self._present("main")
            capture = self._should_capture("main")
            report = self._observe(root, capture, resize=True)
            if self.initial_appearance is None:
                self.initial_appearance = dict(theme=report.get("theme"), language=report.get("language"))
            if capture:
                self._record(report, root, [])
            self._visit(report, root, [], frozenset(), frozenset(), frozenset())
        except Exception as error:
            self._error("main", "inspect", error, untrusted=True)
        finally:
            self._profile = None

    def restore_appearance(self):
        """Put the original appearance back after a discovery pass over every profile."""
        if not self._appearance_changed:
            return
        initial = self.initial_appearance or {}
        try:
            if initial.get("theme"):
                self.request(self.app, op="theme", theme=initial["theme"])
            if initial.get("language"):
                self.request(self.app, op="language", language=initial["language"])
            self._appearance_changed = False
        except Exception as error:
            self._error("main", "exit", error, untrusted=True)

    def catalog_list(self):
        rows = []
        for page_id in sorted(self.catalog):
            row = public_page(self.catalog[page_id])
            if page_id in self.declared_by_id:
                row["nested_discovery"] = "on_visit"
            if page_id in self.unavailable:
                row["available"] = False; row["reason"] = self.unavailable[page_id]
            else:
                row["available"] = True
            rows.append(row)
        return rows

    def summary(self):
        from .review import save_gallery
        problems = [row for row in self.results if row["issues"]]
        if self.o.output:
            save_gallery(self.o, self.results, problems)
        results = copy.deepcopy(self.results)
        fill_later_probes(results)
        # A named-page run carries listing-probe errors for its needed pages
        # (the leading _inherited_error_count entries), then the formal pass
        # may re-encounter the same failures. Deduplication is strictly
        # one-to-one across origins: a formal error merges into at most one
        # unpaired probe error with the same (id, phase, scope) identity,
        # keeping the probe entry's position, ORing untrusted, and retaining
        # the formal detail bounded on the detail text. Errors from the same
        # origin are independent failures and are never merged, however
        # similar their key or detail; a different scope stays distinct.
        inherited = getattr(self, "_inherited_error_count", 0)
        errors = []
        unpaired_probe = {}
        for position, item in enumerate(copy.deepcopy(self.error_log)):
            scope = item.get("scope") if isinstance(item, dict) else None
            scope = scope if isinstance(scope, dict) else {}
            key = (item.get("id"), item.get("phase"),
                   scope.get("size"), scope.get("theme"), scope.get("language"), scope.get("page"))
            if position < inherited:
                unpaired_probe.setdefault(key, []).append(item)
                errors.append(item)
                continue
            slots = unpaired_probe.get(key)
            if not slots:
                errors.append(item)
                continue
            kept = slots.pop(0)
            kept["untrusted"] = bool(kept.get("untrusted") or item.get("untrusted"))
            detail = item.get("detail")
            current = kept.get("detail") or ""
            if detail and detail not in current:
                merged = f"{current} | also: {detail}" if current else str(detail)
                kept["detail"] = merged[:997] + "..." if len(merged) > 1000 else merged
        failures = list(problems) + [dict(page=item["id"], phase=item["phase"],
                                          error=f"{item['id']}: {item['phase']}: {item['detail']}") for item in errors]
        summary = render_result(results, failures, self.o.output)
        visited = []; seen = set()
        for row in self.results:
            descriptor = public_page(row.get("page") or {})
            page_id = descriptor.get("id")
            if page_id and page_id not in seen:
                seen.add(page_id); visited.append(descriptor)
        selected = self.selected
        union_present = set(seen)
        for profile in self.profiles:
            union_present.update(profile["present"]); union_present.update(profile["visited"])
        unvisited = []
        for page_id in sorted(self.catalog):
            if page_id in seen:
                continue
            if page_id in self.errors:
                reason, detail = "navigation_error", self.errors[page_id]
            elif page_id in self.unavailable:
                reason, detail = "unavailable", self.unavailable[page_id]
            elif isinstance(selected, list) and page_id not in selected:
                reason, detail = "not_selected", "page was not selected by --pages"
            elif self.state_broken is not None:
                broken = self.state_broken
                reason, detail = "not_visited", f"traversal stopped after {broken['id']} {broken['phase']} failure: {broken['detail']}"
            elif self.profiles and not any(page_id in profile["present"] or page_id in profile["visited"] for profile in self.profiles):
                reason, detail = "not_present_in_profile", "page was not present at any requested profile"
            else:
                reason, detail = "not_visited", "page was not reached in this viewport/appearance scope"
            unvisited.append(dict(public_page(self.catalog[page_id]), reason=reason, detail=detail))
        profile_gaps = []
        for profile in self.profiles:
            if profile.get("aborted"):
                continue
            scope = profile["scope"]
            label = f"{scope['size']} (theme={scope['theme']}, language={scope['language']})"
            for page_id in sorted(self.catalog):
                if page_id in profile["present"] or page_id in profile["visited"]:
                    continue
                if page_id in self.unavailable:
                    continue
                if isinstance(selected, list) and page_id not in selected:
                    continue
                if page_id not in union_present:
                    continue
                if any(isinstance(err, dict) and err.get("id") == page_id for err in profile["errors"]):
                    continue
                profile_gaps.append(dict(public_page(self.catalog[page_id]), reason="not_present_in_profile",
                                         detail=f"page was not present at {label}"))
        if unvisited or profile_gaps:
            gaps = list(summary.get("not_covered") or [])
            for item in [*unvisited, *profile_gaps]:
                gaps.append(dict(kind="page", id=item["id"], reason=item["reason"], detail=item["detail"]))
            unique = {}
            for item in gaps:
                unique[(item.get("kind", ""), item.get("id", ""), item.get("reason", ""), item.get("detail", ""))] = item
            summary["not_covered"] = sorted(unique.values(), key=lambda item: (item.get("kind", ""), item.get("id", "")))
            if summary.get("verdict") == "passed":
                summary["verdict"] = "partial"
            summary["coverage"] = "partial"
        summary["visited_pages"] = visited
        summary["unvisited_pages"] = unvisited + profile_gaps
        summary["errors"] = errors
        summary["errors_count"] = len(errors)
        summary["state_trusted"] = self.state_broken is None
        return summary


def _run_profiles(walker, profiles):
    for profile in profiles:
        if walker.state_broken is not None:
            break
        walker.run_profile(*profile)


def review_pages(o, app, request):
    """Run extended safe page traversal for --pages/--all-pages review requests."""
    from .review import viewports
    if o.output:
        o.output.mkdir(parents=True, exist_ok=False)
    page_request = getattr(o, "page_request", None)
    if page_request is None:
        page_request = parse_selector(getattr(o, "pages", None))
    declared = getattr(o, "page_declarations", None) or []
    profiles = viewports(o)
    if page_request == "list":
        walker = _Walker(o, app, request, declared, selected=None, listing=True)
        _run_profiles(walker, profiles)
        pages = walker.catalog_list()
        errors = copy.deepcopy(walker.error_log)
        result = dict(ok=not errors, listed=True, pages=pages, count=len(pages),
                      errors=errors, errors_count=len(errors), state_trusted=walker.state_broken is None)
        if errors:
            result.update(verdict="failed", coverage="partial")
        return result
    if page_request == "all":
        walker = _Walker(o, app, request, declared, selected="all", listing=False)
        _run_profiles(walker, profiles)
        return walker.summary()
    # Discover pages across every profile before resolving an explicit selection.
    probe = _Walker(o, app, request, declared, selected=None, listing=True)
    _run_profiles(probe, profiles)
    if probe.state_broken is not None:
        return probe.summary()
    probe.restore_appearance()
    if probe.state_broken is not None:
        return probe.summary()
    selected = resolve_pages(page_request, probe.catalog, declared)
    needed = _needed(selected, probe.catalog)
    walker = _Walker(o, app, request, declared, selected=selected, listing=False, needed=needed)
    walker.catalog = copy.deepcopy(probe.catalog)
    walker.unavailable = dict(probe.unavailable)
    # Only probe failures on the selected pages (and their ancestors) belong to
    # this named run; unselected branches were listed, not requested. Failures
    # the formal pass re-encounters are deduplicated in summary().
    walker.error_log = [item for item in copy.deepcopy(probe.error_log) if item.get("id") in needed]
    walker._inherited_error_count = len(walker.error_log)
    walker.errors = {page_id: detail for page_id, detail in probe.errors.items() if page_id in needed}
    walker.initial_appearance = copy.deepcopy(probe.initial_appearance)
    _run_profiles(walker, profiles)
    return walker.summary()
