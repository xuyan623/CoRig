"""First launch from the actual DSH UI. See dsh_setup for trust and registration isolation."""
from pathlib import Path
import sys
from dsh_setup import run


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
