#!/usr/bin/env python3
"""Rebuild and re-sign 一键指令.apk with the current mc-cmd-v2.html.

The APK embeds the web app in assets/www/index.html. This script patches the
manifest, swaps in the current HTML, rebuilds the zip, aligns it and signs it
with apksigner (v1+v2+v3).

Requirements (resolved automatically):
  * apksigner + zipalign from the Android SDK build-tools:
      - pass --build-tools DIR, or
      - set ANDROID_HOME / ANDROID_SDK_ROOT, or
      - have them on PATH
  * keytool (JDK) only when the keystore does not exist yet

Signing password is never stored in this file: pass --store-pass, set
MC_CMD_SIGN_PASS, or answer the interactive prompt.

Usage:
    python rebuild_apk.py [--apk PATH] [--html PATH] [--keystore PATH]
                          [--alias NAME] [--build-tools DIR]
"""
import argparse
import getpass
import os
import shutil
import struct
import subprocess
import sys
import zipfile
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_APK = HERE / "一键指令.apk"
DEFAULT_HTML = HERE / "mc-cmd-v2.html"
DEFAULT_KEYSTORE = HERE / "sign.jks"
DEFAULT_ALIAS = "mc_cmd"


def run_tool(tool: Path, args):
    """Run an SDK tool; .bat/.cmd wrappers need cmd.exe on Windows."""
    cmd = [str(tool)] + [str(a) for a in args]
    if os.name == "nt" and tool.suffix.lower() in (".bat", ".cmd"):
        cmd = [os.environ.get("COMSPEC", "cmd.exe"), "/c"] + cmd
    return subprocess.run(cmd, capture_output=True, text=True)


def version_key(name: str):
    parts = []
    for chunk in name.split("."):
        parts.append(int(chunk) if chunk.isdigit() else -1)
    return parts


def find_in_dir(directory: Path, names):
    for n in names:
        p = directory / n
        if p.is_file():
            return p
    return None


def find_build_tools(explicit: str | None):
    apk_names = ("apksigner", "apksigner.bat", "apksigner.cmd", "apksigner.exe")
    zip_names = ("zipalign", "zipalign.bat", "zipalign.cmd", "zipalign.exe")

    def from_build_tools_dir(d: Path):
        apk = find_in_dir(d, apk_names)
        zip_ = find_in_dir(d, zip_names)
        return (apk, zip_) if apk and zip_ else None

    if explicit:
        d = Path(explicit).expanduser()
        found = from_build_tools_dir(d)
        if not found:
            # allow passing the SDK root instead of the build-tools/<ver> dir
            bt = d / "build-tools"
            if bt.is_dir():
                for sub in sorted((p for p in bt.iterdir() if p.is_dir()),
                                  key=lambda p: version_key(p.name), reverse=True):
                    found = from_build_tools_dir(sub)
                    if found:
                        break
        if found:
            return found
        print(f"[error] apksigner/zipalign not found in --build-tools {d}", file=sys.stderr)
        return None

    for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        sdk = os.environ.get(var)
        if sdk:
            bt = Path(sdk) / "build-tools"
            if bt.is_dir():
                for sub in sorted((p for p in bt.iterdir() if p.is_dir()),
                                  key=lambda p: version_key(p.name), reverse=True):
                    found = from_build_tools_dir(sub)
                    if found:
                        return found

    for n in apk_names:
        apk = shutil.which(n)
        if apk:
            for m in zip_names:
                zip_ = shutil.which(m)
                if zip_:
                    return Path(apk), Path(zip_)
    return None


def resolve_tool(name: str, env_home: str, subdir: str):
    exe = ".exe" if os.name == "nt" else ""
    home = os.environ.get(env_home)
    if home:
        p = Path(home) / "bin" / (name + exe)
        if p.is_file():
            return p
    w = shutil.which(name)
    return Path(w) if w else None


def read_password(cli_value):
    if cli_value is not None:
        return cli_value
    env = os.environ.get("MC_CMD_SIGN_PASS")
    if env:
        return env
    if sys.stdin.isatty():
        return getpass.getpass("Keystore password: ")
    print("[error] no signing password: pass --store-pass or set MC_CMD_SIGN_PASS", file=sys.stderr)
    sys.exit(1)


