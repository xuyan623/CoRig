"""Disable and re-enable an isolated plugin, then stop its own Host with the page open."""
from pathlib import Path
import sys
from dsh_sidebar import main


if __name__ == "__main__":
    main(Path(sys.argv[1]), host_exit=True)
