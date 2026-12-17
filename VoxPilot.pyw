"""Start VoxPilot (double-click, or run.bat). On the Steam Deck: steamdeck/voxpilot.sh (Desktop Mode) or
steamdeck/voxpilot-game.sh from Elite's launch options (Game Mode, no window: --headless)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

if __name__ == "__main__":
    if "--headless" in sys.argv:
        from voxpilot.headless import main as headless
        sys.exit(headless())
    from voxpilot.gui import main
    main()
