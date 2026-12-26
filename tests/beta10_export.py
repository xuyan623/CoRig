"""Beta 10 export encoding, strict re-read and file integrity verification."""
import base64
import csv
import hashlib
import json
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
from xml.dom import minidom
from xml.parsers import expat
from unittest.mock import patch

from evidence import workspace

out = workspace()
env = {key: value for key, value in os.environ.items() if not key.startswith("CORIG_")}
env.update(CORIG_DATA=str(out / "data"), CORIG_SCOPE=out.name,
           USERPROFILE=str(out / "user"), LOCALAPPDATA=str(out / "profile"))
(out / "user").mkdir()
(out / "profile").mkdir()
for key in ("CORIG_PREVIEW", "CORIG_DEMO", "CORIG_REPLAY", "CORIG_EXERCISE",
            "CORIG_HIDDEN", "CORIG_APP_ID", "CORIG_SECRET", "CORIG_PROFILE"):
    os.environ.pop(key, None)
os.environ.update(env)
sdk = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
if sdk.is_file():
    sdk = sdk.parent
sdk_path = sdk / "sdk" if (sdk / "sdk").is_dir() else sdk
sys.path.insert(0, str(sdk_path))

import view_settings
from corig import ui
from corig.replay import History
from corig.series import Series
from corig.streams import SampleStream
from corig.traffic import Terminal

checks = []
report = {}


def expect_raises(error_type, call, text=""):
    try:
        call()
    except error_type as error:
        if text:
            assert text in str(error), (text, str(error))
        return error
    raise AssertionError(f"Expected {error_type.__name__} containing {text!r}")


def read_strict_xml(path):
    """Use independent strict XML readers on the actual saved bytes."""
    raw = path.read_bytes()
    raw.decode("utf-8")  # strict UTF-8 byte validation
    root = ET.fromstring(raw)
    parsed = ET.parse(path).getroot()
    dom = minidom.parse(str(path)).documentElement
    parser = expat.ParserCreate()
    parser.Parse(raw, True)
    assert root.tag == parsed.tag == "{http://www.w3.org/2000/svg}svg"
    assert dom.tagName == "svg"
    return raw, root


