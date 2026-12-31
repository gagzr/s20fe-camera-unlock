# Changelog

## v0.9.2 (2026-12-31)
- **Fixed Portrait Video `3×` (`Cam 52`) effects (`Glitch`, `Colour point`, `Big circle`, `Blur` strength) natively in HAL (`CHI v7` / `T5`):**
  - **Root cause:** `SamsungCamera 17.0.00.43` (`Lp8/y;->f`) gates effect and intensity updates on `AvailableFeature.VIDEO_BOKEH` (`17`) inside `samsung.android.control.availableFeatures (806e0027)`. While `legacy/0, 1, 3, 21, 23, 40, 41` already advertise `17`, `legacy/52` (`[0 1 6 18 7 8 11 27 30 201 202 21 33 71]`) omitted it, causing `BokehEffectController: updateVideoBokehEffectLevel : Returned because it is not supported current device.` and freezing ArcSoft at `i32Effect=1, i32BlurLevel=0`.
  - **Fix (`T5`, `116 B`, stack-only, zero heap alloc, no LSPosed hook or APK edit):** Hooks the `availableFeatures` `update_metadata` call (`mov x2, x21; mov x3, x23; ldr x26, [x16, #8]; blr x26`). For `ChiCameraType == 4` (`Cam 52`) only, guards `x23 <= 0x80` (`<= 32` `int32` entries) and `(x23 & 3) == 0`, copies entries onto an aligned 144-byte stack frame (exiting to passthrough if `17` is already present), appends `17`, calls `blr x26` with `x2=sp, x3=x23+4`, restores `sp`, and returns to `mov w27, w0`.
  - **Verified live on `SM-G781B` (Raito ROM `1.0.3`, `S20FETeleFix` rolled back to `v1.0.2` with no Portrait Video hook):**
    - `dumpsys media.camera`: `legacy/52` `availableFeatures` changed from `int32[14]` to `int32[15]` (`[0 1 6 18 7 8 11 27 30 201 202 21 33 71 17]`); `legacy/0, 2, 21, 23` unchanged with no duplicate `17`.
    - No `BokehEffectController` `"not supported current device"` warnings; `Blur` (`i32BlurLevel=71`), `Big circle` (`i32Effect=2, i32BlurLevel=36`), `Colour point` (`i32Effect=6, i32Intensity=40`), and `Glitch` (`i32Effect=3, i32Intensity=71`) all logged `ARC_AEPKV_Process return 0`; `Glitch` RGB-split visually verified in preview.
    - **Recorded-clip visual verification** of `Big circle`, `Colour point`, and `Blur` strength dial changes confirmed by user.
    - Quick regression check: Pro `T` shows `UW | W | T` and `Telephoto 3.0`; Portrait `3×` opens normally; zero new tombstones.
- **Updated `rom/patch_chi_tele_dyn.py` to `v7` (`T1–T5`, zero hardcoded offsets):**
  - Dynamic Hook 5 lookup via `samsung.android.control` + `availableFeatures` RO cstrings and ADRP+ADD refs.
  - Supports both fresh `mfev`/stock → `v7` patching and in-place `v6 → v7` upgrade (appends `T5` only). Both unpatched `mfev` CHI and Raito `1.0.3`'s `v6` CHI produce byte-for-byte identical output (`sha256: 74d53f8a4be2502f628163924bcefd3f3b994f0250f41d9d968b1776f9b51d0b`). Idempotent (`rc=2`, `--allow-already-patched` `rc=0`).
- **Updated `module/service.sh` and `scripts/build_module.py`:**
  - `service.sh` adds `T5` upgrade/patch support across `r103-v6` (`0x26fcb0`), `mfev-v6` (`0x26fd30`), `stock-v6` (`0x26fc50`), `v5`, and fresh bases (`sh -n`, live `t5_only` patch Run 1, and Run 2/3 idempotency verified).
  - `raito103` zip now uses `ENABLE_CHI_PATCH=t5_only` so Raito `1.0.3` users get the Portrait Video `3×` effects fix immediately and automatically skip binding once merged into the ROM.
