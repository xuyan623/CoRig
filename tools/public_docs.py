"""Publish only reviewed screenshots and public measurements from the Windows kit."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from workspace import ROOT, DIST, scratch, catalog, installer

KIT = DIST / "CoRig"
VERSION = (ROOT / "VERSION").read_text().strip()
README = ROOT / "README.md"
REPORT = ROOT / "docs/EVALUATION.md"
IMAGES = ROOT / "docs/images"
BASE = "https://github.com/xuyan623/CoRig/releases"
PRIVATE = ("AGENTS.md", "docs/development/CURRENT.md", "docs/REQUIREMENTS.md")


def cli(work, *args, kit=KIT):
    """Use a private data directory even if a developer has a global resource override."""
    env = dict(os.environ, CORIG_DATA=str(work/"data"), USERPROFILE=str(work/"user"),
               LOCALAPPDATA=str(work/"local"))
    p = subprocess.run([kit/"corig.exe", *args], cwd=work, env=env, capture_output=True, timeout=120)
    if p.returncode:
        raise RuntimeError(p.stderr.decode("utf8", "replace"))
    return json.loads(p.stdout)


@contextmanager
def hidden(work, entry, kit=KIT):
    """Never attach to a user's instance."""
    info = cli(work, "run", entry, "--hidden", "--full", kit=kit)
    try:
        yield info
    finally:
        cli(work, "stop", "--app", info["app"], kit=kit)


def example(work, images=None, kit=KIT):
    """Execute the exact introductory example and verify both ends of the binding."""
    source, = re.findall(r"```python\n(.*?)```", README.read_text("utf8"), re.S)
    if not cli(work,"search","waveform",kit=kit) or not cli(work,"ui","describe","workspace",kit=kit):
        raise ValueError("README discovery example failed")
    entry = work/"main.py"
    entry.write_text(source,"utf8")
    if not cli(work,"check",entry,kit=kit)["ok"]:
        raise ValueError("README example failed static checks")
    report = cli(work,"ui","review",entry,"--quick","--output",work/"review",kit=kit)
    if not report["ok"]:
        raise ValueError(report)
    with hidden(work, entry, kit) as info:
        app = info["app"]
        cli(work,"ui","set","speed","1800","--app",app,kit=kit)
        values = cli(work,"status","rate.value","--app",app,kit=kit)
        if values["rate.value"] != "30.00":
            raise ValueError(values)
        if images:
            cli(work,"ui","tree","--size","660x240","--app",app)
            cli(work,"capture","--output",images/"controls.png","--app",app)


def gallery():
    """Capture the shipped replay plus offline regression fixtures. No desktop or device access."""
    from PIL import Image
    with scratch("gallery-") as work:
        images = work/"images"
        images.mkdir()
        example(work, images)
        desk = KIT/"examples/signal_desk"
        with hidden(work, desk) as info:
            app = info["app"]
            cli(work,"language","set","zh-CN","--app",app)
            cli(work,"call","tape.load","path="+str(desk/"resources/csv_replay/trace.csv"),"--app",app)
            cli(work,"call","tape.seek","cursor=1024","--app",app)
            if cli(work,"status","wave.last","--app",app)["wave.last"] != 1024:
                raise ValueError("Replay missing")
            for mode in ("dark","light"):
                cli(work,"theme","set",mode,"--app",app)
                cli(work,"ui","tree","--app",app,"--size","1220x710")
                cli(work,"capture","--app",app,"--output",images/f"signal-{mode}.png")
        fixtures = {"responsive":{"640x480":"compact","1440x900":"motor"},
                    "monitoring":{"monitor0":"monitor"}}
        for suite, files in fixtures.items():
            subprocess.run([sys.executable,"-B",ROOT/f"tests/{suite}.py",KIT,"--gallery"],
                           cwd=ROOT,check=True,env=dict(os.environ,CORIG_DATA=str(work/suite)))
            for source, name in files.items():
                shutil.copyfile(ROOT/f"build/verification/{suite}/latest/{source}.png",images/f"{name}.png")
        IMAGES.mkdir(exist_ok=True)
        for path in images.glob("*.png"):
            with Image.open(path) as img:
                img.verify()
            shutil.copyfile(path, IMAGES/path.name)
        print("Review docs/images before committing. Check paths, identifiers and legibility.")


def private(path):
    """Use repository-relative names, including files present only on a developer machine."""
    path = path.casefold()
    return (path in {name.casefold() for name in PRIVATE} or ".agent" in Path(path).parts or
            path.startswith(("docs/local/", "docs/archive/", ".dsh-meow/")))