def svg_export_encoding_content_and_failures():
    channels = {
        '温度 & <x> "q" \'a\'': "°C & <deg>",
        "speed": "m/s",
        "Δ-速度-🚀": "µm/°",
    }
    series = Series(channels, capacity=16)
    series.append(0.0, **{"温度 & <x> \"q\" 'a'": 1.25, "speed": -2.5, "Δ-速度-🚀": 0.5})
    series.append(0.5, **{"温度 & <x> \"q\" 'a'": None, "speed": 3.75, "Δ-速度-🚀": 1.5})
    series.append(1.0, **{"温度 & <x> \"q\" 'a'": 2.25, "speed": 0.0, "Δ-速度-🚀": None})
    series.segment("baseline")
    series.append(2.0, **{"温度 & <x> \"q\" 'a'": 4.5, "speed": None, "Δ-速度-🚀": 2.5})
    series.select(reference="baseline")
    svg = out / "温度-曲线-🚀.svg"
    series.export_svg(str(svg), pixels=640)
    raw, root = read_strict_xml(svg)
    declaration = raw.split(b"\n", 1)[0]
    assert declaration == b"<?xml version='1.0' encoding='utf-8'?>", declaration
    assert b"encoding='utf8'" not in raw and b'encoding="utf8"' not in raw
    assert raw.startswith(b"<?xml version=") and not raw.startswith(b"\xef\xbb\xbf")
    ns = {"s": "http://www.w3.org/2000/svg"}
    assert root.attrib["width"] == str(640 + 90)
    assert root.attrib["height"] == str(200 * 3)
    texts = [node.text or "" for node in root.findall("s:text", ns)]
    state = series.state(640)
    for key, unit in channels.items():
        values = [item[1] for layer in ("channels", "reference")
                  for item in state[layer][key] if item[1] is not None]
        expected = f"{key} ({unit})  {min(values):g} … {max(values):g}"
        assert expected in texts, (expected, texts)
    joined = "\n".join(texts)
    assert "温度 & <x> \"q\" 'a'" in joined and "°C & <deg>" in joined
    assert "Δ-速度-🚀" in joined and "µm/°" in joined and "…" in joined
    assert "&amp;" not in joined and "&lt;" not in joined
    assert b"&amp;" in raw and b"&lt;" in raw and "…".encode("utf-8") in raw
    paths = root.findall("s:path", ns)
    assert len(paths) == 6, len(paths)
    reference = [node for node in paths if node.attrib.get("stroke-dasharray") == "4 4"]
    live = [node for node in paths if node.attrib.get("stroke-dasharray") == "none"]
    assert len(reference) == 3 and len(live) == 3
    assert all(node.attrib["d"] and "nan" not in node.attrib["d"].lower() and "=" not in node.attrib["d"] for node in paths)
    assert any(node.attrib["d"].count("M") >= 2 for node in live), "Missing value must break the line"
    assert any(node.attrib["d"].count("M") >= 2 for node in reference), "Reference gaps must break the line"
    report["svg"] = {"declaration": declaration.decode("ascii"), "path": svg.name,
                     "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                     "texts": texts}

    # ASCII/English names and explicit data branches use the same valid declaration.
    english = Series({"speed": "m/s"}, capacity=8)
    english.append(0.0, speed=1.0)
    ascii_svg = out / "english.svg"
    english.export_svg(str(ascii_svg), pixels=300)
    ascii_raw, ascii_root = read_strict_xml(ascii_svg)
    assert ascii_raw.split(b"\n", 1)[0] == declaration
    assert "speed (m/s)  1 … 1" in [node.text for node in ascii_root.findall("s:text", ns)]
    provided = dict(english.state(300), units={"speed": "m/s"}, channels={"speed": [(0.0, 1.0), (1.0, 3.0)]},
                    reference={"speed": [(0.5, 2.0)]})
    data_path = out / "provided-data.svg"
    english.export_svg(str(data_path), pixels=300, data=provided)
    _, provided_root = read_strict_xml(data_path)
    assert any("1 … 3" in (node.text or "") for node in provided_root.findall("s:text", ns))
    assert any(node.attrib.get("stroke-dasharray") == "4 4" for node in provided_root.findall("s:path", ns))

    # Existing targets and symlinks are never overwritten; partial new files are removed on failure.
    before = svg.read_bytes()
    expect_raises(FileExistsError, lambda: series.export_svg(str(svg)))
    assert svg.read_bytes() == before
    old_target = out / "old-svg.svg"
    old_target.write_bytes(b"old svg bytes")
    expect_raises(FileExistsError, lambda: series.export_svg(str(old_target)))
    assert old_target.read_bytes() == b"old svg bytes"
    link = out / "link-svg.svg"
    try:
        os.symlink(ascii_svg, link)
    except OSError:
        pass
    else:
        expect_raises(FileExistsError, lambda: series.export_svg(str(link)))
        assert link.is_symlink() and link.read_bytes() == ascii_raw
    for pixels in (0, -1, True, float("nan"), float("inf"), "400", None):
        bad = out / f"invalid-pixels-{pixels!r}.svg"
        expect_raises((ValueError, TypeError), lambda: english.export_svg(str(bad), pixels=pixels))
        assert not bad.exists()
    def partial_write(self, stream, *args, **kwargs):
        stream.write(b"<svg>partial")
        stream.flush()
        raise OSError("disk full")
    with patch.object(ET.ElementTree, "write", partial_write):
        failure = expect_raises(OSError, lambda: series.export_svg(str(out / "partial.svg")), "disk full")
    assert not (out / "partial.svg").exists(), "Failed new SVG export left a partial file"
    assert "disk full" in str(failure)
    with patch("corig.series.os.fsync", side_effect=OSError("disk full")):
        expect_raises(OSError, lambda: series.export_svg(str(out / "unsynced.svg")), "disk full")
    assert not (out / "unsynced.svg").exists(), "Failed fsync SVG export left a partial file"
    checks.append("svg_export_encoding_content_and_failures")


def csv_exports_actual_content_and_integrity():
    series = Series({'通道, "A"': "°C", "speed": "m/s"}, capacity=8)
    key = '通道, "A"'
    series.append(0.0, **{key: 1.5, "speed": -2.0})
    series.append(0.5, **{key: None, "speed": 2.5})
    series.append(1.0, **{key: 3.0, "speed": None})
    target = out / "导出-raw.csv"
    series.export(target)
    raw = target.read_bytes()
    raw.decode("utf-8")
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert raw.count(b"\r\n") == 7 and b"\n" not in raw.replace(b"\r\n", b"")
    assert '"通道, ""A"""' in raw.decode("utf-8")
    with target.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream, strict=True))
    assert rows == [
        ["channel", "time", "value", "unit"],
        [key, "0.0", "1.5", "°C"],
        [key, "0.5", "", "°C"],
        [key, "1.0", "3.0", "°C"],
        ["speed", "0.0", "-2.0", "m/s"],
        ["speed", "0.5", "2.5", "m/s"],
        ["speed", "1.0", "", "m/s"],
    ], rows
    subset = out / "selection-export.csv"
    selection = series.selection(["speed"], start=0.0, end=1.0)
    selection.export(subset)
    with subset.open(encoding="utf-8", newline="") as stream:
        assert list(csv.reader(stream, strict=True)) == [
            ["channel", "time", "value", "unit"],
            ["speed", "0.0", "-2.0", "m/s"], ["speed", "0.5", "2.5", "m/s"], ["speed", "1.0", "", "m/s"]]
    assert selection.rows() == [
        {"channel": "speed", "time": 0.0, "value": -2.0, "unit": "m/s"},
        {"channel": "speed", "time": 0.5, "value": 2.5, "unit": "m/s"},
        {"channel": "speed", "time": 1.0, "value": None, "unit": "m/s"}]
    existing = out / "existing-export.csv"
    existing.write_bytes(b"keep-existing")
    expect_raises(FileExistsError, lambda: series.export(existing))
    expect_raises(FileExistsError, lambda: selection.export(existing))
    assert existing.read_bytes() == b"keep-existing"
    expect_raises(ValueError, lambda: series.export(existing, replace=1))
    assert existing.read_bytes() == b"keep-existing"

    atomic_dir = out / "atomic"
    atomic_dir.mkdir()
    atomic = atomic_dir / "report.csv"
    atomic.write_bytes(b"old,target\r\n")
    with patch("corig.series.os.fsync", side_effect=OSError("disk full")):
        expect_raises(OSError, lambda: series.export(atomic, replace=True), "disk full")
    assert atomic.read_bytes() == b"old,target\r\n" and not list(atomic_dir.glob("*.tmp"))
    with patch("corig.series.os.replace", side_effect=OSError("locked out")):
        expect_raises(OSError, lambda: series.export(atomic, replace=True), "locked out")
    assert atomic.read_bytes() == b"old,target\r\n" and not list(atomic_dir.glob("*.tmp"))
    series.export(atomic, replace=True)
    with atomic.open(encoding="utf-8", newline="") as stream:
        replaced_rows = list(csv.reader(stream, strict=True))
    assert replaced_rows[0] == ["channel", "time", "value", "unit"] and len(replaced_rows) == 7
    assert atomic.read_bytes() != b"old,target\r\n"
    fresh_dir = out / "fresh"
    fresh_dir.mkdir()
    fresh = fresh_dir / "failed.csv"
    class BrokenWriter:
        def writerow(self, row): raise OSError("disk full")
        def writerows(self, rows): raise OSError("disk full")
    with patch("corig.series.csv.writer", lambda stream: BrokenWriter()):
        expect_raises(OSError, lambda: series.export(fresh), "disk full")
    assert not fresh.exists() and not list(fresh_dir.glob("*.tmp"))
    directory = out / "not-a-file"
    directory.mkdir()
    expect_raises(ValueError, lambda: series.export(directory, replace=True), "regular file")
    assert directory.is_dir()
    bad = Series({"V": "V"}, capacity=8)
    for call in (lambda: bad.append(float("nan"), V=1.0), lambda: bad.append(0.0, V=float("nan")),
                 lambda: bad.append(0.0, V=float("inf"))):
        expect_raises(ValueError, call)
    bad.append(0.0, V=1.0)
    bad.append(1.0, V=2.0)
    good_path = out / "valid-values.csv"
    bad.export(good_path)
    valid_before = good_path.read_bytes()
    expect_raises(ValueError, lambda: bad.append(1.0, V=3.0))
    expect_raises((KeyError, ValueError), lambda: bad.append(2.0, Unknown=1.0))
    assert good_path.read_bytes() == valid_before
    with good_path.open(encoding="utf-8", newline="") as stream:
        assert list(csv.reader(stream, strict=True))[1:] == [["V", "0.0", "1.0", "V"], ["V", "1.0", "2.0", "V"]]
    checks.append("csv_exports_actual_content_and_integrity")


