# Feature Matrix & Mainline Comparison (`r8q` / `SamsungCamera 17.0.00.43`)

## 1. Active in `v0.9.2` (`128` entries in `module/files/extra_features.xml`; `127` pure-script; `121` / `120` in `raito103`)

### High-Speed, Pro Telephoto & Portrait `3×`
| Flag | Status | Notes |
| :--- | :--- | :--- |
| `BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_7680X4320_24FPS` + `SUPPORT_PRO_VIDEO_8K` | Verified (upscaled) | Enables `8K 24` in Stock `Video` & `Pro Video` on rear main `1×`/`W` (`Cam 0`, `IMX555`) using `legacy/0`'s existing `[34 7680 4320 0]` stream + SM8250 Venus `OMX.qcom.video.encoder.hevc` (`80 Mbps` target). **Upscaled from `12 MP` (`4032×2268` → `7680×4320`, not native 33 MP)**. Flash-lit `Pro Video 8K 24`: `HEVC Main`, `yuv420p`, `bt709`, `23.52 fps` avg (`41.68 ms` median, `1` spike `167.77 ms`), `75.9 Mbps`, `61.1 MB` / `6.38 s`, `3/60` dups, zero crash. |
| `SUPPORT_BACK_WIDE_NORMAL_DUAL_PORTRAIT_VIDEO` | Verified (preview + `.mp4`) | Switches Portrait Video `1×` (`Lte/f1`) from single `Cam 0` (`nCameraMode=1`, face-only) to `BACK_NORMAL_DUAL_PORTRAIT` (**`Cam 23`**, Main + UW stereo pair, `MultiLiveFocus VIDEO CASE`, `760`-byte `TripleZTCalibration_uw.bin`, `Shift[0]=13.35 mm`, **`nCameraMode=5` / `DUALHYBRID`**, `~19–20 ms/frame`). **`Blur` (`i32Effect=1`)** works on non-face objects (`Ready`, `ARCVRF_Process ret=0`, `m_nDepthFitCount=123`, `m_nDepthNotFitCount=0`; recorded `1920×1080` `HEVC Main`, `bt709`, `29.65 fps`, `10.35 Mbps`, `104` frames, `3.51 s`). `Big circle` (`2`), `Glitch` (`3`), and `Colour point` (`6`) stay face-gated (`Find a subject to focus on.`). Zero regression on Portrait Video `1× → T → 1×` or Portrait Photo `1×/3×`. |
| `SUPPORT_BACK_TELE_PRO` | Verified (`CHI v7` + optional `S20FETeleFix`) | Works with `com.qti.chi.override.so` (`service.sh` / `rom/patch_chi_tele_dyn.py` `v7`): `T1` sets `availableMinDigitalZoomList[5..6] = 1.0015f` on `Cam 52` (`zoomRatio = 1.001`, `SCALER_CROP_REGION = Rect(2, 1 - 3262, 2447)` = `3260×2446`, **0.12% crop**, avoiding the old `3.0f` 3× digital crop), `T2` unlocks `4032×3024`, and `T4` appends `(33, 3264, 2448, 0)` for Expert RAW `T` (`6.0.02.8`). Optional `S20FETeleFix v1.0.2` (upstream PR `s20fe-oneui9#11`) switches Stock Pro `T` (4:3) to native `3264×2448` JPEG, clamps `1.001f → 1.0f` (`0%` crop), shows `Telephoto 3.0×`, and relabels Portrait Video `1 | 3×`. |
| `SUPPORT_LIVE_FOCUS_LENS_TYPE_CHANGE` + `SUPPORT_BACK_DUAL_PORTRAIT` | Verified (preview + capture + recorded clips) | Uses `DualBokehPhotoMaker` / `dual_bokeh.samsung.v1_1` (avoids crashing `PortraitZoomPhotoMaker` / `v2`). **Portrait Photo `3×` (`Cam 21`)**: `T1` keeps `3.0f` (`1 \| 3×`, `ARCSOFT_DUAL_CAMERA zoomRatio = 3.000000`); `v0.9.1` fixes `R8Param` T–W `2016×1512 → 3264×2448` in `liblivefocus_{preview,capture}_engine.so` (`rom/patch_livefocus_r8_dyn.py`, PR `s20fe-oneui9#12`), eliminating `nRet=0x10007` (`"Find a subject to focus on."`) and enabling yellow `Ready` + `4032×3024` `DualShot: 8` SEF bokeh captures (`EXIF.DigitalZoomRatio: 3.0`). **Portrait Video `3×` (`Cam 52`)**: `T3` redirects `HI847 modeIndex:1 → 0` (`3264×2448`) fixing `frame error: type 3` → `SIGABRT`; `v0.9.2` `T5` (`116 B`, PR `s20fe-oneui9#13`) appends `17` (`VIDEO_BOKEH`) to `legacy/52`'s `availableFeatures (806e0027)`, enabling `Blur` strength dial, `Big circle`, `Colour point`, and `Glitch` natively in HAL (live `return 0`, `Glitch` preview screenshot, and recorded-clip visual checks verified). |
| `BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_3840X2160_120FPS` | Verified | Selects stock `IMX555` `modeIndex:6` (`4032×2268 @ 120 fps`) in Video, Pro Video, and Slow Motion. Slow Motion (`20261230_031621.mp4`, `96.7 MB`, `14.18 s`): `HEVC Main`, `54.0 Mbps`, `1,563` frames, `8.489 ms` median (`~117.80 fps`), `114.73 fps` steady avg, `87/87` unique frames (`0` dups). Pro Video `10-bit` (`20261230_031641.mp4`, `17.5 MB`): `HEVC Main 10` (`yuv420p10le`, `BT.2020`), `66.8 Mbps`, `8.489 ms` median, `108.92 fps` steady avg, `87/87` unique frames (`0` dups). |
| `BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X1080_240FPS` | Verified (Slow Motion) | Scoped to `supported-mode="slow_motion"` (excluded from `pro_video` because `Ld8/r;` omits `value=13` from `BACK_CAMCORDER_PRO_RESOLUTION`). Unlocks `FHD 240` (`1/8 speed slow motion`) alongside `UHD 120` & `FHD 120` in Slow Motion → Video size. Test clip (`20261230_031228.mp4`): `1920×1080` `HEVC Main`, `com.android.capture.fps=240.000000`, `OMX-VENC avg. fps 240.73–240.92`, `3,877` frames (`129.3 s` @ `30 fps` playback = `16.16 s` real capture), `0` adjacent duplicate frames across `t=20s` (`83/83`), `t=60s` (`83/83`), and `t=100s` (`84/84`); zero crashes. |
| `BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X1080_120FPS` | Verified | Video, Pro Video, and Slow Motion. `1920×1080`, `HEVC Main 10` (`BT.2020`), `87.41 Mbps`, `115.63 fps` avg (`408` frames). |
| `BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X824_120FPS` | Loaded, untested | `legacy/0` advertises `1920×824@120`. |
| `FRONT_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X1080_120FPS` | Loaded, untested | `legacy/1` advertises `1920×1080@120`. |
| `FRONT_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X824_120FPS` | Loaded, untested | `legacy/1` advertises `1920×824@120`. |
| `SUPPORT_SUPER_STEADY_HORIZONTAL_LOCK` | Optional (`src/hlock_v10.c`) | Auto-omitted in pure-script builds when `files/libvdis_interface.so` is absent. Updated in `v0.7-test` with a bounds-checked 4-BIG-core NEON `NV12 → P010` bypass fixing `FHD60` & `UHD30` `LOG + VDIS=1` split-screen/green bands (`60.01 fps` / `29.83 fps`, `3–11.4 ms` copy); Horizon Lock itself (`super_only=1`) still exhibits yaw/pitch shake. |

