"""Interrupt one real view connection, recover in place, then lose the browser."""
from pathlib import Path
import sys
from dsh_sidebar import main


if __name__ == "__main__":
    main(Path(sys.argv[1]), reconnect=True)