def terminal_text_and_raw_recording_exports():
    class Port:
        def __init__(self):
            self.rx = SampleStream(1)
    terminal = Terminal(Port())
    try:
        payload = "温度 speed 🚀\r\nline2\t结束".encode("utf-8")
        terminal.feed(payload)
        saved = out / "terminal-导出.txt"
        terminal.save(str(saved))
        text = saved.read_bytes().decode("utf-8")
        assert text == "温度 speed 🚀\r\nline2\t结束", repr(text)
        assert saved.read_bytes() == payload
        old = out / "terminal-existing.txt"
        old.write_bytes(b"keep-terminal")
        expect_raises(FileExistsError, lambda: terminal.save(str(old)))
        assert old.read_bytes() == b"keep-terminal"
        raw = out / "terminal-raw.bin"
        terminal.record(str(raw))
        binary = b"\x00\x01\xff\xfe A & < \r\n"
        terminal.feed(binary)
        terminal.record()
        assert raw.read_bytes() == binary
        old_raw = out / "terminal-existing.bin"
        old_raw.write_bytes(b"keep-raw")
        expect_raises(FileExistsError, lambda: terminal.record(str(old_raw)))
        assert old_raw.read_bytes() == b"keep-raw" and terminal.recording is None
        terminal.mode = "hex"
        hex_saved = out / "terminal-hex.txt"
        terminal.save(str(hex_saved))
        assert hex_saved.read_bytes().decode("utf-8") == terminal.buffer.state()["hex"]
    finally:
        terminal.close()
    checks.append("terminal_text_and_raw_recording_exports")