### `LOG` Video Behavior Matrix (`v0.7-test`)
| Mode | `VDIS=0` | `VDIS=1` (stock shim) | `VDIS=1` (`v0.7-test` `src/hlock_v10.c` shim) |
| :--- | :--- | :--- | :--- |
| `FHD60 LOG` | Clean flat Log (`Main 10`, `yuv420p10le`, `bt2020nc`, `53.6 Mbps`) | Split-screen doubled (`x=960` cut, `dx=1152` repeat) | Clean (`60.01 fps`, `56.74 Mbps`, zero seam; 8-bit `NV12` input → `P010` bypass, OIS only) |
| `UHD30 LOG` | Clean flat Log (`Main 10`, `yuv420p10le`, `bt2020nc`, `96.1 Mbps`) | Split-screen doubled (`x=1920` cut, `dx=2304` repeat) | Clean (`29.83 fps`, `95.65 Mbps`, zero seam; 8-bit `NV12` input → `P010` bypass, OIS only) |
| `UHD60 LOG` | **Broken:** solid dark green (`yuv420p`, `149.6 kbps`, `hdr10="true"` ruled out) | **Broken:** solid dark green (`yuv420p`, `146.5 kbps`) | **Broken:** solid dark green (bypasses VDIS; HAL/encoder failure) |
| `UHD120` / `FHD120 LOG` | `Main 10` `yuv420p10le` `bt2020nc`, **not flat Log** (`std=72–78`, `p5=0`) | N/A (`vdis="false"`) | N/A (`vdis="false"`) |

