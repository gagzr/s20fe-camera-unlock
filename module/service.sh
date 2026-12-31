#!/system/bin/sh
# s20fe_camera v0.9.2 service:
# - Clears boot_fail
# - Applies idempotent com.qti.chi.override.so hex-patch (v7: T1-T5) on a private tmpfs
#   in PID 1 mount namespace (raito103 extras-only build sets ENABLE_CHI_PATCH=t5_only
#   to apply T5 VIDEO_BOKEH=17 on top of Raito 1.0.3's v6 CHI, skipping once merged)
# - Applies idempotent R8Param T-W 2016x1512 -> 3264x2448 patch to
#   liblivefocus_preview_engine.so and liblivefocus_capture_engine.so on private tmpfs
#   so Portrait Photo 3x (Cam 21) locks focus ("Ready") and applies real dual-cam bokeh
#   instead of nRet=0x10007 ("Find a subject to focus on.")
# - Restarts camera provider / cameraserver once only if a library was newly patched
# - Ensures hlock.conf permissions
# - Foreground-only cpu4/cpu7 boost watcher (gated by /data/adb/s20fe_camera/enable_boost, default OFF)
MODDIR=${0%/*}
STATE=/data/adb/s20fe_camera
PKG=com.sec.android.app.camera
ENABLE_CHI_PATCH=1
CHI_SAFE=/dev/s20fe_chi_safe
CHI_DST=/vendor/lib64/hw/com.qti.chi.override.so
LF_SAFE=/dev/s20fe_lf_safe
LFP_DST=/vendor/lib64/liblivefocus_preview_engine.so
LFC_DST=/vendor/lib64/liblivefocus_capture_engine.so
RESTART_CAM=0

until [ "$(getprop sys.boot_completed)" = "1" ]; do sleep 2; done

mkdir -p "$STATE"
echo 0 > "$STATE/boot_fail"
exec > "$STATE/service.log" 2>&1
echo "=== s20fe_camera v0.9.2 service $(date) ==="

hex_at() { nsenter -t 1 -m -- sh -c "dd if='$1' bs=1 skip='$2' count='$3' 2>/dev/null | od -v -An -tx1 | tr -d ' \n'"; }

patch_and_bind_chi() {
  [ -s "$CHI_DST" ] || { echo "CHI missing at $CHI_DST"; return 0; }

  H1_ORIG="960640f9e20317aae15341b9e30319aa"
  H2_ORIG="ef6f40b9ff150071a1020054f66b40b9"
  H3_ORIG="b01a0794e0031baaf44f50a9"
  H4_ORIG="5a430091bf4a00f1005c0054"
  H5_ORIG="e15341b9e02f40f9e20315aae30317aa1a0640f9"
  PH_STOCK="10fb26000000000010fb260000000000"
  PH_MFEV="84fb26000000000084fb260000000000"

  # stock -> tele+p3x+pv3x+eraw+pv3x_fx v7 (T1@0x327b20, T2@0x327ba0, T3@0x327bc0, T4@0x327c20, T5@0x327c60, PH[2]=0x26fcd4)
  A_H1_DONE="960640f923c60014e15341b9e30319aa"
  A_H2_DONE="ef6f40b976db0014a1020054f66b40b9"
  A_H3_DONE="b01a0794b31d0714f44f50a9"
  A_H4_DONE="5a43009173db0014005c0054"
  A_H5_DONE="e15341b9e02f40f940f80014e30317aa1a0640f9"
  A_T1_DONE="f06f40b91f120071e00000541f3a0071c10200543f7300f1230100541008a852050000143f7300f1a3000054f024865210f0a772f01600b9f01a00b9e02f40f9ff4300d1902e81529045a072f00300b901018052e100a072e203009183008052c0023fd6ff430091e20317aac339ff17"
  A_T2_DONE="ff1100716091e454ff3900712091e454ff1500718624ff17"
  A_T3_DONE="690740b93f050071e101005469ab42290b9881523f010b6b610100548ce580525f010c6b010100546d8304d1a9a942293f010b6b810000540c3281525f010c6bbb019b9ae0031baa3ce2f817"
  A_T4_DONE="bf4a00f1cb91e4548cede454f66f40b9df12007121ede454ba0000108824ff1721000000c00c00009009000000000000"
  A_T5_DONE="e96f40b93f11007101030054ff0202f1c8020054ff0640f281020054ff4302d1ea031faa5f0117ebe2000054ab6a6ab87f45007180010054eb6b2ab84a110091f9ffff172b028052eb6b37b8e2030091e31200911a0640f940033fd6ff430291ac07ff17ff430291e20315aae30317aaa607ff17"
  A_PH_V5="0cfc2600000000000cfc260000000000"
  A_PH_V6="50fc26000000000050fc260000000000"
  A_PH_DONE="d4fc260000000000d4fc260000000000"

  # mfev (service.sh v6) -> v7 (T2@0x327c00, T1@0x327c20, T3@0x327ca0, T4@0x327d00, T5@0x327d40, PH[2]=0x26fdb4)
  B_H1_DONE="960640f963c60014e15341b9e30319aa"
  B_H2_DONE="ef6f40b98edb0014a1020054f66b40b9"
  B_H3_DONE="b01a0794eb1d0714f44f50a9"
  B_H4_DONE="5a430091abdb0014005c0054"
  B_H5_DONE="e15341b9e02f40f978f80014e30317aa1a0640f9"
  B_T1_DONE="f06f40b91f120071e00000541f3a0071c10200543f7300f1230100541008a852050000143f7300f1a3000054f024865210f0a772f01600b9f01a00b9e02f40f9ff4300d1902e81529045a072f00300b901018052e100a072e203009183008052c0023fd6ff430091e20317aa8339ff17"
  B_T2_DONE="ff110071608ee454ff390071208ee454ff1500716e24ff17"
  B_T3_DONE="690740b93f050071e101005469ab42290b9881523f010b6b610100548ce580525f010c6b010100546d8304d1a9a942293f010b6b810000540c3281525f010c6bbb019b9ae0031baa04e2f817"
  B_T4_DONE="bf4a00f1cb8ae4548ce6e454f66f40b9df12007121e6e454ba0000105024ff1721000000c00c00009009000000000000"
  B_T5_DONE="e96f40b93f11007101030054ff0202f1c8020054ff0640f281020054ff4302d1ea031faa5f0117ebe2000054ab6a6ab87f45007180010054eb6b2ab84a110091f9ffff172b028052eb6b37b8e2030091e31200911a0640f940033fd6ff4302917407ff17ff430291e20315aae30317aa6e07ff17"
  B_PH_V5="ecfc260000000000ecfc260000000000"
  B_PH_V6="30fd26000000000030fd260000000000"
  B_PH_DONE="b4fd260000000000b4fd260000000000"

  # Raito 1.0.3 / patch_chi_tele_dyn.py v6 -> v7 (T1@0x327ba0, T2@0x327c10, T3@0x327c30, T4@0x327c80, T5@0x327cc0, PH[2]=0x26fd34)
  C_H1_DONE="960640f943c60014e15341b9e30319aa"
  C_H2_DONE="ef6f40b992db0014a1020054f66b40b9"
  C_H3_DONE="b01a0794cf1d0714f44f50a9"
  C_H4_DONE="5a4300918bdb0014005c0054"
  C_H5_DONE="e15341b9e02f40f958f80014e30317aa1a0640f9"
  C_T1_DONE="f06f40b91f120071e00000541f3a0071c10200543f7300f1230100541008a852050000143f7300f1a3000054f024865210f0a772f01600b9f01a00b9e02f40f9ff4300d1902e81529045a072f00300b901018052e100a072e203009183008052c0023fd6ff430091e20317aaa339ff17"
  C_T2_DONE="ff110071e08de454ff390071a08de454ff1500716a24ff17"
  C_T3_DONE="690740b93f050071e101005469ab42290b9881523f010b6b610100548ce580525f010c6b010100546d8304d1a9a942293f010b6b810000540c3281525f010c6bbb019b9ae0031baa20e2f817"
  C_T4_DONE="bf4a00f1cb8ee4548ceae454f66f40b9df12007121eae454ba0000107024ff1721000000c00c00009009000000000000"
  C_T5_DONE="e96f40b93f11007101030054ff0202f1c8020054ff0640f281020054ff4302d1ea031faa5f0117ebe2000054ab6a6ab87f45007180010054eb6b2ab84a110091f9ffff172b028052eb6b37b8e2030091e31200911a0640f940033fd6ff4302919407ff17ff430291e20315aae30317aa8e07ff17"
  C_PH_V6="b0fc260000000000b0fc260000000000"
  C_PH_DONE="34fd26000000000034fd260000000000"

  cur_h1=$(hex_at "$CHI_DST" 3105424 16)
  cur_h2=$(hex_at "$CHI_DST" 3083716 16)
  cur_h3=$(hex_at "$CHI_DST" 1443056 12)
  cur_h4=$(hex_at "$CHI_DST" 3083856 12)
  cur_h5=$(hex_at "$CHI_DST" 3054424 20)
  cur_ph=$(hex_at "$CHI_DST" 208 16)

  if [ "$cur_h1" = "$C_H1_DONE" ] && [ "$cur_h2" = "$C_H2_DONE" ] && [ "$cur_h3" = "$C_H3_DONE" ] && [ "$cur_h4" = "$C_H4_DONE" ] && [ "$cur_h5" = "$C_H5_DONE" ] && [ "$cur_ph" = "$C_PH_DONE" ]; then
    cur_t1=$(hex_at "$CHI_DST" 3308448 112)
    cur_t2=$(hex_at "$CHI_DST" 3308560 24)
    cur_t3=$(hex_at "$CHI_DST" 3308592 76)
    cur_t4=$(hex_at "$CHI_DST" 3308672 48)
    cur_t5=$(hex_at "$CHI_DST" 3308736 116)
    if [ "$cur_t1" = "$C_T1_DONE" ] && [ "$cur_t2" = "$C_T2_DONE" ] && [ "$cur_t3" = "$C_T3_DONE" ] && [ "$cur_t4" = "$C_T4_DONE" ] && [ "$cur_t5" = "$C_T5_DONE" ]; then
      echo "CHI already patched (dyn v7) sha=$(nsenter -t 1 -m -- sha256sum "$CHI_DST" | awk '{print $1}')"
      return 0
    fi
  fi
  if [ "$cur_h1" = "$B_H1_DONE" ] && [ "$cur_h2" = "$B_H2_DONE" ] && [ "$cur_h3" = "$B_H3_DONE" ] && [ "$cur_h4" = "$B_H4_DONE" ] && [ "$cur_h5" = "$B_H5_DONE" ] && [ "$cur_ph" = "$B_PH_DONE" ]; then
    cur_t1=$(hex_at "$CHI_DST" 3308576 112)
    cur_t2=$(hex_at "$CHI_DST" 3308544 24)
    cur_t3=$(hex_at "$CHI_DST" 3308704 76)
    cur_t4=$(hex_at "$CHI_DST" 3308800 48)
    cur_t5=$(hex_at "$CHI_DST" 3308864 116)
    if [ "$cur_t1" = "$B_T1_DONE" ] && [ "$cur_t2" = "$B_T2_DONE" ] && [ "$cur_t3" = "$B_T3_DONE" ] && [ "$cur_t4" = "$B_T4_DONE" ] && [ "$cur_t5" = "$B_T5_DONE" ]; then
      echo "CHI already patched (mfev v7) sha=$(nsenter -t 1 -m -- sha256sum "$CHI_DST" | awk '{print $1}')"
      return 0
    fi
  fi
  if [ "$cur_h1" = "$A_H1_DONE" ] && [ "$cur_h2" = "$A_H2_DONE" ] && [ "$cur_h3" = "$A_H3_DONE" ] && [ "$cur_h4" = "$A_H4_DONE" ] && [ "$cur_h5" = "$A_H5_DONE" ] && [ "$cur_ph" = "$A_PH_DONE" ]; then
    cur_t1=$(hex_at "$CHI_DST" 3308320 112)
    cur_t2=$(hex_at "$CHI_DST" 3308448 24)
    cur_t3=$(hex_at "$CHI_DST" 3308480 76)
    cur_t4=$(hex_at "$CHI_DST" 3308576 48)
    cur_t5=$(hex_at "$CHI_DST" 3308640 116)
    if [ "$cur_t1" = "$A_T1_DONE" ] && [ "$cur_t2" = "$A_T2_DONE" ] && [ "$cur_t3" = "$A_T3_DONE" ] && [ "$cur_t4" = "$A_T4_DONE" ] && [ "$cur_t5" = "$A_T5_DONE" ]; then
      echo "CHI already patched (stock v7) sha=$(nsenter -t 1 -m -- sha256sum "$CHI_DST" | awk '{print $1}')"
      return 0
    fi
  fi

  upgrade_mode="full"
  if [ "$cur_h1" = "$C_H1_DONE" ] && [ "$cur_h2" = "$C_H2_DONE" ] && [ "$cur_h3" = "$C_H3_DONE" ] && [ "$cur_h4" = "$C_H4_DONE" ] && [ "$cur_h5" = "$H5_ORIG" ] && [ "$cur_ph" = "$C_PH_V6" ]; then
    upgrade_mode="t5"
    base_kind="r103-v6(0x26fcb0)"
    T1_OFF=3308448; T2_OFF=3308560; T3_OFF=3308592; T4_OFF=3308672; T5_OFF=3308736
    H5_BYTES='\x58\xf8\x00\x14'
    T5_BYTES='\xe9\x6f\x40\xb9\x3f\x11\x00\x71\x01\x03\x00\x54\xff\x02\x02\xf1\xc8\x02\x00\x54\xff\x06\x40\xf2\x81\x02\x00\x54\xff\x43\x02\xd1\xea\x03\x1f\xaa\x5f\x01\x17\xeb\xe2\x00\x00\x54\xab\x6a\x6a\xb8\x7f\x45\x00\x71\x80\x01\x00\x54\xeb\x6b\x2a\xb8\x4a\x11\x00\x91\xf9\xff\xff\x17\x2b\x02\x80\x52\xeb\x6b\x37\xb8\xe2\x03\x00\x91\xe3\x12\x00\x91\x1a\x06\x40\xf9\x40\x03\x3f\xd6\xff\x43\x02\x91\x94\x07\xff\x17\xff\x43\x02\x91\xe2\x03\x15\xaa\xe3\x03\x17\xaa\x8e\x07\xff\x17'
    PH_BYTES='\x34\xfd\x26\x00\x00\x00\x00\x00\x34\xfd\x26\x00\x00\x00\x00\x00'
    H1_DONE="$C_H1_DONE"; H2_DONE="$C_H2_DONE"; H3_DONE="$C_H3_DONE"; H4_DONE="$C_H4_DONE"; H5_DONE="$C_H5_DONE"
    T1_DONE="$C_T1_DONE"; T2_DONE="$C_T2_DONE"; T3_DONE="$C_T3_DONE"; T4_DONE="$C_T4_DONE"; T5_DONE="$C_T5_DONE"; PH_DONE="$C_PH_DONE"
  elif [ "$cur_h1" = "$B_H1_DONE" ] && [ "$cur_h2" = "$B_H2_DONE" ] && [ "$cur_h3" = "$B_H3_DONE" ] && [ "$cur_h4" = "$B_H4_DONE" ] && [ "$cur_h5" = "$H5_ORIG" ] && [ "$cur_ph" = "$B_PH_V6" ]; then
    upgrade_mode="t5"
    base_kind="mfev-v6(0x26fd30)"
    T1_OFF=3308576; T2_OFF=3308544; T3_OFF=3308704; T4_OFF=3308800; T5_OFF=3308864
    H5_BYTES='\x78\xf8\x00\x14'
    T5_BYTES='\xe9\x6f\x40\xb9\x3f\x11\x00\x71\x01\x03\x00\x54\xff\x02\x02\xf1\xc8\x02\x00\x54\xff\x06\x40\xf2\x81\x02\x00\x54\xff\x43\x02\xd1\xea\x03\x1f\xaa\x5f\x01\x17\xeb\xe2\x00\x00\x54\xab\x6a\x6a\xb8\x7f\x45\x00\x71\x80\x01\x00\x54\xeb\x6b\x2a\xb8\x4a\x11\x00\x91\xf9\xff\xff\x17\x2b\x02\x80\x52\xeb\x6b\x37\xb8\xe2\x03\x00\x91\xe3\x12\x00\x91\x1a\x06\x40\xf9\x40\x03\x3f\xd6\xff\x43\x02\x91\x74\x07\xff\x17\xff\x43\x02\x91\xe2\x03\x15\xaa\xe3\x03\x17\xaa\x6e\x07\xff\x17'
    PH_BYTES='\xb4\xfd\x26\x00\x00\x00\x00\x00\xb4\xfd\x26\x00\x00\x00\x00\x00'
    H1_DONE="$B_H1_DONE"; H2_DONE="$B_H2_DONE"; H3_DONE="$B_H3_DONE"; H4_DONE="$B_H4_DONE"; H5_DONE="$B_H5_DONE"
    T1_DONE="$B_T1_DONE"; T2_DONE="$B_T2_DONE"; T3_DONE="$B_T3_DONE"; T4_DONE="$B_T4_DONE"; T5_DONE="$B_T5_DONE"; PH_DONE="$B_PH_DONE"
  elif [ "$cur_h1" = "$A_H1_DONE" ] && [ "$cur_h2" = "$A_H2_DONE" ] && [ "$cur_h3" = "$A_H3_DONE" ] && [ "$cur_h4" = "$A_H4_DONE" ] && [ "$cur_h5" = "$H5_ORIG" ] && [ "$cur_ph" = "$A_PH_V6" ]; then
    upgrade_mode="t5"
    base_kind="stock-v6(0x26fc50)"
    T1_OFF=3308320; T2_OFF=3308448; T3_OFF=3308480; T4_OFF=3308576; T5_OFF=3308640
    H5_BYTES='\x40\xf8\x00\x14'
    T5_BYTES='\xe9\x6f\x40\xb9\x3f\x11\x00\x71\x01\x03\x00\x54\xff\x02\x02\xf1\xc8\x02\x00\x54\xff\x06\x40\xf2\x81\x02\x00\x54\xff\x43\x02\xd1\xea\x03\x1f\xaa\x5f\x01\x17\xeb\xe2\x00\x00\x54\xab\x6a\x6a\xb8\x7f\x45\x00\x71\x80\x01\x00\x54\xeb\x6b\x2a\xb8\x4a\x11\x00\x91\xf9\xff\xff\x17\x2b\x02\x80\x52\xeb\x6b\x37\xb8\xe2\x03\x00\x91\xe3\x12\x00\x91\x1a\x06\x40\xf9\x40\x03\x3f\xd6\xff\x43\x02\x91\xac\x07\xff\x17\xff\x43\x02\x91\xe2\x03\x15\xaa\xe3\x03\x17\xaa\xa6\x07\xff\x17'
    PH_BYTES='\xd4\xfc\x26\x00\x00\x00\x00\x00\xd4\xfc\x26\x00\x00\x00\x00\x00'
    H1_DONE="$A_H1_DONE"; H2_DONE="$A_H2_DONE"; H3_DONE="$A_H3_DONE"; H4_DONE="$A_H4_DONE"; H5_DONE="$A_H5_DONE"
    T1_DONE="$A_T1_DONE"; T2_DONE="$A_T2_DONE"; T3_DONE="$A_T3_DONE"; T4_DONE="$A_T4_DONE"; T5_DONE="$A_T5_DONE"; PH_DONE="$A_PH_DONE"
  elif [ "$ENABLE_CHI_PATCH" = "t5_only" ]; then
    echo "SKIP CHI T5 patch: unrecognized base (ph=$cur_ph h5=$cur_h5)"
    return 0
  elif [ "$cur_h1" = "$B_H1_DONE" ] && [ "$cur_h2" = "$B_H2_DONE" ] && [ "$cur_h3" = "$B_H3_DONE" ] && [ "$cur_h4" = "$H4_ORIG" ] && [ "$cur_h5" = "$H5_ORIG" ] && [ "$cur_ph" = "$B_PH_V5" ]; then
    upgrade_mode="t4t5"
    base_kind="mfev-v5(0x26fcec)"
    T1_OFF=3308576; T2_OFF=3308544; T3_OFF=3308704; T4_OFF=3308800; T5_OFF=3308864
    H4_BYTES='\xab\xdb\x00\x14'
    H5_BYTES='\x78\xf8\x00\x14'
    T4_BYTES='\xbf\x4a\x00\xf1\xcb\x8a\xe4\x54\x8c\xe6\xe4\x54\xf6\x6f\x40\xb9\xdf\x12\x00\x71\x21\xe6\xe4\x54\xba\x00\x00\x10\x50\x24\xff\x17\x21\x00\x00\x00\xc0\x0c\x00\x00\x90\x09\x00\x00\x00\x00\x00\x00'
    T5_BYTES='\xe9\x6f\x40\xb9\x3f\x11\x00\x71\x01\x03\x00\x54\xff\x02\x02\xf1\xc8\x02\x00\x54\xff\x06\x40\xf2\x81\x02\x00\x54\xff\x43\x02\xd1\xea\x03\x1f\xaa\x5f\x01\x17\xeb\xe2\x00\x00\x54\xab\x6a\x6a\xb8\x7f\x45\x00\x71\x80\x01\x00\x54\xeb\x6b\x2a\xb8\x4a\x11\x00\x91\xf9\xff\xff\x17\x2b\x02\x80\x52\xeb\x6b\x37\xb8\xe2\x03\x00\x91\xe3\x12\x00\x91\x1a\x06\x40\xf9\x40\x03\x3f\xd6\xff\x43\x02\x91\x74\x07\xff\x17\xff\x43\x02\x91\xe2\x03\x15\xaa\xe3\x03\x17\xaa\x6e\x07\xff\x17'
    PH_BYTES='\xb4\xfd\x26\x00\x00\x00\x00\x00\xb4\xfd\x26\x00\x00\x00\x00\x00'
    H1_DONE="$B_H1_DONE"; H2_DONE="$B_H2_DONE"; H3_DONE="$B_H3_DONE"; H4_DONE="$B_H4_DONE"; H5_DONE="$B_H5_DONE"
    T1_DONE="$B_T1_DONE"; T2_DONE="$B_T2_DONE"; T3_DONE="$B_T3_DONE"; T4_DONE="$B_T4_DONE"; T5_DONE="$B_T5_DONE"; PH_DONE="$B_PH_DONE"
  elif [ "$cur_h1" = "$A_H1_DONE" ] && [ "$cur_h2" = "$A_H2_DONE" ] && [ "$cur_h3" = "$A_H3_DONE" ] && [ "$cur_h4" = "$H4_ORIG" ] && [ "$cur_h5" = "$H5_ORIG" ] && [ "$cur_ph" = "$A_PH_V5" ]; then
    upgrade_mode="t4t5"
    base_kind="stock-v5(0x26fc0c)"
    T1_OFF=3308320; T2_OFF=3308448; T3_OFF=3308480; T4_OFF=3308576; T5_OFF=3308640
    H4_BYTES='\x73\xdb\x00\x14'
    H5_BYTES='\x40\xf8\x00\x14'
    T4_BYTES='\xbf\x4a\x00\xf1\xcb\x91\xe4\x54\x8c\xed\xe4\x54\xf6\x6f\x40\xb9\xdf\x12\x00\x71\x21\xed\xe4\x54\xba\x00\x00\x10\x88\x24\xff\x17\x21\x00\x00\x00\xc0\x0c\x00\x00\x90\x09\x00\x00\x00\x00\x00\x00'
    T5_BYTES='\xe9\x6f\x40\xb9\x3f\x11\x00\x71\x01\x03\x00\x54\xff\x02\x02\xf1\xc8\x02\x00\x54\xff\x06\x40\xf2\x81\x02\x00\x54\xff\x43\x02\xd1\xea\x03\x1f\xaa\x5f\x01\x17\xeb\xe2\x00\x00\x54\xab\x6a\x6a\xb8\x7f\x45\x00\x71\x80\x01\x00\x54\xeb\x6b\x2a\xb8\x4a\x11\x00\x91\xf9\xff\xff\x17\x2b\x02\x80\x52\xeb\x6b\x37\xb8\xe2\x03\x00\x91\xe3\x12\x00\x91\x1a\x06\x40\xf9\x40\x03\x3f\xd6\xff\x43\x02\x91\xac\x07\xff\x17\xff\x43\x02\x91\xe2\x03\x15\xaa\xe3\x03\x17\xaa\xa6\x07\xff\x17'
    PH_BYTES='\xd4\xfc\x26\x00\x00\x00\x00\x00\xd4\xfc\x26\x00\x00\x00\x00\x00'
    H1_DONE="$A_H1_DONE"; H2_DONE="$A_H2_DONE"; H3_DONE="$A_H3_DONE"; H4_DONE="$A_H4_DONE"; H5_DONE="$A_H5_DONE"
    T1_DONE="$A_T1_DONE"; T2_DONE="$A_T2_DONE"; T3_DONE="$A_T3_DONE"; T4_DONE="$A_T4_DONE"; T5_DONE="$A_T5_DONE"; PH_DONE="$A_PH_DONE"
  else
    if [ "$cur_h1" != "$H1_ORIG" ] || [ "$cur_h2" != "$H2_ORIG" ] || [ "$cur_h3" != "$H3_ORIG" ] || [ "$cur_h4" != "$H4_ORIG" ] || [ "$cur_h5" != "$H5_ORIG" ]; then
      echo "SKIP CHI patch: signature mismatch (h1=$cur_h1 h2=$cur_h2 h3=$cur_h3 h4=$cur_h4 h5=$cur_h5 ph=$cur_ph)"
      return 1
    fi

    case "$cur_ph" in
      "$PH_STOCK")
        base_kind="stock(0x26fb10)"
        T1_OFF=3308320; T2_OFF=3308448; T3_OFF=3308480; T4_OFF=3308576; T5_OFF=3308640
        H1_BYTES='\x23\xc6\x00\x14'; H2_BYTES='\x76\xdb\x00\x14'; H3_BYTES='\xb3\x1d\x07\x14'; H4_BYTES='\x73\xdb\x00\x14'; H5_BYTES='\x40\xf8\x00\x14'
        T1_BYTES='\xf0\x6f\x40\xb9\x1f\x12\x00\x71\xe0\x00\x00\x54\x1f\x3a\x00\x71\xc1\x02\x00\x54\x3f\x73\x00\xf1\x23\x01\x00\x54\x10\x08\xa8\x52\x05\x00\x00\x14\x3f\x73\x00\xf1\xa3\x00\x00\x54\xf0\x24\x86\x52\x10\xf0\xa7\x72\xf0\x16\x00\xb9\xf0\x1a\x00\xb9\xe0\x2f\x40\xf9\xff\x43\x00\xd1\x90\x2e\x81\x52\x90\x45\xa0\x72\xf0\x03\x00\xb9\x01\x01\x80\x52\xe1\x00\xa0\x72\xe2\x03\x00\x91\x83\x00\x80\x52\xc0\x02\x3f\xd6\xff\x43\x00\x91\xe2\x03\x17\xaa\xc3\x39\xff\x17'
        T2_BYTES='\xff\x11\x00\x71\x60\x91\xe4\x54\xff\x39\x00\x71\x20\x91\xe4\x54\xff\x15\x00\x71\x86\x24\xff\x17'
        T3_BYTES='\x69\x07\x40\xb9\x3f\x05\x00\x71\xe1\x01\x00\x54\x69\xab\x42\x29\x0b\x98\x81\x52\x3f\x01\x0b\x6b\x61\x01\x00\x54\x8c\xe5\x80\x52\x5f\x01\x0c\x6b\x01\x01\x00\x54\x6d\x83\x04\xd1\xa9\xa9\x42\x29\x3f\x01\x0b\x6b\x81\x00\x00\x54\x0c\x32\x81\x52\x5f\x01\x0c\x6b\xbb\x01\x9b\x9a\xe0\x03\x1b\xaa\x3c\xe2\xf8\x17'
        T4_BYTES='\xbf\x4a\x00\xf1\xcb\x91\xe4\x54\x8c\xed\xe4\x54\xf6\x6f\x40\xb9\xdf\x12\x00\x71\x21\xed\xe4\x54\xba\x00\x00\x10\x88\x24\xff\x17\x21\x00\x00\x00\xc0\x0c\x00\x00\x90\x09\x00\x00\x00\x00\x00\x00'
        T5_BYTES='\xe9\x6f\x40\xb9\x3f\x11\x00\x71\x01\x03\x00\x54\xff\x02\x02\xf1\xc8\x02\x00\x54\xff\x06\x40\xf2\x81\x02\x00\x54\xff\x43\x02\xd1\xea\x03\x1f\xaa\x5f\x01\x17\xeb\xe2\x00\x00\x54\xab\x6a\x6a\xb8\x7f\x45\x00\x71\x80\x01\x00\x54\xeb\x6b\x2a\xb8\x4a\x11\x00\x91\xf9\xff\xff\x17\x2b\x02\x80\x52\xeb\x6b\x37\xb8\xe2\x03\x00\x91\xe3\x12\x00\x91\x1a\x06\x40\xf9\x40\x03\x3f\xd6\xff\x43\x02\x91\xac\x07\xff\x17\xff\x43\x02\x91\xe2\x03\x15\xaa\xe3\x03\x17\xaa\xa6\x07\xff\x17'
        PH_BYTES='\xd4\xfc\x26\x00\x00\x00\x00\x00\xd4\xfc\x26\x00\x00\x00\x00\x00'
        H1_DONE="$A_H1_DONE"; H2_DONE="$A_H2_DONE"; H3_DONE="$A_H3_DONE"; H4_DONE="$A_H4_DONE"; H5_DONE="$A_H5_DONE"
        T1_DONE="$A_T1_DONE"; T2_DONE="$A_T2_DONE"; T3_DONE="$A_T3_DONE"; T4_DONE="$A_T4_DONE"; T5_DONE="$A_T5_DONE"; PH_DONE="$A_PH_DONE"
        ;;
      "$PH_MFEV")
        base_kind="mfev(0x26fb84)"
        T1_OFF=3308576; T2_OFF=3308544; T3_OFF=3308704; T4_OFF=3308800; T5_OFF=3308864
        H1_BYTES='\x63\xc6\x00\x14'; H2_BYTES='\x8e\xdb\x00\x14'; H3_BYTES='\xeb\x1d\x07\x14'; H4_BYTES='\xab\xdb\x00\x14'; H5_BYTES='\x78\xf8\x00\x14'
        T1_BYTES='\xf0\x6f\x40\xb9\x1f\x12\x00\x71\xe0\x00\x00\x54\x1f\x3a\x00\x71\xc1\x02\x00\x54\x3f\x73\x00\xf1\x23\x01\x00\x54\x10\x08\xa8\x52\x05\x00\x00\x14\x3f\x73\x00\xf1\xa3\x00\x00\x54\xf0\x24\x86\x52\x10\xf0\xa7\x72\xf0\x16\x00\xb9\xf0\x1a\x00\xb9\xe0\x2f\x40\xf9\xff\x43\x00\xd1\x90\x2e\x81\x52\x90\x45\xa0\x72\xf0\x03\x00\xb9\x01\x01\x80\x52\xe1\x00\xa0\x72\xe2\x03\x00\x91\x83\x00\x80\x52\xc0\x02\x3f\xd6\xff\x43\x00\x91\xe2\x03\x17\xaa\x83\x39\xff\x17'
        T2_BYTES='\xff\x11\x00\x71\x60\x8e\xe4\x54\xff\x39\x00\x71\x20\x8e\xe4\x54\xff\x15\x00\x71\x6e\x24\xff\x17'
        T3_BYTES='\x69\x07\x40\xb9\x3f\x05\x00\x71\xe1\x01\x00\x54\x69\xab\x42\x29\x0b\x98\x81\x52\x3f\x01\x0b\x6b\x61\x01\x00\x54\x8c\xe5\x80\x52\x5f\x01\x0c\x6b\x01\x01\x00\x54\x6d\x83\x04\xd1\xa9\xa9\x42\x29\x3f\x01\x0b\x6b\x81\x00\x00\x54\x0c\x32\x81\x52\x5f\x01\x0c\x6b\xbb\x01\x9b\x9a\xe0\x03\x1b\xaa\x04\xe2\xf8\x17'
        T4_BYTES='\xbf\x4a\x00\xf1\xcb\x8a\xe4\x54\x8c\xe6\xe4\x54\xf6\x6f\x40\xb9\xdf\x12\x00\x71\x21\xe6\xe4\x54\xba\x00\x00\x10\x50\x24\xff\x17\x21\x00\x00\x00\xc0\x0c\x00\x00\x90\x09\x00\x00\x00\x00\x00\x00'
        T5_BYTES='\xe9\x6f\x40\xb9\x3f\x11\x00\x71\x01\x03\x00\x54\xff\x02\x02\xf1\xc8\x02\x00\x54\xff\x06\x40\xf2\x81\x02\x00\x54\xff\x43\x02\xd1\xea\x03\x1f\xaa\x5f\x01\x17\xeb\xe2\x00\x00\x54\xab\x6a\x6a\xb8\x7f\x45\x00\x71\x80\x01\x00\x54\xeb\x6b\x2a\xb8\x4a\x11\x00\x91\xf9\xff\xff\x17\x2b\x02\x80\x52\xeb\x6b\x37\xb8\xe2\x03\x00\x91\xe3\x12\x00\x91\x1a\x06\x40\xf9\x40\x03\x3f\xd6\xff\x43\x02\x91\x74\x07\xff\x17\xff\x43\x02\x91\xe2\x03\x15\xaa\xe3\x03\x17\xaa\x6e\x07\xff\x17'
        PH_BYTES='\xb4\xfd\x26\x00\x00\x00\x00\x00\xb4\xfd\x26\x00\x00\x00\x00\x00'
        H1_DONE="$B_H1_DONE"; H2_DONE="$B_H2_DONE"; H3_DONE="$B_H3_DONE"; H4_DONE="$B_H4_DONE"; H5_DONE="$B_H5_DONE"
        T1_DONE="$B_T1_DONE"; T2_DONE="$B_T2_DONE"; T3_DONE="$B_T3_DONE"; T4_DONE="$B_T4_DONE"; T5_DONE="$B_T5_DONE"; PH_DONE="$B_PH_DONE"
        ;;
      *) echo "SKIP CHI patch: unexpected PH[2] sizes ($cur_ph)"; return 1 ;;
    esac
  fi

  # Ensure target trampoline area is zeroed
  case "$upgrade_mode" in
    t5)
      z5=$(hex_at "$CHI_DST" "$T5_OFF" 116)
      case "$z5" in *[!0]*) echo "SKIP CHI patch: T5 cave not zeroed"; return 1 ;; esac
      ;;
    t4t5)
      z4=$(hex_at "$CHI_DST" "$T4_OFF" 48)
      z5=$(hex_at "$CHI_DST" "$T5_OFF" 116)
      case "$z4$z5" in *[!0]*) echo "SKIP CHI patch: T4/T5 cave not zeroed"; return 1 ;; esac
      ;;
    full)
      z1=$(hex_at "$CHI_DST" "$T1_OFF" 112)
      z2=$(hex_at "$CHI_DST" "$T2_OFF" 24)
      z3=$(hex_at "$CHI_DST" "$T3_OFF" 76)
      z4=$(hex_at "$CHI_DST" "$T4_OFF" 48)
      z5=$(hex_at "$CHI_DST" "$T5_OFF" 116)
      case "$z1$z2$z3$z4$z5" in *[!0]*) echo "SKIP CHI patch: trampoline cave not zeroed"; return 1 ;; esac
      ;;
  esac

  # Prepare dedicated tmpfs inside PID 1 mount namespace and copy live CHI (preserves mfev if mounted).
  mkdir -p "$CHI_SAFE"
  if ! grep -q " $CHI_SAFE " /proc/1/mountinfo; then
    nsenter -t 1 -m -- mount -t tmpfs -o size=16m,mode=755 tmpfs "$CHI_SAFE" || { echo "CHI tmpfs failed"; return 1; }
  else
    nsenter -t 1 -m -- mount -o remount,rw,size=16m "$CHI_SAFE" 2>/dev/null
  fi

  WORK="$CHI_SAFE/com.qti.chi.override.so"
  WORK_TMP="$CHI_SAFE/.com.qti.chi.override.so.tmp"
  nsenter -t 1 -m -- cp -f "$CHI_DST" "$WORK_TMP" || { echo "CHI cp failed"; return 1; }

  # Apply hex-patch via PID 1 view of WORK_TMP, then atomically replace WORK.
  case "$upgrade_mode" in
    t5)
      nsenter -t 1 -m -- sh -c "
        printf '$H5_BYTES' | dd of='$WORK_TMP' bs=1 seek=3054432 count=4 conv=notrunc 2>/dev/null &&
        printf '$T5_BYTES' | dd of='$WORK_TMP' bs=1 seek=$T5_OFF count=116 conv=notrunc 2>/dev/null &&
        printf '$PH_BYTES' | dd of='$WORK_TMP' bs=1 seek=208 count=16 conv=notrunc 2>/dev/null
      " || { echo "CHI dd failed"; nsenter -t 1 -m -- rm -f "$WORK_TMP"; return 1; }
      ;;
    t4t5)
      nsenter -t 1 -m -- sh -c "
        printf '$H4_BYTES' | dd of='$WORK_TMP' bs=1 seek=3083860 count=4 conv=notrunc 2>/dev/null &&
        printf '$H5_BYTES' | dd of='$WORK_TMP' bs=1 seek=3054432 count=4 conv=notrunc 2>/dev/null &&
        printf '$T4_BYTES' | dd of='$WORK_TMP' bs=1 seek=$T4_OFF count=48 conv=notrunc 2>/dev/null &&
        printf '$T5_BYTES' | dd of='$WORK_TMP' bs=1 seek=$T5_OFF count=116 conv=notrunc 2>/dev/null &&
        printf '$PH_BYTES' | dd of='$WORK_TMP' bs=1 seek=208 count=16 conv=notrunc 2>/dev/null
      " || { echo "CHI dd failed"; nsenter -t 1 -m -- rm -f "$WORK_TMP"; return 1; }
      ;;
    full)
      nsenter -t 1 -m -- sh -c "
        printf '$H1_BYTES' | dd of='$WORK_TMP' bs=1 seek=3105428 count=4 conv=notrunc 2>/dev/null &&
        printf '$H2_BYTES' | dd of='$WORK_TMP' bs=1 seek=3083720 count=4 conv=notrunc 2>/dev/null &&
        printf '$H3_BYTES' | dd of='$WORK_TMP' bs=1 seek=1443060 count=4 conv=notrunc 2>/dev/null &&
        printf '$H4_BYTES' | dd of='$WORK_TMP' bs=1 seek=3083860 count=4 conv=notrunc 2>/dev/null &&
        printf '$H5_BYTES' | dd of='$WORK_TMP' bs=1 seek=3054432 count=4 conv=notrunc 2>/dev/null &&
        printf '$T1_BYTES' | dd of='$WORK_TMP' bs=1 seek=$T1_OFF count=112 conv=notrunc 2>/dev/null &&
        printf '$T2_BYTES' | dd of='$WORK_TMP' bs=1 seek=$T2_OFF count=24 conv=notrunc 2>/dev/null &&
        printf '$T3_BYTES' | dd of='$WORK_TMP' bs=1 seek=$T3_OFF count=76 conv=notrunc 2>/dev/null &&
        printf '$T4_BYTES' | dd of='$WORK_TMP' bs=1 seek=$T4_OFF count=48 conv=notrunc 2>/dev/null &&
        printf '$T5_BYTES' | dd of='$WORK_TMP' bs=1 seek=$T5_OFF count=116 conv=notrunc 2>/dev/null &&
        printf '$PH_BYTES' | dd of='$WORK_TMP' bs=1 seek=208 count=16 conv=notrunc 2>/dev/null
      " || { echo "CHI dd failed"; nsenter -t 1 -m -- rm -f "$WORK_TMP"; return 1; }
      ;;
  esac

  v_h1=$(hex_at "$WORK_TMP" 3105424 16)
  v_h2=$(hex_at "$WORK_TMP" 3083716 16)
  v_h3=$(hex_at "$WORK_TMP" 1443056 12)
  v_h4=$(hex_at "$WORK_TMP" 3083856 12)
  v_h5=$(hex_at "$WORK_TMP" 3054424 20)
  v_t1=$(hex_at "$WORK_TMP" "$T1_OFF" 112)
  v_t2=$(hex_at "$WORK_TMP" "$T2_OFF" 24)
  v_t3=$(hex_at "$WORK_TMP" "$T3_OFF" 76)
  v_t4=$(hex_at "$WORK_TMP" "$T4_OFF" 48)
  v_t5=$(hex_at "$WORK_TMP" "$T5_OFF" 116)
  v_ph=$(hex_at "$WORK_TMP" 208 16)
  if [ "$v_h1" != "$H1_DONE" ] || [ "$v_h2" != "$H2_DONE" ] || [ "$v_h3" != "$H3_DONE" ] || [ "$v_h4" != "$H4_DONE" ] || [ "$v_h5" != "$H5_DONE" ] || [ "$v_t1" != "$T1_DONE" ] || [ "$v_t2" != "$T2_DONE" ] || [ "$v_t3" != "$T3_DONE" ] || [ "$v_t4" != "$T4_DONE" ] || [ "$v_t5" != "$T5_DONE" ] || [ "$v_ph" != "$PH_DONE" ]; then
    echo "CHI verify failed (h1=$v_h1 h2=$v_h2 h3=$v_h3 h4=$v_h4 h5=$v_h5 ph=$v_ph)"
    nsenter -t 1 -m -- rm -f "$WORK_TMP"
    return 1
  fi

  nsenter -t 1 -m -- sh -c "
    chown 0:0 '$WORK_TMP' && chmod 0644 '$WORK_TMP' && (chcon u:object_r:vendor_file:s0 '$WORK_TMP' 2>/dev/null || true) &&
    mv -f '$WORK_TMP' '$WORK' &&
    if grep -q ' $CHI_DST ' /proc/1/mountinfo; then umount -l '$CHI_DST'; fi &&
    mount --bind '$WORK' '$CHI_DST' &&
    (mount -o remount,bind,ro '$CHI_DST' 2>/dev/null || true)
  " || { echo "CHI bind failed"; return 1; }

  echo "CHI patched OK (v7, $upgrade_mode) from $base_kind sha=$(nsenter -t 1 -m -- sha256sum "$CHI_DST" | awk '{print $1}')"
  RESTART_CAM=1
}

patch_one_lf() {
  LABEL="$1"; DST="$2"; OFF="$3"; CNT="$4"
  ORIG_HEX="$5"; DONE_HEX="$6"; PATCH_BYTES="$7"
  G1_OFF="$8"; G1_LEN="$9"; G1_HEX="${10}"
  G2_OFF="${11}"; G2_LEN="${12}"; G2_HEX="${13}"
  G3_OFF="${14}"; G3_LEN="${15}"; G3_HEX="${16}"

  [ -s "$DST" ] || { echo "$LABEL missing at $DST"; return 0; }
  cur=$(hex_at "$DST" "$OFF" "$CNT")
  if [ "$cur" = "$DONE_HEX" ]; then
    echo "$LABEL already patched (3264x2448) sha=$(nsenter -t 1 -m -- sha256sum "$DST" | awk '{print $1}')"
    return 0
  fi
  if [ "$cur" != "$ORIG_HEX" ]; then
    echo "SKIP $LABEL patch: site mismatch (got=$cur)"
    return 1
  fi
  g1=$(hex_at "$DST" "$G1_OFF" "$G1_LEN")
  g2=$(hex_at "$DST" "$G2_OFF" "$G2_LEN")
  if [ "$g1" != "$G1_HEX" ] || [ "$g2" != "$G2_HEX" ]; then
    echo "SKIP $LABEL patch: rodata quad mismatch (g1=$g1 g2=$g2)"
    return 1
  fi
  if [ -n "$G3_OFF" ]; then
    g3=$(hex_at "$DST" "$G3_OFF" "$G3_LEN")
    if [ "$g3" != "$G3_HEX" ]; then
      echo "SKIP $LABEL patch: trailing guard mismatch (g3=$g3)"
      return 1
    fi
  fi

  mkdir -p "$LF_SAFE"
  if ! grep -q " $LF_SAFE " /proc/1/mountinfo; then
    nsenter -t 1 -m -- mount -t tmpfs -o size=4m,mode=755 tmpfs "$LF_SAFE" || { echo "$LABEL tmpfs failed"; return 1; }
  else
    nsenter -t 1 -m -- mount -o remount,rw,size=4m "$LF_SAFE" 2>/dev/null
  fi

  BASE_NAME=$(basename "$DST")
  WORK="$LF_SAFE/$BASE_NAME"
  WORK_TMP="$LF_SAFE/.$BASE_NAME.tmp"
  nsenter -t 1 -m -- cp -f "$DST" "$WORK_TMP" || { echo "$LABEL cp failed"; return 1; }
  nsenter -t 1 -m -- sh -c "printf '$PATCH_BYTES' | dd of='$WORK_TMP' bs=1 seek=$OFF count=$CNT conv=notrunc 2>/dev/null" || {
    echo "$LABEL dd failed"; nsenter -t 1 -m -- rm -f "$WORK_TMP"; return 1;
  }
  v=$(hex_at "$WORK_TMP" "$OFF" "$CNT")
  if [ "$v" != "$DONE_HEX" ]; then
    echo "$LABEL verify failed (got=$v)"
    nsenter -t 1 -m -- rm -f "$WORK_TMP"
    return 1
  fi

  nsenter -t 1 -m -- sh -c "
    chown 0:0 '$WORK_TMP' && chmod 0644 '$WORK_TMP' && (chcon u:object_r:vendor_file:s0 '$WORK_TMP' 2>/dev/null || true) &&
    mv -f '$WORK_TMP' '$WORK' &&
    if grep -q ' $DST ' /proc/1/mountinfo; then umount -l '$DST'; fi &&
    mount --bind '$WORK' '$DST' &&
    (mount -o remount,bind,ro '$DST' 2>/dev/null || true)
  " || { echo "$LABEL bind failed"; return 1; }

  echo "$LABEL patched OK (3264x2448) sha=$(nsenter -t 1 -m -- sha256sum "$DST" | awk '{print $1}')"
  RESTART_CAM=1
}

patch_and_bind_livefocus() {
  # liblivefocus_preview_engine.so R8Param ctor @ 0x04d0e8 (20 B -> 0x30fb0 / 0x30f90)
  patch_one_lf "LFP" "$LFP_DST" 315624 20 \
    "2affff90018800ad4155c03d2affff90420dc13d" \
    "0afffff0018800ad41edc33d0afffff042e5c33d" \
    '\x0a\xff\xff\xf0\x01\x88\x00\xad\x41\xed\xc3\x3d\x0a\xff\xff\xf0\x42\xe5\xc3\x3d' \
    200624 16 "c00c0000c00c0000c00c000090090000" \
    200592 16 "900900002c070000e205000090090000" \
    315644 8  "0afffff0039001ad"

  # liblivefocus_capture_engine.so R8Param ctor @ 0x046664 (24 B -> 0x28210 / 0x28200)
  patch_one_lf "LFC" "$LFC_DST" 288356 24 \
    "0affffd0018800ad41c1c03d0affffd04241c13d0affffd0" \
    "0affffd0018800ad4185c03d0affffd04281c03d0affffd0" \
    '\x0a\xff\xff\xd0\x01\x88\x00\xad\x41\x85\xc0\x3d\x0a\xff\xff\xd0\x42\x81\xc0\x3d\x0a\xff\xff\xd0' \
    164368 16 "c00c0000c00c0000c00c000090090000" \
    164352 16 "900900002c070000e205000090090000" \
    "" "" ""
}

if [ "$ENABLE_CHI_PATCH" = "1" ] || [ "$ENABLE_CHI_PATCH" = "t5_only" ]; then
  patch_and_bind_chi
else
  echo "CHI patch skipped (ENABLE_CHI_PATCH=$ENABLE_CHI_PATCH)"
fi

patch_and_bind_livefocus

if [ "$RESTART_CAM" = "1" ]; then
  OLD_P=$(pidof vendor.samsung.hardware.camera.provider@4.0-service_64 2>/dev/null)
  OLD_C=$(pidof cameraserver 2>/dev/null)
  [ -n "$OLD_P" ] && kill "$OLD_P" 2>/dev/null
  sleep 1
  [ -n "$OLD_C" ] && kill "$OLD_C" 2>/dev/null
  sleep 2
  echo "Camera provider restarted (old=$OLD_P/$OLD_C new=$(pidof vendor.samsung.hardware.camera.provider@4.0-service_64 2>/dev/null)/$(pidof cameraserver 2>/dev/null))"
fi

if [ -s "$MODDIR/files/libvdis_interface.so" ] && [ -d /data/vendor/camera ] && [ -f "$MODDIR/files/hlock.conf" ]; then
  if [ ! -f /data/vendor/camera/hlock.conf ]; then
    cp "$MODDIR/files/hlock.conf" /data/vendor/camera/hlock.conf
  fi
  chown camera:camera /data/vendor/camera/hlock.conf 2>/dev/null
  chmod 0644 /data/vendor/camera/hlock.conf 2>/dev/null
  chcon u:object_r:vendor_camera_data_file:s0 /data/vendor/camera/hlock.conf 2>/dev/null
  echo "hlock.conf ok"
fi

boosted=0
miss_cnt=0
sg4=""; sm4=""; sg7=""; sm7=""

ensure_boost() {
  reapplied=0
  for c in 4 7; do
    P=/sys/devices/system/cpu/cpu$c/cpufreq
    [ -r "$P/cpuinfo_max_freq" ] || continue
    cur_g=$(cat "$P/scaling_governor" 2>/dev/null)
    cur_m=$(cat "$P/scaling_max_freq" 2>/dev/null)
    hw_m=$(cat "$P/cpuinfo_max_freq" 2>/dev/null)
    avail=$(cat "$P/scaling_available_governors" 2>/dev/null)
    case "$hw_m" in ""|*[!0-9]*) continue ;; esac
    need_g=0; need_m=0
    if echo "$avail" | grep -qw schedutil && [ "$cur_g" != "schedutil" ]; then need_g=1; fi
    if [ "$cur_m" != "$hw_m" ]; then need_m=1; fi
    if [ "$need_g" = "1" ] || [ "$need_m" = "1" ]; then
      if [ "$c" = "4" ]; then
        [ "$need_g" = "1" ] && sg4="$cur_g"
        [ "$need_m" = "1" ] && sm4="$cur_m"
      else
        [ "$need_g" = "1" ] && sg7="$cur_g"
        [ "$need_m" = "1" ] && sm7="$cur_m"
      fi
      chmod 644 "$P/scaling_governor" "$P/scaling_max_freq" 2>/dev/null
      [ "$need_g" = "1" ] && echo schedutil > "$P/scaling_governor" 2>/dev/null
      [ "$need_m" = "1" ] && echo "$hw_m" > "$P/scaling_max_freq" 2>/dev/null
      reapplied=1
    fi
  done
  if [ "$reapplied" = "1" ]; then
    echo "$(date +%T) boost ON/REAPPLY (saved cpu4=${sg4:-keep}/${sm4:-keep} cpu7=${sg7:-keep}/${sm7:-keep})"
    boosted=1
  fi
}

restore_boost() {
  [ "$boosted" = "1" ] || return 0
  for c in 4 7; do
    P=/sys/devices/system/cpu/cpu$c/cpufreq
    [ -d "$P" ] || continue
    if [ "$c" = "4" ]; then og="$sg4"; om="$sm4"; else og="$sg7"; om="$sm7"; fi
    chmod 644 "$P/scaling_governor" "$P/scaling_max_freq" 2>/dev/null
    [ -n "$og" ] && echo "$og" > "$P/scaling_governor" 2>/dev/null
    [ -n "$om" ] && echo "$om" > "$P/scaling_max_freq" 2>/dev/null
  done
  echo "$(date +%T) boost OFF (restored cpu4=${sg4:-keep}/${sm4:-keep} cpu7=${sg7:-keep}/${sm7:-keep})"
  boosted=0; sg4=""; sm4=""; sg7=""; sm7=""
}

is_cam_fg() {
  for p in $1; do
    adj=$(cat "/proc/$p/oom_score_adj" 2>/dev/null)
    case "$adj" in ""|*[!0-9-]*) adj=999 ;; esac
    [ "$adj" -le 200 ] && return 0
  done
  return 1
}

echo "watching $PKG (boost gated by $STATE/enable_boost, default OFF)"
while true; do
  [ -d "$MODDIR" ] && [ ! -f "$MODDIR/disable" ] && [ ! -f "$MODDIR/remove" ] || { restore_boost; exit 0; }
  if [ ! -f "$STATE/enable_boost" ]; then
    [ "$boosted" = "1" ] && { restore_boost; miss_cnt=0; }
    sleep 5
    continue
  fi
  pids=$(pidof $PKG 2>/dev/null)
  if [ -n "$pids" ] && is_cam_fg "$pids"; then
    miss_cnt=0
    ensure_boost
  elif [ "$boosted" = "1" ]; then
    miss_cnt=$((miss_cnt + 1))
    [ "$miss_cnt" -ge 3 ] && { restore_boost; miss_cnt=0; }
  fi
  sleep 1
done
