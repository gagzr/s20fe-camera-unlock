# s20fe-camera-unlock

Unlocks hidden Stock Camera (`17.0.00.43`) and Camera Assistant (`5.0.00.7`) features on the **Galaxy S20 FE 5G** (`r8q`, SM-G781B) running One UI 9.x custom ROMs.

No APK mods, nothing on `/system` or `/vendor` is changed on disk, and no proprietary APKs or vendor `.so` files are bundled.

> **On Raito ROM 1.0.3+?** Most core unlocks are already built in via [`s20fe-oneui9#8`](https://github.com/YatogamiRaito/s20fe-oneui9/pull/8), [`#9`](https://github.com/YatogamiRaito/s20fe-oneui9/pull/9), and [`s20fe-kernel#3`](https://github.com/YatogamiRaito/s20fe-kernel/pull/3). Flash the `raito103` zip for the Portrait Photo `3×` (`R8Param` `3264×2448`) fix, Portrait Video `3×` (`CHI v7` / `T5`, `VIDEO_BOKEH = 17`) fix, extra software toggles (incl. upscaled `8K 24`), and optional Horizontal Lock — until open PRs [`#11`](https://github.com/YatogamiRaito/s20fe-oneui9/pull/11), [`#12`](https://github.com/YatogamiRaito/s20fe-oneui9/pull/12), and [`#13`](https://github.com/YatogamiRaito/s20fe-oneui9/pull/13) are merged into the ROM.

**Status:** v0.9.2, tested on Raito ROM 1.0.3 (One UI 9.0 / Android 17) with Vector v2.2.

## Features

| Feature | Notes |
|---|---|
| 8K 24fps (Video, Pro Video) | Upscaled from 12 MP, main lens only |
| 4K120 (Video, Pro Video, Slow Motion) | 10-bit in Pro Video |
| 1080p240 Slow Motion | 1/8 speed |
| 1080p120 10-bit (Pro Video) | |
| 3× telephoto in Pro and Pro Video | Also fixes Expert RAW telephoto; optional `S20FETeleFix` fixes native `3264×2448` JPEG, `0%` crop & `Telephoto 3.0×` caption (upstream PR [`s20fe-oneui9#11`](https://github.com/YatogamiRaito/s20fe-oneui9/pull/11)) |
| Portrait Video 1× blur on non-face subjects | Blur effect only |
| Portrait and Portrait Video 3× | Portrait Photo 3× bokeh fixed (`R8Param` `3264×2448`, `Ready`, `DualShot` SEF; upstream PR [`s20fe-oneui9#12`](https://github.com/YatogamiRaito/s20fe-oneui9/pull/12)); Portrait Video 3× effects (`Blur` strength, `Big circle`, `Colour point`, `Glitch`) fixed natively via `CHI v7` / `T5` (`VIDEO_BOKEH = 17` on `Cam 52`; upstream PR [`s20fe-oneui9#13`](https://github.com/YatogamiRaito/s20fe-oneui9/pull/13)) |
| Extra toggles | Focus peaking, LOG, Motion Photo, Auto Framing, Dual Recording, Watermark and more |
| Camera Assistant | Zoom shortcuts, lens switching, timer options, audio monitoring and more |
| Horizontal Lock (optional) | Must be compiled yourself from `src/hlock_v10.c` |

<details>
<summary>Screenshots</summary>

#### Core Modes & Pro / `4K120` / `LOG`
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

#### Camera Settings & Camera Assistant
| Settings (Top) | Settings (Bottom) | Photo Format | Motion Photos |
| :---: | :---: | :---: | :---: |
| <img src="docs/screenshots/settings-top.png" width="160" alt="Settings top" /> | <img src="docs/screenshots/settings-bottom.png" width="160" alt="Settings bottom" /> | <img src="docs/screenshots/settings-photo-format.png" width="160" alt="Photo format" /> | <img src="docs/screenshots/settings-motion-photos.png" width="160" alt="Motion photos" /> |

| Camera Assistant (Top) | Camera Assistant (Mid) | Camera Assistant (Bottom) |
| :---: | :---: | :---: |
| <img src="docs/screenshots/camera-assistant-top.png" width="180" alt="Camera Assistant top" /> | <img src="docs/screenshots/camera-assistant-mid.png" width="180" alt="Camera Assistant mid" /> | <img src="docs/screenshots/camera-assistant-bottom.png" width="180" alt="Camera Assistant bottom" /> |

</details>

## Requirements

- Galaxy S20 FE 5G (`r8q`) on a One UI 9.x custom ROM
- Root with **KernelSU + SuSFS `OPEN_REDIRECT`** (standard Magisk is not verified)

## Install

1. Download a zip from [Releases](https://github.com/gagzr/s20fe-camera-unlock/releases), or build it:
   ```sh
   python3 scripts/build_module.py --variant both
   ```
   *(Default builds `full` only; pass `--variant raito103` or `--variant both` for the Raito `1.0.3+` companion zip.)*
2. Flash the zip that matches your ROM:

   | ROM | Zip |
   |---|---|
   | Raito 1.0.3+ | `s20fe_camera-v0.9.2-raito103-module.zip` (extras + Portrait 3× & PV 3× `T5` fix) |
   | Raito 1.0.1 or older | `s20fe_camera-v0.9.2-module.zip` (full) |
   | Optional (`S20FETeleFix` LSPosed / Vector) | `S20FETeleFix-v1.0.2.apk` (scope: `com.sec.android.app.camera`) |

3. Reboot.

The module disables itself after 3 failed boots.

## Uninstall

Disable or uninstall `s20fe_camera` in your root manager, then reboot.

## Known issues

- **8K is not native.** It has no 33 MP detail. Long-recording heat and 8K LOG are untested.
- **UHD60 LOG records solid dark green.** Use UHD30 LOG, FHD60 LOG or UHD60 SDR.
- **120fps LOG is not flat.** Contrast looks like Rec.709.
- **LOG with stabilization (VDIS)** shows a split screen or green band. Keep VDIS off, or compile the Horizontal Lock shim. True 10-bit and electronic VDIS still need VDIS off.
- **Portrait Video:** Big circle, Glitch and Colour point need a face. 3× (`Cam 52`) runs in single-cam `nCameraMode = 1` (face-only); effect switching & strength (`Glitch`, `Colour point`, `Big circle`, `Blur`) are fixed natively in HAL via `CHI v7` / `T5` (`VIDEO_BOKEH = 17`, upstream PR [`s20fe-oneui9#13`](https://github.com/YatogamiRaito/s20fe-oneui9/pull/13)).
- **Portrait Photo `3×` EXIF:** `EXIF.DigitalZoomRatio` still records `3.0` because `Cam 21` carries `zoomRatio = 3.0` (framing is native `3×` optical).
- **Pro telephoto & Portrait Video `3×`:** without `S20FETeleFix-v1.0.2.apk`, Pro telephoto shows "Telephoto 1.0×" + upscaled `4032×3024` JPEG and Portrait Video shows `1× | 1` (fixed with the LSPosed/Vector companion APK; Pro pill always says `T`).
- **Live LUT preview** is unavailable on this vendor base.

## Not yet tested

- Cold boot of the `v0.9.2` zips (`full` and `raito103`; `service.sh` live `v6 → v7` patch and idempotency are verified, and `v0.9.1-raito103` was cold-boot verified)
- Expert RAW telephoto `.dng` output and bright-light results
- Pro telephoto video recording regression specifically after `CHI v7` / `T5` (`Pro Video UHD 30 T` was verified in `v0.9` before `T5`)
- Long 4K120 and 1080p240 sessions (heat, dropped frames)
- `1920×824@120` (back/front) and front `1080p120` recording
- Actual output of some added toggles (Auto Framing, Preview LUT, JPEG-R, Super Steady HDR10, DOF adapter, Anamorphic)
- Other variants (SM-G780G, SM-G7810, SM-G781N) and One UI 8.x

## More details

- [Feature matrix](docs/FEATURE_MATRIX.md): every flag, including excluded and hardware-blocked ones
- [Changelog](CHANGELOG.md)
- [`scripts/build_lsposed.py`](scripts/build_lsposed.py): zero-Gradle builder for `S20FETeleFix` (`lsposed/s20fe_tele_fix/`)
- [`rom/patch_chi_tele_dyn.py`](rom/patch_chi_tele_dyn.py): dynamic, offset-free `com.qti.chi.override.so` patcher (`v7`: `T1–T5`, fresh + `v6 → v7` upgrade)
- [`rom/patch_livefocus_r8_dyn.py`](rom/patch_livefocus_r8_dyn.py): dynamic, offset-free `liblivefocus_{preview,capture}_engine.so` `R8Param` `3264×2448` patcher

## Credits

- **rsta** for Horizontal Lock (`src/hlock_v10.c` base)
- AI tools assisted with development, reverse-engineering checks and testing

Samsung firmware components remain the property of Samsung. This project is not affiliated with or endorsed by Samsung.