### `Le5/d` Boolean Flags Enabled in `extra_features.xml`
- **Focus Peaking & Pro / Video tools:** `SUPPORT_FOCUS_PEAKING`, `SUPPORT_PRO_VIDEO_FOCUS_PEAKING`, `SUPPORT_VIDEO_MODE_ZOOM_ROCKER`, `SUPPORT_PRO_WHITE_BALANCE_TINT`, `SUPPORT_PRO_AE_PRIORITY_MODE`, `SUPPORT_PRO_RAW_ONLY_PICTURE_FORMAT`, `SUPPORT_VIDEO_HIGH_BITRATE`, `SUPPORT_VIDEO_AUTO_FPS`, `SUPPORT_VIDEO_AUTO_FPS_OPTION`, `SUPPORT_HDR_VIDEOS_MENU`, `SUPPORT_HDR10_LABS_TAG`, `SUPPORT_DEFAULT_HEVC`, `SUPPORT_HEVC_HIERARCHICAL_B_ENCODING`, `SUPPORT_VIDEO_SAVING_LENS_INFO`, `SUPPORT_VIDEO_EMBEDDED_THUMBNAIL`, `SUPPORT_VIDEO_PALM_DETECTION`, `SUPPORT_VIDEO_FACE_RECT_UPDATE`, `SUPPORT_RECORDING_MULTI_MIC_ZOOM_FOCUS`, `SUPPORT_RECORDING_360_BT_MIC`, `SUPPORT_NEURAL_AUDIO_ZOOM`, `SUPPORT_OBJECT_TRACKING_AF`, `SUPPORT_SLOW_MOTION_AF_DURING_RECORDING`.
- **Camera Assistant (`5.0.00.7`):** `SUPPORT_CAMERA_ASSISTANT_FOCUS_PEAKING`, `_NIGHT_VIDEO`, `_ADDITIONAL_MODE_NIGHT`, `_ANAMORPHIC_LENS`, `_PRO_MODE_PRESETS`, `_VIDEO_SOFTENING`, `_TOUCH_AF_AE_IN_PRO_VIDEO_MODE`, `_OPTICAL_IMAGE_STABILIZATION`, `_WIDE_FLASH_MENU`, `_CAMERA_TIMEOUT`, `_CUSTOMIZE_INDICATORS`, `_AUTO_EXPOSURE_LIMIT`, `_AUTO_ZOOM_STYLE`, `_CROP_ZOOM_X2`, `_CROP_ZOOM_X10`, `_DIGITAL_ZOOM_UPSCALE`, `_DOF_ADAPTER`, `_FOCUS_SPEED_SETTINGS`, `_TILTA_WIRELESS_LENS_CONTROLLER`.
- **Auto Framing, Log, LUT, HDR:** `SUPPORT_VIDEO_AUTO_FRAMING`, `_UHD`, `_MULTI_LENS`, `SUPPORT_SUPER_STEADY_HDR10_RECORDING`, `SUPPORT_LOG_VIDEO`, `SUPPORT_PREVIEW_LUT`.
- **Motion Photo:** `SUPPORT_MOTION_PHOTO`, `_VDIS`, `_BEST_FACE`, `_AUTO_TRIM_MODE`, `_CAPTURE_MODE`, `_SHUTTER_SOUND_TIMING`, `_SHUTTER_SOUND_TYPE`.
- **Photo / Scan / Settings:** `SUPPORT_DETAIL_ENHANCER`, `_BUTTON`, `SUPPORT_DOCUMENT_SCAN_OBJECT_REMOVAL`, `SUPPORT_SMART_SCAN`, `SUPPORT_MULTI_SCAN`, `SUPPORT_QR_CODE_SHARE_ACTION`, `SUPPORT_QR_CODE_DETECTION_WITH_DETAIL_ENHANCER`, `SUPPORT_QUICK_SHUTTER`, `SUPPORT_SHUTTER_SOUND_MENU`, `SUPPORT_LENS_DIRTY_DETECTION`, `SUPPORT_SCENE_OPTIMIZER`, `SUPPORT_FRAME_WATERMARK`, `SUPPORT_WATERMARK_FONT_SAMSUNG_SHARP_SANS`, `SUPPORT_JPEGR_PICTURE_FORMAT`, `SUPPORT_SELFIE_TONE_V2_MODE`, `SUPPORT_SELFIE_TONE_V3_MODE`, `SUPPORT_PREVIEW_FIT_TO_FULL_SCREEN`, `SUPPORT_LIVE_BLUR`, `SUPPORT_LIVE_BEAUTY_SHAPE_CORRECTION`, `SUPPORT_SMART_BEAUTY`.
- **Night & Hyperlapse:** `SUPPORT_PHOTO_MAX_NIGHT_SHOT`, `SUPPORT_POST_PROCESSING_MAX_NIGHT_SHOT`, `SUPPORT_NIGHT_CAPTURE_STOP`, `SUPPORT_NIGHT_BEAUTY`, `SUPPORT_NIGHT_SCREEN_FLASH`, `SUPPORT_NIGHT_CIRCLE_SCREEN_FLASH`, `SUPPORT_HYPER_LAPSE_UHD`, `SUPPORT_HYPER_LAPSE_VDIS`, `SUPPORT_HYPER_LAPSE_NIGHT`, `SUPPORT_HYPER_LAPSE_SEAMLESS_ZOOM`.
- **Dual Rec / Directors View / Single Take:** `SUPPORT_DIRECTORS_VIEW_SAVE_OPTION`, `_PIP_SIZE_CONTROL`, `_AUTO_TRACKING`, `_VDIS`, `SUPPORT_DUAL_RECORDING_IN_VIDEO_MODE`, `SUPPORT_EFFECT_VIDEO_SNAPSHOT`, `SUPPORT_SINGLE_TAKE_UHD`, `_DYNAMIC_SLOW_MO`, `_MULTI_CAMERA`, `_VIDEO_SNAPSHOT`, `_BEAUTY`, `_BURST_CAPTURE`, `_CONTINUOUS_AF`, `_SCENE_OPTIMIZER`, `SUPPORT_VDIS_IN_SINGLE_TAKE`.
- **Portrait / Bokeh (non-tele-dual):** `SUPPORT_PORTRAIT_FILTER`, `_SELFIE_CORRECTION`, `_INTELLIGENT_OPTIMIZATION`, `SUPPORT_PORTRAIT_VIDEO_MULTI_EFFECT`, `SUPPORT_BOKEH_HDR_CAPTURE`, `_LIGHTING`, `_OBJECT_DETECTION`, `_SCENE_DETECTION`, `_TORCH_FLASH`, `SUPPORT_30FPS_FOR_ALL_EFFECTS_PORTRAIT_VIDEO`, `SUPPORT_VIDEO_BOKEH_NATURAL_BLUR`, `_UHD`, `_VDIS`, `_LENS_TYPE_CHANGE`, `SUPPORT_BACK_VIDEO_BOKEH_BEAUTY`, `SUPPORT_FRONT_VIDEO_BOKEH_BEAUTY`.