def parameter_json_and_web_export_paths():
    note = '中文 "引号" \\ 制表\t换行\n🚀'
    params = ui.Parameters(
        ui.text("说明", name="note", value=note),
        ui.number("增益", name="gain", min=0, max=10, value=1.25, unit="dB"),
        ui.switch("启用", name="enabled", value=True),
        ui.select("模式", {"自动": "Auto", "手动": "Manual"}, name="mode", value="自动"),
        apply=lambda values: values)
    target = out / "参数-export.json"
    params.export(str(target))
    raw = target.read_bytes()
    text = raw.decode("utf-8")
    assert "中文" in text and "🚀" in text and '"note"' in text
    def reject_constant(value):
        raise AssertionError("non-standard JSON constant: " + value)
    loaded = json.loads(text, parse_constant=reject_constant)
    assert loaded == {"note": note, "gain": 1.25, "enabled": True, "mode": "自动"}, loaded
    assert "\\n" in text and "\\t" in text and "\\\"" in text
    old = out / "existing-parameters.json"
    old.write_bytes(b"keep-json")
    expect_raises(FileExistsError, lambda: params.export(str(old)))
    assert old.read_bytes() == b"keep-json"
    reloaded = ui.Parameters(
        ui.text("说明", name="note", value=""),
        ui.number("增益", name="gain", min=0, max=10, value=0, unit="dB"),
        ui.switch("启用", name="enabled", value=False),
        ui.select("模式", {"自动": "Auto", "手动": "Manual"}, name="mode", value="手动"),
        apply=lambda values: values)
    reloaded.load(str(target))
    assert reloaded.values() == loaded
    expect_raises(ValueError, lambda: reloaded.validate({"note": "x", "gain": "nan", "enabled": True, "mode": "自动"}))
    expect_raises(ValueError, lambda: reloaded.validate({"note": "x", "gain": 1, "enabled": True}))

    csv_payload = '名称,"引用"\r\n温度,1\r\n'
    web_csv = out / "web-export.csv"
    view_settings.export("csv", csv_payload, str(web_csv))
    assert web_csv.read_bytes() == csv_payload.encode("utf-8")
    with web_csv.open(encoding="utf-8", newline="") as stream:
        assert list(csv.reader(stream, strict=True)) == [["名称", "引用"], ["温度", "1"]]
    old = out / "web-existing.csv"
    old.write_bytes(b"keep-web")
    expect_raises(FileExistsError, lambda: view_settings.export("csv", "new", str(old)))
    assert old.read_bytes() == b"keep-web"
    web_svg = out / "web-export.svg"
    svg_payload = '<?xml version="1.0" encoding="UTF-8"?><svg xmlns="http://www.w3.org/2000/svg"><text>温度 &amp; 🚀</text></svg>'
    view_settings.export("svg", svg_payload, str(web_svg))
    assert web_svg.read_bytes() == svg_payload.encode("utf-8")
    _, web_root = read_strict_xml(web_svg)
    assert web_root[0].text == "温度 & 🚀"
    png = b"\x89PNG\r\n\x1a\n" + b"test-payload"
    web_png = out / "web-export.png"
    view_settings.export("png", base64.b64encode(png).decode("ascii"), str(web_png))
    assert web_png.read_bytes() == png
    old_png = out / "web-existing.png"
    old_png.write_bytes(b"keep-png")
    expect_raises(FileExistsError, lambda: view_settings.export("png", base64.b64encode(png).decode("ascii"), str(old_png)))
    assert old_png.read_bytes() == b"keep-png"
    invalid_png = out / "invalid.png"
    expect_raises(ValueError, lambda: view_settings.export("png", base64.b64encode(b"not-png").decode("ascii"), str(invalid_png)), "Invalid PNG")
    assert not invalid_png.exists()
    expect_raises(ValueError, lambda: view_settings.export("svg", "<svg/>", str(out / "wrong.txt")), "Expected .svg")
    assert not (out / "wrong.txt").exists()
    expect_raises(ValueError, lambda: view_settings.export("bogus", "data"))
    checks.append("parameter_json_and_web_export_paths")


