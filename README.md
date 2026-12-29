# s20fe-camera-unlock

Unlocks hidden Stock Camera (`17.0.00.43`) and Camera Assistant (`5.0.00.7`) features on the **Galaxy S20 FE 5G (`r8q`, SM-G781B)** running One UI 9.x custom ROMs — **without modifying `SamsungCamera.apk`, `floating_feature.xml`, `/system`, or `/vendor` on disk**, and **without bundling any proprietary APK or vendor `.so` binaries**.

> **Status:** Pre-release `v0.6-test` — tested live on Raito ROM (One UI 9.0 / Android 17, `SM-G781B`, KernelSU + SuSFS `OPEN_REDIRECT`).

## Highlights
- **Native `1080p240` (`1/8 speed slow motion`) in Slow Motion:** `BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X1080_240FPS` (`supported-mode="slow_motion"`, keeping `pro_video` crash-free because `Ld8/r;` omits `value=13` from `BACK_CAMCORDER_PRO_RESOLUTION`) paired with `slow_motion` added to `1080p120` and `4K120` unlocks Slow Motion's **Video size** menu (`UHD | FHD` · `240 | 120`).
  - Verified clip (`9.1 MB`, `3,877` frames): `1920×1080` · `HEVC Main` · `com.android.capture.fps=240.000000` · **`OMX-VENC avg. fps 240.73–240.92`** · `0` duplicate frames at `t=20s` (`83/83`), `t=60s` (`83/83`), and `t=100s` (`84/84`) playback.
- **Native `4K120` (`UHD 120`) in Video, Pro Video (`10-bit BT.2020` / `LOG`), and Slow Motion:** `BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_3840X2160_120FPS` activates Samsung's stock `IMX555` **`modeIndex:6` (`4032×2268 @ 120 fps`)** readout with zero kernel or HAL patches.
  - Verified Slow Motion clip (`96.7 MB`, `14.18 s`): `3840×2160` · `HEVC Main` · `54.0 Mbps` · `1,563` frames · **`8.489 ms` median (`~117.80 fps`)**, **`114.73 fps` steady avg**, `87/87` unique frames (`0` dups).
  - Verified Pro Video `LOG` clip (`17.5 MB`): `3840×2160` · `HEVC Main 10` (`yuv420p10le`, `bt2020` / `bt2020nc`) · `66.8 Mbps` · **`108.92 fps` steady avg**, `87/87` unique frames (`0` dups).
- **Native `1080p120` 10-bit `LOG` in Pro Video:** verified `1920×1080` · `HEVC Main 10` (`BT.2020`) · `87.41 Mbps` · `115.63 fps` avg (`408` frames).
- **3× Telephoto (`T`) in Pro Photo & Pro Video (`24` / `30 fps`):** pairs `SUPPORT_BACK_TELE_PRO=true` with an idempotent on-device `com.qti.chi.override.so` hex-patch (`service.sh`, also standalone in [`rom/patch_chi_tele_dyn.py`](rom/patch_chi_tele_dyn.py)) fixing `availableMinDigitalZoomList=3.0`, `"Special supported size"` (`4032×3024` JPEG on type 4), and `ANDROID_JPEG_MAX_SIZE=36440436`.
- **`123` verified `camera-feature.xml` additions** (`Le5/d` booleans + high-speed maps): **Focus Peaking**, **LOG** toggle, **Video Zoom Rocker**, **Pro WB Tint**, **Pro AE Priority**, **Auto Framing**, **Motion Photo** (`Before and after shutter` / `VDIS` / `Best Face`), **Auto FPS**, **Dual Recording in Video**, **Shutter sound menu**, **Watermark**, **HEVC / High Bitrate**, **Night / Hyperlapse / Single Take / Portrait** software extras.
- **Camera Assistant unlocks:** `Zoom shortcuts (2x, 10x)`, `Auto zoom in Flex mode`, `Auto lens switching`, `Touch AF/AE in Pro video mode`, `Focus peaking in Pro modes`, `Presets in Pro mode`, `Camera timeout`, `Customise indicators`, `DOF adapter correction`, `Anamorphic lens correction`, `TILTA wireless lens controller`, `Quick tap shutter`, `Timer multi-photo options`, `Audio monitoring`.
- **Optional 360° Horizon Lock:** C wrapper source included at [`src/hlock_v10.c`](src/hlock_v10.c) (`super_only=1` via [`module/files/hlock.conf`](module/files/hlock.conf)). Pure-script builds omit the compiled `.so` and automatically skip mounting it (and omit `SUPPORT_SUPER_STEADY_HORIZONTAL_LOCK`) unless you compile and place `files/libvdis_interface.so`.

