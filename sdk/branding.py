"""Set the offline Windows application's version and icon resources before publishing."""
import ctypes as ct
from pathlib import Path
import struct
import sys

BASE = Path(__file__).resolve().parents[1]


def icon_bytes(source: Path) -> bytes:
    """Keep original ICO frames. Generate several sizes for SVG artwork."""
    data = source.read_bytes()
    if source.suffix.lower()==".ico" and data.startswith(b"\0\0\1\0"):
        return data
    if source.suffix.lower()==".svg":
        deps = BASE/"branding" if (BASE/"branding").is_dir() else BASE/"build/deps/branding"
        sys.path.insert(0,str(deps))
        try:
            from resvg_py import svg_to_bytes
            images = [svg_to_bytes(svg_string=data.decode("utf-8-sig"), width=n, height=n,
                                   skip_system_fonts=True) for n in (16,24,32,48,64,128,256)]
        finally:
            sys.path.pop(0)
    else:
        images = [data]
    offset = 6+16*len(images)
    entries = bytearray(struct.pack("<HHH",0,1,len(images)))
    for image in images:
        if not image.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Choose an SVG, ICO or square PNG icon")
        w,h = struct.unpack_from(">II",image,16)
        if not 1<=w==h<=256:
            raise ValueError("Use square icons up to 256 px")
        entries.extend(struct.pack("<BBBBHHII",w%256,h%256,0,0,1,32,len(image),offset))
        offset += len(image)
    return bytes(entries)+b"".join(images)


def version_data(app: dict, filename: str) -> bytes:
    """Pack a standard aligned VS_VERSIONINFO tree for Explorer."""
    def block(key, value=b"", children=(), text=True):
        def align(data):
            return data + b"\0" * (-len(data)%4)
        out = align(struct.pack("<HHH",0,len(value)//(2 if text else 1),int(text))+
                    (key+"\0").encode("utf-16le"))+value
        for child in children:
            out=align(out)+child
        return struct.pack("<H",len(out))+out[2:]

    version = app.get("version","1.0.0")
    parts = list(map(int,version.partition("-")[0].split(".")))
    if any(n>65535 for n in parts):
        raise ValueError("Version fields exceed 65535")
    a,b,c,d = (parts+[0])[:4]
    pair=(a<<16|b,c<<16|d)
    fixed=struct.pack("<13I",0xFEEF04BD,0x10000,*pair,*pair,63,0,0x40004,1,0,0,0)
    name=app.get("name","CoRig")
    labels=dict(ProductName=name,FileDescription=app.get("description",name),OriginalFilename=filename,
                ProductVersion=version,FileVersion=version,InternalName=name)
    table=block("040904B0",children=[block(k,(v+"\0").encode("utf-16le")) for k,v in labels.items()])
    var=block("Translation",struct.pack("<HH",0x409,1200),text=False)
    return block("VS_VERSION_INFO",fixed,[block("StringFileInfo",children=[table]),
                 block("VarFileInfo",children=[var])],False)


def stamp(target: Path, app: dict, folder: Path, *, host: Path | None = None) -> None:
    """Only modify the new copy in the publisher's private staging directory."""
    data = [(16,1,version_data(app,target.name))]
    if host is not None:
        # RT_RCDATA / 1 belongs only to the local development stub, never to a portable product.
        data.append((10, 1, (str(host)+"\0").encode("utf-16le")))
    ico = icon_bytes(folder/app["icon"] if app.get("icon") else BASE/"web/brand/application.svg")
    if ico:
        count=struct.unpack_from("<H",ico,4)[0]
        if not 1<=count<=256:
            raise ValueError("Invalid icon count")
        group=bytearray(ico[:6])
        for i in range(count):
            pos=6+i*16
            size,offset=struct.unpack_from("<II",ico,pos+8)
            if not size or offset+size>len(ico):
                raise ValueError("Invalid icon frame")
            data.append((3,i+1,ico[offset:offset+size]))
            group.extend(ico[pos:pos+12]+struct.pack("<H",i+1))
        data.append((14,1,bytes(group)))
    api=ct.WinDLL("kernel32",use_last_error=True)
    api.BeginUpdateResourceW.restype=ct.c_void_p
    handle=ct.c_void_p(api.BeginUpdateResourceW(str(target),False))
    if not handle:
        raise ct.WinError(ct.get_last_error())
    discard=True
    try:
        for kind,key,value in data:
            if not api.UpdateResourceW(handle,kind,key,0x409,value,len(value)):
                raise ct.WinError(ct.get_last_error())
        discard=False
    finally:
        if not api.EndUpdateResourceW(handle,discard):
            raise ct.WinError(ct.get_last_error())
