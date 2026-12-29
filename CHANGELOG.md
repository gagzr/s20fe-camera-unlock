# Changelog

## v0.7-test (2026-12-30) — Draft pre-release
- Added **Portrait Photo `3×`** (`Cam 21` = `BACK_TELE_DUAL_PORTRAIT`): enabled `SUPPORT_LIVE_FOCUS_LENS_TYPE_CHANGE="true"` and `SUPPORT_BACK_DUAL_PORTRAIT="true"` in `module/files/extra_features.xml` (`125` `<local>` entries; `124` merged at runtime in pure-script builds when `libvdis_interface.so` is absent). Uses `DualBokehPhotoMaker` / `dual_bokeh.samsung.v1_1` rather than the crashing `PortraitZoomPhotoMaker` (`v2`) path.
- Upgraded `module/service.sh` to **`v4`** (supports both `stock 0x26fb10` and `mfev 0x26fb84` bases, idempotent, `sh -n` clean):
  - `T1` + `T2` now match both `ChiCameraType == 4` (`Cam 52`) and `ChiCameraType == 14` (`Cam 21`), lifting `Cam 21`'s JPEG cap from `2288×1080` to **`4032×3024`**, setting `availableMinDigitalZoomList[5..6] = 3.0f` (`zoomRatio = 3.0`), and keeping `ANDROID_JPEG_MAX_SIZE = 36440436`.
  - Added **`T3` epilogue hook** at `FindBestSensorMode()` (`0x1604F4`), strictly guarded on `modeIndex == 1`, `W == 3264`, `H == 1836`, `prev == 3264×2448`, redirecting `HI847` `modeIndex:1 → 0` (`3264×2448`) to fix the **Portrait Video `3×`** `CSLHwInternalSendRequestManagerEvent() frame error: type 3` → `SIGABRT` crash (`tombstone_18`).
- Updated [`src/hlock_v10.c`](src/hlock_v10.c) (source only; no `.so` bundled in repo/zip) with a **bounds-checked 4-BIG-core NEON `NV12 → P010` bypass** (`P010_BYPASS`) for `LOG + VDIS=1` (`FHD60` `2304×1296 → 1920×1080`, `rawS=1152/1920`; `UHD30` `4608×3072 → 3840×2160`, `rawS=2304/3840`). Lets stock `p_VDIS_3_0()` run first so frame-queue signaling stays intact, then overwrites `outY`/`outUV` via `vshll_n_u8` (`CPUs 4–7`). Verified `UHD30 LOG + VDIS=1` (`29.83 fps`, `95.65 Mbps`, `10.4–11.4 ms` copy, zero seam) and `FHD60 LOG + VDIS=1` (`60.01 fps`, `56.74 Mbps`, `3.0–6.0 ms` copy, zero seam); `SDR + VDIS=1` untouched (`29.84 fps` / `60.01 fps`).
- Added `docs/screenshots/portrait-3x.png` and `docs/screenshots/portrait-video-3x.png`.
- Documented `LOG` caveats (`UHD60 LOG` solid dark green, `120 fps` non-flat Log contrast, missing vendor LUT tags, and `LOG + VDIS=1` 8-bit `NV12` input tradeoff) plus updated `samsung-sm8250-aosp-mainline` / `vanadium/mainline` `7.4.0` comparison (`imx616_6528x3672_regs[]`).
- **Known limits:** `rom/patch_chi_tele_dyn.py` still reflects `v0.6-test` (`Cam 52` only); cold reboot of `v0.7-test` and bright-room bokeh/LOG visual checks still pending.

## v0.6-test (2026-12-30) — Pre-release
- Added **`BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X1080_240FPS`** (`supported-mode="slow_motion"`) and added `slow_motion` to `1920X1080_120FPS` and `3840X2160_120FPS`, unlocking Slow Motion's **Video size** menu (`UHD | FHD`, `240 | 120`, `1/8 speed slow motion`) while keeping `240` out of `pro_video` (where `Ld8/r;` omits `value = 13` from `BACK_CAMCORDER_PRO_RESOLUTION`). Verified `1920×1080` `HEVC Main`, `com.android.capture.fps=240.000000`, `OMX-VENC avg. fps 240.73–240.92`, `0` adjacent duplicate frames across `t=20s` (`83/83`), `t=60s` (`83/83`), and `t=100s` (`84/84`).
- Added **`BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_3840X2160_120FPS`** (`4K120` native via stock `IMX555` `modeIndex:6` `4032×2268@120`; verified `14.18 s` Slow Motion clip: `54.0 Mbps`, `1,563` frames, `114.73 fps` steady avg, `87/87` unique frames; Pro Video 10-bit `BT.2020` `LOG` clips: `66.8–82.66 Mbps`, `8.489 ms` median, `107.11–108.92 fps` steady avg, `87/87` unique frames) and `FRONT_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X824_120FPS`.
- Tested and removed `1920X1440` (back/front) and `3840X2880` (back/front) since SamsungCamera `17.0.00.43` lacks a `3:4` video ratio toggle.
- Relaxed `post-fs-data.sh` `f120` guard from `== 3` to `>= 3`, added `PATH=/data/adb/ksu/bin:$PATH`, and made `files/libvdis_interface.so` optional so the repository stays pure source + scripts (no `.so` binaries bundled).
- Added `docs/FEATURE_MATRIX.md` with full `samsung-sm8250-aosp-mainline` hardware/codec audit, `scripts/build_module.py`, `rom/patch_chi_tele_dyn.py`, `src/hlock_v10.c`, and `27` curated UI screenshots.

## v0.5-test (2026-12-30)
- Extracted `extra_features.xml` from `Le5/d` in `SamsungCamera 17.0.00.43` (`120` verified boolean + high-speed flags: Focus Peaking, `LOG`, Video Zoom Rocker, Camera Assistant unlocks, Auto Framing, Motion Photo, Night, Hyperlapse, Single Take, Portrait software flags).
- Switched `post-fs-data.sh` to `awk`-based deduplicated XML merging.
- Caught and removed 3 Portrait zoom flags (`SUPPORT_PORTRAIT_SEAMLESS_ZOOM`, `SUPPORT_PORTRAIT_CROP_ZOOM_X2`, `SUPPORT_BOKEH_LENS_TYPE_CHANGE`) that triggered a `PortraitZoomPhotoMaker` → `SecDualBokehNode` (`v2`) `NullPointerException`.

## v0.4-test (2026-12-28)
- Order-independent `com.qti.chi.override.so` 3× Telephoto hex-patch in `service.sh` (works from both stock `0x26fb10` and `multiFrameEv` `0x26fb84` bases): `availableMinDigitalZoomList=3.0`, `"Special supported size"` for `ChiCameraType == 4`, and `ANDROID_JPEG_MAX_SIZE=36440436`.
- Added native `1080p120` flags and `SUPPORT_BACK_TELE_PRO`.
- Paired with `hlock_v10` wrapper (`super_only=1`) and default-OFF foreground CPU boost watcher.
