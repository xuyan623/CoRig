"""Check scoped CoRig tools in a disposable DSH host without an external model."""
from pathlib import Path
import sys
from dsh_sidebar import main


if __name__ == "__main__":
    main(Path(sys.argv[1]), agent=True, suite=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None)
