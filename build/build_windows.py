"""Build the Windows x64 standalone GUI executable."""

import os
import subprocess
import sys
from pathlib import Path


def main():
    if sys.platform != "win32":
        raise SystemExit("Use Windows Python to build GameOVER.exe.")
    root = Path(__file__).resolve().parents[1]
    assets = root / "assets"
    icon = assets / "GameOver.ico"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--windowed",
            "--noupx",
            "--name",
            "GameOVER",
            "--icon",
            str(icon),
            "--paths",
            str(root),
            "--distpath",
            str(root / "dist"),
            "--workpath",
            str(root / "build" / "pyinstaller-work"),
            "--specpath",
            str(root / "build"),
            "--add-data",
            f"{assets / 'GameOver.mp3'}{os.pathsep}assets",
            "--add-data",
            f"{icon}{os.pathsep}assets",
            str(root / "main.py"),
        ],
        check=True,
        cwd=root,
    )


if __name__ == "__main__":
    main()
