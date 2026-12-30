#!/usr/bin/env python3
"""Minimal zero-Gradle builder for S20FETeleFix (LSPosed / Vector module APK).

Requires JDK 11+ (javac, keytool) and Android SDK (build-tools + platforms/android-*).
Never bundles compile-only Xposed stubs into classes.dex or commits keystores.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOD_DIR = os.path.join(ROOT, "lsposed", "s20fe_tele_fix")
DIST_DIR = os.path.join(ROOT, "dist")
BUILD_DIR = os.path.join(ROOT, "build", "s20fe_tele_fix")
APK_NAME = "S20FETeleFix-v1.0.2.apk"


def find_sdk() -> str:
    for env in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        val = os.environ.get(env)
        if val and os.path.isdir(val):
            return val
    candidates = [
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk"),
        os.path.expanduser("~/Android/Sdk"),
        "/opt/android-sdk",
    ]
    for c in candidates:
        if c and os.path.isdir(c):
            return c
    raise RuntimeError("Android SDK not found; set ANDROID_HOME or ANDROID_SDK_ROOT")


def pick_latest(parent: str, prefix: str = "") -> str:
    items = sorted(d for d in os.listdir(parent) if d.startswith(prefix) and os.path.isdir(os.path.join(parent, d)))
    if not items:
        raise RuntimeError(f"No entries found under {parent}")
    return os.path.join(parent, items[-1])


def find_tool(name: str, extra_dir: str = "") -> str:
    exts = (".exe", ".bat", "") if os.name == "nt" else ("",)
    if extra_dir:
        for ext in exts:
            p = os.path.join(extra_dir, name + ext)
            if os.path.isfile(p):
                return p
    found = shutil.which(name)
    if found:
        return found
    raise RuntimeError(f"Tool not found: {name}")


def collect_files(base: str, suffix: str) -> list[str]:
    out = []
    for dp, _, fns in os.walk(base):
        for fn in sorted(fns):
            if fn.endswith(suffix):
                out.append(os.path.join(dp, fn))
    return out


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def main() -> int:
    sdk = find_sdk()
    bt = pick_latest(os.path.join(sdk, "build-tools"))
    plat = pick_latest(os.path.join(sdk, "platforms"), "android-")
    android_jar = os.path.join(plat, "android.jar")

    java_bin = os.path.join(os.environ.get("JAVA_HOME", ""), "bin") if os.environ.get("JAVA_HOME") else ""
    javac = find_tool("javac", java_bin)
    keytool = find_tool("keytool", java_bin)
    d8 = find_tool("d8", bt)
    aapt2 = find_tool("aapt2", bt)
    zipalign = find_tool("zipalign", bt)
    apksigner = find_tool("apksigner", bt)

    if os.path.isdir(BUILD_DIR):
        shutil.rmtree(BUILD_DIR)
    for sub in ("stubs", "classes", "dex", "res"):
        os.makedirs(os.path.join(BUILD_DIR, sub), exist_ok=True)
    os.makedirs(DIST_DIR, exist_ok=True)

    run([javac, "--release", "11", "-cp", android_jar, "-d", os.path.join(BUILD_DIR, "stubs"),
         *collect_files(os.path.join(MOD_DIR, "stubs"), ".java")])

    cp_sep = os.pathsep
    run([javac, "--release", "11", "-cp", f"{android_jar}{cp_sep}{os.path.join(BUILD_DIR, 'stubs')}",
         "-d", os.path.join(BUILD_DIR, "classes"),
         *collect_files(os.path.join(MOD_DIR, "src"), ".java")])

    run([d8, "--release", "--min-api", "33", "--lib", android_jar,
         "--classpath", os.path.join(BUILD_DIR, "stubs"),
         "--output", os.path.join(BUILD_DIR, "dex"),
         *collect_files(os.path.join(BUILD_DIR, "classes"), ".class")])

    compiled_res = os.path.join(BUILD_DIR, "res", "compiled.zip")
    unsigned_apk = os.path.join(BUILD_DIR, "unsigned.apk")
    aligned_apk = os.path.join(BUILD_DIR, "aligned.apk")

    run([aapt2, "compile", "--dir", os.path.join(MOD_DIR, "res"), "-o", compiled_res])
    run([aapt2, "link", "-o", unsigned_apk, "-I", android_jar,
         "--manifest", os.path.join(MOD_DIR, "AndroidManifest.xml"),
         "-A", os.path.join(MOD_DIR, "assets"),
         compiled_res, "--auto-add-overlay"])

    with zipfile.ZipFile(unsigned_apk, "a", compression=zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(BUILD_DIR, "dex", "classes.dex"), "classes.dex")

    run([zipalign, "-f", "-p", "4", unsigned_apk, aligned_apk])

    ks = os.path.join(BUILD_DIR, "debug.keystore")
    if not os.path.isfile(ks):
        run([keytool, "-genkeypair", "-keystore", ks, "-storepass", "android",
             "-alias", "s20fetelefix", "-keypass", "android", "-keyalg", "RSA",
             "-keysize", "2048", "-validity", "10000", "-dname", "CN=gagzr, O=local, C=XX"])

    out_apk = os.path.join(DIST_DIR, APK_NAME)
    run([apksigner, "sign", "--ks", ks, "--ks-pass", "pass:android",
         "--key-pass", "pass:android", "--ks-key-alias", "s20fetelefix",
         "--out", out_apk, aligned_apk])

    with open(out_apk, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    print(f"Built {out_apk}: {os.path.getsize(out_apk):,} bytes")
    print(f"SHA256: {digest.upper()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
