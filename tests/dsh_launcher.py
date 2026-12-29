"""Use the isolated DSH global panel without a conversation or a desktop launcher window."""
from pathlib import Path
import sys
from dsh_sidebar import main


if __name__ == "__main__":
    main(Path(sys.argv[1]), launcher=True)
