#!/usr/bin/env python3
"""Rebuild Windows zip: replace HTML, set window size, add VBS shortcut creator."""
import zipfile, os, shutil

WIN_ZIP = '/workspace/一键指令-Windows桌面版.zip'
HTML_SRC = '/workspace/mc-cmd-website/mc-cmd-v2.html'
TEMP_DIR = '/workspace/mc-cmd-website/win_temp'
VBS_SRC = '/workspace/mc-cmd-website/创建快捷方式.vbs'

if os.path.exists(TEMP_DIR): shutil.rmtree(TEMP_DIR)
os.makedirs(TEMP_DIR)

with zipfile.ZipFile(WIN_ZIP, 'r') as z:
    z.extractall(TEMP_DIR)

# Replace HTML
for root, dirs, files in os.walk(TEMP_DIR):
    for f in files:
        if f.endswith('.html'):
            dest = os.path.join(root, f)
            shutil.copy2(HTML_SRC, dest)
            print(f"Replaced: {dest}")

# Modify main.js: set window size to 1000x700
for root, dirs, files in os.walk(TEMP_DIR):
    for f in files:
        if f == 'main.js':
            fp = os.path.join(root, f)
            with open(fp, 'r', encoding='utf-8') as fh:
                content = fh.read()
            content = content.replace('width: 430,', 'width: 1000,')
            content = content.replace('height: 780,', 'height: 700,')
            content = content.replace('minWidth: 360,', 'minWidth: 800,')
            content = content.replace('minHeight: 600,', 'minHeight: 500,')
            with open(fp, 'w', encoding='utf-8') as fh:
                fh.write(content)
            print(f"Modified: {fp}")

# Remove old shortcut files
for old in ['一键指令.lnk', '一键指令.bat', '一键指令.vbs', '创建快捷方式.vbs']:
    p = os.path.join(TEMP_DIR, old)
    if os.path.exists(p): os.remove(p)

# Copy VBS
if os.path.exists(VBS_SRC):
    shutil.copy2(VBS_SRC, os.path.join(TEMP_DIR, '创建快捷方式.vbs'))
    print("Added: 创建快捷方式.vbs")

# Rebuild zip
NEW_ZIP = '/workspace/mc-cmd-website/win_new.zip'
if os.path.exists(NEW_ZIP): os.remove(NEW_ZIP)
with zipfile.ZipFile(NEW_ZIP, 'w', zipfile.ZIP_DEFLATED) as zout:
    for root, dirs, files in os.walk(TEMP_DIR):
        for f in files:
            fp = os.path.join(root, f)
            zout.write(fp, os.path.relpath(fp, TEMP_DIR))
shutil.move(NEW_ZIP, WIN_ZIP)
shutil.rmtree(TEMP_DIR)
print("Windows zip updated: " + WIN_ZIP)
