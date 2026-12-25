#!/usr/bin/env python3
"""Rebuild the Windows desktop zip (lightweight Edge app-mode launcher).

The package layout:
    创建快捷方式.vbs
    使用说明.txt
    yijianzhiling/yijianzhiling.exe
    yijianzhiling/resources/app/index.html

The launcher (windows-launcher/launcher.cs) opens the bundled HTML in the
system Microsoft Edge (app mode, isolated profile).  No Electron runtime is
shipped, so the zip is only a few hundred KB.

Usage (from any directory):
    python rebuild_win.py [--zip PATH] [--html PATH] [--vbs PATH] [--launcher PATH]
"""
import argparse
import os
import shutil
import sys
import zipfile
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ZIP = HERE / "一键指令-Windows轻量版.zip"
DEFAULT_HTML = HERE / "mc-cmd-v2.html"
DEFAULT_VBS = HERE / "创建快捷方式.vbs"
DEFAULT_LAUNCHER = HERE / "windows-launcher" / "yijianzhiling.exe"
BACKUP_DIR = HERE / "_backup"
LEGACY_BACKUP = BACKUP_DIR / "一键指令-Windows桌面版.electron-old.zip"

USAGE_TEXT = """一键指令 · Windows 桌面版
========================

使用方法
1. 将整个压缩包解压到一个普通文件夹（例如桌面或 D 盘）。
2. 直接双击 yijianzhiling\\yijianzhiling.exe；也可以先运行
   “创建快捷方式.vbs”，在桌面生成“一键指令”快捷方式。
3. 启动器会调用系统自带的 Microsoft Edge 应用窗口打开界面。
   Windows 10 / 11 默认已安装 Edge，无需另外安装浏览器或运行时。

说明
- 不要单独移动 yijianzhiling.exe，它需要同目录下的 resources\\app\\index.html。
- 这是一个完全离线的本地页面，不上传任何数据；收藏与历史记录保存在
  本机 Edge 的应用配置目录（localStorage）。
- 如果解压后运行异常，请确认系统已安装 Microsoft Edge，并尝试重新解压整个文件夹。
"""


def build(zip_path: Path, html_src: Path, vbs_src: Path, launcher_src: Path) -> int:
    missing = [str(p) for p in (html_src, vbs_src, launcher_src) if not p.is_file()]
    if missing:
        for m in missing:
            print(f"[error] file not found: {m}", file=sys.stderr)
        return 1

    # Keep a one-time copy of the old Electron-based package for rollback.
    if zip_path.is_file() and not LEGACY_BACKUP.exists():
        BACKUP_DIR.mkdir(exist_ok=True)
        shutil.copy2(zip_path, LEGACY_BACKUP)
        print(f"Backup (legacy zip): {LEGACY_BACKUP}")

    tmp = HERE / (".cb_win_" + uuid.uuid4().hex[:8])
    tmp.mkdir()
    try:
        app_dir = tmp / "yijianzhiling"
        app_res = app_dir / "resources" / "app"
        app_res.mkdir(parents=True)

        shutil.copy2(launcher_src, app_dir / "yijianzhiling.exe")
        print(f"Added: yijianzhiling/yijianzhiling.exe ({launcher_src.stat().st_size} bytes)")
        shutil.copy2(html_src, app_res / "index.html")
        print(f"Added: yijianzhiling/resources/app/index.html ({html_src.stat().st_size} bytes)")
        shutil.copy2(vbs_src, tmp / "创建快捷方式.vbs")
        print("Added: 创建快捷方式.vbs")
        (tmp / "使用说明.txt").write_text(USAGE_TEXT, encoding="utf-8-sig")
        print("Added: 使用说明.txt")

        new_zip = tmp.parent / (tmp.name + ".zip")
        try:
            with zipfile.ZipFile(new_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zout:
                for root, _dirs, files in os.walk(tmp):
                    for f in sorted(files):
                        fp = Path(root) / f
                        zout.write(fp, Path(os.path.relpath(fp, tmp)).as_posix())
            os.replace(new_zip, zip_path)
        finally:
            if new_zip.exists():
                new_zip.unlink()

        print(f"Windows zip updated: {zip_path} ({zip_path.stat().st_size} bytes)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--zip", type=Path, default=DEFAULT_ZIP)
    parser.add_argument("--html", type=Path, default=DEFAULT_HTML)
    parser.add_argument("--vbs", type=Path, default=DEFAULT_VBS)
    parser.add_argument("--launcher", type=Path, default=DEFAULT_LAUNCHER)
    args = parser.parse_args()
    return build(args.zip, args.html, args.vbs, args.launcher)


if __name__ == "__main__":
    raise SystemExit(main())
