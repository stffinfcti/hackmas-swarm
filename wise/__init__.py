"""Three Wise Machines: three small computers that share one memory and answer from proof."""
import json
import os
import pathlib
import threading

HOME = pathlib.Path(__file__).resolve().parent.parent
LINES = threading.BoundedSemaphore(7)  # a sprite may have 16 calls to the gateway open, and one of them runs two programs
SETTINGS = json.loads(pathlib.Path(os.environ.get("WISE_SETTINGS", HOME / "settings.json")).read_text())
