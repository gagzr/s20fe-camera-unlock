package io.github.gagzr.s20fetelefix;

import android.graphics.Rect;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CaptureRequest;
import android.text.SpannableStringBuilder;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import java.util.List;
import java.util.Locale;

import de.robv.android.xposed.IXposedHookLoadPackage;
import de.robv.android.xposed.XC_MethodHook;
import de.robv.android.xposed.XposedBridge;
import de.robv.android.xposed.XposedHelpers;
import de.robv.android.xposed.callbacks.XC_LoadPackage.LoadPackageParam;

/**
 * Runtime LSPosed fix for SamsungCamera 17.0.00.43 on Galaxy S20 FE 5G (r8q):
 *
 * 1. Lvc/j;->i(Ll9/x;)I
 *    Returns native 3264x2448 (Ll9/a2.RESOLUTION_3264X2448) for BACK_TELE (Cam 52)
 *    when BACK_CAMERA_RESOLUTION is 4:3 (4032x3024 or 4000x3000), eliminating
 *    upscaled JPEG sizes in Stock Pro T to match Expert RAW.
 *
 * 2. Outgoing Cam 52 zoomRatio (MakerPublicKey.w0 = samsung.android.scaler.zoomRatio)
 *    and SCALER_CROP_REGION (MakerPublicKey.s):
 *    Scoped via ThreadLocal around Lx8/p;->n, Lwc/m;->w1, and Lud/p;->o1 whenever
 *    CamCapability.a() equals "52" (never touches Cam 21 Portrait 3x).
 *    - Raito 1.0.3 (minZoom ~1.0015f): clamps 1.0f..1.005f -> 1.0f and restores full
 *      activeArraySize for 0% crop.
 *    - Clean CHI (minZoom >= 2.9f): divides outgoing zoomRatio by 3.0f and recomputes
 *      a centered crop region (1.0f -> full activeArraySize).
 *
 * 3. Lv9/k;->run()V (ZoomView overlay caption formatter):
 *    When the Telephoto lens button (prefixName == 0x7f13084a) uses relative scale
 *    (minZoom ~1.0015f), scales the formatted numeric value by 3.0f (e.g. 1.0 -> 3.0)
 *    in-place on both the StrokedTextView and its contentDescription, preserving spans.
 */
public final class TelephotoFixModule implements IXposedHookLoadPackage {
    private static final String TAG = "S20FETeleFix: ";
    private static final String TARGET_PKG = "com.sec.android.app.camera";
    private static final String CAM_TELE_ID = "52";
    private static final int RES_TELE_ZOOM_PREFIX = 0x7f13084a; // string/tele_zoom ("Telephoto %s")
    private static final int ZOOM_TEXT_UPDATE_MODE = 0; // v9.k packed-switch: case 0 -> 0x18 (text update)

    private static final ThreadLocal<Cam52Scope> sCam52Scope = new ThreadLocal<>();

    private static volatile boolean sCam52InfoLoaded = false;
    private static volatile Class<?> sSemCharCls = null;
    private static volatile float sCam52MinZoom = Float.NaN;
    private static volatile Rect sCam52ActiveArray = null;
    private static volatile Boolean sTeleButtonRelative = null;
    private static volatile CaptureRequest.Key<?> sKeyZoomRatio = null;
    private static volatile CaptureRequest.Key<?> sKeyCropRegion = null;
    private static volatile boolean sLoggedResFix = false;
    private static volatile boolean sLoggedZoomFix = false;
    private static volatile boolean sLoggedCaptionFix = false;
    private static volatile boolean sLoggedPvButtonFix = false;

    private static final class Cam52Scope {
        int depth = 0;
        float lastEffectiveRatio = Float.NaN;
    }

    @Override
    public void handleLoadPackage(final LoadPackageParam lpparam) {
        if (!TARGET_PKG.equals(lpparam.packageName)) {
            return;
        }
        final ClassLoader cl = lpparam.classLoader;
        XposedBridge.log(TAG + "loaded in " + lpparam.processName);

        hookTelephotoResolution(cl);
        hookTelephotoZoomAndCrop(cl);
        hookTelephotoCaption(cl);
        hookPortraitVideoTeleButton(cl);
    }

