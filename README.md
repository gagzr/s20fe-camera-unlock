# s20fe-camera-unlock

Unlocks hidden Stock Camera (`17.0.00.43`) and Camera Assistant (`5.0.00.7`) features on the **Galaxy S20 FE 5G (`r8q`, SM-G781B)** running One UI 9.x custom ROMs — **without modifying `SamsungCamera.apk`, `floating_feature.xml`, `/system`, or `/vendor` on disk**, and **without bundling any proprietary APK or vendor `.so` binaries**.

> **Merged upstream:** Core unlocks (`CHI v6` `T1`–`T4`, Expert RAW `T`, `3×` Pro/Pro Video & Portrait, Portrait Video `1×`/`3×`, `4K120`, `1080p120`/`240`) are now built into **Raito ROM `1.0.3+`** via [`s20fe-oneui9#8`](https://github.com/YatogamiRaito/s20fe-oneui9/pull/8), [`#9`](https://github.com/YatogamiRaito/s20fe-oneui9/pull/9), and [`s20fe-kernel#3`](https://github.com/YatogamiRaito/s20fe-kernel/pull/3) — on `1.0.3+`, this module is only needed for the extra software toggles or optional `src/hlock_v10.c` shim.

> **Status:** `v0.8` — tested live on Raito ROM `1.0.3` (One UI 9.0 / Android 17, `SM-G781B`, KernelSU + SuSFS `OPEN_REDIRECT`); `service.sh v5` cold-boot verified in `v0.7.1`.

## Highlights
- **Upscaled `8K 24fps` (`7680×4320`) in `Video` & `Pro Video` (`v0.8`, rear `1×` `IMX555`):** `BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_7680X4320_24FPS` + `SUPPORT_PRO_VIDEO_8K` use `legacy/0`'s existing `7680×4320` stream entry and SM8250 Venus `OMX.qcom.video.encoder.hevc` (`80 Mbps` target) with zero HAL/APK patches. **Upscaled from `12 MP` (`4032×2268` → `7680×4320`, not native 33 MP)**; `UW`/`T` are hidden in `8K`. Verified live on Raito `1.0.3` (flash-lit `Pro Video 8K 24`: `7680×4320` `HEVC Main`, **`23.52 fps` avg**, `41.68 ms` median, **`75.9 Mbps`**, `61.1 MB` / `6.38 s`, `3/60` dups, zero crashes).
- **Expert RAW (`6.0.02.8`) Telephoto (`T`, `Cam 52`) fix (`v0.7.3`):** `service.sh v6` and `rom/patch_chi_tele_dyn.py` add a guarded `T4` hook (`48 B` at `0x2f0e54`) appending `(33, 3264, 2448, 0)` to `legacy/52`'s `availablePictureStreamConfigurations (80720004)` via the function's own `std::vector<int>::push_back` path — fixing Expert RAW's `firstPicCbImgSize(3264x2448) is not available` timeout after `T2` exposed `4032×3024`/`4000×3000`, while keeping Stock `Pro T` at `4032×3024` and leaving `legacy/0`, `2`, and `21` untouched. Verified live (`W → UW → W → T`, `Telephoto 3.0×`, `F 2.4`, `zoomRatio=1.001`; `3264×2448` JPEG saved).
- **Portrait Photo & Portrait Video non-face / cinematic stereo-depth Blur (`1×`, `Cam 23`):**
  - **Portrait Photo `1×` (`Cam 23`, Main + Ultrawide):** already uses `BACK_NORMAL_DUAL_PORTRAIT` (`SUPPORT_BACK_WIDE_NORMAL_DUAL_PORTRAIT="true"` in stock `camera-feature.xml`, `buttonList = [1000, 3000]`) for dual-cam stereo-depth blur on non-face subjects (re-verified live: **`Ready`** with gradual background blur on a non-face subject).
  - **Portrait Video `1×` (`Cam 23`, added in `v0.7.2`):** `SUPPORT_BACK_WIDE_NORMAL_DUAL_PORTRAIT_VIDEO="true"` switches Portrait Video `1×` (`Lte/f1`) from single-camera `Cam 0` (`nCameraMode = 1`, face-only human segmentation) to `BACK_NORMAL_DUAL_PORTRAIT` (**`Cam 23`**, Main + Ultrawide stereo pair), activating `chxsecusecasemultilivefocus.cpp` (`LiveFocusRealtimePreview0/1` + `LiveFocusOfflineVideo`), loading the device's factory `760`-byte wide/ultra calibration (`TripleZTCalibration_uw.bin`, `Shift[0] = 13.35 mm`, `return 0`), and running `ARC_DCVR_Process` (`nCameraMode = 5` / `DUALHYBRID`, `~19–20 ms/frame`, `requestedCameraNum(2)`) — **zero `.so` patch, APK edit, or external firmware needed**.
  - Verified Portrait Video live preview (`Blur`, Effect strength `5`, zero face in frame): **`Ready`** (`ARCVRF_Process ret = 0`, `m_nDepthFitCount = 123`, `m_nDepthNotFitCount = 0`).
  - Verified Portrait Video recorded `.mp4`: `1920×1080` · `HEVC Main` · `bt709` · **`29.65 fps`** · `10.35 Mbps` · `104` frames (`3.51 s`) with gradual stereo-depth background blur.
  - Note: in Portrait Video `1×`, `Big circle`, `Glitch`, and `Colour point` remain face-gated (`Find a subject to focus on.`), and Portrait Video `T` (`3×`) stays on single-camera `Cam 52` (face-only).
- **Portrait Photo `3×` (`Cam 21`):** `SUPPORT_LIVE_FOCUS_LENS_TYPE_CHANGE` + `SUPPORT_BACK_DUAL_PORTRAIT` (uses `DualBokehPhotoMaker` / `dual_bokeh.samsung.v1_1`, avoiding the crashing `v2` path) paired with `service.sh v6` (`ChiCameraType == 14` unlocked to `4032×3024` JPEG, `zoomRatio = 3.0`, `1 | 3×` button). Tested live (`4032×3024` `1.89 MB` JPEG; `ARCSOFT_DUAL_CAMERA zoomRatio = 3.000000` verified live in `v0.7.3`; dark-room test hit fallback `-28`, lit-room `3×` bokeh capture still pending).
- **Portrait Video `3×` (`Cam 52`, `1080p30`):** `service.sh v6` adds a guarded `T3` epilogue hook at `FindBestSensorMode()` (`0x1604F4`) redirecting `HI847` `modeIndex:1` (`3264×1836`) → `modeIndex:0` (`3264×2448`), fixing the `frame error: type 3` → `SIGABRT` crash. Tested live (`1920×1080` `HEVC`, `102` frames, `29.7 fps`, zero crash; dark desk `120 KB`).
- **`LOG + VDIS=1` split-screen / green-band fix (optional compiled shim):** updated [`src/hlock_v10.c`](src/hlock_v10.c) (C source only; no `.so` bundled) adds a bounds-checked **4-BIG-core NEON `NV12 → P010` bypass** (`P010_BYPASS`) after stock `p_VDIS_3_0()`.
  - Verified `UHD30 LOG + VDIS=1`: `3840×2160` `Main 10` `yuv420p10le` `bt2020nc` · **`29.83 fps`** · `95.65 Mbps` · `10.4–11.4 ms` copy · zero seam.
  - Verified `FHD60 LOG + VDIS=1`: `1920×1080` `Main 10` `yuv420p10le` `bt2020nc` · **`60.01 fps`** · `56.74 Mbps` · `3.0–6.0 ms` copy · zero seam.
  - Verified `UHD30` / `FHD60` `SDR + VDIS=1` unchanged (`29.84 fps` / `60.01 fps`, `bt709`).
- **Native `1080p240` (`1/8 speed slow motion`) in Slow Motion:** `BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X1080_240FPS` (`supported-mode="slow_motion"`, keeping `pro_video` crash-free because `Ld8/r;` omits `value=13` from `BACK_CAMCORDER_PRO_RESOLUTION`) paired with `slow_motion` added to `1080p120` and `4K120` unlocks Slow Motion's **Video size** menu (`UHD | FHD` · `240 | 120`).
  - Verified clip (`9.1 MB`, `3,877` frames): `1920×1080` · `HEVC Main` · `com.android.capture.fps=240.000000` · **`OMX-VENC avg. fps 240.73–240.92`** · `0` duplicate frames at `t=20s` (`83/83`), `t=60s` (`83/83`), and `t=100s` (`84/84`) playback.
- **Native `4K120` (`UHD 120`) in Video, Pro Video (`10-bit BT.2020`), and Slow Motion:** `BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_3840X2160_120FPS` activates Samsung's stock `IMX555` **`modeIndex:6` (`4032×2268 @ 120 fps`)** readout with zero kernel or HAL patches.
  - Verified Slow Motion clip (`96.7 MB`, `14.18 s`): `3840×2160` · `HEVC Main` · `54.0 Mbps` · `1,563` frames · **`8.489 ms` median (`~117.80 fps`)**, **`114.73 fps` steady avg**, `87/87` unique frames (`0` dups).
  - Verified Pro Video `10-bit` clip (`17.5 MB`): `3840×2160` · `HEVC Main 10` (`yuv420p10le`, `bt2020` / `bt2020nc`) · `66.8 Mbps` · **`108.92 fps` steady avg**, `87/87` unique frames (`0` dups).
- **Native `1080p120` 10-bit in Pro Video:** verified `1920×1080` · `HEVC Main 10` (`BT.2020`) · `87.41 Mbps` · `115.63 fps` avg (`408` frames).
- **3× Telephoto (`T`) in Pro Photo & Pro Video (`24` / `30 fps`):** pairs `SUPPORT_BACK_TELE_PRO=true` with the idempotent `com.qti.chi.override.so` patch (`service.sh v6` and synced dynamic [`rom/patch_chi_tele_dyn.py`](rom/patch_chi_tele_dyn.py)). `T1` is split by `ChiCameraType`: **`1.0015f`** on `Cam 52` (`zoomRatio = 1.001`, `SCALER_CROP_REGION = Rect(2, 1 - 3262, 2447)` = `3260×2446`, **0.12% crop**, avoiding both the `T`-button drop at `1.0f` and the old 3× digital crop at `3.0f`; overlay caption reads `Telephoto 1.0×`, pill button stays `T`) and **`3.0f`** on `Cam 21` (keeps Portrait `1 | 3×`). Also unlocks `"Special supported size"` (`4032×3024` JPEG on types `4` and `14`), `ANDROID_JPEG_MAX_SIZE=36440436`, and `T4` `(33, 3264, 2448, 0)` on `Cam 52` for Expert RAW.
- **`128` `camera-feature.xml` additions** (`127` applied in pure-script builds when `files/libvdis_interface.so` is absent — `SUPPORT_SUPER_STEADY_HORIZONTAL_LOCK` is omitted unless the optional shim is present; `121`/`120` in the `raito103` extras-only zip): **8K 24fps** (upscaled), **Focus Peaking**, **LOG** toggle, **Video Zoom Rocker**, **Pro WB Tint**, **Pro AE Priority**, **Auto Framing**, **Motion Photo** (`Before and after shutter` / `VDIS` / `Best Face`), **Auto FPS**, **Dual Recording in Video**, **Shutter sound menu**, **Watermark**, **HEVC / High Bitrate**, **Night / Hyperlapse / Single Take / Portrait** software extras (`SUPPORT_LIVE_FOCUS_LENS_TYPE_CHANGE`, `SUPPORT_BACK_DUAL_PORTRAIT`, `SUPPORT_BACK_WIDE_NORMAL_DUAL_PORTRAIT_VIDEO`).
- **Camera Assistant unlocks:** `Zoom shortcuts (2x, 10x)`, `Auto zoom in Flex mode`, `Auto lens switching`, `Touch AF/AE in Pro video mode`, `Focus peaking in Pro modes`, `Presets in Pro mode`, `Camera timeout`, `Customise indicators`, `DOF adapter correction`, `Anamorphic lens correction`, `TILTA wireless lens controller`, `Quick tap shutter`, `Timer multi-photo options`, `Audio monitoring`.
- **Optional 360° Horizontal Lock (`hlock`, credit: rsta) + `LOG/VDIS` P010 bypass:** C source at [`src/hlock_v10.c`](src/hlock_v10.c) (`super_only=1` via [`module/files/hlock.conf`](module/files/hlock.conf)). Pure-script builds omit the compiled `.so` and automatically skip mounting it (and omit `SUPPORT_SUPER_STEADY_HORIZONTAL_LOCK`) unless you compile and place `files/libvdis_interface.so`.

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

| Portrait (`3×`) | Portrait Video (`3×`) |
| :---: | :---: |
| <img src="docs/screenshots/portrait-3x.png" width="160" alt="Portrait 3x mode" /> | <img src="docs/screenshots/portrait-video-3x.png" width="160" alt="Portrait Video 3x mode" /> |

### Camera Settings & Camera Assistant
| Settings (Top) | Settings (Bottom) | Photo Format | Motion Photos |
| :---: | :---: | :---: | :---: |
| <img src="docs/screenshots/settings-top.png" width="160" alt="Settings top" /> | <img src="docs/screenshots/settings-bottom.png" width="160" alt="Settings bottom" /> | <img src="docs/screenshots/settings-photo-format.png" width="160" alt="Photo format" /> | <img src="docs/screenshots/settings-motion-photos.png" width="160" alt="Motion photos" /> |

| Camera Assistant (Top) | Camera Assistant (Mid) | Camera Assistant (Bottom) |
| :---: | :---: | :---: |
| <img src="docs/screenshots/camera-assistant-top.png" width="180" alt="Camera Assistant top" /> | <img src="docs/screenshots/camera-assistant-mid.png" width="180" alt="Camera Assistant mid" /> | <img src="docs/screenshots/camera-assistant-bottom.png" width="180" alt="Camera Assistant bottom" /> |

## How It Works
1. **`module/post-fs-data.sh`:** Runs a `boot_fail` bootloop guard (auto-disables after 3 failed boots), merges [`module/files/extra_features.xml`](module/files/extra_features.xml) into the active `/system/cameradata/camera-feature.xml` on private tmpfs (deduplicating keys via `awk`), registers a SuSFS `open_redirect` (so Zygote-forked apps marked `TIF_PROC_UMOUNTED` see the merged file), and bind-mounts it. If `files/libvdis_interface.so` is present, it also bind-mounts the Horizontal Lock (`hlock`) wrapper and installs `hlock.conf`.
2. **`module/service.sh` (`v6`):** Clears `boot_fail`, applies the idempotent `com.qti.chi.override.so` hex-patch on a private tmpfs in PID 1's mount namespace (supports stock `0x26fb10`, `multiFrameEv`-patched `0x26fb84`, and `v5 → v6` upgrade: split `T1` with `1.0015f` on `Cam 52` / `3.0f` on `Cam 21`, `T2` for `ChiCameraType == 4` and `14`, `T3` `HI847` `modeIndex:1 → 0` redirect at `0x1604F4`, plus `T4` Expert RAW `(33, 3264, 2448, 0)` append at `0x2f0e54`, then restarts the camera provider), and starts an optional foreground-only CPU boost watcher (default **OFF**, gated by `/data/adb/s20fe_camera/enable_boost`).
3. **`rom/patch_chi_tele_dyn.py`:** Standalone dynamic AArch64 ELF64 patcher (zero hardcoded offsets, synced to full `v6` parity `T1`–`T4`) for build-time ROM integration after `s20fe-oneui9` PR #8 (`patch_chi_mfev.py`).

## Install & Revert
1. Rooted **Galaxy S20 FE 5G (`r8q`)** on One UI 9.x with **KernelSU + SuSFS `OPEN_REDIRECT`** (needed so Zygote-forked apps marked `TIF_PROC_UMOUNTED` see the merged `camera-feature.xml`; standard Magisk without equivalent redirect support is not verified).
2. Build the module zip locally (or download it from the **Releases** page):
   ```bash
   python3 scripts/build_module.py
   ```
3. Flash the matching zip in your root manager and **reboot**:
   - **Raito ROM `1.0.3+`:** `s20fe_camera-v0.8-raito103-module.zip` *(extras-only — skips `CHI v6` & PR #9 flags already in ROM)*.
   - **Older Raito builds (`≤ 1.0.1`):** `dist/s20fe_camera-v0.8-module.zip` *(universal full build with `CHI v6`)*.
4. To revert completely, disable or uninstall `s20fe_camera` and reboot (`uninstall.sh` removes `/data/adb/s20fe_camera`, `/data/vendor/camera/hlock.conf`, and `/dev/.s20fe_cf.xml`).

## Tested & Known Issues
See [`docs/FEATURE_MATRIX.md`](docs/FEATURE_MATRIX.md) for the complete flag breakdown, excluded crashing flags (`PortraitZoomPhotoMaker` NPE, `1920X1440` `KeyCommandIdMap` crash), hardware-blocked flags, and comparison against [`samsung-sm8250-aosp-mainline`](https://github.com/samsung-sm8250-aosp-mainline).

**Known issues (`v0.8`):**
- **`8K 24fps` is upscaled, not native:** `IMX555` is physically `12 MP` (`4032×2268` in 16:9), so `7680×4320` offers no native 33 MP detail, uses `~76 Mbps`, and restricts Video / Pro Video to the `1×`/`W` main rear lens (`3/60` near-duplicate frames observed in flash-lit `Pro Video` test). Sustained daylight thermals and `8K 24` + `LOG` are untested.
- **Portrait Video non-face blur scope:** on `Cam 23` (`1×`), **`Blur`** (`i32Effect=1`) works on non-face subjects; **`Big circle`** (`2`), **`Glitch`** (`3`), and **`Colour point`** (`6`) remain face-gated (`Find a subject to focus on.`). Portrait Video **`T` (`3×`)** still opens single-camera `Cam 52` (face-only).
- **S22–S25 `Natural Blur` vendor tags missing on `r8q`:** `naturalBlurManualTrackingRegions`, `naturalBlurTrackingRegions`, `naturalBlurTrackingState`, and `petDetectionInfo` are absent from `r8q`'s One UI 5.1 vendor HAL (so `SEC_FLOATING_FEATURE_CAMERA_SUPPORT_CINEMATIC_PORTRAITVIDEO` is not enabled). Dual-cam `Cam 23` `Blur` is the native hardware equivalent on `r8q`.
- **`UHD60 LOG` outputs solid dark green** (`yuv420p` in `Main 10`, `~146–150 kbps`, `meanRGB=[0, 58, 0]`) regardless of `VDIS` ON/OFF, `hdr10="true"`, or the `libvdis_interface.so` shim. Use `UHD30 LOG`, `FHD60 LOG`, or `UHD60 SDR` instead.
- **`UHD120` & `FHD120` in `LOG` mode are not flat Log:** tagged `Main 10` / `bt2020nc`, but contrast matches Rec.709 (`std=72–78`, `p5=0`) instead of flat Log (`std=40.2`, `p5=52` on `FHD60`).
- **`LOG + VDIS=1` tradeoff:** the compiled `libvdis_interface.so` built from `src/hlock_v10.c` fixes the split-screen / green-band corruption and does not disable OIS (forwards `vsSetOISMode`; OIS shake stabilization not separately verified). Because `r8q`'s `uniplugin_vdis` feeds 8-bit `NV12` into the shim when `VDIS` is ON, **true 10-bit gradation and electronic VDIS stabilization require `VDIS` OFF**. Pure-script release zips omit `libvdis_interface.so`, so without compiling `src/hlock_v10.c`, keep **`VDIS` OFF** when shooting `LOG`.
- **Missing vendor LUT tags:** `colorSpaceAvailableModes`, `colorSpaceMode`, and `logPreviewLutColorSpace` do not exist on `r8q`'s One UI 5.1 vendor base (`UnsupportedOperationException`) — live Preview LUT is unavailable.
- **`Pro`/`Pro Video` `T` overlay caption reads `"Telephoto 1.0×"`:** the pill button still says `T` (`UW | W | T`); the caption reflects `1.0015f` relative to the `3×` optical lens while actual FOV is uncropped `3260×2446` `3×` optical.
- **`patch_chi_mfev.py` ordering:** `rom/patch_chi_tele_dyn.py` (`v6`) must run **after** `patch_chi_mfev.py` (as in `customize.sh`); re-running `patch_chi_mfev.py` after `v6` exceeds `mfev`'s 256-byte tail window check. Also, `service.sh` and `patch_chi_tele_dyn.py` use different cave offsets (`0x327c00..0x327d30` vs `0x327ba0..0x327cb0`), so installing the module on a ROM already patched by `patch_chi_tele_dyn.py` skips cleanly with a signature warning (no double-patch).
- **`legacy/52` mixes native & upscaled JPEG sizes:** advertises both native `3264×2448` (Expert RAW) and upscaled `4032×3024` (Stock `Pro T`).
- **`legacy/21` retains `min[5..6]=3.0f > max[5..6]=1.0f` by design** (to preserve Portrait's `1 | 3×` button and `ARCSOFT_DUAL_CAMERA zoomRatio = 3.0`). Portrait `3×` is verified working on this config, but the inversion is still present in the capability list.

**Not yet tested end-to-end:**
- Cold boot of `v0.7.3` (`service.sh v6`), bright-light Expert RAW `T` `.dng` + `.jpg` completion/EXIF comparison (dark-room `MFRP_MERGE` saved the `3264×2448` JPEG; `.dng` not verified yet), and `SUPPORT_BACK_PORTRAIT_VIDEO_TELE_DUAL` (`Cam 21` dual-cam for Portrait Video `3×`)
- Bright-light / real-subject FOV comparison between Pro `T` (`1.0015f`), Photo `3×`, and Portrait Photo `3×` (`Cam 21` kept `3.0f`; dark-room test hit fallback `-28` and earlier JPEG recorded `EXIF.DigitalZoomRatio: 2.0`), Portrait Video `3×` (`Too dark.`), and lit-scene `LOG + VDIS=1` bypass frames
- `Pro T` / `Pro Video T` (`4K30`) **recording** regression check with `T3` (`modeIndex:1 → 0`)
- Daylight / long-duration `4K120` & `1080p240` thermals & frame-drop rate
- `1920×824@120` (back & front) and `1080p120` front recording
- Actual capture/output behavior of every added software toggle (`Auto Framing`, `Preview LUT`, `JPEG-R`, `Super Steady HDR10`, `DOF adapter`, `Anamorphic`)
- Other variants (`SM-G780G`, `SM-G7810`, `SM-G781N`) and One UI 8.x

## Upstream ROM Work
- **[PR #9 (`s20fe-oneui9`)](https://github.com/YatogamiRaito/s20fe-oneui9/pull/9):** build-time ROM integration of full `v6` `patch_chi_tele.py` (`T1`–`T4`: Tele Pro/Expert RAW `T`, Portrait `3×`, Portrait Video `3×`) plus `camera-feature.xml` (`4K120`, `1080p120`, `1080p240` Slow Motion, Portrait `3×`, Portrait Video `1×` non-face Blur).

## Credits
- **rsta** — Horizontal Lock (`hlock`) implementation (`src/hlock_v10.c` base).

---

*AI tools were used to assist with development, reverse-engineering checks, and testing.*

Samsung firmware components remain the property of Samsung. This project is not affiliated with or endorsed by Samsung.
