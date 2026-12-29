"""Run on an isolated Windows kit; exercise the actual Workspace via public CLI."""
from beta10_b12_layout import cli, composites, controls, simple_source, start, stop, tree, write_project


def exercise(kind):
    source = simple_source(kind).replace('toolbar=ui.toolbar(ui.button("Run",name="run_action")),', "")
    assert "toolbar=" not in source
    app = start(write_project("edges-" + kind, source))
    try:
        sides = ("left", "right") if kind == "both" else (kind,)
        for height in (880, 540):
            size = f"1280x{height}"
            report = tree(app, size)
            center = controls(report)["center_probe"]["rect"]
            assert center[1] < 40, center
            for side in sides:
                key = "region." + side
                toggle = composites(report)[key + ".toggle"]
                x, y, w, h = controls(report)["probe_ws." + side]["rect"]
                assert abs(y + h / 2 - height / 2) < 12, toggle
                assert (x + w <= center[0] if side == "left" else x >= center[0] + center[2]), toggle
                cli("ui", "click", toggle["id"], "--app", app)
                folded = composites(tree(app, size))
                assert not folded[key]["visible"] and folded[key + ".toggle"]["visible"]
                cli("ui", "key", toggle["id"], "Enter", "--app", app)
                report = tree(app, size)
                assert composites(report)[key]["visible"]
        for side in sides:
            key = "region." + side
            narrow = composites(tree(app, "500x540"))
            assert not narrow[key]["visible"]
            target = narrow[key + ".toggle"]["id"]
            cli("ui", "key", target, "Space", "--app", app)
            assert composites(tree(app, "500x540"))[key]["visible"]
            cli("ui", "click", target, "--app", app)
            assert controls(tree(app, "500x540"))["center_probe"]["visible"]
    finally:
        stop(app)


if __name__ == "__main__":
    for kind in ("right", "left", "both"):
        exercise(kind)
        print(kind, "OK")

