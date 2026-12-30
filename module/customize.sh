#!/system/bin/sh
# S20 FE Camera Extras (r8q) - installer helper
command -v ui_print >/dev/null 2>&1 || ui_print() { echo "$@"; }
command -v abort >/dev/null 2>&1 || abort() { echo "$@"; exit 1; }

VER=$(sed -n 's/^version=//p' "$MODPATH/module.prop" 2>/dev/null)
ui_print "- Installing S20 FE Camera Extras (r8q) ${VER:-unknown}"

ABI=$(getprop ro.product.cpu.abi 2>/dev/null)
case "$ABI" in
  arm64*) ;;
  *) abort "! Requires arm64-v8a (found: ${ABI:-unknown})" ;;
esac

if [ ! -s "$MODPATH/files/extra_features.xml" ]; then
  abort "! Missing files/extra_features.xml"
fi

if command -v set_perm_recursive >/dev/null 2>&1; then
  set_perm_recursive "$MODPATH" 0 0 0755 0644
  set_perm "$MODPATH/post-fs-data.sh" 0 0 0755
  set_perm "$MODPATH/service.sh" 0 0 0755
  set_perm "$MODPATH/uninstall.sh" 0 0 0755
  set_perm "$MODPATH/customize.sh" 0 0 0755
else
  chmod 0755 "$MODPATH/post-fs-data.sh" "$MODPATH/service.sh" "$MODPATH/uninstall.sh" "$MODPATH/customize.sh" 2>/dev/null
  chmod 0644 "$MODPATH/module.prop" "$MODPATH/files/extra_features.xml" "$MODPATH/files/hlock.conf" 2>/dev/null
fi

if [ -s "$MODPATH/files/libvdis_interface.so" ]; then
  ui_print "- Optional Horizon Lock wrapper detected; will bind-mount on boot."
else
  ui_print "- Pure script build (no .so/APK bundled); Horizon Lock mount skipped."
  ui_print "- Build src/hlock_v10.c and drop into files/libvdis_interface.so to enable it."
fi
ui_print "- Reboot to apply (bootloop guard active)."
