#!/system/bin/sh
rm -rf /data/adb/s20fe_camera
rm -f /data/vendor/camera/hlock.conf /dev/.s20fe_cf.xml
PREF=/data/data/com.sec.android.app.camera/shared_prefs/com.sec.android.app.camera_preferences.xml
if [ -f "$PREF" ]; then
  # Reset saved 8K 24 (Ll9/a2 id=115) back to FHD 30 (id=13) so removing the
  # module never leaves Video size menu crashing on Lha/h0.l() NPE.
  sed -i 's/name="back_camcorder_resolution">115</name="back_camcorder_resolution">13</' "$PREF" 2>/dev/null
  sed -i 's/name="pro_camcorder_resolution">115</name="pro_camcorder_resolution">13</' "$PREF" 2>/dev/null
fi
