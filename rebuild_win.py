#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rebuild the Windows standalone Electron zip from the latest app HTML.

Keeps the existing Electron runtime, main.js, preload.js and resources in
`一键指令-Windows桌面版.zip`, replaces resources/app/index.html with the
current mc-cmd-v2.html and ensures 创建快捷方式.vbs is present.

The Electron runtime itself is NOT embedded in this script; it lives in the
zip (backup: _backup/一键指令-Windows桌面版.electron-old.zip).
"""
import shutil
import sys
import uuid
import zipfile
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ZIP = HERE / "一键指令-Windows桌面版.zip"
HTML = HERE / "mc-cmd-v2.html"
INNER_HTML = "yijianzhiling/resources/app/index.html"
INNER_MAIN = "yijianzhiling/resources/app/main.js"
VBS_NAME = "创建快捷方式.vbs"


def ensure_main_js(text: str) -> str:
    """Make Electron start reliably on sandboxed/RDP/VM Windows."""
    if "appendSwitch('no-sandbox')" in text:
        return text
    import re

    patched = re.sub(
        r"(const path = require\('path'\);\r?\n)",
        r"\1\napp.commandLine.appendSwitch('no-sandbox');\napp.disableHardwareAcceleration();\n",
        text,
        count=1,
    )
    return patched


def rebuild(zip_path: Path, html_path: Path = HTML) -> None:
    if not zip_path.exists():
        raise SystemExit(f"base Electron zip not found: {zip_path}")
    if not html_path.exists():
        raise SystemExit(f"source html not found: {html_path}")
    html = html_path.read_bytes()
    tmp = HERE / (".cb_win_" + uuid.uuid4().hex[:8])
    tmp.mkdir()
    new_zip = HERE / (tmp.name + ".zip")
    try:
        with zipfile.ZipFile(zip_path, "r") as zin, zipfile.ZipFile(
            new_zip, "w", compression=zipfile.ZIP_DEFLATED
        ) as zout:
            names = zin.namelist()
            if INNER_HTML not in names:
                raise SystemExit(f"missing entry in zip: {INNER_HTML}")
            for info in zin.infolist():
                if info.filename == INNER_HTML:
                    new_info = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                    new_info.compress_type = zipfile.ZIP_DEFLATED
                    new_info.external_attr = info.external_attr
                    zout.writestr(new_info, html)
                    print("Replaced:", INNER_HTML)
                elif info.filename == INNER_MAIN:
                    old_main = zin.read(info.filename).decode("utf-8")
                    new_main = ensure_main_js(old_main)
                    new_info = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                    new_info.compress_type = zipfile.ZIP_DEFLATED
                    new_info.external_attr = info.external_attr
                    zout.writestr(new_info, new_main.encode("utf-8"))
                    print("Patched:" if new_main != old_main else "Unchanged:", INNER_MAIN)
                else:
                    zout.writestr(info, zin.read(info.filename))
            if VBS_NAME not in names:
                vbs = HERE / VBS_NAME
                zout.write(vbs, VBS_NAME)
                print("Added:", VBS_NAME)
        os.replace(new_zip, zip_path)
        print(f"Electron zip updated: {zip_path}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if new_zip.exists():
            try:
                new_zip.unlink()
            except OSError:
                pass


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, default=DEFAULT_ZIP)
    parser.add_argument("--html", type=Path, default=HTML)
    args = parser.parse_args()
    rebuild(args.zip, args.html)


if __name__ == "__main__":
    main()