---

## 2. Excluded (Tested Crashes or Known Issues)

| Flag(s) | Reason |
| :--- | :--- |
| `SUPPORT_PORTRAIT_SEAMLESS_ZOOM`, `SUPPORT_PORTRAIT_CROP_ZOOM_X2`, `SUPPORT_BOKEH_LENS_TYPE_CHANGE` | Routed Portrait Photo to `PortraitZoomPhotoMaker` → `SecDualBokehNode` (`v2`) `setEntryMode` `NullPointerException`. This ROM only registers `dual_bokeh.samsung.v1_1`. |
| `BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X1440`, `FRONT_..._1920X1440`, `BACK_/FRONT_..._3840X2880` | SamsungCamera `17.0.00.43` has no `3:4` / `4:3` video ratio toggle. |
| `BACK_CAMCORDER_RESOLUTION_FEATURE_MAP_1920X1080_240FPS` (in `pro_video`) | `Ld8/r;` (`KeyCommandIdMap`) omits `value = 13` (`FHD_240`) from `BACK_CAMCORDER_PRO_RESOLUTION`, crashing Pro Video Quick Controls (`KeyCommandIdMap not contain key = BACK_CAMCORDER_PRO_RESOLUTION, value = 13`). Fixed by scoping `1920X1080_240FPS` to `supported-mode="slow_motion"`, where `BACK_CAMCORDER_SLOW_MOTION_RESOLUTION` maps `value = 13` → `BACK_SLOW_MOTION_RESOLUTION_FHD_240` (`429`). |
| `SUPPORT_BACK_PORTRAIT_TELE_DUAL` | Superseded | Portrait Photo `3×` (`Cam 21`) now works via `SUPPORT_LIVE_FOCUS_LENS_TYPE_CHANGE` + `SUPPORT_BACK_DUAL_PORTRAIT` + `CHI v7` (`T1`/`T2`) + `R8Param` `3264×2448` fix (`v0.9.1`). |
| `SUPPORT_BACK_PORTRAIT_VIDEO_TELE_DUAL` | Untested candidate | Portrait Video `T` (`3×`) uses single-cam `Cam 52` (`T3` + `T5` `VIDEO_BOKEH=17`, face-only); `Le5/f` checks `SUPPORT_BACK_PORTRAIT_VIDEO_TELE_DUAL` + `BACK_TELE_CAMERA_ID`, so enabling `Cam 21` dual-cam for Portrait Video `3×` is not yet tested and not shipped in `v0.9.2`. |

