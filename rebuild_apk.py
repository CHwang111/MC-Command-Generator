#!/usr/bin/env python3
"""Rebuild and sign APK with v1+v2+v3 signing scheme using apksigner."""
import zipfile, struct, os, shutil, subprocess

SRC_APK = '/workspace/一键指令.apk'
HTML_PATH = '/workspace/mc-cmd-website/mc-cmd-v2.html'
UNSIGNED = '/workspace/mc-cmd-website/unsigned.apk'
ALIGNED = '/workspace/mc-cmd-website/aligned.apk'
SIGNED = '/workspace/mc-cmd-website/一键指令_final.apk'
TEMP = '/workspace/mc-cmd-website/apk_temp'
KEYSTORE = '/workspace/mc-cmd-website/sign.jks'
PASS = 'mc_cmd_123'
APKSIGNER = '/tmp/android-14/apksigner'
ZIPALIGN = '/tmp/android-14/zipalign'

if os.path.exists(TEMP): shutil.rmtree(TEMP)
os.makedirs(TEMP)

with zipfile.ZipFile(SRC_APK, 'r') as z:
    manifest_data = z.read('AndroidManifest.xml')

# Patch minSdkVersion: 24->21, targetSdkVersion: 34->33
patched = bytearray(manifest_data)
for i in range(8, len(patched)-4):
    val = struct.unpack('<I', patched[i:i+4])[0]
    if val == 24 and i > 0 and patched[i-1] == 0x10:
        patched[i:i+4] = struct.pack('<I', 21)
    elif val == 34 and i > 0 and patched[i-1] == 0x10:
        patched[i:i+4] = struct.pack('<I', 33)

# Extract all files (no META-INF)
orig_compress = {}
with zipfile.ZipFile(SRC_APK, 'r') as z:
    for info in z.infolist():
        orig_compress[info.filename] = info.compress_type
        if info.filename.startswith('META-INF'): continue
        if info.filename == 'AndroidManifest.xml':
            outpath = os.path.join(TEMP, info.filename)
            os.makedirs(os.path.dirname(outpath), exist_ok=True)
            with open(outpath, 'wb') as f:
                f.write(bytes(patched))
        else:
            z.extract(info.filename, TEMP)

# Replace HTML
for root, dirs, files in os.walk(TEMP):
    for f in files:
        if f.endswith('.html') or f == 'index.html':
            dest = os.path.join(root, f)
            shutil.copy2(HTML_PATH, dest)
            print(f"Replaced: {dest}")

# Build unsigned APK
if os.path.exists(UNSIGNED): os.remove(UNSIGNED)
with zipfile.ZipFile(UNSIGNED, 'w', zipfile.ZIP_DEFLATED) as zout:
    for root, dirs, files in sorted(os.walk(TEMP)):
        dirs.sort()
        for f in sorted(files):
            fp = os.path.join(root, f)
            arcname = os.path.relpath(fp, TEMP)
            ctype = orig_compress.get(arcname, zipfile.ZIP_DEFLATED)
            zout.write(fp, arcname, compress_type=ctype)
shutil.rmtree(TEMP)

# Generate keystore if needed
if not os.path.exists(KEYSTORE):
    subprocess.run(['keytool', '-genkeypair', '-v', '-keystore', KEYSTORE, '-alias', 'mc_cmd',
        '-keyalg', 'RSA', '-keysize', '2048', '-validity', '36500',
        '-storepass', PASS, '-keypass', PASS,
        '-dname', 'CN=MC, O=MC, C=CN'], check=True, capture_output=True)

# zipalign (4-byte alignment for stored/uncompressed files)
if os.path.exists(ALIGNED): os.remove(ALIGNED)
align_result = subprocess.run([
    ZIPALIGN, '-f', '4', UNSIGNED, ALIGNED
], capture_output=True, text=True)
if align_result.returncode != 0:
    print(f"zipalign error: {align_result.stderr}")
    # Try alternative: compress all files to avoid alignment issues
    if os.path.exists(ALIGNED): os.remove(ALIGNED)
    with zipfile.ZipFile(UNSIGNED, 'r') as zin:
        with zipfile.ZipFile(ALIGNED, 'w', zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                zout.writestr(item.filename, data, compress_type=zipfile.ZIP_DEFLATED)
    print("Fallback: all files compressed")
else:
    print("zipalign OK")
os.remove(UNSIGNED)

# Sign with apksigner (v1+v2+v3)
if os.path.exists(SIGNED): os.remove(SIGNED)
result = subprocess.run([
    APKSIGNER, 'sign',
    '--ks', KEYSTORE,
    '--ks-pass', 'pass:' + PASS,
    '--key-pass', 'pass:' + PASS,
    '--ks-key-alias', 'mc_cmd',
    '--out', SIGNED,
    ALIGNED
], capture_output=True, text=True)

if result.returncode == 0:
    shutil.copy2(SIGNED, SRC_APK)
    os.remove(SIGNED)
    os.remove(ALIGNED)
    print("APK updated, aligned, and signed (v1+v2+v3): " + SRC_APK)
else:
    print(f"Signing error: {result.stderr}")
