#!/system/bin/sh
# s20fe_camera v0.9.2 (Raito ROM One UI 9.0 / r8q)
# - Injects camera-feature.xml flags from files/extra_features.xml via
#   SuSFS open_redirect (for Zygote-forked apps marked TIF_PROC_UMOUNTED) + bind mount
# - Optionally bind-mounts files/libvdis_interface.so (built from src/hlock_v10.c)
#   over /vendor/lib64/libvdis_interface.so and installs /data/vendor/camera/hlock.conf
#   when present (skips Horizon Lock cleanly in pure-script builds)
# - Note: com.qti.chi.override.so (CHI v7: T1-T5) and liblivefocus_*_engine.so
#   (R8Param 3264x2448) patches run in service.sh after all post-fs-data.sh scripts complete.
# Leaves SamsungCamera.apk, floating_feature.xml, libcore2nativeutil, and libhwui untouched.
umask 022
export PATH=/data/adb/ksu/bin:$PATH
MODDIR=${0%/*}
STATE=/data/adb/s20fe_camera
LOG=$STATE/pfd.log
SAFE=/dev/s20fe_cam_safe

mkdir -p "$STATE"
exec > "$LOG" 2>&1
echo "=== s20fe_camera v0.9.2 post-fs-data $(date) ==="

FAIL=0
[ -f "$STATE/boot_fail" ] && FAIL=$(cat "$STATE/boot_fail" 2>/dev/null)
case "$FAIL" in ""|*[!0-9]*) FAIL=0 ;; esac
FAIL=$((FAIL + 1))
echo "$FAIL" > "$STATE/boot_fail"
if [ "$FAIL" -ge 3 ]; then
  echo "BOOTLOOP GUARD TRIGGERED (fail=$FAIL) -> disabling module"
  touch "$MODDIR/disable"
  exit 0
fi

VDIS_SRC="$MODDIR/files/libvdis_interface.so"
CONF_SRC="$MODDIR/files/hlock.conf"
EXTRA_SRC="$MODDIR/files/extra_features.xml"
CF_SRC=/system/cameradata/camera-feature.xml
VDIS_DST=/vendor/lib64/libvdis_interface.so

for f in "$EXTRA_SRC" "$CF_SRC"; do
  if [ ! -s "$f" ]; then
    echo "ABORT: missing $f"
    exit 0
  fi
done

HAS_VDIS=0
if [ -s "$VDIS_SRC" ] && [ -s "$CONF_SRC" ]; then
  HAS_VDIS=1
fi
echo "HAS_VDIS=$HAS_VDIS"

mkdir -p "$SAFE"
if ! grep -q " $SAFE " /proc/mounts; then
  mount -t tmpfs -o size=8m,mode=755 tmpfs "$SAFE" || { echo "ABORT: tmpfs mount failed"; exit 0; }
else
  mount -o remount,rw "$SAFE" 2>/dev/null || true
fi

if [ "$HAS_VDIS" = "1" ]; then
  cp "$VDIS_SRC" "$SAFE/libvdis_interface.so" || { echo "ABORT: cp vdis"; exit 0; }
fi

# Strip any existing copies of keys defined in extra_features.xml, then append before </resources>.
# When libvdis_interface.so is absent, also omit SUPPORT_SUPER_STEADY_HORIZONTAL_LOCK.
awk -v extra="$EXTRA_SRC" -v has_vdis="$HAS_VDIS" '
  BEGIN {
    while ((getline line < extra) > 0) {
      if (match(line, /name="[^"]+"/)) {
        k = substr(line, RSTART+6, RLENGTH-7)
        skip[k] = 1
      }
    }
    close(extra)
  }
  /<\/resources>/ { next }
  {
    if (match($0, /name="[^"]+"/)) {
      k = substr($0, RSTART+6, RLENGTH-7)
      if (k in skip) next
    }
    print
  }
  END {
    while ((getline line < extra) > 0) {
      if (has_vdis == "0" && index(line, "\"SUPPORT_SUPER_STEADY_HORIZONTAL_LOCK\"") > 0) continue
      print line
    }
    close(extra)
    print "</resources>"
  }
' "$CF_SRC" > "$SAFE/camera-feature.xml" || { echo "ABORT: merge camera-feature.xml"; exit 0; }

chown 0:0 "$SAFE/camera-feature.xml"
chmod 0644 "$SAFE/camera-feature.xml"
chcon u:object_r:system_file:s0 "$SAFE/camera-feature.xml" 2>/dev/null

# Sanity check
C_TP=$(grep -c '"SUPPORT_BACK_TELE_PRO"' "$SAFE/camera-feature.xml" 2>/dev/null)
C_120=$(grep -c '120FPS"' "$SAFE/camera-feature.xml" 2>/dev/null)
C_END=$(grep -c '</resources>' "$SAFE/camera-feature.xml" 2>/dev/null)
C_EXP=$(grep -c '<local name="' "$EXTRA_SRC" 2>/dev/null)
echo "GUARDS tp=$C_TP f120=$C_120 end=$C_END extra=$C_EXP"
if [ "$C_TP" != "1" ] || [ "$C_120" -lt 3 ] || [ "$C_END" != "1" ]; then
  echo "ABORT: camera-feature guard failed"
  exit 0
fi

CF_REDIRECT=/dev/.s20fe_cf.xml
cp -f "$SAFE/camera-feature.xml" "$CF_REDIRECT" && {
  chown 0:0 "$CF_REDIRECT"
  chmod 0644 "$CF_REDIRECT"
  chcon u:object_r:system_file:s0 "$CF_REDIRECT" 2>/dev/null
} || echo "WARN: cp CF_REDIRECT failed"

# Register SuSFS open_redirect BEFORE bind-mounting so it binds to the stock inode.
if [ -s "$CF_REDIRECT" ] && command -v ksu_susfs >/dev/null 2>&1; then
  ksu_susfs add_open_redirect "$CF_SRC" "$CF_REDIRECT" 3 && echo "open_redirect CF OK" || echo "open_redirect CF FAIL"
fi

mount --bind "$SAFE/camera-feature.xml" "$CF_SRC" && echo "bind CF OK" || echo "bind CF FAIL"

if [ "$HAS_VDIS" = "1" ]; then
  chown 0:0 "$SAFE/libvdis_interface.so"
  chmod 0644 "$SAFE/libvdis_interface.so"
  chcon u:object_r:vendor_file:s0 "$SAFE/libvdis_interface.so" 2>/dev/null
  mount --bind "$SAFE/libvdis_interface.so" "$VDIS_DST" && {
    mount -o remount,bind,ro "$VDIS_DST" 2>/dev/null
    echo "bind VDIS OK sha=$(sha256sum "$VDIS_DST" | awk '{print $1}')"
  } || echo "bind VDIS FAIL"

  if [ -d /data/vendor/camera ]; then
    cp -f "$CONF_SRC" /data/vendor/camera/hlock.conf
    chown camera:camera /data/vendor/camera/hlock.conf 2>/dev/null
    chmod 0644 /data/vendor/camera/hlock.conf 2>/dev/null
    chcon u:object_r:vendor_camera_data_file:s0 /data/vendor/camera/hlock.conf 2>/dev/null
    echo "hlock.conf installed"
  fi
fi
echo "=== post-fs-data DONE ==="
