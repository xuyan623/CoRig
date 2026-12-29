"""Live session delivery checks in a throwaway authenticated DSH profile."""
from pathlib import Path
import sys
from dsh_sidebar import main


if __name__ == "__main__":
    main(Path(sys.argv[1]), delivery=True)