---

## 3. Comparison vs `samsung-sm8250-aosp-mainline` (`r8q`)

Audited against live `camdump.txt`, `/vendor/etc/media_codecs_kona.xml`, `/vendor/etc/media_profiles_vendor.xml`, and `com.samsung.sensormodule.*.bin` (`2026-12-30`):

| Capability | `samsung-sm8250-aosp-mainline` | One UI 9.0 + `v0.9.2` | Notes |
| :--- | :---: | :---: | :--- |
| Main `4K120` (`IMX555`) | Yes (`4032×2268@120`, rev 48) | **Yes** (`3840×2160`, 10-bit `BT.2020`, `modeIndex:6`) | Venus `OMX.qcom.video.encoder.hevc` already supports `8192×8192` / `3.92M` blocks/s / `performance-point-3840x2160=120`. |
| Main `1080p120` | Yes | **Yes** (10-bit `BT.2020`) | Verified `115.63 fps` avg. |
| Tele `4K30` (`HI847`) | Yes (GPU upscale) | **Yes** (Pro Video `4K30`) | Verified `30.02 fps` on `Cam 52`. |
| Ultrawide `4K30` (`S5K3L6`) | README yes (overlay FHD) | **Yes** | Video & Pro Video. |
| Front `4K60` (`IMX616`) | No | **Yes** | Stock One UI 9.0. |
| OpenGate 4:3 photos | Yes | **Yes** | `4032×3024`, `4000×3000`, `3264×2448`, `6528×4896` front. |
| OpenGate 4:3 video | Yes (Aperture) | **HAL-ready** (3rd-party Camera2 app) | `CAM 0` (`4032×3024`), `CAM 2` (`4000×3000`), `CAM 52` (`3264×2448`), `CAM 1` (`3264×2448`) all expose `fmt 34` `PRIVATE` outputs. SamsungCamera lacks a `3:4` video ratio button. |
| Front `6K30` (`6528×3672`) | Yes (`vanadium/mainline` `7.4.0` commit `29c8edc` adds `imx616_6528x3672_regs[]` + `1028`/`1108 MHz` link freq; `Aperture` + `v4l2_codec2` H.264 L6.0) | **No** | Stock `1_sony_imx616.bin` / `12_sony_imx616_full.bin` lack a `6528×3672@30` readout mode (`6528×4896` is photo-only). Mainline's `imx616` table is not drop-in usable on One UI `4.19` (`sensormodule` rebuild + `CHI` stream config + 3rd-party Camera2 app required). |
| Torch brightness control | Yes | **Yes** | `TORCH_BRIGHTNESS_LEVEL=TRUE`. |
| HDR / Night / Portrait / Expert RAW / `LOG` | Basic GPU-ISP HDR (`H.264` only, no HEVC 10-bit / HDR10+ / EIS / VDIS) | **Yes** | ArcSoft `mfhdr.v3`/`llhdr.v3`, `super_night.mpi.v2`, Camera Assistant, Portrait Photo/Video `3×`, dual-cam non-face Portrait Video `Blur` (`1×`), `LOG` toggle (`FHD60`/`UHD30` working; see `LOG` matrix above). |