- **Opened upstream [`s20fe-oneui9` PR #13](https://github.com/YatogamiRaito/s20fe-oneui9/pull/13)** (separate from PR #11 and PR #12).

## v0.9.1 (2026-12-31)
- **Fixed Portrait Photo `3×` (`Cam 21`) stuck on `"Find a subject to focus on."`:**
  - **Root cause:** In Samsung's shared LiveFocus engines (`/vendor/lib64/liblivefocus_preview_engine.so` and `/vendor/lib64/liblivefocus_capture_engine.so`), `R8Param`'s constructor loaded the stale `2016×1512` (`4032/2 × 3024/2`) table into its T–W (`camType == 3`) slot (`+0x88/+0x98`), while both the live `HI847` stream (`chxpipeline.cpp`) and factory calibration (`TripleZTCalibration_wt.bin`, matching `/efs/FactoryApp/camera_tilt_calibration_info_3_1`) are `3264×2448`. That caused `ArcSoft_DualCamRefocus_1.6` to return `nRet=0x10007` → `depthResult=1` (`"Find a subject to focus on."`) and bypass bokeh on every frame — even with a 99%-confidence face detected (`fC 1`).
  - **Fix:** Both libraries already contain `(3264, 3264, 3264, 2448)` and `(2448, 1836, 1506, 2448)` in `.rodata`. Because the `2016×1512` entries are shared by another device constructor (`0x04c6ec`) in `liblivefocus_preview_engine.so`, the fix redirects only the `ADRP`/`LDR` instructions inside `R8Param`'s constructor (zero `.rodata` overwrites, zero code caves, zero `PT_LOAD` growth):
    - `liblivefocus_preview_engine.so` (`0x4d0e8`–`0x4d0f8`, 8 changed bytes → `0x30fb0` / `0x30f90`)
    - `liblivefocus_capture_engine.so` (`0x4666c`–`0x46674`, 3 changed bytes → `0x28210` / `0x28200`)
  - **Verified live on `SM-G781B` (Raito ROM `1.0.3`, zero crashes / zero new tombstones):**
    - `Portrait 3×` preview: `Sensor Main Width: 3264, Height: 2448, Sub Width: 4032, Height: 3024`, switches to yellow **`Ready`** with live background blur (`0` `process fail case` lines on settled `e(1,5)`, also reached `Ready` at `fC 0` / `Cm 47`).
    - `Portrait 3×` capture: Camera app mount namespace sees patched `liblivefocus_capture_engine.so`; `GetDisparity result 0`, `DCIR_Process in ColorPop X : 0`, `DCPLI_Process X : 0`, `WriteResults result 0`, `makeDualBokeh X: Capture bokeh effect was applied.`; saved `4032×3024` JPEG (`6.16 MB`, `7.12 mm` / `76 mm` eq., `F 2.4`, `ISO 500`, `DualShot: 8` SEF) with clean telephoto bokeh + ColorPop.
    - `Portrait 1×` regression check: unchanged (`4032×3024` / `4000×3000`, `Ready`).
- **Portrait Video `3×` (`Cam 52`) live investigation:**
  - Verified `1 | 3` labels (`S20FETeleFix`), `CameraDevice-52` (`runningPhysicalId = 52`), `zoomRatio = 1.0`, `cropInfo = (0, 0, 3264, 2448)`, upright `1920×1080` `HEVC Main` recording (`8.65 Mbps`, `3.51 s`, `80` frames, `~22.8 fps` indoor vs `23.0 fps` on `1×`), zero crashes.
  - Confirmed architectural split: `PV 1×` (`Cam 23`) runs dual-cam `nCameraMode = 5` (`cameraType(0)`, factory `uw` calibration), while `PV 3×` (`Cam 52`) runs single-cam `nCameraMode = 1` (`cameraType(1)`, `TOF VIDEO CASE`, `calibration load failed`).
  - Documented caveat: `Glitch` effect (`type = 3`) did not produce visible RGB-split overlay on the `3×` test clip (rendered clearly on `1×`).
- **Added `rom/patch_livefocus_r8_dyn.py`:** zero-hardcoded-offset dynamic ELF64 patcher (pure Python stdlib) for both LiveFocus engines, ready for ROM build-time integration.
- **Updated `module/service.sh` and `scripts/build_module.py`:**
  - Both full and `raito103` zips now run the idempotent, signature-guarded `patch_and_bind_livefocus` step on private tmpfs (`/dev/s20fe_lf_safe`) and restart the camera provider only if a library was newly patched.
  - Added `--variant {full,raito103,both}` to `scripts/build_module.py` so both zips build reproducibly from one `module/service.sh` (`ENABLE_CHI_PATCH=1` / `0`).

## v0.9 (2026-12-31)
- **Added `S20FETeleFix` `v1.0.2` LSPosed / Vector companion module (`lsposed/s20fe_tele_fix/` + `scripts/build_lsposed.py`):**
  - **Native `3264×2448` JPEG on Stock Pro `T` (`Cam 52`, `4:3`):** hooks `Lvc/j.i(Ll9/x;)I` to return `RESOLUTION_3264X2448` (`id=0`) when `BACK_CAMERA_RESOLUTION` is `4032×3024` or `4000×3000`, matching Expert RAW without modifying `SamsungCamera.apk`. Non-4:3 ratios keep Samsung's default.
  - **True `0%` crop on `Cam 52`:** scopes `Lu8/p.c(CaptureRequest.Key, Object)` inside `Lx8/p.n`, `Lwc/m.w1`, and `Lud/p.o1` (only when `CamCapability.a()` is `"52"`, leaving `Cam 21` Portrait `3×` untouched), reading `SemCameraCharacteristics.s0` (`availableMinDigitalZoomList[5]`) to clamp `1.001f → 1.0f` and restore full `Rect(0, 0 - 3264, 2448)` (also handles future clean `3.0f` CHI by dividing outgoing `zoomRatio` by `3.0f`).
  - **Real `"Telephoto 3.0×"` caption:** hooks `Lv9/k.run()` (`mode == 0`) to replace the relative formatted numeric token (`1.0 → 3.0`) in-place via `SpannableStringBuilder` on both `ZoomTextView` text and `contentDescription`, preserving Samsung's bold span, LTR mark, and `×` suffix.
  - **Portrait Video `1 | 3×` button label fix:** hooks `ZoomLensTextButton.setText(int)` for `BACK_CAMERA_VIDEO_BOKEH_LENS_TYPE_TELE` (`1001 → 3000` display only, keeping stored `zoomValue = 1001` so taps still request uncropped `1.0f`).
  - **Verified live on Raito ROM `1.0.3` (One UI 9.0 / Android 17, Vector `v2.2` `3080`, `Zygisk Next 1.5.2`):**
    - Pro Photo `T` (4:3): **`Telephoto 3.0×`**, `UW | W | T`, `zoomRatio 1.001 → 1.0`, saved JPEG **`3264×2448`** (`7.12 mm` / `76 mm` eq., `F 2.4`, zero digital zoom).
    - Pro Video `UHD 30 T`: **`Telephoto 3.0×`**, `UW | W | T`, `zoomRatio 1.001 → 1.0`, recorded `3840×2160` `H.264 High` `30.00 fps`.
    - Portrait Video: **`1× | 3`** / **`1 | 3×`**, `zoomRatio 1.001 → 1.0`.
    - Portrait `3×` (`Cam 21`): untouched, `1 | 3×` pill, `Ready`, zero crashes.
  - Portable zero-Gradle builder (`scripts/build_lsposed.py`) uses compile-only Xposed API 82 stubs (never bundled in `classes.dex`).
- **Fixed stale `8K 24` (`id=115`) crash on uninstall:** `module/uninstall.sh` resets saved `back_camcorder_resolution` / `pro_camcorder_resolution` from `115` (`8K 24fps`) back to `13` (`1920×1080`) so removing the module never triggers `VideoResolutionChooserMenuPresenter` (`ha.h0.l()`) `NullPointerException` when opening the Video size menu.
- **Fixed `module/customize.sh` version print:** reads `version=` dynamically from `module.prop` instead of hardcoded `v0.6-test`.
- **Prepared upstream Raito ROM (`s20fe-oneui9`) build-time patch:** adds a release-independent `telephoto_pro` step to `target/r8q/patches/camera/app/adapt.py` + `DeviceCompat.smali.in` implementing all 4 fixes (native `3264×2448`, `0%` crop, `Telephoto 3.0×` caption, and Portrait Video `1 | 3×` button label) without hardcoded obfuscated names.
- Updated `s20fe_camera-v0.9-module.zip` and `s20fe_camera-v0.9-raito103-module.zip` companion builds.

## v0.8 (2026-12-31)
- **Added upscaled `8K 24fps` (`7680×4320`) in Stock `Video` and `Pro Video` (rear main `Cam 0`, `IMX555`):**
  - Enabled `BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_7680X4320_24FPS` (`supported-mode="video,pro_video"`, `preview-size="1920x1080"`, `touch-af="true"`) and `SUPPORT_PRO_VIDEO_8K="true"` in `module/files/extra_features.xml` (`128` entries total; `127` in pure-script builds; `121`/`120` in the `raito103` extras-only zip).
  - Uses SM8250's existing `OMX.qcom.video.encoder.hevc` (`8192×8192` max, `performance-point-7680x4320=30`, `80 Mbps` target) and `legacy/0`'s existing `availablePreviewStreamConfigurations` (`[34 7680 4320 0]`) / `availableVideoConfigurations` (`[7680 4320 30 30]`) — **zero HAL/CHI patch or APK edit needed**.
  - **Note:** `IMX555` is physically **`12 MP` (`4032×3024`, `4032×2268` in 16:9)**, so `8K 24` is **upscaled from ~9 MP to `33.18 MP`** (not native optical 8K). Only the `1×` / `W` main rear lens is offered by Samsung Camera in `8K` (`UW` and `T` are hidden, matching stock Samsung behavior).
  - **Verified live on Raito ROM `1.0.3` (`SM-G781B`):**
    - `Video 8K 24` (dark): `7680×4320`, `HEVC Main`, `yuv420p`, `bt709`, `23.31 fps` avg (`115` frames, `4.93 s`, `7.77 Mbps`).
    - `Pro Video 8K 24` (dark): `7680×4320`, `HEVC Main`, `yuv420p`, `bt709`, `23.42 fps` avg (`116` frames, `4.95 s`, `8.65 Mbps`).
    - `Pro Video 8K 24` (flash-lit): `7680×4320`, `HEVC Main`, `yuv420p`, `bt709`, **`23.52 fps` avg** (`41.68 ms` median frame interval = exact `24 fps`, `1` start/stop spike `167.77 ms`), **`75.9 Mbps`** video (`76.6 Mbps` total, `61.1 MB` / `6.38 s`), `meanRGB=[139.2, 75.3, 58.6]`, `std=45.0`, `3/60` near-duplicate frames (`diff < 0.01`), zero crashes or new tombstones.
- Also ships the **`s20fe_camera-v0.8-raito103-module.zip`** companion build for **Raito ROM `1.0.3+`** (extras-only: skips `CHI v6` patch & PR #9's 7 XML keys, includes `8K 24`).

## v0.7.3 (2026-12-30)
- **Fixed Expert RAW (`6.0.02.8`) Telephoto (`T`, `Cam 52`) preview/capture (`module/service.sh` `v6`):**
  - **Root cause:** Expert RAW's `ScalerCapability.a()` builds its JPEG size list from `samsung.android.scaler.availablePictureStreamConfigurations (80720004)` and only falls back to `SCALER_STREAM_CONFIGURATION_MAP.getOutputSizes(256)` (`3264×2448`) when **none** of `3264×2448`, `4032×3024`, or `4000×3000` are present. Once `T2` exposed `4032×3024` and `4000×3000` without `3264×2448`, Expert RAW skipped the fallback and rejected its own `firstPicCbImgSize(3264x2448)` check (`CONNECTING -> SHUTDOWN`, black screen, `Connection timed out (-110)`).
  - **Fix (`T4`, `48 B`):** Added a guarded trampoline at `0x2f0e54` (replacing `cmp x21, #0x12` at the end of CHI's `0xa2c70` loop) using the function's own `std::vector<int>::push_back` path. For `ChiCameraType == 4` (`legacy/52`) only, runs one extra iteration appending `(33, 3264, 2448, 0)` (`int32[76]`) while preserving `4032×3024` for Stock `Pro T` and leaving `legacy/0`, `2`, and `21` untouched. Supports `stock`, `mfev`, and in-place `v5 → v6` upgrades.
- **Synced [`rom/patch_chi_tele_dyn.py`](rom/patch_chi_tele_dyn.py) to full `v6` parity (`T1`–`T4`, zero hardcoded offsets):**
  - Updated with `T1` split (`1.0015f` / `3.0f`), `T2` (`4`/`14`), `T3` (`HI847 modeIndex:1 → 0`), and `T4` (`(33, 3264, 2448, 0)` on `Cam 52`), matching `service.sh v6` instruction-for-instruction.
  - Updated upstream [`s20fe-oneui9` PR #9](https://github.com/YatogamiRaito/s20fe-oneui9/pull/9) with the full `v6` patcher and XML bundle (`4K120`, `1080p240`, `slow_motion`, Portrait `3×`, Portrait Video `1×` non-face Blur).
  - Note: `patch_chi_mfev.py` must run **before** `patch_chi_tele_dyn.py` (`v6` grows `PT_LOAD[2]` by `0x12c`, exceeding `mfev`'s 256-byte tail window check on rerun).
- **Verified live (`SM-G781B`, both `service.sh v6` and exact `patch_chi_tele_dyn.py` binary `sha256: a5d64001...`):**
  - `dumpsys media.camera`: `legacy/52` (`jpegMax=36440436`, `picLen=76`, `3264×2448` + `4032×3024`, `minZoom=1.0015`), `legacy/21` (`picLen=72`, `minZoom=3.0`), `legacy/0` & `2` untouched.
  - Expert RAW `W → UW → W → T` (`PREVIEWING`, `Telephoto 3.0×`, `F 2.4`, `zoomRatio=1.001`; `EXPERT_RAW_MFRP_MERGE` collected 16/16 RAW frames and saved `3264×2448` JPEG).
  - Stock `Pro T` (`4032×3024` JPEG), `Pro Video UHD 30 T` (with `LOG` ON, `zoomRatio=1.001`), Portrait `3×` (`zoomRatio=3.0`), Portrait Video `1×` (`requestedCameraNum(2)`), Portrait Video `3×` (`cameraId=52`, zero frame error). Zero new tombstones.

## v0.7.2 (2026-12-30)
- **Added Portrait Video non-face / cinematic stereo-depth Blur (`1×`, `Cam 23`):**
  - Enabled `SUPPORT_BACK_WIDE_NORMAL_DUAL_PORTRAIT_VIDEO="true"` in `module/files/extra_features.xml` (`126` entries total; `125` applied in pure-script builds when `files/libvdis_interface.so` is absent).
  - Switches Portrait Video `1×` (`Lte/f1`) from single-camera `Cam 0` (`nCameraMode = 1`, face-only human segmentation) to `BACK_NORMAL_DUAL_PORTRAIT` (**`Cam 23`**, physical IDs `[0, 2]` = Main + Ultrawide), activating `chxsecusecasemultilivefocus.cpp` (`LiveFocusRealtimePreview0/1` + `LiveFocusOfflineVideo`), loading the device's factory `760`-byte wide/ultra calibration (`TripleZTCalibration_uw.bin`, `Shift[0] = 13.35 mm`, `return 0`), and running `ArcSoft_Video_Effect_Wrapper` in **`nCameraMode = 5` (`DUALHYBRID`)** / `ARC_DCVR_Process` (`~19–20 ms/frame`, `requestedCameraNum(2)`).
  - **No `.so` patch, APK mod, or external firmware needed** — uses `r8q`'s built-in OpenCL stereo-depth engine (`libarcsoft_aieffectpk_video_bokeh.so`).
  - **Verified live on non-face scene (preview + recorded `.mp4`):**
    - `Blur` (`i32Effect=1`, Effect strength `5`): yellow **`Ready`** (`ARCVRF_Process ret = 0`, `m_nDepthFitCount = 123`, `m_nDepthNotFitCount = 0`).
    - Encoded video: `1920×1080`, `HEVC Main`, `yuv420p`, `bt709`, `29.65 fps` avg, `104` frames, `3.51 s`, `10.35 Mbps` (`4,536,501 B`) — confirmed sharp foreground object and gradual stereo-depth background blur.
    - Regression-checked with `vendor.uniplugin.videoeffect.log=0`: Portrait Video `1× → T (Cam 52) → 1× (Cam 23)` and Portrait Photo `1× (Cam 23)` / `3× (Cam 21, zoomRatio = 3.000000)` clean, zero new tombstones.
  - **Effect limits:** `Big circle` (`i32Effect=2`), `Glitch` (`i32Effect=3`), and `Colour point` (`i32Effect=6`) remain face-gated (`Find a subject to focus on.`). Portrait Video `T` (`3×`) still uses single-camera `Cam 52` (face-only).

## v0.7.1 (2026-12-30)
- **Fixed Pro / Pro Video `3×` Telephoto over-zoom (`module/service.sh` `v5`):**
  - Previously, setting `availableMinDigitalZoomList[5..6] = 3.0f` on `Cam 52` (`ChiCameraType == 4`) also made `SamsungCamera 17.0.00.43` (`Lp8/n1.b()` → `Lxd/i.d()` → `Lx8/p.n()` / `Lud/p.o1()`) send `samsung.android.scaler.zoomRatio = 3.0` and `SCALER_CROP_REGION = Rect(1088, 816 - 2176, 1632)` (`1088×816`), applying a 3× digital crop on top of the 3× optical lens.
  - Verified live that `1.0f` collides with Main (`NORMAL = 1000`) and drops the `T` button, while `1.0078125f` keeps `T` (`3240×2430`) but changes Portrait to `1 | 1×` when shared with `Cam 21`.
  - Split trampoline `T1` by `ChiCameraType` (both `stock` `PH[2]=0x26fc0c` and `mfev` `PH[2]=0x26fcec` layouts, `112 B`):
    - `ChiCameraType == 4` (`Cam 52`, Pro & Pro Video `T`): **`1.0015f`** (`0x3f803127`, `zl=1001`) → `zoomRatio = 1.001`, `SCALER_CROP_REGION = Rect(2, 1 - 3262, 2447)` (**`3260×2446`, 0.12% crop**, true uncropped `3×` optical; UI label reads `Telephoto 1.0×`).
    - `ChiCameraType == 14` (`Cam 21`, Portrait `3×`): keeps **`3.0f`** (`0x40400000`) so Portrait retains `1 | 3×` and `ARCSOFT_DUAL_CAMERA zoomRatio = 3.000000`.
- **Cold-boot verified** on `SM-G781B` (Raito ROM, `mfev` base, `CHI` SHA `86ef46bc...`, `libvdis_interface.so` SHA `816a8df8...`, `boot_fail = 0`, single clean tmpfs mounts, zero camera tombstones). Verified Pro `T`, Pro Video `UHD 30 T` (`LOG` off), and Portrait `3×` post-boot.

## v0.7-test (2026-12-30) — Pre-release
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
