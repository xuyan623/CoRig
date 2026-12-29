"""Open a stopped, edited project through its real DSH session reference."""
from pathlib import Path
import sys
from dsh_sidebar import main


if __name__ == "__main__":
    main(Path(sys.argv[1]), reopen=True)