---

## 4. Hardware-Blocked / Skipped `Le5/d` Flags
- **No 4th rear sensor:** `SUPPORT_BACK_SECOND_TELE_*`, `PRO_VIDEO_SECOND_TELE_*`
- **No 50/200 MP sensor / Adaptive Pixel:** `SUPPORT_BACK_HIGH/MEDIUM/MULTI_HIGH/PRO_HIGH_RESOLUTION`, `SUPPORT_PORTRAIT_MEDIUM_RESOLUTION`, `SUPPORT_FRONT_HIGH_RESOLUTION`, `SUPPORT_FUSION_HIGH_RESOLUTION`, `SUPPORT_24MP/50MP_MOTION_PHOTO`, `SUPPORT_50MP_PHOTO_FILTER`, `SUPPORT_CAMERA_ASSISTANT_ADAPTIVE_PIXEL`, `SUPPORT_HIGH_RESOLUTION_SHUTTER_VI`
- **Sensor / ISP FPS & resolution caps:** `SUPPORT_CAMERA_ASSISTANT_RECORDING_8K_WHEN_MIRRORING`, `SUPPORT_PRO_VIDEO_TELE_LENS_60/120FPS`, `SUPPORT_PRO_VIDEO_WIDE_LENS_60/120FPS`, `SUPPORT_BACK_WIDE_SUPER_SLOW_MOTION`
- **No HW support:** `SUPPORT_APV`, `SUPPORT_STEREO_CAPTURE*`, `SUPPORT_CAMERA_ASSISTANT_STEREO_CAPTURE`, `SUPPORT_CAMERA_ASSISTANT_ANAMORPHIC_LENS_HW_SCALER`, `SUPPORT_CAMERA_ASSISTANT_ZOOM_X100`
- **Region / downgrade flags:** `IS_COUNTRY_*`, `IS_AUX_TUNING_USING_LOCAL_FILE`, `IS_UNPACK_BINARY`, `SUPPORT_LOW_PERFORMANCE_*`, `SUPPORT_DISPLAY_FRAME_RATE_60HZ`, `SUPPORT_SCENE_DETECTION_LITE`, `SUPPORT_3_5_PI_HEADSET`, `SUPPORT_ACTIVE_KEY`, `SUPPORT_ESIM`, `SUPPORT_HOME_KEY_QUICK_LAUNCH`, `SUPPORT_RECOVERY_MODE`, `SUPPORT_SECURITY_MDM_SERVICE`, `SUPPORT_SUPER_SLOW_MOTION_FRC_FIXED`.