    private void hookTelephotoResolution(final ClassLoader cl) {
        try {
            final Class<?> vcjCls = XposedHelpers.findClassIfExists("vc.j", cl);
            final Class<?> xCls = XposedHelpers.findClassIfExists("l9.x", cl);
            final Class<?> a2Cls = XposedHelpers.findClassIfExists("l9.a2", cl);
            if (vcjCls == null || xCls == null || a2Cls == null) {
                XposedBridge.log(TAG + "skip resolution hook (missing class)");
                return;
            }
            final Object res3264x2448Enum = XposedHelpers.getStaticObjectField(a2Cls, "RESOLUTION_3264X2448");
            final int res3264x2448Id = (Integer) XposedHelpers.callMethod(res3264x2448Enum, "e");

            XposedHelpers.findAndHookMethod(vcjCls, "i", xCls, new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    try {
                        Object camArg = param.args[0];
                        if (!(camArg instanceof Enum<?>)) {
                            return;
                        }
                        if (!"BACK_TELE".equals(((Enum<?>) camArg).name())) {
                            return;
                        }
                        Object resObj = param.getResult();
                        if (!(resObj instanceof Integer)) {
                            return;
                        }
                        Object curA2 = XposedHelpers.callStaticMethod(a2Cls, "j", (Integer) resObj);
                        if (!(curA2 instanceof Enum<?>)) {
                            return;
                        }
                        String curName = ((Enum<?>) curA2).name();
                        if ("RESOLUTION_4032X3024".equals(curName) || "RESOLUTION_4000X3000".equals(curName)) {
                            param.setResult(res3264x2448Id);
                            if (!sLoggedResFix) {
                                sLoggedResFix = true;
                                XposedBridge.log(TAG + "Cam 52 resolution override: " + curName + " -> RESOLUTION_3264X2448 (id=" + res3264x2448Id + ")");
                            }
                        }
                    } catch (Throwable t) {
                        XposedBridge.log(TAG + "resolution hook error: " + t);
                    }
                }
            });
            XposedBridge.log(TAG + "hooked vc.j.i(l9.x) -> 3264x2448 (id=" + res3264x2448Id + ")");
        } catch (Throwable t) {
            XposedBridge.log(TAG + "failed resolution hook: " + t);
        }
    }

    private void hookTelephotoZoomAndCrop(final ClassLoader cl) {
        try {
            final Class<?> mpkCls = XposedHelpers.findClassIfExists("com.samsung.android.camera.core2.MakerPublicKey", cl);
            final Class<?> u8eCls = XposedHelpers.findClassIfExists("u8.e", cl);
            final Class<?> u8pCls = XposedHelpers.findClassIfExists("u8.p", cl);
            final Class<?> xCls = XposedHelpers.findClassIfExists("l9.x", cl);
            sSemCharCls = XposedHelpers.findClassIfExists(
                    "com.samsung.android.camera.core2.local.vendorkey.SemCameraCharacteristics", cl);
            if (mpkCls == null || u8eCls == null || u8pCls == null || xCls == null) {
                XposedBridge.log(TAG + "skip zoom hook (missing class)");
                return;
            }
            sKeyZoomRatio = (CaptureRequest.Key<?>) XposedHelpers.getStaticObjectField(mpkCls, "w0");
            sKeyCropRegion = (CaptureRequest.Key<?>) XposedHelpers.getStaticObjectField(mpkCls, "s");

            final XC_MethodHook scopeHook = new XC_MethodHook() {
                @Override
                protected void beforeHookedMethod(MethodHookParam param) {
                    try {
                        Object u8e = findU8eArg(param.args, u8eCls);
                        if (u8e == null) {
                            return;
                        }
                        Object cap = XposedHelpers.getObjectField(u8e, "s");
                        if (cap == null) {
                            return;
                        }
                        Object camId = XposedHelpers.callMethod(cap, "a");
                        if (!CAM_TELE_ID.equals(camId)) {
                            return;
                        }
                        ensureCam52Info(cap);
                        Cam52Scope scope = sCam52Scope.get();
                        if (scope == null) {
                            scope = new Cam52Scope();
                            sCam52Scope.set(scope);
                        }
                        scope.depth++;
                    } catch (Throwable t) {
                        XposedBridge.log(TAG + "scope before error: " + t);
                    }
                }

                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    Cam52Scope scope = sCam52Scope.get();
                    if (scope == null) {
                        return;
                    }
                    scope.depth--;
                    if (scope.depth <= 0) {
                        sCam52Scope.remove();
                    }
                }
            };

            hookIfPresent("x8.p", cl, "n", new Object[]{u8eCls, u8pCls, int.class, scopeHook});
            hookIfPresent("wc.m", cl, "w1", new Object[]{xCls, u8eCls, u8pCls, int.class, scopeHook});
            hookIfPresent("ud.p", cl, "o1", new Object[]{xCls, u8eCls, u8pCls, scopeHook});

            XposedHelpers.findAndHookMethod(u8pCls, "c", CaptureRequest.Key.class, Object.class, new XC_MethodHook() {
                @Override
                protected void beforeHookedMethod(MethodHookParam param) {
                    Cam52Scope scope = sCam52Scope.get();
                    if (scope == null || scope.depth <= 0) {
                        return;
                    }
                    try {
                        Object key = param.args[0];
                        Object val = param.args[1];
                        if (key == null || val == null) {
                            return;
                        }
                        float minZoom = sCam52MinZoom;
                        boolean isRelative = !Float.isNaN(minZoom) && minZoom > 0.99f && minZoom < 1.5f;
                        boolean isAbsolute3x = !Float.isNaN(minZoom) && minZoom >= 2.9f;

                        if (key.equals(sKeyZoomRatio) && val instanceof Float) {
                            float raw = (Float) val;
                            float fixed = raw;
                            if (isRelative) {
                                if (raw >= 1.0f && raw <= 1.005f) {
                                    fixed = 1.0f;
                                }
                            } else if (isAbsolute3x) {
                                fixed = Math.max(1.0f, raw / 3.0f);
                            }
                            scope.lastEffectiveRatio = fixed;
                            if (fixed != raw) {
                                param.args[1] = fixed;
                                if (!sLoggedZoomFix) {
                                    sLoggedZoomFix = true;
                                    XposedBridge.log(TAG + "Cam 52 zoomRatio " + raw + " -> " + fixed + " (minZoom=" + minZoom + ")");
                                }
                            }
                        } else if (key.equals(sKeyCropRegion) && val instanceof Rect) {
                            Rect active = sCam52ActiveArray;
                            float eff = scope.lastEffectiveRatio;
                            if (active != null && !Float.isNaN(eff)) {
                                if (eff <= 1.0005f) {
                                    param.args[1] = new Rect(active);
                                } else if (isAbsolute3x) {
                                    param.args[1] = computeCenterCrop(active, eff);
                                }
                            }
                        }
                    } catch (Throwable t) {
                        XposedBridge.log(TAG + "u8.p.c hook error: " + t);
                    }
                }
            });
            XposedBridge.log(TAG + "hooked zoomRatio & crop region setters for Cam 52");
        } catch (Throwable t) {
            XposedBridge.log(TAG + "failed zoom hook: " + t);
        }
    }

    private void hookTelephotoCaption(final ClassLoader cl) {
        try {
            final Class<?> v9kCls = XposedHelpers.findClassIfExists("v9.k", cl);
            final Class<?> zlnbCls = XposedHelpers.findClassIfExists(
                    "com.sec.android.app.camera.layer.keyscreen.zoom.widget.ZoomLensNameButton", cl);
            if (v9kCls == null || zlnbCls == null) {
                XposedBridge.log(TAG + "skip caption hook (missing class)");
                return;
            }
            XposedHelpers.findAndHookMethod(v9kCls, "run", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    try {
                        int mode = XposedHelpers.getIntField(param.thisObject, "a");
                        if (mode != ZOOM_TEXT_UPDATE_MODE) {
                            return;
                        }
                        int zoomVal = XposedHelpers.getIntField(param.thisObject, "c");
                        Object zoomView = XposedHelpers.getObjectField(param.thisObject, "b");
                        if (zoomView == null) {
                            return;
                        }
                        Object binding = XposedHelpers.getObjectField(zoomView, "a");
                        if (binding == null) {
                            return;
                        }
                        ViewGroup lensList = (ViewGroup) XposedHelpers.getObjectField(binding, "j");
                        Object zoomTextView = XposedHelpers.getObjectField(binding, "m");
                        if (lensList == null || zoomTextView == null) {
                            return;
                        }

                        boolean matchedTele = false;
                        int childCount = lensList.getChildCount();
                        for (int i = 0; i < childCount; i++) {
                            View child = lensList.getChildAt(i);
                            if (child == null || !zlnbCls.isInstance(child)) {
                                continue;
                            }
                            int prefix = (Integer) XposedHelpers.callMethod(child, "getPrefixName");
                            if (prefix == RES_TELE_ZOOM_PREFIX) {
                                int btnZoom = (Integer) XposedHelpers.callMethod(child, "getZoomValue");
                                sTeleButtonRelative = (btnZoom < 2000);
                                if (btnZoom == zoomVal) {
                                    matchedTele = true;
                                }
                            }
                        }
                        if (!matchedTele) {
                            return;
                        }
                        boolean isRelative;
                        float minZoom = sCam52MinZoom;
                        if (!Float.isNaN(minZoom)) {
                            isRelative = (minZoom > 0.99f && minZoom < 1.5f);
                        } else if (sTeleButtonRelative != null) {
                            isRelative = sTeleButtonRelative;
                        } else {
                            return;
                        }
                        if (!isRelative) {
                            return;
                        }

                        String oldFmt = String.format(Locale.UK, "%.1f", zoomVal / 1000.0f);
                        String newFmt = String.format(Locale.UK, "%.1f", (zoomVal / 1000.0f) * 3.0f);
                        if (oldFmt.equals(newFmt)) {
                            return;
                        }

                        Object ztvBinding = XposedHelpers.getObjectField(zoomTextView, "i");
                        if (ztvBinding != null) {
                            TextView tv = (TextView) XposedHelpers.getObjectField(ztvBinding, "b");
                            if (tv != null) {
                                CharSequence cur = tv.getText();
                                if (cur != null) {
                                    String s = cur.toString();
                                    int idx = s.indexOf(oldFmt);
                                    if (idx >= 0) {
                                        SpannableStringBuilder ssb = new SpannableStringBuilder(cur);
                                        ssb.replace(idx, idx + oldFmt.length(), newFmt);
                                        tv.setText(ssb);
                                        if (!sLoggedCaptionFix) {
                                            sLoggedCaptionFix = true;
                                            XposedBridge.log(TAG + "caption updated: '" + s + "' -> '" + ssb + "'");
                                        }
                                    }
                                }
                            }
                        }
                        if (zoomTextView instanceof View) {
                            View zv = (View) zoomTextView;
                            CharSequence cd = zv.getContentDescription();
                            if (cd != null) {
                                String cds = cd.toString();
                                int idx = cds.indexOf(oldFmt);
                                if (idx >= 0) {
                                    zv.setContentDescription(cds.substring(0, idx) + newFmt + cds.substring(idx + oldFmt.length()));
                                }
                            }
                        }
                    } catch (Throwable t) {
                        XposedBridge.log(TAG + "caption hook error: " + t);
                    }
                }
            });
            XposedBridge.log(TAG + "hooked v9.k.run() for Telephoto caption");
        } catch (Throwable t) {
            XposedBridge.log(TAG + "failed caption hook: " + t);
        }
    }

    private void hookPortraitVideoTeleButton(final ClassLoader cl) {
        final String[] buttonClasses = {
                "com.sec.android.app.camera.layer.keyscreen.zoom.widget.ZoomLensTextButton",
        };
        for (final String clsName : buttonClasses) {
            try {
                final Class<?> btnCls = XposedHelpers.findClassIfExists(clsName, cl);
                if (btnCls == null) {
                    continue;
                }
                XposedHelpers.findAndHookMethod(btnCls, "setText", int.class, new XC_MethodHook() {
                    @Override
                    protected void beforeHookedMethod(MethodHookParam param) {
                        try {
                            Object cmd = XposedHelpers.callMethod(param.thisObject, "getCommandId");
                            if (!(cmd instanceof Enum<?>)) {
                                return;
                            }
                            if (!"BACK_CAMERA_VIDEO_BOKEH_LENS_TYPE_TELE".equals(((Enum<?>) cmd).name())) {
                                return;
                            }
                            int val = (Integer) param.args[0];
                            if (val > 0 && val < 2000) {
                                int scaled = Math.round((val / 1000.0f) * 3.0f) * 1000;
                                param.args[0] = scaled;
                                if (!sLoggedPvButtonFix) {
                                    sLoggedPvButtonFix = true;
                                    XposedBridge.log(TAG + "Portrait Video tele button label: " + val + " -> " + scaled);
                                }
                            }
                        } catch (Throwable t) {
                            XposedBridge.log(TAG + "PV button hook error: " + t);
                        }
                    }
                });
                XposedBridge.log(TAG + "hooked " + clsName + ".setText(int)");
            } catch (Throwable t) {
                XposedBridge.log(TAG + "failed PV button hook " + clsName + ": " + t);
            }
        }
    }

    private static void hookIfPresent(String clsName, ClassLoader cl, String methodName, Object[] args) {
        Class<?> cls = XposedHelpers.findClassIfExists(clsName, cl);
        if (cls == null) {
            XposedBridge.log(TAG + "missing " + clsName + "." + methodName);
            return;
        }
        try {
            XposedHelpers.findAndHookMethod(cls, methodName, args);
            XposedBridge.log(TAG + "hooked " + clsName + "." + methodName);
        } catch (Throwable t) {
            XposedBridge.log(TAG + "failed hook " + clsName + "." + methodName + ": " + t);
        }
    }

    private static Object findU8eArg(Object[] args, Class<?> u8eCls) {
        if (args == null) {
            return null;
        }
        for (Object a : args) {
            if (a != null && u8eCls.isInstance(a)) {
                return a;
            }
        }
        return null;
    }

    private static void ensureCam52Info(Object cap) {
        if (sCam52InfoLoaded) {
            return;
        }
        synchronized (TelephotoFixModule.class) {
            if (sCam52InfoLoaded) {
                return;
            }
            try {
                CameraManager cm = (CameraManager) XposedHelpers.getObjectField(cap, "b");
                if (cm == null) {
                    return;
                }
                CameraCharacteristics cc = cm.getCameraCharacteristics(CAM_TELE_ID);
                Rect active = cc.get(CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE);
                if (active != null) {
                    sCam52ActiveArray = new Rect(active);
                }
                if (sSemCharCls != null) {
                    @SuppressWarnings("unchecked")
                    CameraCharacteristics.Key<float[]> minZoomKey =
                            (CameraCharacteristics.Key<float[]>) XposedHelpers.getStaticObjectField(sSemCharCls, "s0");
                    if (minZoomKey != null) {
                        float[] list = cc.get(minZoomKey);
                        if (list != null && list.length > 5) {
                            sCam52MinZoom = list[5];
                        }
                    }
                }
                if (Float.isNaN(sCam52MinZoom)) {
                    List<CameraCharacteristics.Key<?>> keys = cc.getKeys();
                    for (CameraCharacteristics.Key<?> k : keys) {
                        if ("samsung.android.scaler.availableMinDigitalZoomList".equals(k.getName())) {
                            Object raw = cc.get(k);
                            if (raw instanceof float[]) {
                                float[] list = (float[]) raw;
                                if (list.length > 5) {
                                    sCam52MinZoom = list[5];
                                }
                            }
                            break;
                        }
                    }
                }
                XposedBridge.log(TAG + "Cam 52 info: minZoom[5]=" + sCam52MinZoom + ", active=" + sCam52ActiveArray);
                sCam52InfoLoaded = true;
            } catch (Throwable t) {
                XposedBridge.log(TAG + "ensureCam52Info error: " + t);
                sCam52InfoLoaded = true;
            }
        }
    }

    private static Rect computeCenterCrop(Rect active, float ratio) {
        int w = active.width();
        int h = active.height();
        int cropW = Math.round(w / ratio) & ~1;
        int cropH = Math.round(h / ratio) & ~1;
        int left = active.left + ((w - cropW) / 2);
        int top = active.top + ((h - cropH) / 2);
        left = Math.max(active.left, left);
        top = Math.max(active.top, top);
        int right = Math.min(active.right, left + cropW);
        int bottom = Math.min(active.bottom, top + cropH);
        return new Rect(left, top, right, bottom);
    }
}