## Screenshots

### Core Modes & Pro / `4K120` / `LOG`
| Photo | Quick Controls | Portrait | Video | Video Size |
| :---: | :---: | :---: | :---: | :---: |
| <img src="docs/screenshots/photo.png" width="160" alt="Photo mode" /> | <img src="docs/screenshots/photo-quick-controls.png" width="160" alt="Photo Quick Controls" /> | <img src="docs/screenshots/portrait.png" width="160" alt="Portrait mode" /> | <img src="docs/screenshots/video.png" width="160" alt="Video mode" /> | <img src="docs/screenshots/video-size.png" width="160" alt="Video size menu" /> |

| Pro (`UW / W / T` + Histogram) | Pro Video (`FHD 120` + `LOG`) | Pro Video (`UHD 120` Menu) | Pro Video (`UHD 120` QC) | More Modes |
| :---: | :---: | :---: | :---: | :---: |
| <img src="docs/screenshots/pro.png" width="160" alt="Pro mode" /> | <img src="docs/screenshots/pro-video-fhd120-log.png" width="160" alt="Pro Video FHD 120 LOG" /> | <img src="docs/screenshots/pro-video-uhd120-menu.png" width="160" alt="Pro Video UHD 120 menu" /> | <img src="docs/screenshots/pro-video-uhd120-qc.png" width="160" alt="Pro Video UHD 120 Quick Controls" /> | <img src="docs/screenshots/more-modes.png" width="160" alt="More modes" /> |

| Video Ratio | Pro Video Ratio | Night | Portrait Video | Hyperlapse |
| :---: | :---: | :---: | :---: | :---: |
| <img src="docs/screenshots/video-ratio.png" width="160" alt="Video ratio menu" /> | <img src="docs/screenshots/pro-video-ratio.png" width="160" alt="Pro Video ratio menu" /> | <img src="docs/screenshots/night.png" width="160" alt="Night mode" /> | <img src="docs/screenshots/portrait-video.png" width="160" alt="Portrait Video mode" /> | <img src="docs/screenshots/hyperlapse.png" width="160" alt="Hyperlapse mode" /> |

| Single Take | Food | Panorama | Dual Recording | Slow Motion (`FHD 240`) |
| :---: | :---: | :---: | :---: | :---: |
| <img src="docs/screenshots/single-take.png" width="160" alt="Single Take mode" /> | <img src="docs/screenshots/food.png" width="160" alt="Food mode" /> | <img src="docs/screenshots/panorama.png" width="160" alt="Panorama mode" /> | <img src="docs/screenshots/dual-recording.png" width="160" alt="Dual Recording mode" /> | <img src="docs/screenshots/slow-motion-fhd240.png" width="160" alt="Slow Motion FHD 240 menu" /> |

### Camera Settings & Camera Assistant
| Settings (Top) | Settings (Bottom) | Photo Format | Motion Photos |
| :---: | :---: | :---: | :---: |
| <img src="docs/screenshots/settings-top.png" width="160" alt="Settings top" /> | <img src="docs/screenshots/settings-bottom.png" width="160" alt="Settings bottom" /> | <img src="docs/screenshots/settings-photo-format.png" width="160" alt="Photo format" /> | <img src="docs/screenshots/settings-motion-photos.png" width="160" alt="Motion photos" /> |

