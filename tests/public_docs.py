"""Break copies of public inputs to exercise the real release checks without touching the checkout."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import public_docs as docs
import workspace


def rejected(check, reason):
    try:
        check()
    except ValueError as error:
        if reason not in str(error):
            raise
    else:
        raise AssertionError("Missing rejection for "+reason)


workspace.check_public_sources()
# Both landing pages must link back to each other and use the shipped demo.
for source, other in (("README.md", "README.en.md"), ("README.en.md", "README.md")):
    page = (workspace.ROOT/source).read_text("utf8")
    assert f"]({other})" in page and "](docs/images/signal-dark.png)" in page
    assert "](examples/signal_desk/main.py)" in page
    compile(page.split("```python", 1)[1].split("```", 1)[0], source, "exec")
assert docs.private("AGENTS.md") and docs.private("docs/local/plan.md")
assert docs.private("docs/development/current.md")
assert not docs.private("skills/corig-app/SKILL.md")
with workspace.scratch("docs-test-") as work:
    # Use the real release inputs and change only a disposable copy of each file.
    readme = docs.README.read_text("utf8")
    report = docs.REPORT.read_text("utf8")
    docs.README = work/"README.md"
    docs.REPORT = work/"results.md"
    docs.README.write_text(readme.replace(docs.BASE, "https://invalid.example",1),"utf8")
    docs.REPORT.write_text(report,"utf8")
    rejected(docs.check_public,"README out of date")
    docs.main("docs")
    assert docs.README.read_text("utf8")==readme
    docs.REPORT.write_text(report.replace("· CoRig `","· CoRig `old-",1),"utf8")
    assert "当前版本待测" in docs.render()
    docs.VERSION = "0.0.0-test"
    rejected(docs.render,"RELEASE.md")
    original = workspace.ROOT
    workspace.ROOT = work
    docs.VERSION = (original/"VERSION").read_text().strip()
    docs.main("docs")
    # Local files must not satisfy public links, even when they exist on disk.
    (work/"AGENTS.md").write_text("private")
    docs.README.write_text("[local](AGENTS.md)\n"+docs.render(),"utf8")
    rejected(workspace.check_public_sources,"non-public link")
    docs.README.write_text("![image](missing.png)\n"+docs.render(),"utf8")
    rejected(workspace.check_public_sources,"broken link")
print("Release metadata, stale metrics, private references and missing images checked")