def replace_block(text, name, body):
    start, end = f"<!-- {name} -->", f"<!-- /{name} -->"
    if text.count(start)!=1 or text.count(end)!=1 or text.index(start)>text.index(end):
        raise ValueError("Expected one generated section "+name)
    return text[:text.index(start)+len(start)]+"\n"+body.strip()+"\n"+text[text.index(end):]


def render():
    """Derive public facts from manifests, release notes and the dated measurement block."""
    text = README.read_text("utf8")
    notes = (ROOT/"docs/RELEASE.md").read_text("utf8")
    title = "CoRig "+VERSION.replace("-beta."," Beta ")
    if notes.splitlines()[0]!="# "+title or notes.count("## 主要变化")!=1:
        raise ValueError("Check docs/RELEASE.md against VERSION")
    changes = notes.split("## 主要变化")[1].split("## ")[0].strip()
    if not changes:
        raise ValueError("Missing release notes")
    tag = "v"+VERSION
    links = [f"**[{title}]({BASE}/tag/{tag})**"]
    for label,name in (("Windows x64 安装包",installer.SETUP),("便携 ZIP",installer.PORTABLE),
                       ("扩展资源",installer.EXTRAS),("SHA-256",installer.CHECKSUMS)):
        links.append(f"[{label}]({BASE}/download/{tag}/{name})")
    if "本地候选版" in notes:
        links = [f"**{title} 本地候选版**", f"[已发布版本]({BASE})"]
    text = replace_block(text,"downloads"," · ".join(links))
    text = replace_block(text,"changes",changes+"\n\n[历史版本]("+BASE+")")
    # Only shipped manifests count. User-installed resources never enter public totals.
    def manifests(folder):
        return [catalog.metadata(p.parent) for p in sorted((ROOT/folder).glob("*/resource.toml"))]
    core, extra = manifests("resources"), manifests("extensions")
    categories = {g["id"] for item in core for g in item["categories"]}
    summary = (f"工具包内置 **{len(core)} 个资源包**，覆盖 {len(categories)} 个分类。"
               f"另提供 {len(extra)} 个可选扩展资源包。这里按清单计数，一个资源包可以包含多个控件或仪表。")
    text = replace_block(text,"inventory",summary)
    data = REPORT.read_text("utf8").split("<!-- measurements -->")[1].split("<!-- /measurements -->")[0]
    measured = re.search(r"测量日期 (\d{4}-\d{2}-\d{2}) · CoRig `([^`]+)`",data)
    if not measured:
        raise ValueError("Missing measurement date or version")
    date, version = measured.groups()
    if version!=VERSION:
        result = f"当前版本待测。最近一次报告来自 `{version}`（{date}）。"
    else:
        fps = re.search(r"\*\*([\d.]+ FPS)\*\*",data)[1]
        def latency(key):
            return re.search(rf"\| {key} \| \d+ \| ([\d.]+ ms)",data)[1]
        result = (f"**{version}** · {date} · Windows x64 单机离线测试，中位数\n\n"
                  "| 16 通道绘图 | 复用配置启动 | CLI 读取单项 | 后台截图 |\n|---:|---:|---:|---:|\n"
                  f"| {fps} | {latency('复用配置启动')} | {latency('读取单项')} | {latency('内部截图')} |")
    return replace_block(text,"results",result)


def check_public():
    """Run before staging or uploading a release. Ignore local-only notes even if present."""
    if README.read_text("utf8") != render():
        raise ValueError("README out of date. Run dev.ps1 docs")
    if (ROOT/".git").exists():
        names = subprocess.check_output(["git","ls-files","-z"],cwd=ROOT).decode().split("\0")
        leaked = [f for f in names if private(f)]
        if leaked:
            raise ValueError(f"Local files tracked by Git: {leaked}")
    from PIL import Image
    for path in IMAGES.glob("*.png"):
        with Image.open(path) as img:
            img.verify()


def main(task):
    if task=="docs":
        text = render()
        if text!=README.read_text("utf8"):
            README.write_text(text,"utf8")
        return
    if (KIT/"VERSION").read_text().strip() != VERSION:
        raise ValueError("Build this version before measuring or capturing it")
    if task=="gallery":
        gallery()
    elif task=="benchmark":
        from benchmark import measure
        with scratch("benchmark-") as work:
            metrics = measure(work,ROOT,KIT,cli,hidden,VERSION)
        REPORT.write_text(replace_block(REPORT.read_text("utf8"),"measurements",metrics),"utf8")
        print(metrics)
        main("docs")
    else:
        raise ValueError(task)


if __name__=="__main__":
    main(sys.argv[1])