| Camera Assistant (Top) | Camera Assistant (Mid) | Camera Assistant (Bottom) |
| :---: | :---: | :---: |
| <img src="docs/screenshots/camera-assistant-top.png" width="180" alt="Camera Assistant top" /> | <img src="docs/screenshots/camera-assistant-mid.png" width="180" alt="Camera Assistant mid" /> | <img src="docs/screenshots/camera-assistant-bottom.png" width="180" alt="Camera Assistant bottom" /> |

## How It Works
1. **`module/post-fs-data.sh`:** Runs a `boot_fail` bootloop guard (auto-disables after 3 failed boots), merges [`module/files/extra_features.xml`](module/files/extra_features.xml) into the active `/system/cameradata/camera-feature.xml` on private tmpfs (deduplicating keys via `awk`), registers a SuSFS `open_redirect` (so Zygote-forked apps marked `TIF_PROC_UMOUNTED` see the merged file), and bind-mounts it. If `files/libvdis_interface.so` is present, it also bind-mounts the Horizon Lock wrapper and installs `hlock.conf`.
2. **`module/service.sh`:** Clears `boot_fail`, applies the idempotent `com.qti.chi.override.so` 3× Telephoto hex-patch on a private tmpfs in PID 1's mount namespace (works with both stock `0x26fb10` and `multiFrameEv`-patched `0x26fb84` bases, then restarts the camera provider), and starts an optional foreground-only CPU boost watcher (default **OFF**, gated by `/data/adb/s20fe_camera/enable_boost`).
3. **`rom/patch_chi_tele_dyn.py`:** Standalone dynamic AArch64 ELF64 patcher (zero hardcoded offsets) for build-time ROM integration alongside `s20fe-oneui9` PR #8 (`multiFrameEv`).

## Install & Revert
1. Rooted **Galaxy S20 FE 5G (`r8q`)** on One UI 9.x (KernelSU / BakaSU / ReSukiSU with SuSFS `OPEN_REDIRECT` recommended).
2. Build the module zip locally (or download it from the **Releases** page):
   ```bash
   python3 scripts/build_module.py
   ```
3. Flash `dist/s20fe_camera-v0.6-test-module.zip` in your root manager and **reboot**.
4. To revert completely, disable or uninstall `s20fe_camera` and reboot (`uninstall.sh` removes `/data/adb/s20fe_camera`, `/data/vendor/camera/hlock.conf`, and `/dev/.s20fe_cf.xml`).

## Tested & Known Limits
See [`docs/FEATURE_MATRIX.md`](docs/FEATURE_MATRIX.md) for the complete flag breakdown, excluded crashing flags (`PortraitZoomPhotoMaker` NPE, `1920X1440` `KeyCommandIdMap` crash), hardware-blocked flags, and comparison against [`samsung-sm8250-aosp-mainline`](https://github.com/samsung-sm8250-aosp-mainline).

**Not yet tested end-to-end:**
- Cold boot of `v0.6-test` (bootloop guard active)
- Daylight / long-duration `4K120` thermals & frame-drop rate (with and without `LOG`)
- `1920×824@120` (back & front) recording and `1080p120` front recording
- Actual capture/output behavior of every added software toggle (`Auto Framing`, `Preview LUT`, `JPEG-R`, `Super Steady HDR10`, `DOF adapter`, `Anamorphic`)
- Other variants (`SM-G780G`, `SM-G7810`, `SM-G781N`) and One UI 8.x

## Upstream ROM Work
- **PR #9 (`s20fe-oneui9`):** `3×` Telephoto in Pro Photo/Pro Video + `1080p120` build-time ROM integration (`rom/patch_chi_tele_dyn.py` + `camera-feature.xml`).

---

*AI tools were used to assist with development, reverse-engineering checks, and testing.*

Samsung firmware components remain the property of Samsung. This project is not affiliated with or endorsed by Samsung.
