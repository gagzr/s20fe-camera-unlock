#!/usr/bin/env python3
"""Deterministic builder for s20fe-camera-unlock KernelSU/Magisk module zip.

Enforces LF line endings, POSIX permissions, and a strict ban on proprietary
binaries (.apk/.so/.dex/.jar/.bin/.mp4/.keystore/.idsig).
"""

import hashlib
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOD_DIR = os.path.join(ROOT, "module")
README = os.path.join(ROOT, "README.md")
DIST_DIR = os.path.join(ROOT, "dist")

BANNED_EXT = (".apk", ".apkm", ".xapk", ".so", ".dex", ".jar", ".bin", ".mp4", ".keystore", ".jks", ".idsig")
TEXT_EXT = (".sh", ".prop", ".xml", ".conf", ".md")

RAITO103_SKIP_KEYS = (
    "BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X1080_120FPS",
    "BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X1080_240FPS",
    "BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_3840X2160_120FPS",
    "SUPPORT_BACK_DUAL_PORTRAIT",
    "SUPPORT_BACK_TELE_PRO",
    "SUPPORT_BACK_WIDE_NORMAL_DUAL_PORTRAIT_VIDEO",
    "SUPPORT_LIVE_FOCUS_LENS_TYPE_CHANGE",
)


def read_version() -> str:
    prop = os.path.join(MOD_DIR, "module.prop")
    with open(prop, "r", encoding="utf-8") as f:
        for line in f:
            m = re.match(r"^version=(.+)$", line.strip())
            if m:
                return m.group(1)
    raise RuntimeError("version= not found in module/module.prop")


def normalize_lf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def transform_raito103(arc: str, raw: bytes, ver: str) -> bytes:
    if arc == "module.prop":
        text = raw.decode("utf-8")
        text = re.sub(r"^name=.*$", "name=S20 FE Camera Extras (Raito 1.0.3+)", text, flags=re.M)
        text = re.sub(r"^version=.*$", f"version={ver}-raito103", text, flags=re.M)
        text = re.sub(
            r"^description=.*$",
            "description=Companion extras for Raito ROM 1.0.3+ (r8q): Portrait Video 3x effects fix (CHI v7 / T5, VIDEO_BOKEH=17 on Cam 52; skips once merged into ROM), Portrait Photo 3x R8Param 3264x2448 fix (preview + capture), plus the 121 camera-feature.xml flags not already baked into the ROM (120 active without libvdis_interface.so), including upscaled 8K24 (Video & Pro Video), Focus Peaking, LOG, Video Zoom Rocker, Pro WB Tint/AE Priority, Auto Framing, Motion Photo extras, Camera Assistant unlocks, Dual Recording in Video, Watermark, and optional Horizon Lock + LOG/VDIS P010 bypass (src/hlock_v10.c).",
            text,
            flags=re.M,
        )
        return text.encode("utf-8")
    if arc == "service.sh":
        text = raw.decode("utf-8")
        if "ENABLE_CHI_PATCH=1" not in text:
            raise RuntimeError("Expected ENABLE_CHI_PATCH=1 in module/service.sh")
        return text.replace("ENABLE_CHI_PATCH=1", "ENABLE_CHI_PATCH=t5_only", 1).encode("utf-8")
    if arc == "files/extra_features.xml":
        lines = []
        for line in raw.decode("utf-8").splitlines(True):
            if any(f'name="{k}"' in line for k in RAITO103_SKIP_KEYS):
                continue
            lines.append(line)
        return "".join(lines).encode("utf-8")
    return raw


def build_zip(ver: str, variant: str) -> tuple[str, str, int]:
    suffix = f"-{variant}" if variant == "raito103" else ""
    zip_name = f"s20fe_camera-{ver}{suffix}-module.zip"
    out_zip = os.path.join(DIST_DIR, zip_name)
    fixed_dt = (2026, 12, 30, 0, 0, 0)

    entries = []
    for dp, _, fns in os.walk(MOD_DIR):
        for fn in sorted(fns):
            if fn.lower().endswith(BANNED_EXT):
                raise RuntimeError(f"Refusing to bundle banned binary: {fn}")
            if fn.endswith(".bak"):
                continue
            full = os.path.join(dp, fn)
            arc = os.path.relpath(full, MOD_DIR).replace("\\", "/")
            entries.append((arc, full))
    entries.sort(key=lambda x: x[0])

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for arc, full in entries:
            with open(full, "rb") as f:
                raw = f.read()
            if arc.endswith(TEXT_EXT) or arc.endswith("updater-script") or arc.endswith("update-binary"):
                raw = normalize_lf(raw)
            if variant == "raito103":
                raw = transform_raito103(arc, raw, ver)
            zi = zipfile.ZipInfo(arc, date_time=fixed_dt)
            zi.compress_type = zipfile.ZIP_DEFLATED
            is_exec = arc.endswith(".sh") or arc.endswith("update-binary")
            zi.external_attr = (0o755 if is_exec else 0o644) << 16
            z.writestr(zi, raw)

        with open(README, "rb") as f:
            rdata = normalize_lf(f.read())
        zi = zipfile.ZipInfo("README.md", date_time=fixed_dt)
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = 0o644 << 16
        z.writestr(zi, rdata)

    with open(out_zip, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    sz = os.path.getsize(out_zip)
    print(f"Built {out_zip}: {sz:,} bytes ({sz/1024:.2f} KB)")
    print(f"SHA256: {digest}")
    return zip_name, digest, sz


def main() -> int:
    args = sys.argv[1:]
    variant = "full"
    ver = None
    i = 0
    while i < len(args):
        if args[i] == "--variant" and i + 1 < len(args):
            variant = args[i + 1]
            i += 2
        elif not args[i].startswith("-"):
            ver = args[i]
            i += 1
        else:
            raise RuntimeError(f"Unknown arg: {args[i]}")
    if ver is None:
        ver = read_version()
    os.makedirs(DIST_DIR, exist_ok=True)

    targets = ["full", "raito103"] if variant == "both" else [variant]
    sums = []
    for t in targets:
        if t not in ("full", "raito103"):
            raise RuntimeError(f"Invalid variant: {t}")
        name, digest, _ = build_zip(ver, t)
        sums.append(f"{digest}  {name}\n")

    sums_path = os.path.join(DIST_DIR, "SHA256SUMS.txt")
    with open(sums_path, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(sums)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
