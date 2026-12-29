# Changelog

## v0.6-test (2026-12-30) — Local draft
- Added **`BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_3840X2160_120FPS`** (`4K120` native via stock `IMX555` `modeIndex:6` `4032×2268@120`; verified 10-bit `BT.2020` `HEVC Main 10`, `82.66 Mbps`, `8.489 ms` median / `107.11 fps` steady avg) and `FRONT_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X824_120FPS`.
- Tested and removed `1920X1080_240FPS`, `1920X1440` (back/front), and `3840X2880` (back/front) after `KeyCommandIdMap` crash (`value = 13`) and confirming SamsungCamera `17.0.00.43` lacks a `3:4` video ratio toggle.
- Relaxed `post-fs-data.sh` `f120` guard from `== 3` to `>= 3`, added `PATH=/data/adb/ksu/bin:$PATH`, and made `files/libvdis_interface.so` optional so the repository stays pure source + scripts (no `.so` binaries bundled).
- Added `docs/FEATURE_MATRIX.md` with full `samsung-sm8250-aosp-mainline` hardware/codec audit, `scripts/build_module.py`, `rom/patch_chi_tele_dyn.py`, `src/hlock_v10.c`, and `26` curated UI screenshots.

## v0.5-test (2026-12-30)
- Extracted `extra_features.xml` from `Le5/d` in `SamsungCamera 17.0.00.43` (`120` verified boolean + high-speed flags: Focus Peaking, `LOG`, Video Zoom Rocker, Camera Assistant unlocks, Auto Framing, Motion Photo, Night, Hyperlapse, Single Take, Portrait software flags).
- Switched `post-fs-data.sh` to `awk`-based deduplicated XML merging.
- Caught and removed 3 Portrait zoom flags (`SUPPORT_PORTRAIT_SEAMLESS_ZOOM`, `SUPPORT_PORTRAIT_CROP_ZOOM_X2`, `SUPPORT_BOKEH_LENS_TYPE_CHANGE`) that triggered a `PortraitZoomPhotoMaker` → `SecDualBokehNode` (`v2`) `NullPointerException`.

## v0.4-test (2026-12-28)
- Order-independent `com.qti.chi.override.so` 3× Telephoto hex-patch in `service.sh` (works from both stock `0x26fb10` and `multiFrameEv` `0x26fb84` bases): `availableMinDigitalZoomList=3.0`, `"Special supported size"` for `ChiCameraType == 4`, and `ANDROID_JPEG_MAX_SIZE=36440436`.
- Added native `1080p120` flags and `SUPPORT_BACK_TELE_PRO`.
- Paired with `hlock_v10` wrapper (`super_only=1`) and default-OFF foreground CPU boost watcher.
