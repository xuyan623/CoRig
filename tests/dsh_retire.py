"""Exercise actual plugin removal and clean DSH profile exit, separate from process death."""
from pathlib import Path
import sys
from dsh_sidebar import main


if __name__ == "__main__":
    main(Path(sys.argv[1]), retire=True)
