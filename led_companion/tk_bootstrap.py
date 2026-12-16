from __future__ import annotations

import os
import sys
from pathlib import Path


def configure_tk() -> None:
    if not getattr(sys, "frozen", False):
        return

    root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    root_text = str(root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)

    tcl_library = root / "_tcl_data"
    tk_library = root / "_tk_data"

    if tcl_library.exists():
        os.environ.setdefault("TCL_LIBRARY", str(tcl_library))
    if tk_library.exists():
        os.environ.setdefault("TK_LIBRARY", str(tk_library))
