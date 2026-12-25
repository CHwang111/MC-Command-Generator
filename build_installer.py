#!/usr/bin/env python3
"""Build the one-click Windows installer (self-extracting EXE) for 一键指令.

The installer embeds 一键指令-Windows桌面版.zip and the app icon. Running it
extracts everything to %LOCALAPPDATA%\\MC-Command-Generator and creates a
Desktop shortcut named 一键指令.lnk.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
SRC_DIR = HERE
SOURCE = SRC_DIR / "installer.cs"
MANIFEST = SRC_DIR / "installer.manifest"
PAYLOAD = HERE / "一键指令-Windows桌面版.zip"
OUTPUT = HERE / "一键指令-安装程序.exe"
ICON_CANDIDATES = [
    HERE / "assets" / "app-icon.ico",
    HERE / "windows-launcher" / "app-icon.ico",
    HERE.parent / "yijianzhiling" / "resources" / "app" / "assets" / "app-icon.ico",
]
CSC_CANDIDATES = [
    r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
    r"C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe",
]


def main():
    if not SOURCE.exists():
        print("missing " + str(SOURCE)); return 1
    if not MANIFEST.exists():
        print("missing " + str(MANIFEST)); return 1
    if not PAYLOAD.exists():
        print("missing " + str(PAYLOAD)); return 1
    icon = next((p for p in ICON_CANDIDATES if p.exists()), None)
    if icon is None:
        print("missing app icon"); return 1
    csc = next((p for p in CSC_CANDIDATES if pathlib.Path(p).exists()), None)
    if csc is None:
        print("csc.exe not found (.NET Framework 4.x required)"); return 1
    cmd = [
        csc,
        "/nologo",
        "/target:winexe",
        "/platform:anycpu",
        "/optimize+",
        "/codepage:65001",
        "/win32icon:" + str(icon),
        "/win32manifest:" + str(MANIFEST),
        "/out:" + str(OUTPUT),
        "/reference:System.dll",
        "/reference:System.Windows.Forms.dll",
        "/reference:System.Drawing.dll",
        "/reference:System.IO.Compression.dll",
        "/reference:System.IO.Compression.FileSystem.dll",
        "/resource:" + str(PAYLOAD) + ",payload.zip",
        "/resource:" + str(icon) + ",app.ico",
        str(SOURCE),
    ]
    print("compiling installer...")
    result = subprocess.run(cmd)
    if result.returncode != 0:
        print("build failed:", result.returncode); return result.returncode
    print("built:", OUTPUT, OUTPUT.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
