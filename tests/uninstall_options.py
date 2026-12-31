"""Uninstall choices on real temporary, unregistered installations, with independent user profiles."""
from itertools import product
import json
import os
from pathlib import Path
import sys

import setup
from evidence import workspace

work=workspace()
kit=Path(sys.argv[1]).resolve(strict=True)
assert kit.is_relative_to(work.parent) and (kit/"corig.exe").is_file()


def case(folder,skills,settings,ownership="owned"):
    """Keep user edits, a prior skill and foreign data for every option combination."""
    folder.mkdir()
    local=folder/"local"
    local.mkdir()
    setup.env={k:v for k,v in os.environ.items() if not k.upper().startswith(("CORIG_","PYTHON"))}
    setup.env.update(LOCALAPPDATA=str(local),USERPROFILE=str(folder),CORIG_SCOPE=folder.name)
    dest=folder/"受管 安装"
    data=folder/"persistent"
    tree=folder/".agents/skills"
    cli=setup.run
    # Test the same cleanup options for owned, modified and pre-existing trees.
    owned=tree/"corig/SKILL.md"
    if ownership=="prior":
        cli(kit/"corig.exe","skill","install")
        assert owned.is_file()
    cli(kit/"corig.exe","install","--path",dest,"--data",data,"--skill","--no-register")
    exe=dest/"corig.exe"
    retained=tree/"corig/references/routes/review.md"
    if ownership=="modified": retained.write_text("mine","utf8")
    assert owned.is_file() and retained.is_file()
    removable=skills and ownership=="owned"
    cli(exe,"language","set","en-US")
    cli(exe,"theme","set","light")
    language=data/"config/language.toml"
    appearance=data/"config/appearance.toml"
    appearance.write_text('theme = "dark"\n',"utf8")
    other=data/"config/other.toml"
    other.write_bytes(b"untouched")
    project=folder/"test-project"
    cli(exe,"new",project)
    assert cli(exe,"ui","review",project,"--changed")["ok"]
    reviews=data/"cache/reviews"
    cache,=reviews.glob("*.json")
    extra=reviews/("f"*64+".json")
    extra.write_bytes(b"foreign")
    flags=[]
    if skills: flags.append("--remove-skills")
    if settings: flags.append("--remove-settings")
    plan=cli(exe,"uninstall","--check",*flags)
    assert plan["ready"] and not plan["removed"]
    assert set(plan["cleanup"]["skills"])==({"corig"} if removable else set()),plan
    assert set(plan["cleanup"]["settings"])==({str(language),str(cache)} if settings else set()),plan
    assert all(p.exists() for p in (exe,cache,owned,retained,language,other))
    result=cli(exe,"uninstall",*flags)
    assert result["removed"] and result["cleanup"]==plan["cleanup"]
    assert owned.exists()!=removable and language.exists()!=settings and cache.exists()!=settings
    assert owned.parent.exists()!=removable
    if ownership=="modified": assert retained.read_text("utf8")=="mine"
    if ownership=="prior": assert owned.read_bytes()==(kit/"skills/corig/SKILL.md").read_bytes()
    assert other.read_bytes()==b"untouched" and extra.read_bytes()==b"foreign"
    assert appearance.read_text("utf8")=='theme = "dark"\n' and (project/"main.py").is_file()
    setup.wait_cleanup(folder)
    return result


cases={}
for skills,settings in product((False,True),repeat=2):
    name=f"skills-{int(skills)}-settings-{int(settings)}"
    cases[name]=case(work/name,skills,settings)
    print(name,"passed",flush=True)
for owner in ("prior","modified"):
    cases[owner]=case(work/owner,True,True,owner)
(work/"choices.json").write_text(json.dumps(cases,ensure_ascii=False,indent=2),"utf8")
