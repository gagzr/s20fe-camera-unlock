#!/system/bin/sh
# s20fe_camera v0.6-test service:
# - Clears boot_fail
# - Applies idempotent com.qti.chi.override.so 3x Telephoto hex-patch on a private tmpfs
#   in PID 1 mount namespace (after ALL post-fs-data.sh scripts, including expertraw_rom_sim,
#   have completed), detaching any prior shared:45 bind mount before mounting on /vendor.
#   Fixes for ChiCameraType == 4 (Camera 52, Pro Tele) and 14 (Camera 21, Portrait 3x):
#     1) availableMinDigitalZoomList[5..6] = 3.0f
#     2) ANDROID_JPEG_MAX_SIZE (0x70008) = 36440436 (matches ProYuv2Jpeg TotalSize)
#     3) "Special supported size" filter allows ChiCameraType 4 and 14 alongside 5 (exposes 4032x3024 JPEG)
#   Fix for Portrait Video 3x (HI847 Camera 52):
#     4) FindBestSensorMode() redirects HI847 modeIndex:1 (3264x1836) -> modeIndex:0 (3264x2448)
#        to avoid frame error / SIGABRT under Pipeline[VideoBeauty]
# - Ensures hlock.conf permissions
# - Foreground-only cpu4/cpu7 boost watcher (gated by /data/adb/s20fe_camera/enable_boost, default OFF)
MODDIR=${0%/*}
STATE=/data/adb/s20fe_camera
PKG=com.sec.android.app.camera
CHI_SAFE=/dev/s20fe_chi_safe
CHI_DST=/vendor/lib64/hw/com.qti.chi.override.so

until [ "$(getprop sys.boot_completed)" = "1" ]; do sleep 2; done

mkdir -p "$STATE"
echo 0 > "$STATE/boot_fail"
exec > "$STATE/service.log" 2>&1
echo "=== s20fe_camera v0.6-test service $(date) ==="

hex_at() { nsenter -t 1 -m -- sh -c "dd if='$1' bs=1 skip='$2' count='$3' 2>/dev/null | od -v -An -tx1 | tr -d ' \n'"; }

patch_and_bind_chi() {
  [ -s "$CHI_DST" ] || { echo "CHI missing at $CHI_DST"; return 0; }

  H1_ORIG="960640f9e20317aae15341b9e30319aa"
  H2_ORIG="ef6f40b9ff150071a1020054f66b40b9"
  H3_ORIG="b01a0794e0031baaf44f50a9"
  PH_STOCK="10fb26000000000010fb260000000000"
  PH_MFEV="84fb26000000000084fb260000000000"

  # stock -> tele+p3x+pv3x v4 (T1 @ 0x327b20 [92B], T2 @ 0x327b80 [24B], T3 @ 0x327ba0 [76B], PH[2] = 0x26fbf0)
  A_H1_DONE="960640f923c60014e15341b9e30319aa"
  A_H2_DONE="ef6f40b96edb0014a1020054f66b40b9"
  A_H3_DONE="b01a0794ab1d0714f44f50a9"
  A_T1_DONE="f06f40b91f120071600000541f3a0071210200543f7300f1830000541008a852f01600b9f01a00b9e02f40f9ff4300d1902e81529045a072f00300b901018052e100a072e203009183008052c0023fd6ff430091e20317aac839ff17"
  A_T2_DONE="ff1100716092e454ff3900712092e454ff1500718e24ff17"
  A_T3_DONE="690740b93f050071e101005469ab42290b9881523f010b6b610100548ce580525f010c6b010100546d8304d1a9a942293f010b6b810000540c3281525f010c6bbb019b9ae0031baa44e2f817"
  A_PH_DONE="f0fb260000000000f0fb260000000000"

  # mfev -> tele+p3x+pv3x v4 (T2 @ 0x327c00 [24B], T1 @ 0x327c20 [92B], T3 @ 0x327c80 [76B], PH[2] = 0x26fcd0)
  B_H1_DONE="960640f963c60014e15341b9e30319aa"
  B_H2_DONE="ef6f40b98edb0014a1020054f66b40b9"
  B_H3_DONE="b01a0794e31d0714f44f50a9"
  B_T1_DONE="f06f40b91f120071600000541f3a0071210200543f7300f1830000541008a852f01600b9f01a00b9e02f40f9ff4300d1902e81529045a072f00300b901018052e100a072e203009183008052c0023fd6ff430091e20317aa8839ff17"
  B_T2_DONE="ff110071608ee454ff390071208ee454ff1500716e24ff17"
  B_T3_DONE="690740b93f050071e101005469ab42290b9881523f010b6b610100548ce580525f010c6b010100546d8304d1a9a942293f010b6b810000540c3281525f010c6bbb019b9ae0031baa0ce2f817"
  B_PH_DONE="d0fc260000000000d0fc260000000000"

  cur_h1=$(hex_at "$CHI_DST" 3105424 16)
  cur_h2=$(hex_at "$CHI_DST" 3083716 16)
  cur_h3=$(hex_at "$CHI_DST" 1443056 12)
  cur_ph=$(hex_at "$CHI_DST" 208 16)

  if [ "$cur_h1" = "$B_H1_DONE" ] && [ "$cur_h2" = "$B_H2_DONE" ] && [ "$cur_h3" = "$B_H3_DONE" ] && [ "$cur_ph" = "$B_PH_DONE" ]; then
    cur_t1=$(hex_at "$CHI_DST" 3308576 92)
    cur_t2=$(hex_at "$CHI_DST" 3308544 24)
    cur_t3=$(hex_at "$CHI_DST" 3308672 76)
    if [ "$cur_t1" = "$B_T1_DONE" ] && [ "$cur_t2" = "$B_T2_DONE" ] && [ "$cur_t3" = "$B_T3_DONE" ]; then
      echo "CHI already patched (mfev+tele+p3x+pv3x v4) sha=$(sha256sum "$CHI_DST" | awk '{print $1}')"
      return 0
    fi
  fi
  if [ "$cur_h1" = "$A_H1_DONE" ] && [ "$cur_h2" = "$A_H2_DONE" ] && [ "$cur_h3" = "$A_H3_DONE" ] && [ "$cur_ph" = "$A_PH_DONE" ]; then
    cur_t1=$(hex_at "$CHI_DST" 3308320 92)
    cur_t2=$(hex_at "$CHI_DST" 3308416 24)
    cur_t3=$(hex_at "$CHI_DST" 3308448 76)
    if [ "$cur_t1" = "$A_T1_DONE" ] && [ "$cur_t2" = "$A_T2_DONE" ] && [ "$cur_t3" = "$A_T3_DONE" ]; then
      echo "CHI already patched (tele+p3x+pv3x v4) sha=$(sha256sum "$CHI_DST" | awk '{print $1}')"
      return 0
    fi
  fi

  if [ "$cur_h1" != "$H1_ORIG" ] || [ "$cur_h2" != "$H2_ORIG" ] || [ "$cur_h3" != "$H3_ORIG" ]; then
    echo "SKIP CHI patch: signature mismatch (h1=$cur_h1 h2=$cur_h2 h3=$cur_h3 ph=$cur_ph)"
    return 1
  fi

  case "$cur_ph" in
    "$PH_STOCK")
      base_kind="stock(0x26fb10)"
      T1_OFF=3308320; T2_OFF=3308416; T3_OFF=3308448
      H1_BYTES='\x23\xc6\x00\x14'; H2_BYTES='\x6e\xdb\x00\x14'; H3_BYTES='\xab\x1d\x07\x14'
      T1_BYTES='\xf0\x6f\x40\xb9\x1f\x12\x00\x71\x60\x00\x00\x54\x1f\x3a\x00\x71\x21\x02\x00\x54\x3f\x73\x00\xf1\x83\x00\x00\x54\x10\x08\xa8\x52\xf0\x16\x00\xb9\xf0\x1a\x00\xb9\xe0\x2f\x40\xf9\xff\x43\x00\xd1\x90\x2e\x81\x52\x90\x45\xa0\x72\xf0\x03\x00\xb9\x01\x01\x80\x52\xe1\x00\xa0\x72\xe2\x03\x00\x91\x83\x00\x80\x52\xc0\x02\x3f\xd6\xff\x43\x00\x91\xe2\x03\x17\xaa\xc8\x39\xff\x17'
      T2_BYTES='\xff\x11\x00\x71\x60\x92\xe4\x54\xff\x39\x00\x71\x20\x92\xe4\x54\xff\x15\x00\x71\x8e\x24\xff\x17'
      T3_BYTES='\x69\x07\x40\xb9\x3f\x05\x00\x71\xe1\x01\x00\x54\x69\xab\x42\x29\x0b\x98\x81\x52\x3f\x01\x0b\x6b\x61\x01\x00\x54\x8c\xe5\x80\x52\x5f\x01\x0c\x6b\x01\x01\x00\x54\x6d\x83\x04\xd1\xa9\xa9\x42\x29\x3f\x01\x0b\x6b\x81\x00\x00\x54\x0c\x32\x81\x52\x5f\x01\x0c\x6b\xbb\x01\x9b\x9a\xe0\x03\x1b\xaa\x44\xe2\xf8\x17'
      PH_BYTES='\xf0\xfb\x26\x00\x00\x00\x00\x00\xf0\xfb\x26\x00\x00\x00\x00\x00'
      H1_DONE="$A_H1_DONE"; H2_DONE="$A_H2_DONE"; H3_DONE="$A_H3_DONE"; T1_DONE="$A_T1_DONE"; T2_DONE="$A_T2_DONE"; T3_DONE="$A_T3_DONE"; PH_DONE="$A_PH_DONE"
      ;;
    "$PH_MFEV")
      base_kind="mfev(0x26fb84)"
      T1_OFF=3308576; T2_OFF=3308544; T3_OFF=3308672
      H1_BYTES='\x63\xc6\x00\x14'; H2_BYTES='\x8e\xdb\x00\x14'; H3_BYTES='\xe3\x1d\x07\x14'
      T1_BYTES='\xf0\x6f\x40\xb9\x1f\x12\x00\x71\x60\x00\x00\x54\x1f\x3a\x00\x71\x21\x02\x00\x54\x3f\x73\x00\xf1\x83\x00\x00\x54\x10\x08\xa8\x52\xf0\x16\x00\xb9\xf0\x1a\x00\xb9\xe0\x2f\x40\xf9\xff\x43\x00\xd1\x90\x2e\x81\x52\x90\x45\xa0\x72\xf0\x03\x00\xb9\x01\x01\x80\x52\xe1\x00\xa0\x72\xe2\x03\x00\x91\x83\x00\x80\x52\xc0\x02\x3f\xd6\xff\x43\x00\x91\xe2\x03\x17\xaa\x88\x39\xff\x17'
      T2_BYTES='\xff\x11\x00\x71\x60\x8e\xe4\x54\xff\x39\x00\x71\x20\x8e\xe4\x54\xff\x15\x00\x71\x6e\x24\xff\x17'
      T3_BYTES='\x69\x07\x40\xb9\x3f\x05\x00\x71\xe1\x01\x00\x54\x69\xab\x42\x29\x0b\x98\x81\x52\x3f\x01\x0b\x6b\x61\x01\x00\x54\x8c\xe5\x80\x52\x5f\x01\x0c\x6b\x01\x01\x00\x54\x6d\x83\x04\xd1\xa9\xa9\x42\x29\x3f\x01\x0b\x6b\x81\x00\x00\x54\x0c\x32\x81\x52\x5f\x01\x0c\x6b\xbb\x01\x9b\x9a\xe0\x03\x1b\xaa\x0c\xe2\xf8\x17'
      PH_BYTES='\xd0\xfc\x26\x00\x00\x00\x00\x00\xd0\xfc\x26\x00\x00\x00\x00\x00'
      H1_DONE="$B_H1_DONE"; H2_DONE="$B_H2_DONE"; H3_DONE="$B_H3_DONE"; T1_DONE="$B_T1_DONE"; T2_DONE="$B_T2_DONE"; T3_DONE="$B_T3_DONE"; PH_DONE="$B_PH_DONE"
      ;;
    *) echo "SKIP CHI patch: unexpected PH[2] sizes ($cur_ph)"; return 1 ;;
  esac

  # Ensure target trampoline area is zeroed
  z1=$(hex_at "$CHI_DST" "$T1_OFF" 92)
  z2=$(hex_at "$CHI_DST" "$T2_OFF" 24)
  z3=$(hex_at "$CHI_DST" "$T3_OFF" 76)
  case "$z1$z2$z3" in
    *[!0]*) echo "SKIP CHI patch: trampoline cave not zeroed"; return 1 ;;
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
  nsenter -t 1 -m -- sh -c "
    printf '$H1_BYTES' | dd of='$WORK_TMP' bs=1 seek=3105428 count=4 conv=notrunc 2>/dev/null &&
    printf '$H2_BYTES' | dd of='$WORK_TMP' bs=1 seek=3083720 count=4 conv=notrunc 2>/dev/null &&
    printf '$H3_BYTES' | dd of='$WORK_TMP' bs=1 seek=1443060 count=4 conv=notrunc 2>/dev/null &&
    printf '$T1_BYTES' | dd of='$WORK_TMP' bs=1 seek=$T1_OFF count=92 conv=notrunc 2>/dev/null &&
    printf '$T2_BYTES' | dd of='$WORK_TMP' bs=1 seek=$T2_OFF count=24 conv=notrunc 2>/dev/null &&
    printf '$T3_BYTES' | dd of='$WORK_TMP' bs=1 seek=$T3_OFF count=76 conv=notrunc 2>/dev/null &&
    printf '$PH_BYTES' | dd of='$WORK_TMP' bs=1 seek=208 count=16 conv=notrunc 2>/dev/null
  " || { echo "CHI dd failed"; nsenter -t 1 -m -- rm -f "$WORK_TMP"; return 1; }

  v_h1=$(hex_at "$WORK_TMP" 3105424 16)
  v_h2=$(hex_at "$WORK_TMP" 3083716 16)
  v_h3=$(hex_at "$WORK_TMP" 1443056 12)
  v_t1=$(hex_at "$WORK_TMP" "$T1_OFF" 92)
  v_t2=$(hex_at "$WORK_TMP" "$T2_OFF" 24)
  v_t3=$(hex_at "$WORK_TMP" "$T3_OFF" 76)
  v_ph=$(hex_at "$WORK_TMP" 208 16)
  if [ "$v_h1" != "$H1_DONE" ] || [ "$v_h2" != "$H2_DONE" ] || [ "$v_h3" != "$H3_DONE" ] || [ "$v_t1" != "$T1_DONE" ] || [ "$v_t2" != "$T2_DONE" ] || [ "$v_t3" != "$T3_DONE" ] || [ "$v_ph" != "$PH_DONE" ]; then
    echo "CHI verify failed (h1=$v_h1 h2=$v_h2 h3=$v_h3 ph=$v_ph)"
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

  echo "CHI patched OK (v4) from $base_kind sha=$(nsenter -t 1 -m -- sha256sum "$CHI_DST" | awk '{print $1}')"

  OLD_P=$(pidof vendor.samsung.hardware.camera.provider@4.0-service_64 2>/dev/null)
  OLD_C=$(pidof cameraserver 2>/dev/null)
  [ -n "$OLD_P" ] && kill "$OLD_P" 2>/dev/null
  sleep 1
  [ -n "$OLD_C" ] && kill "$OLD_C" 2>/dev/null
  sleep 2
  echo "CHI provider restarted (old=$OLD_P/$OLD_C new=$(pidof vendor.samsung.hardware.camera.provider@4.0-service_64 2>/dev/null)/$(pidof cameraserver 2>/dev/null))"
}

patch_and_bind_chi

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
