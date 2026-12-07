"""Start VoxPilot (double-click, or run.bat)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from voxpilot.gui import main

if __name__ == "__main__":
    main()