def build(apk: Path, html: Path, keystore: Path, alias: str, build_tools: str | None, store_pass: str | None) -> int:
    if not apk.is_file():
        print(f"[error] apk not found: {apk}", file=sys.stderr)
        return 1
    if not html.is_file():
        print(f"[error] html not found: {html}", file=sys.stderr)
        return 1

    tools = find_build_tools(build_tools)
    if not tools:
        print(
            "[error] Android SDK build-tools not found (need apksigner + zipalign).\n"
            "        Install them, then either set ANDROID_HOME/ANDROID_SDK_ROOT,\n"
            "        add build-tools to PATH, or pass --build-tools <dir>.",
            file=sys.stderr,
        )
        return 1
    apksigner, zipalign = tools
    print(f"apksigner: {apksigner}")
    print(f"zipalign : {zipalign}")

    with zipfile.ZipFile(apk, "r") as z:
        manifest_data = z.read("AndroidManifest.xml")

    # Patch minSdkVersion: 24->21, targetSdkVersion: 34->33
    patched = bytearray(manifest_data)
    for i in range(8, len(patched) - 4):
        val = struct.unpack("<I", patched[i:i + 4])[0]
        if val == 24 and i > 0 and patched[i - 1] == 0x10:
            patched[i:i + 4] = struct.pack("<I", 21)
        elif val == 34 and i > 0 and patched[i - 1] == 0x10:
            patched[i:i + 4] = struct.pack("<I", 33)

    tmp = HERE / (".cb_apk_" + uuid.uuid4().hex[:8])
    tmp.mkdir()
    try:
        temp = tmp / "apk_temp"
        temp.mkdir()
        orig_compress = {}
        with zipfile.ZipFile(apk, "r") as z:
            for info in z.infolist():
                orig_compress[info.filename] = info.compress_type
                if info.filename.startswith("META-INF"):
                    continue
                if info.filename == "AndroidManifest.xml":
                    outpath = temp / info.filename
                    outpath.parent.mkdir(parents=True, exist_ok=True)
                    outpath.write_bytes(bytes(patched))
                else:
                    z.extract(info.filename, temp)

        replaced = 0
        for root, _dirs, files in os.walk(temp):
            for f in files:
                if f.endswith(".html") or f == "index.html":
                    dest = Path(root) / f
                    shutil.copy2(html, dest)
                    replaced += 1
                    print(f"Replaced: {dest.relative_to(temp)}")
        if replaced == 0:
            print("[warn] no .html file found inside the apk", file=sys.stderr)

        unsigned = tmp / "unsigned.apk"
        with zipfile.ZipFile(unsigned, "w", zipfile.ZIP_DEFLATED) as zout:
            for root, dirs, files in sorted(os.walk(temp)):
                dirs.sort()
                for f in sorted(files):
                    fp = Path(root) / f
                    arcname = os.path.relpath(fp, temp)
                    ctype = orig_compress.get(arcname, zipfile.ZIP_DEFLATED)
                    zout.write(fp, arcname, compress_type=ctype)

        if not keystore.is_file():
            keytool = resolve_tool("keytool", "JAVA_HOME", "bin")
            if not keytool:
                print("[error] keystore missing and keytool not found (install a JDK or set JAVA_HOME)", file=sys.stderr)
                return 1
            password = read_password(store_pass)
            print(f"Generating keystore: {keystore}")
            gen = run_tool(keytool, [
                "-genkeypair", "-v", "-keystore", keystore, "-alias", alias,
                "-keyalg", "RSA", "-keysize", "2048", "-validity", "36500",
                "-storepass", password, "-keypass", password,
                "-dname", "CN=MC, O=MC, C=CN",
            ])
            if gen.returncode != 0:
                print(f"[error] keytool failed:\n{gen.stderr}", file=sys.stderr)
                return 1
        password = read_password(store_pass)

        aligned = tmp / "aligned.apk"
        align_result = run_tool(zipalign, ["-f", "4", unsigned, aligned])
        if align_result.returncode != 0:
            print(f"[warn] zipalign failed, compressing all entries instead:\n{align_result.stderr}", file=sys.stderr)
            with zipfile.ZipFile(unsigned, "r") as zin:
                with zipfile.ZipFile(aligned, "w", zipfile.ZIP_DEFLATED) as zout:
                    for item in zin.infolist():
                        zout.writestr(item.filename, zin.read(item.filename), compress_type=zipfile.ZIP_DEFLATED)
            print("Fallback: all files compressed")
        else:
            print("zipalign OK")

        signed = tmp / "signed.apk"
        result = run_tool(apksigner, [
            "sign",
            "--ks", keystore,
            "--ks-pass", "pass:" + password,
            "--key-pass", "pass:" + password,
            "--ks-key-alias", alias,
            "--out", signed,
            aligned,
        ])
        if result.returncode != 0:
            print(f"[error] apksigner failed (apk left untouched):\n{result.stderr}", file=sys.stderr)
            return 1

        os.replace(signed, apk)
        print(f"APK updated, aligned, and signed (v1+v2+v3): {apk}")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apk", type=Path, default=DEFAULT_APK)
    parser.add_argument("--html", type=Path, default=DEFAULT_HTML)
    parser.add_argument("--keystore", type=Path, default=DEFAULT_KEYSTORE)
    parser.add_argument("--alias", default=DEFAULT_ALIAS)
    parser.add_argument("--build-tools", default=None, help="Android SDK build-tools directory")
    parser.add_argument("--store-pass", default=None, help="keystore/key password (else env MC_CMD_SIGN_PASS, else prompt)")
    args = parser.parse_args()
    return build(args.apk, args.html, args.keystore, args.alias, args.build_tools, args.store_pass)


if __name__ == "__main__":
    raise SystemExit(main())
