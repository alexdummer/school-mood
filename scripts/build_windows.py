#!/usr/bin/env python3
"""
Build-Skript für das Windows-Testbundle (.exe + kompilierte .pyd-Module via Nuitka).

Ausführung auf einem Windows-Rechner (mit installierten Paketen aus requirements.txt + nuitka):
    python scripts/build_windows.py

Ergebnis:
    dist/SchoolMood/SchoolMood.exe (inkl. kompilierter src/*.pyd-Module, ohne Quellcode von src/)
"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT / "dist"
BUILD_TMP = ROOT / "build_nuitka"
SRC_MODULES = [
    "src/license.py",
    "src/auth.py",
    "src/db.py",
    "src/dashboard.py",
    "src/classes.py",
    "src/kiosk.py",
]


def _run(cmd: list[str]) -> None:
    print(">>>", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)


def main() -> int:
    if sys.platform != "win32":
        print(
            "Hinweis: Dieses Build-Skript ist für Windows gedacht, um native .exe- und .pyd-Dateien "
            "zu erzeugen. Führe es auf einem Windows-System aus.",
            file=sys.stderr,
        )

    if BUILD_TMP.exists():
        shutil.rmtree(BUILD_TMP)
    BUILD_TMP.mkdir(parents=True, exist_ok=True)

    # 1. Alle src/*.py-Module mit Nuitka zu nativen Binärmodulen (.pyd) kompilieren
    compiled_src_dir = BUILD_TMP / "src"
    compiled_src_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "src" / "__init__.py", compiled_src_dir / "__init__.py")

    for mod in SRC_MODULES:
        _run(
            [
                sys.executable,
                "-m",
                "nuitka",
                "--module",
                f"--output-dir={compiled_src_dir}",
                "--remove-output",
                str(ROOT / mod),
            ]
        )

    # 2. run_app.py als eigenständiges Windows-Bundle (SchoolMood.exe) bauen
    _run(
        [
            sys.executable,
            "-m",
            "nuitka",
            "--standalone",
            "--output-filename=SchoolMood.exe",
            f"--output-dir={DIST_DIR}",
            "--include-package=streamlit",
            "--include-package=plotly",
            "--include-package=pandas",
            "--include-package=streamlit_autorefresh",
            "--include-package-data=streamlit",
            "--include-package-data=plotly",
            "--include-package-data=streamlit_autorefresh",
            "--remove-output",
            str(ROOT / "run_app.py"),
        ]
    )

    bundle_dir = DIST_DIR / "run_app.dist"
    final_dir = DIST_DIR / "SchoolMood"
    if final_dir.exists():
        shutil.rmtree(final_dir)
    bundle_dir.rename(final_dir)

    # 3. app.py und kompilierte src/*.pyd in das fertige Bundle kopieren
    shutil.copy2(ROOT / "app.py", final_dir / "app.py")
    target_src = final_dir / "src"
    if target_src.exists():
        shutil.rmtree(target_src)
    shutil.copytree(compiled_src_dir, target_src)

    # 4. Leeres .streamlit/config.toml ohne Telemetrie anlegen
    st_cfg_dir = final_dir / ".streamlit"
    st_cfg_dir.mkdir(exist_ok=True)
    (st_cfg_dir / "config.toml").write_text(
        '[browser]\ngatherUsageStats = false\n\n[server]\naddress = "127.0.0.1"\n',
        encoding="utf-8",
    )

    print(f"\nFertig! Das Windows-Testbundle liegt unter: {final_dir}")
    print("WICHTIG: scripts/generate_license.py ist NICHT enthalten und bleibt nur bei dir.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
