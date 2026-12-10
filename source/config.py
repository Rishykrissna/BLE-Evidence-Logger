"""Application defaults for the BLE evidence logger."""

from pathlib import Path
import sys

PROJECT_DIR = Path(__file__).resolve().parent
# In a frozen build, store evidence beside the executable rather than inside
# PyInstaller's temporary extraction directory.
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else PROJECT_DIR
DEFAULT_PORT = "COM7"
DEFAULT_BAUD_RATE = 115200
SERIAL_TIMEOUT_SECONDS = 1
DEFAULT_EVIDENCE_DIR = APP_DIR / "evidence"
