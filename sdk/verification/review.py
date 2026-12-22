"""Traverse visible pages and collect rendered geometry."""
import json

from .result import render_result

SIZES = ("960x540","1010x623","1280x720","1440x900","1920x1080")

def configured_scope(o,entry):
    """Respect saved verification settings. Explicit viewport requests always win."""
    import catalog
    saved=catalog.project_settings(entry.parent).get("creation",{})
    o.policy=saved.get("verification","essential")
    o.appearances=[]
    if o.size or o.sizes or o.responsive or o.full:
        return
    if o.policy not in ("essential","standard","delivery","full"):
        raise ValueError("Unknown creation.verification")
    o.responsive=o.policy!="essential"
    if o.policy=="full":
        themes=("dark","light") if saved.get("theme_switch") else (None,)
        languages=list(dict.fromkeys([saved.get("language"),*saved.get("locales",[])]))
        o.appearances=[(t,l if l in ("zh-CN","en-US") else None) for t in themes for l in languages]


def responsive_sizes(o):
    """Check declared bounds and both sides of known breakpoints, then shrink back."""
    # Revisit the narrow viewport after expansion to detect state loss.
    widths=("2560x1440","1024x768","960x540") if o.full else ("960x540","1280x720","1920x1080","2560x1440","1024x768","960x540")
    if getattr(o,"minimum",None):
        widths=(o.minimum,*widths)
    minimum=getattr(o,"minimum","320x240")
    w,h=map(int,minimum.split("x"))
    sides=[f"{n}x{max(h,540)}" for b in getattr(o,"breakpoints",()) for n in (b-1,b+1) if w<=n<=4096]
    usable=[s for s in widths if int(s.split("x")[0])>=w and int(s.split("x")[1])>=h]
    widths=list(dict.fromkeys([*usable[:1],*sides,*usable[1:]]))
    widths.append(getattr(o,"minimum","960x540"))
    return widths


def viewports(o):
    """An explicit matrix overrides project defaults. Narrow revisits remain intentional."""
    profiles=[(o.size,None,None)]
    if getattr(o,"sizes",None):
        profiles=[(size.strip(),None,None) for size in o.sizes.split(",")]
    if o.quick: profiles=[(o.size or "1010x623",None,None)]
    if o.matrix or o.full:
        profiles=[(s,t,l) for s in SIZES for t in ("dark","light") for l in ("zh-CN","en-US")]
    if getattr(o,"responsive",False):
        widths=responsive_sizes(o)
        for size in widths:
            if profiles[-1][0]!=size:profiles.append((size,None,None))
    # One complete layout pass, then only the configured alternate appearances.
    for theme,language in getattr(o,"appearances",()):
        candidate=(o.size,theme,language)
        if candidate not in profiles:profiles.append(candidate)
    return profiles


def save_gallery(o,results,problems):
    """Create local thumbnails and crops from measured rectangles."""
    # Local crops use browser coordinates, leaving original PNGs untouched.
    crops=[]
    for row in problems:
        width,height=row["size"]
        for issue in row["issues"][:5]:
            at=issue.get("at")
            if not isinstance(at,list) or len(at)!=4: continue
            x,y,_w,_h=at
            if not all(isinstance(v,(int,float)) for v in at): continue
            x=max(0,min(width-280,x-24))
            y=max(0,min(height-136,y-24))
            crops.append(f'<a href="{row["file"]}"><div style="overflow:hidden;width:280px;height:136px;border:2px solid #e59160">'
                f'<img src="{row["file"]}" style="width:{width}px;transform:translate(-{x}px,-{y}px)"></div>{row["file"]}</a>')
    # A local, script-free contact sheet. Only generated file names go into HTML.
    tiles = [f'<a href="{r["file"]}"><img loading="lazy" width="360" src="{r["file"]}"><br>'
             f'{r["file"]} · {r["size"]} · {r["theme"]} · {r["language"]} · {len(r["issues"])} issues</a>'
             for r in results]
    (o.output/"index.html").write_text('<meta charset="utf-8"><title>CoRig UI</title>'
        '<style>body{background:#13161b;font:14px system-ui}a{display:inline-block;color:#eee;margin:12px}</style>'
        + "".join(crops+tiles),"utf8")
    (o.output/"report.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),"utf8")


def review(o,app,request):
    """Review a private hidden instance. Walk reachable pages without clicking business actions."""
    if o.output:
        o.output.mkdir(parents=True,exist_ok=False)
    results=[]
    profiles=viewports(o)
    for size,theme,language in profiles:
        if theme:
            request(app,op="theme",theme=theme)
        if language:
            request(app,op="language",language=language)
        def walk(route):
            report=request(app,op="observe",output=bool(o.output),size=size if not route else None)
            record=dict(requested_size=size,revision=report['revision'],size=report["size"],theme=theme,language=language,locale=report.get("locale"),
                        pixel_ratio=report.get("pixel_ratio"),tabs=list(route),tab_labels=[t["label"] for t in report["tabs"] if t["active"]],layout_version=report.get("layoutVersion"),issues=report["issues"],advice=report.get("advice",[]))
            record["warnings"]=report.get("warnings",[])
            record["unverified"]=report.get("unverified",[])
            record["unverified_reasons"]=report.get("unverified_reasons",[])
            if o.output:
                path=o.output/f"{len(results):03d}.png"
                pic=report
                if pic["shows"] or pic["activations"]:
                    raise ValueError("Unexpected visible window")
                path.write_bytes(pic["png"])
                record["file"]=path.name
            results.append(record)
            if not (o.all_pages or (o.action=="review" and not o.quick)):
                return
            for tab in report["tabs"]:
                group=tab["id"].split(".")[0]
                if tab["active"] or any(r.split(".")[0]==group for r in route):
                    continue
                current=next(t["id"] for t in report["tabs"] if t["active"] and t["id"].split(".")[0]==group)
                request(app,op="ui",action="select",target=tab["id"])
                try:
                    walk([*route,tab["id"]])
                finally:
                    request(app,op="ui",action="select",target=current)
        walk([])
    problems=[r for r in results if r["issues"]]
    if o.output:
        save_gallery(o,results,problems)
    return render_result(results,problems,o.output)
