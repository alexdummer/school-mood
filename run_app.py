"""
Lokaler Starter für das paketierte Windows-Bundle (SchoolMood.exe).

Startet Streamlit lokal auf 127.0.0.1 mit deaktivierter Nutzungsstatistik
(100 % offline, keine Datenübertragung ins Internet).
"""

from __future__ import annotations

import os
from pathlib import Path
import sys


def main() -> None:
    if getattr(sys, "frozen", False):
        base_dir = Path(sys.executable).resolve().parent
    else:
        base_dir = Path(__file__).resolve().parent
    os.chdir(base_dir)

    app_script = base_dir / "app.py"
    sys.argv = [
        "streamlit",
        "run",
        str(app_script),
        "--server.address=127.0.0.1",
        "--server.port=8501",
        "--server.headless=false",
        "--global.developmentMode=false",
        "--browser.gatherUsageStats=false",
    ]

    from streamlit.web import cli as stcli

    sys.exit(stcli.main())


if __name__ == "__main__":
    main()