def beta9_history_append_and_export_semantics():
    folder = out / "history"
    history = History(folder)
    history.append("traces.csv", 0.0, {"V": 1.0}, units={"V": "V"})
    first = (folder / "traces.csv").read_bytes()
    history.append("traces.csv", 0.5, {"V": None})
    history.append("traces.csv", 1.0, {"V": 2.5})
    raw = (folder / "traces.csv").read_bytes()
    assert raw.startswith(first), "History.append rewrote existing rows"
    selection = History(folder).load("traces.csv")
    assert [(row["channel"], row["time"], row["value"], row["unit"]) for row in selection.rows()] == [
        ("V", 0.0, 1.0, "V"), ("V", 0.5, None, "V"), ("V", 1.0, 2.5, "V")]
    expect_raises(ValueError, lambda: history.append("traces.csv", 0.5, {"V": 9.0}), "Non-increasing")
    expect_raises(ValueError, lambda: history.append("traces.csv", 2.0, {"V": 3.0}, units={"V": "K"}), "Changed unit")
    assert (folder / "traces.csv").read_bytes() == raw
    exported = out / "history-export.csv"
    selection.export(exported)
    with exported.open(encoding="utf-8", newline="") as stream:
        assert list(csv.reader(stream, strict=True)) == [
            ["channel", "time", "value", "unit"], ["V", "0.0", "1.0", "V"],
            ["V", "0.5", "", "V"], ["V", "1.0", "2.5", "V"]]
    before = exported.read_bytes()
    expect_raises(FileExistsError, lambda: selection.export(exported))
    assert exported.read_bytes() == before
    checks.append("beta9_history_append_and_export_semantics")


svg_export_encoding_content_and_failures()
csv_exports_actual_content_and_integrity()
terminal_text_and_raw_recording_exports()
parameter_json_and_web_export_paths()
beta9_history_append_and_export_semantics()
report.update(ok=True, checks=checks)
(out / "beta10_export.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf8")
print("Beta 10 SVG encoding, CSV/JSON/text/image export content, failure integrity and strict re-read passed.")
