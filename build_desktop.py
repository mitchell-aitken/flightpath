"""Build a desktop folder that can be zipped and sent to someone else.

The Mapbox token is not included. Each person pastes their own token the
first time they open the program, and it is saved beside the program.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILD_ROOT = Path(tempfile.mkdtemp(prefix="flightpath-desktop-"))
DIST = BUILD_ROOT / "dist"
WORK = BUILD_ROOT / "work"
FINAL = HERE / "desktop-dist"
APP_NAME = "Flight Path"
README = """Flight Path

1. Unzip this folder onto your desktop.
2. Open the Flight Path folder.
3. Double-click "Flight Path.exe".
4. Leave the black window open while you use the app. Closing it quits the app.
5. Your browser opens the app. The first time, paste your own Mapbox access token.
   That token stays on your computer in mapbox_token.txt. Do not send that file to anyone.

The program needs an internet connection so the map and driving routes can load.
"""


def build():
    subprocess.check_call([
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--name", APP_NAME,
        "--distpath", str(DIST),
        "--workpath", str(WORK),
        "--specpath", str(WORK),
        "--add-data", f"{HERE / 'index.html'}{os.pathsep}.",
        "--hidden-import", "shortest_dist",
        "--collect-submodules", "numpy",
        "--collect-submodules", "lxml",
        str(HERE / "app.py"),
    ])
    folder = DIST / APP_NAME
    (folder / "HOW-TO-OPEN.txt").write_text(README, encoding="utf-8")
    zip_path = DIST / "Flight-Path.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in folder.rglob("*"):
            if path.name.lower() in {".env", "mapbox_token.txt"}:
                continue
            archive.write(path, Path(APP_NAME) / path.relative_to(folder))
    FINAL.mkdir(exist_ok=True)
    final_zip = FINAL / "Flight-Path.zip"
    shutil.copy2(zip_path, final_zip)
    print(f"Folder: {folder}")
    print(f"Zip: {final_zip}")
    print(f"Zip size: {final_zip.stat().st_size}")


if __name__ == "__main__":
    build()
