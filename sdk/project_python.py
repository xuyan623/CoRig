"""Execute trusted engineering scripts with the exact interpreter and SDK of the CLI."""
import runpy
import sys
from pathlib import Path


def run(args):
    """Match script/module argv and imports without enabling inline shell evaluation."""
    module = args[0] == "-m"
    if module and len(args) < 2:
        raise ValueError("Expected module name")
    script = Path(args[0]).resolve()
    if not module and (script.suffix != ".py" or not script.is_file()):
        raise ValueError("Expected a Python file or -m module")
    sys.dont_write_bytecode = True
    from catalog import shared_python
    from corig import resources
    base=Path.cwd() if module else script.parent
    sys.path[1:1]=[str(base),str(Path.cwd())]
    if (base/"resources").is_dir():
        resources.__path__.insert(0,str(base/"resources"))
    for name,path in shared_python(base).items():
        folder=str(path.parents[name.count("/")])
        if folder not in sys.path:
            sys.path.insert(1,folder)
    sys.argv = args[1:] if module else args
    if module:
        runpy.run_module(args[1], run_name="__main__", alter_sys=True)
    else:
        runpy.run_path(str(script), run_name="__main__")
