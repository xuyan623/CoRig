"""Open the same project independently in two real DSH conversations."""
from pathlib import Path
import sys
from dsh_sidebar import main


if __name__ == "__main__":
    main(Path(sys.argv[1]), sessions=True)
