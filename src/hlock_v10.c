// Horizontal Lock (hlock) by rsta.
// LOG + VDIS=1 NEON NV12 -> P010 bypass added on top.
#define _GNU_SOURCE
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <math.h>
#include <dlfcn.h>
#include <pthread.h>
#include <unistd.h>
#include <time.h>
#include <sched.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <android/log.h>
#if defined(__ARM_NEON)
#include <arm_neon.h>
#endif

#define TAG "HLOCK_V10"
#define CONF_PATH "/data/vendor/camera/hlock.conf"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, TAG, __VA_ARGS__)

#define DMA_BUF_SYNC_READ  (1ULL << 0)
#define DMA_BUF_SYNC_WRITE (2ULL << 0)
#define DMA_BUF_SYNC_START (0ULL << 2)
#define DMA_BUF_SYNC_END   (1ULL << 2)
struct h_dma_buf_sync { uint64_t flags; };
#define H_DMA_BUF_IOCTL_SYNC _IOW('b', 0, struct h_dma_buf_sync)

/* ---------- Config ---------- */
typedef struct {
    int enable, super_only, mode, snap, skip, sync, sensor, fast, axis, sign;
    int gsign, delay_ms, maxw, maxfps, has_ang;
    float off, angle, kgrav;
} cfg_t;

static pthread_mutex_t g_cfg_lk = PTHREAD_MUTEX_INITIALIZER;
static cfg_t g_cfg;
static int g_cfg_init = 0;
static time_t g_cfg_mtime = 0;
static off_t g_cfg_size = -1;
static ino_t g_cfg_ino = 0;

static void cfg_defaults(cfg_t *c) {
    memset(c, 0, sizeof(*c));
    c->enable = 1; c->super_only = 1; c->mode = 1; c->snap = 1;
    c->skip = 0; c->sync = 2; c->sensor = 1; c->fast = 2;
    c->axis = 0; c->sign = 1; c->gsign = -1; c->delay_ms = 35;
    c->kgrav = 0.035f; c->maxw = 4096; c->maxfps = 35;
}

static void cfg_trim(char *s) {
    size_t n = strlen(s);
    while (n > 0 && (s[n - 1] == '\n' || s[n - 1] == '\r' || s[n - 1] == ' ' || s[n - 1] == '\t')) s[--n] = 0;
}

static void cfg_reload(int force) {
    struct stat st;
    int has = (stat(CONF_PATH, &st) == 0);
    pthread_mutex_lock(&g_cfg_lk);
    if (!g_cfg_init) { cfg_defaults(&g_cfg); g_cfg_init = 1; force = 1; }
    if (!force && has && st.st_mtime == g_cfg_mtime && st.st_size == g_cfg_size && st.st_ino == g_cfg_ino) {
        pthread_mutex_unlock(&g_cfg_lk);
        return;
    }
    cfg_t nc;
    cfg_defaults(&nc);
    if (has) {
        FILE *f = fopen(CONF_PATH, "r");
        if (f) {
            char line[128];
            while (fgets(line, sizeof(line), f)) {
                char *eq = strchr(line, '=');
                if (!eq || line[0] == '#') continue;
                *eq = 0;
                char *k = line, *v = eq + 1;
                while (*k == ' ' || *k == '\t') k++;
                cfg_trim(k);
                while (*v == ' ' || *v == '\t') v++;
                cfg_trim(v);
                if (!*v) continue;
                if (!strcmp(k, "enable")) nc.enable = atoi(v);
                else if (!strcmp(k, "super_only")) nc.super_only = atoi(v);
                else if (!strcmp(k, "mode")) nc.mode = atoi(v);
                else if (!strcmp(k, "snap")) nc.snap = atoi(v);
                else if (!strcmp(k, "skip")) nc.skip = atoi(v);
                else if (!strcmp(k, "sync")) nc.sync = atoi(v);
                else if (!strcmp(k, "sensor")) nc.sensor = atoi(v);
                else if (!strcmp(k, "fast")) nc.fast = atoi(v);
                else if (!strcmp(k, "axis")) nc.axis = atoi(v);
                else if (!strcmp(k, "sign")) nc.sign = atoi(v);
                else if (!strcmp(k, "gsign")) nc.gsign = atoi(v);
                else if (!strcmp(k, "delay")) nc.delay_ms = atoi(v);
                else if (!strcmp(k, "kgrav")) nc.kgrav = (float)atof(v);
                else if (!strcmp(k, "maxw")) nc.maxw = atoi(v);
                else if (!strcmp(k, "maxfps")) nc.maxfps = atoi(v);
                else if (!strcmp(k, "off")) nc.off = (float)atof(v);
                else if (!strcmp(k, "angle")) { nc.angle = (float)atof(v); nc.has_ang = 1; }
            }
            fclose(f);
        }
        g_cfg_mtime = st.st_mtime; g_cfg_size = st.st_size; g_cfg_ino = st.st_ino;
    } else {
        g_cfg_mtime = 0; g_cfg_size = -1; g_cfg_ino = 0;
    }
    if (nc.delay_ms < 0) nc.delay_ms = 0;
    if (nc.delay_ms > 250) nc.delay_ms = 250;
    if (nc.kgrav < 0.002f) nc.kgrav = 0.002f;
    if (nc.kgrav > 0.5f) nc.kgrav = 0.5f;
    g_cfg = nc;
    pthread_mutex_unlock(&g_cfg_lk);
    LOGI("CFG en=%d so=%d skip=%d sync=%d fast=%d gsign=%d delay=%d kgrav=%.3f",
         nc.enable, nc.super_only, nc.skip, nc.sync, nc.fast, nc.gsign, nc.delay_ms, nc.kgrav);
}

static cfg_t cfg_get(void) {
    cfg_t c;
    pthread_mutex_lock(&g_cfg_lk);
    if (!g_cfg_init) { cfg_defaults(&g_cfg); g_cfg_init = 1; }
    c = g_cfg;
    pthread_mutex_unlock(&g_cfg_lk);
    return c;
}

static uint64_t now_us(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000ULL + (uint64_t)(ts.tv_nsec / 1000ULL);
}

static float wrap180(float d) {
    while (d > 180.0f) d -= 360.0f;
    while (d < -180.0f) d += 360.0f;
    return d;
}

/* ---------- Dynamic symbols from libvdis_core.so ---------- */
static void *g_core = NULL;
static void *(*p_vsInit)(const char *, void *, void *, void *);
static void  (*p_vsParamFree)(void *);
static void  (*p_vsSetOutStrideWidth)(void *, int);
static void  (*p_vsSetDeviceOrientation)(void *, int);
static void  (*p_vsSetAttribute)(void *, int, void *);
static void  (*p_vsGetAttribute)(void *, int, void *);
static void  (*p_vsSetDualParam)(void *, int, int);
static void  (*p_vsSetZoomRatio)(void *, float);
static void  (*p_vsSetExposureTime)(void *, int);
static void  (*p_vsSetEV)(void *, float);
static void  (*p_vsSetLux)(void *, int);
static void  (*p_vsSetOISMode)(void *, int);
static void  (*p_vsSetPreviewBufSize)(void *, void *, void *);
static void  (*p_vsSetFacePos)(void *, void *, int);
static void  (*p_vsSetPreviewBufInfo)(void *, void *, void *, int, int);
static void  (*p_vsGetRecordBufInfo)(void *, void *, void *);
static void  (*p_vsGetMotionState)(void *, void *);
static void  (*p_vsGetOffset)(void *, void *, void *, void *);
static void  (*p_VDIS_3_0)(void *, void *);

static pthread_mutex_t g_sym_lk = PTHREAD_MUTEX_INITIALIZER;
static int g_syms_ok = 0;

static void *sym_get(void *lib, const char *name) {
    void *p = lib ? dlsym(lib, name) : NULL;
    if (!p) p = dlsym(RTLD_DEFAULT, name);
    return p;
}

static int resolve_vdis(void) {
    if (__atomic_load_n(&g_syms_ok, __ATOMIC_ACQUIRE)) return 1;
    pthread_mutex_lock(&g_sym_lk);
    if (!g_syms_ok) {
        g_core = dlopen("libvdis_core.so", RTLD_NOW | RTLD_LOCAL);
        if (!g_core) LOGE("dlopen libvdis_core.so fail: %s", dlerror());
        p_vsInit                 = sym_get(g_core, "vsInit");
        p_vsParamFree            = sym_get(g_core, "vsParamFree");
        p_vsSetOutStrideWidth    = sym_get(g_core, "vsSetOutStrideWidth");
        p_vsSetDeviceOrientation = sym_get(g_core, "vsSetDeviceOrientation");
        p_vsSetAttribute         = sym_get(g_core, "vsSetAttribute");
        p_vsGetAttribute         = sym_get(g_core, "vsGetAttribute");
        p_vsSetDualParam         = sym_get(g_core, "vsSetDualParam");
        p_vsSetZoomRatio         = sym_get(g_core, "vsSetZoomRatio");
        p_vsSetExposureTime      = sym_get(g_core, "vsSetExposureTime");
        p_vsSetEV                = sym_get(g_core, "vsSetEV");
        p_vsSetLux               = sym_get(g_core, "vsSetLux");
        p_vsSetOISMode           = sym_get(g_core, "vsSetOISMode");
        p_vsSetPreviewBufSize    = sym_get(g_core, "vsSetPreviewBufSize");
        p_vsSetFacePos           = sym_get(g_core, "vsSetFacePos");
        p_vsSetPreviewBufInfo    = sym_get(g_core, "vsSetPreviewBufInfo");
        p_vsGetRecordBufInfo     = sym_get(g_core, "vsGetRecordBufInfo");
        p_vsGetMotionState       = sym_get(g_core, "vsGetMotionState");
        p_vsGetOffset            = sym_get(g_core, "vsGetOffset");
        p_VDIS_3_0               = sym_get(g_core, "VDIS_3_0");
        if (p_vsInit && p_vsParamFree && p_VDIS_3_0) {
            LOGI("VDIS_CORE READY");
            __atomic_store_n(&g_syms_ok, 1, __ATOMIC_RELEASE);
        } else {
            LOGE("VDIS_CORE MISSING");
        }
    }
    pthread_mutex_unlock(&g_sym_lk);
    return g_syms_ok;
}

/* ---------- Gyro (200Hz) + Gravity (100Hz) complementary fusion + delay ring ---------- */
typedef struct {
    int32_t version, sensor, type, reserved0;
    int64_t timestamp;
    float data[16];
    uint32_t flags;
    int32_t reserved1[3];
} s_event_t;

typedef struct {
    uint64_t t_us;
    float fused_deg;
    float grav_deg;
} ang_sample_t;

#define RING_SZ 128

typedef void *(*fn_get_inst)(const char *);
typedef const void *(*fn_get_def)(void *, int);
typedef void *(*fn_looper_prep)(int);
typedef void *(*fn_create_q)(void *, void *, int, void *, void *);
typedef int (*fn_enable)(void *, const void *);
typedef int (*fn_set_rate)(void *, const void *, int32_t);
typedef ssize_t (*fn_get_ev)(void *, s_event_t *, size_t);
typedef int (*fn_poll)(int, int *, int *, void **);
typedef void (*fn_destroy_q)(void *, void *);

static pthread_mutex_t g_sens_lk = PTHREAD_MUTEX_INITIALIZER;
static pthread_mutex_t g_sens_ctrl_lk = PTHREAD_MUTEX_INITIALIZER;
static pthread_t g_sens_thr;
static int g_sens_thr_valid = 0, g_sens_run = 0, g_active_insts = 0;
static uint32_t g_grav_cnt = 0, g_gyro_cnt = 0;
static uint64_t g_last_gyro_us = 0, g_last_grav_us = 0;
static int g_fused_ready = 0;
static float g_fused_deg = -90.0f, g_grav_deg = -90.0f, g_gxy = 9.8f, g_gz = 0.0f;
static float g_ax = 0.0f, g_ay = 9.8f;
static ang_sample_t g_ring[RING_SZ];
static int g_ring_w = 0, g_ring_n = 0;

static void ring_push_locked(uint64_t t_us, float fused, float grav) {
    g_ring[g_ring_w].t_us = t_us;
    g_ring[g_ring_w].fused_deg = fused;
    g_ring[g_ring_w].grav_deg = grav;
    g_ring_w = (g_ring_w + 1) & (RING_SZ - 1);
    if (g_ring_n < RING_SZ) g_ring_n++;
}

static void ring_lookup_locked(uint64_t target_us, float *out_fused, float *out_grav) {
    if (g_ring_n == 0) {
        *out_fused = g_fused_deg;
        *out_grav = g_grav_deg;
        return;
    }
    int best = (g_ring_w - 1) & (RING_SZ - 1);
    for (int i = 0; i < g_ring_n; i++) {
        int idx = (g_ring_w - 1 - i) & (RING_SZ - 1);
        if (g_ring[idx].t_us <= target_us) {
            best = idx;
            break;
        }
        best = idx;
    }
    *out_fused = g_ring[best].fused_deg;
    *out_grav = g_ring[best].grav_deg;
}

static float calc_grav_deg(float gx, float gy, int axis) {
    float r;
    if (axis == 1)      r = atan2f(gy, gx);
    else if (axis == 2) r = atan2f(gx, gy);
    else if (axis == 3) r = atan2f(-gx, gy);
    else                r = atan2f(-gy, gx);
    return r * 57.2957795f;
}

static void *sensor_loop(void *arg) {
    (void)arg;
    const char *src = "libsensorndkbridge.so";
    void *lib = dlopen(src, RTLD_NOW | RTLD_LOCAL);
    if (!lib) { src = "libandroid.so"; lib = dlopen(src, RTLD_NOW | RTLD_LOCAL); }
    if (!lib) { LOGE("sensor dlopen fail"); return NULL; }

    fn_get_inst pGetInst = (fn_get_inst)dlsym(lib, "ASensorManager_getInstanceForPackage");
    fn_get_def pGetDef = (fn_get_def)dlsym(lib, "ASensorManager_getDefaultSensor");
    fn_looper_prep pPrep = (fn_looper_prep)dlsym(lib, "ALooper_prepare");
    fn_create_q pCreateQ = (fn_create_q)dlsym(lib, "ASensorManager_createEventQueue");
    fn_destroy_q pDestroyQ = (fn_destroy_q)dlsym(lib, "ASensorManager_destroyEventQueue");
    fn_enable pEnable = (fn_enable)dlsym(lib, "ASensorEventQueue_enableSensor");
    fn_set_rate pRate = (fn_set_rate)dlsym(lib, "ASensorEventQueue_setEventRate");
    fn_get_ev pGetEv = (fn_get_ev)dlsym(lib, "ASensorEventQueue_getEvents");
    fn_poll pPoll = (fn_poll)dlsym(lib, "ALooper_pollOnce");
    if (!pGetInst || !pGetDef || !pPrep || !pCreateQ || !pEnable || !pGetEv || !pPoll) return NULL;

    void *mgr = pGetInst("hlock");
    void *lp = pPrep(1);
    if (!mgr || !lp) return NULL;

    int gtype = 9;
    const void *sGrav = pGetDef(mgr, 9);
    if (!sGrav) { gtype = 1; sGrav = pGetDef(mgr, 1); }
    const void *sGyro = pGetDef(mgr, 4);
    if (!sGrav && !sGyro) return NULL;

    void *q = pCreateQ(mgr, lp, 1, NULL, NULL);
    if (!q) return NULL;
    if (sGrav) { pEnable(q, sGrav); if (pRate) pRate(q, sGrav, 10000); }
    if (sGyro) { pEnable(q, sGyro); if (pRate) pRate(q, sGyro, 5000); }
    LOGI("SENSOR READY src=%s grav=%d gyro=%d", src, sGrav ? gtype : 0, sGyro ? 4 : 0);

    s_event_t ev[32];
    uint32_t q_evs = 0;
    int64_t prev_gyro_ts = 0;
    uint64_t last_ok = now_us();

    while (__atomic_load_n(&g_sens_run, __ATOMIC_ACQUIRE)) {
        pPoll(10, NULL, NULL, NULL);
        cfg_t c = cfg_get();
        ssize_t n;
        int got_any = 0;
        while ((n = pGetEv(q, ev, 32)) > 0) {
            got_any = 1;
            uint64_t tu = now_us();
            pthread_mutex_lock(&g_sens_lk);
            for (ssize_t i = 0; i < n; i++) {
                if (ev[i].type == 4) {
                    float gz = ev[i].data[2];
                    g_gz = gz;
                    if (prev_gyro_ts > 0 && ev[i].timestamp > prev_gyro_ts) {
                        float dt = (float)(ev[i].timestamp - prev_gyro_ts) * 1e-9f;
                        if (dt > 0.0f && dt < 0.05f && g_fused_ready) {
                            g_fused_deg = wrap180(g_fused_deg + (float)c.gsign * gz * 57.2957795f * dt);
                            ring_push_locked(tu, g_fused_deg, g_grav_deg);
                        }
                    }
                    prev_gyro_ts = ev[i].timestamp;
                    g_last_gyro_us = tu;
                    g_gyro_cnt++;
                } else if (ev[i].type == 9 || ev[i].type == 1) {
                    if (ev[i].type == 9) {
                        g_ax = ev[i].data[0]; g_ay = ev[i].data[1];
                    } else {
                        g_ax = g_ax * 0.85f + ev[i].data[0] * 0.15f;
                        g_ay = g_ay * 0.85f + ev[i].data[1] * 0.15f;
                    }
                    float gxy = sqrtf(g_ax * g_ax + g_ay * g_ay);
                    g_gxy = gxy;
                    float gd = calc_grav_deg(g_ax, g_ay, c.axis);
                    g_grav_deg = gd;
                    if (!g_fused_ready) {
                        g_fused_deg = gd;
                        g_fused_ready = 1;
                        ring_push_locked(tu, g_fused_deg, gd);
                    } else {
                        int gyro_live = (g_last_gyro_us && (tu - g_last_gyro_us) < 100000ULL);
                        if (gxy >= 3.8f) {
                            float w = (gxy >= 5.5f) ? 1.0f : (gxy - 3.8f) / 1.7f;
                            float err = wrap180(gd - g_fused_deg);
                            float k = gyro_live ? c.kgrav : 0.35f;
                            /* Faster pull only when stationary and way off (e.g. startup) */
                            if (gyro_live && fabsf(g_gz) < 0.08f && fabsf(err) > 20.0f) k = 0.25f;
                            g_fused_deg = wrap180(g_fused_deg + err * (k * w));
                        }
                        if (!gyro_live) ring_push_locked(tu, g_fused_deg, gd);
                    }
                    g_last_grav_us = tu;
                    g_grav_cnt++;
                }
            }
            pthread_mutex_unlock(&g_sens_lk);
            q_evs += (uint32_t)n;
            last_ok = tu;
            if (n < 32) break;
        }
        uint64_t now = now_us();
        int timed_out = (!got_any && (now - last_ok) >= 450000ULL);
        if (q_evs >= 25000 || timed_out) {
            if (pDestroyQ) pDestroyQ(mgr, q);
            q = NULL;
            prev_gyro_ts = 0;
            if (!__atomic_load_n(&g_sens_run, __ATOMIC_ACQUIRE)) break;
            q = pCreateQ(mgr, lp, 1, NULL, NULL);
            if (q) {
                if (sGrav) { pEnable(q, sGrav); if (pRate) pRate(q, sGrav, 10000); }
                if (sGyro) { pEnable(q, sGyro); if (pRate) pRate(q, sGyro, 5000); }
                LOGI("SENSOR REOPEN reason=%s grav=%u gyro=%u", timed_out ? "stall" : "rotate", g_grav_cnt, g_gyro_cnt);
            }
            q_evs = 0;
            last_ok = now_us();
            if (!q) usleep(50000);
        }
    }
    if (q && pDestroyQ) pDestroyQ(mgr, q);
    return NULL;
}

static void sensor_acquire(void) {
    if (!cfg_get().sensor) return;
    pthread_mutex_lock(&g_sens_ctrl_lk);
    g_active_insts++;
    if (!g_sens_thr_valid) {
        __atomic_store_n(&g_sens_run, 1, __ATOMIC_RELEASE);
        if (pthread_create(&g_sens_thr, NULL, sensor_loop, NULL) == 0)
            g_sens_thr_valid = 1;
    }
    pthread_mutex_unlock(&g_sens_ctrl_lk);
}

static void sensor_release(void) {
    pthread_t thr = 0;
    int do_join = 0;
    pthread_mutex_lock(&g_sens_ctrl_lk);
    if (g_active_insts > 0) g_active_insts--;
    if (g_active_insts == 0 && g_sens_thr_valid) {
        __atomic_store_n(&g_sens_run, 0, __ATOMIC_RELEASE);
        thr = g_sens_thr;
        g_sens_thr_valid = 0;
        do_join = 1;
    }
    pthread_mutex_unlock(&g_sens_ctrl_lk);
    if (do_join) pthread_join(thr, NULL);
}

/* ---------- 4 dedicated BIG-core workers (CPUs 4,5,6,7) with atomic work-stealing ---------- */
#define N_WORKERS 4
#define TH_Y 16
#define TW_Y 16
#define TH_U 8
#define TW_U 8

typedef struct {
    const uint8_t * __restrict inY;
    const uint8_t * __restrict inUV;
    uint8_t * __restrict outY;
    uint8_t * __restrict outUV;
    int inW, inH, inS, outW, outH, outS;
    int32_t dux, dvx, duy, dvy;
    int32_t cx_y_fp, cy_y_fp, cx_uv_fp, cy_uv_fp;
    int32_t maxU_y, maxV_y, maxU_uv, maxV_uv;
    int fast;
} warp_job_t;

static pthread_mutex_t g_wp_lk = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_wp_cv = PTHREAD_COND_INITIALIZER;
static pthread_cond_t g_wp_done_cv = PTHREAD_COND_INITIALIZER;
static int g_wp_init = 0, g_wp_left = 0;
static int g_next_row_y = 0, g_next_row_uv = 0;
static uint32_t g_wp_gen = 0;
static warp_job_t g_wp_job;

static void pin_single_cpu(int cpu) {
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    sched_setaffinity(0, sizeof(set), &set);
}

static void run_warp_steal(const warp_job_t *j) {
    if (j->fast == 9) {
        const int outW = j->outW, outH = j->outH;
        const int inS = j->inS, outS = j->outS;
        const int ox = j->dux, oy = j->dvx;
        const int uvOutH = outH >> 1, uvOy = oy >> 1;
        int ty;
        while ((ty = __atomic_fetch_add(&g_next_row_y, 32, __ATOMIC_RELAXED)) < outH) {
            int end = ty + 32; if (end > outH) end = outH;
            for (int y = ty; y < end; y++) {
                const uint8_t *src = j->inY + (size_t)(y + oy) * inS + ox;
                uint16_t *dst = (uint16_t *)(j->outY + (size_t)y * outS);
                int x = 0;
#if defined(__ARM_NEON)
                for (; x + 16 <= outW; x += 16) {
                    uint8x16_t s = vld1q_u8(src + x);
                    vst1q_u16(dst + x,     vshll_n_u8(vget_low_u8(s), 8));
                    vst1q_u16(dst + x + 8, vshll_high_n_u8(s, 8));
                }
#endif
                for (; x < outW; x++) dst[x] = (uint16_t)src[x] << 8;
            }
        }
        while ((ty = __atomic_fetch_add(&g_next_row_uv, 32, __ATOMIC_RELAXED)) < uvOutH) {
            int end = ty + 32; if (end > uvOutH) end = uvOutH;
            for (int y = ty; y < end; y++) {
                const uint8_t *src = j->inUV + (size_t)(y + uvOy) * inS + ox;
                uint16_t *dst = (uint16_t *)(j->outUV + (size_t)y * outS);
                int x = 0;
#if defined(__ARM_NEON)
                for (; x + 16 <= outW; x += 16) {
                    uint8x16_t s = vld1q_u8(src + x);
                    vst1q_u16(dst + x,     vshll_n_u8(vget_low_u8(s), 8));
                    vst1q_u16(dst + x + 8, vshll_high_n_u8(s, 8));
                }
#endif
                for (; x < outW; x++) dst[x] = (uint16_t)src[x] << 8;
            }
        }
        return;
    }
    const int inW = j->inW, inH = j->inH, inS = j->inS;
    const int outW = j->outW, outH = j->outH, outS = j->outS;
    const int32_t dux = j->dux, dvx = j->dvx, duy = j->duy, dvy = j->dvy;
    const int maxY_U = j->maxU_y, maxY_V = j->maxV_y;
    const uint8_t * __restrict inY = j->inY;
    uint8_t * __restrict outY = j->outY;
    const int y_near = (j->fast == 1);
    const int32_t inW_fp = inW << 16, inH_fp = inH << 16;

    int ty;
    while ((ty = __atomic_fetch_add(&g_next_row_y, TH_Y, __ATOMIC_RELAXED)) < outH) {
        int ty_end = ty + TH_Y; if (ty_end > outH) ty_end = outH;
        int32_t base_u = j->cx_y_fp + ty * duy;
        int32_t base_v = j->cy_y_fp + ty * dvy;
        for (int tx = 0; tx < outW; tx += TW_Y) {
            int tx_end = tx + TW_Y; if (tx_end > outW) tx_end = outW;
            int w = tx_end - tx, h = ty_end - ty;
            int32_t u00 = base_u + tx * dux, v00 = base_v + tx * dvx;
            int32_t u10 = u00 + (w - 1) * dux, v10 = v00 + (w - 1) * dvx;
            int32_t u01 = u00 + (h - 1) * duy, v01 = v00 + (h - 1) * dvy;
            int32_t u11 = u10 + (h - 1) * duy, v11 = v10 + (h - 1) * dvy;
            int inside =
                ((uint32_t)u00 < (uint32_t)maxY_U) && ((uint32_t)v00 < (uint32_t)maxY_V) &&
                ((uint32_t)u10 < (uint32_t)maxY_U) && ((uint32_t)v10 < (uint32_t)maxY_V) &&
                ((uint32_t)u01 < (uint32_t)maxY_U) && ((uint32_t)v01 < (uint32_t)maxY_V) &&
                ((uint32_t)u11 < (uint32_t)maxY_U) && ((uint32_t)v11 < (uint32_t)maxY_V);
            int32_t ru = u00, rv = v00;
            if (inside && !y_near) {
                for (int dy = ty; dy < ty_end; dy++) {
                    uint8_t *dst = outY + dy * outS + tx;
                    int32_t u = ru, v = rv;
                    if (dy + 1 < ty_end)
                        __builtin_prefetch(inY + ((rv + dvy) >> 16) * inS + ((ru + duy) >> 16), 0, 1);
                    for (int k = 0; k < w; k++) {
                        int sx = u >> 16, sy = v >> 16;
                        uint32_t fx = ((uint32_t)u & 0xFFFFu) >> 8;
                        uint32_t fy = ((uint32_t)v & 0xFFFFu) >> 8;
                        uint32_t ix = 256u - fx, iy = 256u - fy;
                        const uint8_t *p = inY + sy * inS + sx;
                        uint32_t top = (uint32_t)p[0] * ix + (uint32_t)p[1] * fx;
                        uint32_t bot = (uint32_t)p[inS] * ix + (uint32_t)p[inS + 1] * fx;
                        dst[k] = (uint8_t)((top * iy + bot * fy + 32768u) >> 16);
                        u += dux; v += dvx;
                    }
                    ru += duy; rv += dvy;
                }
            } else if (inside) {
                for (int dy = ty; dy < ty_end; dy++) {
                    uint8_t *dst = outY + dy * outS + tx;
                    int32_t u = ru, v = rv;
                    for (int k = 0; k < w; k++) {
                        dst[k] = inY[((v + 32768) >> 16) * inS + ((u + 32768) >> 16)];
                        u += dux; v += dvx;
                    }
                    ru += duy; rv += dvy;
                }
            } else {
                for (int dy = ty; dy < ty_end; dy++) {
                    uint8_t *dst = outY + dy * outS + tx;
                    int32_t u = ru, v = rv;
                    for (int k = 0; k < w; k++) {
                        if ((uint32_t)u < (uint32_t)maxY_U && (uint32_t)v < (uint32_t)maxY_V)
                            dst[k] = inY[((v + 32768) >> 16) * inS + ((u + 32768) >> 16)];
                        else if ((uint32_t)u < (uint32_t)inW_fp && (uint32_t)v < (uint32_t)inH_fp)
                            dst[k] = inY[(v >> 16) * inS + (u >> 16)];
                        else
                            dst[k] = 16;
                        u += dux; v += dvx;
                    }
                    ru += duy; rv += dvy;
                }
            }
        }
    }

    const int uvInW = inW >> 1, uvInH = inH >> 1;
    const int uvOutW = outW >> 1, uvOutH = outH >> 1;
    const int maxU = j->maxU_uv, maxV = j->maxV_uv;
    const uint8_t * __restrict inUV = j->inUV;
    uint8_t * __restrict outUV = j->outUV;
    const int uv_near = (j->fast != 0);
    const int32_t uvW_fp = uvInW << 16, uvH_fp = uvInH << 16;

    while ((ty = __atomic_fetch_add(&g_next_row_uv, TH_U, __ATOMIC_RELAXED)) < uvOutH) {
        int ty_end = ty + TH_U; if (ty_end > uvOutH) ty_end = uvOutH;
        int32_t base_u = j->cx_uv_fp + ty * duy;
        int32_t base_v = j->cy_uv_fp + ty * dvy;
        for (int tx = 0; tx < uvOutW; tx += TW_U) {
            int tx_end = tx + TW_U; if (tx_end > uvOutW) tx_end = uvOutW;
            int w = tx_end - tx, h = ty_end - ty;
            int32_t u00 = base_u + tx * dux, v00 = base_v + tx * dvx;
            int32_t u10 = u00 + (w - 1) * dux, v10 = v00 + (w - 1) * dvx;
            int32_t u01 = u00 + (h - 1) * duy, v01 = v00 + (h - 1) * dvy;
            int32_t u11 = u10 + (h - 1) * duy, v11 = v10 + (h - 1) * dvy;
            int inside =
                ((uint32_t)u00 < (uint32_t)maxU) && ((uint32_t)v00 < (uint32_t)maxV) &&
                ((uint32_t)u10 < (uint32_t)maxU) && ((uint32_t)v10 < (uint32_t)maxV) &&
                ((uint32_t)u01 < (uint32_t)maxU) && ((uint32_t)v01 < (uint32_t)maxV) &&
                ((uint32_t)u11 < (uint32_t)maxU) && ((uint32_t)v11 < (uint32_t)maxV);
            int32_t ru = u00, rv = v00;
            if (inside && !uv_near) {
                for (int dy = ty; dy < ty_end; dy++) {
                    uint8_t *dst = outUV + dy * outS + (tx << 1);
                    int32_t u = ru, v = rv;
                    for (int k = 0; k < w; k++) {
                        int sx = u >> 16, sy = v >> 16;
                        uint32_t fx = ((uint32_t)u & 0xFFFFu) >> 8;
                        uint32_t fy = ((uint32_t)v & 0xFFFFu) >> 8;
                        uint32_t ix = 256u - fx, iy = 256u - fy;
                        const uint8_t *p = inUV + sy * inS + (sx << 1);
                        uint32_t t0 = (uint32_t)p[0] * ix + (uint32_t)p[2] * fx;
                        uint32_t b0 = (uint32_t)p[inS] * ix + (uint32_t)p[inS + 2] * fx;
                        uint32_t t1 = (uint32_t)p[1] * ix + (uint32_t)p[3] * fx;
                        uint32_t b1 = (uint32_t)p[inS + 1] * ix + (uint32_t)p[inS + 3] * fx;
                        dst[k << 1]       = (uint8_t)((t0 * iy + b0 * fy + 32768u) >> 16);
                        dst[(k << 1) + 1] = (uint8_t)((t1 * iy + b1 * fy + 32768u) >> 16);
                        u += dux; v += dvx;
                    }
                    ru += duy; rv += dvy;
                }
            } else if (inside) {
                for (int dy = ty; dy < ty_end; dy++) {
                    uint8_t *dst = outUV + dy * outS + (tx << 1);
                    int32_t u = ru, v = rv;
                    for (int k = 0; k < w; k++) {
                        const uint8_t *p = inUV + ((v + 32768) >> 16) * inS + (((u + 32768) >> 16) << 1);
                        dst[k << 1] = p[0]; dst[(k << 1) + 1] = p[1];
                        u += dux; v += dvx;
                    }
                    ru += duy; rv += dvy;
                }
            } else {
                for (int dy = ty; dy < ty_end; dy++) {
                    uint8_t *dst = outUV + dy * outS + (tx << 1);
                    int32_t u = ru, v = rv;
                    for (int k = 0; k < w; k++) {
                        if ((uint32_t)u < (uint32_t)uvW_fp && (uint32_t)v < (uint32_t)uvH_fp) {
                            const uint8_t *p = inUV + (v >> 16) * inS + ((u >> 16) << 1);
                            dst[k << 1] = p[0]; dst[(k << 1) + 1] = p[1];
                        } else {
                            dst[k << 1] = 128; dst[(k << 1) + 1] = 128;
                        }
                        u += dux; v += dvx;
                    }
                    ru += duy; rv += dvy;
                }
            }
        }
    }
}

static void *worker_main(void *arg) {
    int tid = (int)(intptr_t)arg;
    pin_single_cpu(4 + tid);
    uint32_t my_gen = 0;
    for (;;) {
        pthread_mutex_lock(&g_wp_lk);
        while (g_wp_gen == my_gen) pthread_cond_wait(&g_wp_cv, &g_wp_lk);
        my_gen = g_wp_gen;
        warp_job_t local = g_wp_job;
        pthread_mutex_unlock(&g_wp_lk);
        run_warp_steal(&local);
        pthread_mutex_lock(&g_wp_lk);
        if (--g_wp_left == 0) pthread_cond_signal(&g_wp_done_cv);
        pthread_mutex_unlock(&g_wp_lk);
    }
    return NULL;
}

static void ensure_pool(void) {
    if (__atomic_load_n(&g_wp_init, __ATOMIC_ACQUIRE)) return;
    pthread_mutex_lock(&g_wp_lk);
    if (!g_wp_init) {
        for (int i = 0; i < N_WORKERS; i++) {
            pthread_t t;
            pthread_create(&t, NULL, worker_main, (void *)(intptr_t)i);
            pthread_detach(t);
        }
        __atomic_store_n(&g_wp_init, 1, __ATOMIC_RELEASE);
    }
    pthread_mutex_unlock(&g_wp_lk);
}

static void dispatch_warp(const warp_job_t *j) {
    ensure_pool();
    pthread_mutex_lock(&g_wp_lk);
    g_wp_job = *j;
    g_next_row_y = 0;
    g_next_row_uv = 0;
    g_wp_left = N_WORKERS;
    g_wp_gen++;
    pthread_cond_broadcast(&g_wp_cv);
    while (g_wp_left > 0) pthread_cond_wait(&g_wp_done_cv, &g_wp_lk);
    pthread_mutex_unlock(&g_wp_lk);
}

/* ---------- Per-instance state ---------- */
typedef struct {
    void *self;
    void *vs;
    int inW, inH, inS, outW, outH, outS, fps, isSuper, isHalfStride, mainCam, sens_held;
    int rawInS, rawOutS;
    uint32_t frames, rec, b0, b2, non_rec_streak;
    uint64_t last_f_us;
    uint64_t win_warp_sum, win_warp_max, win_sync_max;
    uint32_t win_n, win_fdt_max, win_jank, tot_jank;
    int clip_started;
    float base_deg;
} inst_t;

static pthread_mutex_t g_inst_lk = PTHREAD_MUTEX_INITIALIZER;
static inst_t g_insts[8];

static inst_t *get_inst(void *self, int create) {
    pthread_mutex_lock(&g_inst_lk);
    inst_t *found = NULL, *empty = NULL;
    for (int i = 0; i < 8; i++) {
        if (g_insts[i].self == self) { found = &g_insts[i]; break; }
        if (!empty && g_insts[i].self == NULL) empty = &g_insts[i];
    }
    if (!found && create && empty) {
        memset(empty, 0, sizeof(*empty));
        empty->self = self;
        found = empty;
    }
    pthread_mutex_unlock(&g_inst_lk);
    return found;
}
static void free_inst(void *self) {
    pthread_mutex_lock(&g_inst_lk);
    for (int i = 0; i < 8; i++) {
        if (g_insts[i].self == self) { memset(&g_insts[i], 0, sizeof(g_insts[i])); break; }
    }
    pthread_mutex_unlock(&g_inst_lk);
}

static float compute_auto_scale(int inW, int inH, int outW, int outH, float rad) {
    float c = fabsf(cosf(rad)), s = fabsf(sinf(rad));
    float hw = outW * 0.5f, hh = outH * 0.5f;
    float reqX = hw * c + hh * s, reqY = hw * s + hh * c;
    float sx = (inW * 0.5f - 2.0f) / (reqX > 1.0f ? reqX : 1.0f);
    float sy = (inH * 0.5f - 2.0f) / (reqY > 1.0f ? reqY : 1.0f);
    float sc = sx < sy ? sx : sy;
    if (sc > 1.0f) sc = 1.0f;
    if (sc < 0.35f) sc = 0.35f;
    return sc;
}

static void dma_sync(int fd, uint64_t flags) {
    if (fd < 0) return;
    struct h_dma_buf_sync s; s.flags = flags;
    ioctl(fd, H_DMA_BUF_IOCTL_SYNC, &s);
}

/* ---------- vdisPlugin vtable ---------- */
static void v_d2(void *self) {
    inst_t *in = get_inst(self, 0);
    if (in && in->sens_held) { in->sens_held = 0; sensor_release(); }
    uint8_t *b = (uint8_t *)self;
    void *mgr = *(void **)(b + 0x330);
    if (mgr) { free(mgr); *(void **)(b + 0x330) = NULL; }
    free_inst(self);
}
static void v_d0(void *self) { v_d2(self); free(self); }

static int v_init(void *self) {
    if (!resolve_vdis()) return -1;
    cfg_reload(1);
    cfg_t c = cfg_get();
    uint8_t *b = (uint8_t *)self;
    int32_t mainCam = *(int32_t *)(b + 0xb8);
    int32_t camCnt = *(int32_t *)(b + 0x298);
    int32_t *cams = NULL;
    int32_t s2[4];
    if (camCnt >= 1 && *(int32_t **)(b + 0x290)) {
        cams = (int32_t *)malloc((size_t)camCnt * 8);
        int32_t *src = *(int32_t **)(b + 0x290);
        for (int i = 0; i < camCnt; i++) {
            cams[2 * i]     = src[8 * i];
            cams[2 * i + 1] = src[8 * i + 1];
        }
        s2[2] = camCnt;
    } else {
        cams = (int32_t *)malloc(8);
        cams[0] = mainCam; cams[1] = *(int32_t *)(b + 0xbc);
        s2[2] = 1;
    }
    *(int32_t **)s2 = cams;
    s2[3] = mainCam;

    int32_t inW = *(int32_t *)(b + 0x60), inH = *(int32_t *)(b + 0x64);
    int32_t outW = *(int32_t *)(b + 0x68), outH = *(int32_t *)(b + 0x6c);
    int32_t inS = *(int32_t *)(b + 0x78), outS = *(int32_t *)(b + 0x7c);
    int32_t bufNum = *(int32_t *)(b + 0xa0);
    uint32_t num = *(uint32_t *)(b + 0x2ac), den = *(uint32_t *)(b + 0x2a8);
    int fps = (den > 0) ? (int)((float)num / (float)den) : 30;
    int isSuper = b[0x2b1];
    int raw2d7 = b[0x2d7], raw2dc = *(int32_t *)(b + 0x2dc);
    int rawInS = inS, rawOutS = outS;
    int isHalfStride = ((inS > 0 && inS < inW && inS * 2 >= inW) ||
                        (outS > 0 && outS < outW && outS * 2 >= outW)) ? 1 : 0;

    inst_t *in = get_inst(self, 1);
    if (!in) { free(cams); return -1; }
    in->inW = inW; in->inH = inH; in->inS = inS;
    in->outW = outW; in->outH = outH; in->outS = outS;
    in->rawInS = rawInS; in->rawOutS = rawOutS;
    in->fps = fps; in->isSuper = isSuper; in->isHalfStride = isHalfStride; in->mainCam = mainCam;
    in->frames = in->rec = in->b0 = in->b2 = in->non_rec_streak = 0;
    in->win_warp_sum = in->win_warp_max = in->win_sync_max = 0;
    in->win_n = in->win_fdt_max = in->win_jank = in->tot_jank = 0;
    in->clip_started = 0; in->last_f_us = 0;

    int32_t s1[7] = { inW, inH, inS, outW, outH, outS, bufNum };
    uint8_t s3[32]; memset(s3, 0, sizeof(s3));
    ((int32_t *)s3)[0] = fps;
    ((int32_t *)s3)[1] = mainCam;
    ((int32_t *)s3)[2] = *(int32_t *)(b + 0x2f8);
    ((int32_t *)s3)[3] = *(int32_t *)(b + 0x304);
    s3[0x11] = b[0x2b2];
    s3[0x12] = b[0x2b1];
    ((int32_t *)s3)[6] = ((int32_t)b[0x2d7]) << 4;
    s3[0x1f] = (*(int32_t *)(b + 0x2dc) == 3) ? 1 : 0;

    LOGI("INIT %dx%d(%d)->%dx%d(%d) rawS=%d/%d half=%d d7=%d dc=%d fps=%d cam=%d super=%d sync=%d fast=%d gsign=%d dly=%d",
         inW, inH, inS, outW, outH, outS, rawInS, rawOutS, isHalfStride, raw2d7, raw2dc, fps, mainCam, isSuper, c.sync, c.fast, c.gsign, c.delay_ms);

    void *vs = p_vsInit("r8qxx", s1, s2, s3);
    free(cams);
    if (!vs) { LOGE("vsInit failed"); return -1; }
    in->vs = vs;
    if (p_vsSetOutStrideWidth) p_vsSetOutStrideWidth(vs, outS);
    if (p_vsSetDeviceOrientation) p_vsSetDeviceOrientation(vs, *(int32_t *)(b + 0x25c));
    if (p_vsSetAttribute) p_vsSetAttribute(vs, 2, b + 0x2dc);
    if (!in->sens_held) { in->sens_held = 1; sensor_acquire(); }
    return 0;
}

static int v_deinit(void *self) {
    inst_t *in = get_inst(self, 0);
    if (in) {
        LOGI("DEINIT cam=%d %dx%d super=%d frames=%u rec=%u jank=%u grav=%u gyro=%u",
             in->mainCam, in->outW, in->outH, in->isSuper, in->frames, in->rec, in->tot_jank, g_grav_cnt, g_gyro_cnt);
        if (in->vs && p_vsParamFree) { p_vsParamFree(in->vs); in->vs = NULL; }
        if (in->sens_held) { in->sens_held = 0; sensor_release(); }
    }
    return 0;
}

static int v_process(void *self) {
    uint8_t *b = (uint8_t *)self;
    inst_t *in = get_inst(self, 0);
    if (!in || !in->vs || !p_VDIS_3_0) return 0;
    void *vs = in->vs;

    in->frames++;
    if ((in->frames % 30) == 0) cfg_reload(0);
    cfg_t c = cfg_get();

    uint64_t t0 = now_us();
    int fdt_ms = in->last_f_us ? (int)((t0 - in->last_f_us) / 1000ULL) : 0;
    in->last_f_us = t0;

    uint8_t *inY   = *(uint8_t **)(b + 0x10);
    uint8_t *inUV  = *(uint8_t **)(b + 0x18);
    uint8_t *outY  = *(uint8_t **)(b + 0x28);
    uint8_t *outUV = *(uint8_t **)(b + 0x30);
    int inFd  = *(int32_t *)(b + 0x40);
    int outFd = *(int32_t *)(b + 0x4c);
    int ori   = *(int32_t *)(b + 0x25c);

    int is_rec = (c.enable && inY && inUV && outY && outUV &&
                  !in->isHalfStride &&
                  in->inW >= 320 && in->inH >= 240 &&
                  in->outW >= 320 && in->outH >= 240 &&
                  in->inW <= c.maxw && in->fps <= c.maxfps &&
                  (!c.super_only || in->isSuper));
    int skip_vdis = is_rec ? c.skip : 0;

    uint64_t vdis_us = 0;
    if (!skip_vdis) {
        uint64_t tv0 = now_us();
        if (p_vsSetDualParam)         p_vsSetDualParam(vs, *(int32_t *)(b + 0xb8), 0);
        if (p_vsSetDeviceOrientation) p_vsSetDeviceOrientation(vs, ori);
        if (p_vsSetZoomRatio)         p_vsSetZoomRatio(vs, *(float *)(b + 0x260));
        if (p_vsSetExposureTime)      p_vsSetExposureTime(vs, *(int32_t *)(b + 0x230));
        if (p_vsSetEV) {
            float ev = (float)(*(uint32_t *)(b + 0x250));
            uint32_t evd = *(uint32_t *)(b + 0x24c);
            if (evd) ev /= (float)evd;
            p_vsSetEV(vs, ev);
        }
        if (p_vsSetLux) {
            uint32_t luxn = *(uint32_t *)(b + 0x238), luxd = *(uint32_t *)(b + 0x234);
            uint32_t lux = luxd ? (luxn / luxd) : luxn;
            if ((int32_t)lux > 20) lux -= 0x01000000u;
            p_vsSetLux(vs, (int32_t)lux);
        }
        if (p_vsSetOISMode) p_vsSetOISMode(vs, *(int32_t *)(b + 0x304));
        if (p_vsSetAttribute) {
            p_vsSetAttribute(vs, 0, b + 0x2d7);
            p_vsSetAttribute(vs, 1, b + 0x2d8);
            p_vsSetAttribute(vs, 7, b + 0x2d6);
        }
        uint8_t v[0x60]; memset(v, 0, sizeof(v));
        memcpy(v + 0x30, b + 0x10, 16);
        *(uint64_t *)(v + 0x40) = *(uint64_t *)(b + 0x40);
        memcpy(v + 0x48, b + 0x28, 16);
        *(uint64_t *)(v + 0x58) = *(uint64_t *)(b + 0x4c);
        memcpy(v + 0x20, b + 0x80, 16);
        *(int32_t *)(v + 0x1c) = *(int32_t *)(b + 0x70);
        p_VDIS_3_0(vs, v);
        vdis_us = now_us() - tv0;
    }

    /* Bypass broken 2021 VDIS_LIB HDR10+/LOG output when HAL passes halved strides
     * (8-bit NV12 input into a P010 10-bit output buffer: idiff=inW*inH, odiff=outW*2*alignedH).
     * Let stock VDIS_3_0 run first with unmodified strides so internal buffer tracking / frame
     * release stays intact, then overwrite outY/outUV with a bounds-checked NV12->P010 center-crop. */
    if (!is_rec && !in->isHalfStride) {
        in->non_rec_streak++;
        if (in->non_rec_streak >= 5) in->clip_started = 0;
        return 0;
    }

    if (in->isHalfStride) {
        if (inY && inUV && outY && outUV && in->inW >= in->outW && in->inH >= in->outH) {
            off_t isz = (inFd >= 0) ? lseek(inFd, 0, SEEK_END) : 0;
            off_t osz = (outFd >= 0) ? lseek(outFd, 0, SEEK_END) : 0;
            intptr_t idiff = (intptr_t)(inUV - inY);
            intptr_t odiff = (intptr_t)(outUV - outY);
            int inIs8 = (idiff >= (intptr_t)in->inW * in->inH && idiff < (intptr_t)in->inW * in->inH * 3 / 2);
            int outIs16 = (odiff >= (intptr_t)in->outW * in->outH * 2);
            int outRowB = (in->rawOutS >= in->outW) ? (in->rawOutS * 2) : (in->outW * 2);
            int inRowB = in->inW;
            int ox = ((in->inW - in->outW) / 2) & ~1;
            int oy = ((in->inH - in->outH) / 2) & ~1;
            int uvOutH = in->outH / 2;
            int uvOy = oy / 2;
            if (inIs8 && outIs16 &&
                isz >= idiff + (off_t)(uvOy + uvOutH) * inRowB &&
                osz >= odiff + (off_t)uvOutH * outRowB &&
                odiff >= (off_t)in->outH * outRowB) {
                uint64_t tp0 = now_us();
                dma_sync(inFd, DMA_BUF_SYNC_START | DMA_BUF_SYNC_READ);
                dma_sync(outFd, DMA_BUF_SYNC_START | DMA_BUF_SYNC_WRITE);
                warp_job_t pjob;
                memset(&pjob, 0, sizeof(pjob));
                pjob.inY = inY; pjob.inUV = inUV; pjob.outY = outY; pjob.outUV = outUV;
                pjob.inS = inRowB; pjob.outS = outRowB;
                pjob.outW = in->outW; pjob.outH = in->outH;
                pjob.dux = ox; pjob.dvx = oy; pjob.fast = 9;
                dispatch_warp(&pjob);
                dma_sync(outFd, DMA_BUF_SYNC_END | DMA_BUF_SYNC_WRITE);
                dma_sync(inFd, DMA_BUF_SYNC_END | DMA_BUF_SYNC_READ);
                if (in->clip_started < 2) {
                    in->clip_started++;
                    LOGI("P010_BYPASS %dx%d->%dx%d rawS=%d/%d copy=%lluus",
                         in->inW, in->inH, in->outW, in->outH, in->rawInS, in->rawOutS,
                         (unsigned long long)(now_us() - tp0));
                }
            }
        }
        return 0;
    }

    in->non_rec_streak = 0;
    in->rec++;

    uint64_t target_t = (t0 > (uint64_t)c.delay_ms * 1000ULL) ? (t0 - (uint64_t)c.delay_ms * 1000ULL) : t0;
    float fused_deg, grav_deg, gz_now;
    uint32_t gcnt, gycnt;
    pthread_mutex_lock(&g_sens_lk);
    ring_lookup_locked(target_t, &fused_deg, &grav_deg);
    gz_now = g_gz;
    gcnt = g_grav_cnt;
    gycnt = g_gyro_cnt;
    pthread_mutex_unlock(&g_sens_lk);

    if (!in->clip_started) {
        in->clip_started = 1;
        in->base_deg = c.snap ? (roundf(fused_deg / 90.0f) * 90.0f) : 0.0f;
    }

    float deg = c.has_ang ? c.angle : wrap180((fused_deg - in->base_deg) * (float)c.sign + c.off);
    float rad = deg * (3.14159265f / 180.0f);

    float sc;
    if (c.mode == 1) {
        float half_in = (in->inW < in->inH ? in->inW : in->inH) * 0.5f - 2.0f;
        sc = half_in / hypotf(in->outW * 0.5f, in->outH * 0.5f);
        if (sc > 1.0f) sc = 1.0f;
    } else {
        sc = compute_auto_scale(in->inW, in->inH, in->outW, in->outH, rad);
    }

    float ca = cosf(rad) * sc, sa = sinf(rad) * sc;
    float inCx = (in->inW - 1) * 0.5f, inCy = (in->inH - 1) * 0.5f;
    float outCx = (in->outW - 1) * 0.5f, outCy = (in->outH - 1) * 0.5f;
    float uvInCx = ((in->inW >> 1) - 1) * 0.5f, uvInCy = ((in->inH >> 1) - 1) * 0.5f;
    float uvOutCx = ((in->outW >> 1) - 1) * 0.5f, uvOutCy = ((in->outH >> 1) - 1) * 0.5f;

    warp_job_t job;
    job.inY = inY; job.inUV = inUV; job.outY = outY; job.outUV = outUV;
    job.inW = in->inW; job.inH = in->inH; job.inS = in->inS;
    job.outW = in->outW; job.outH = in->outH; job.outS = in->outS;
    job.dux = (int32_t)llroundf(ca * 65536.0f);
    job.dvx = (int32_t)llroundf(sa * 65536.0f);
    job.duy = (int32_t)llroundf(-sa * 65536.0f);
    job.dvy = (int32_t)llroundf(ca * 65536.0f);
    job.cx_y_fp  = (int32_t)llroundf((inCx - outCx * ca + outCy * sa) * 65536.0f);
    job.cy_y_fp  = (int32_t)llroundf((inCy - outCx * sa - outCy * ca) * 65536.0f);
    job.cx_uv_fp = (int32_t)llroundf((uvInCx - uvOutCx * ca + uvOutCy * sa) * 65536.0f);
    job.cy_uv_fp = (int32_t)llroundf((uvInCy - uvOutCx * sa - uvOutCy * ca) * 65536.0f);
    job.maxU_y  = (in->inW - 1) << 16;
    job.maxV_y  = (in->inH - 1) << 16;
    job.maxU_uv = ((in->inW >> 1) - 1) << 16;
    job.maxV_uv = ((in->inH >> 1) - 1) << 16;
    job.fast = c.fast;

    uint64_t ts0 = now_us(), ts1 = ts0, ts2 = ts0;
    if (c.sync >= 1) {
        dma_sync(inFd, DMA_BUF_SYNC_START | DMA_BUF_SYNC_READ);
        ts1 = now_us();
        dma_sync(outFd, DMA_BUF_SYNC_START | DMA_BUF_SYNC_WRITE);
        ts2 = now_us();
    }
    dispatch_warp(&job);
    uint64_t tw1 = now_us(), te1 = tw1, te2 = tw1;
    if (c.sync >= 1) {
        dma_sync(outFd, DMA_BUF_SYNC_END | DMA_BUF_SYNC_WRITE);
        te1 = now_us();
        if (c.sync == 1) dma_sync(inFd, DMA_BUF_SYNC_END | DMA_BUF_SYNC_READ);
        te2 = now_us();
    }
    uint64_t sin_us = (ts1 - ts0) + (te2 - te1);
    uint64_t sout_us = (ts2 - ts1) + (te1 - tw1);
    uint64_t sync_us = sin_us + sout_us;
    uint64_t warp_us = tw1 - ts2;

    in->win_warp_sum += warp_us;
    if (warp_us > in->win_warp_max) in->win_warp_max = warp_us;
    if (sync_us > in->win_sync_max) in->win_sync_max = sync_us;
    if ((uint32_t)fdt_ms > in->win_fdt_max) in->win_fdt_max = (uint32_t)fdt_ms;
    if (fdt_ms > 42) { in->win_jank++; in->tot_jank++; }
    in->win_n++;

    if (in->rec <= 2 || (in->rec % 30) == 0) {
        uint64_t avg_w = in->win_n ? (in->win_warp_sum / in->win_n) : warp_us;
        LOGI("HLOCK r=%u grav=%.1f fused=%.1f deg=%.1f gz=%.2f vdis=%lluus sin=%lluus w_avg=%lluus w_max=%lluus s_max=%lluus fdt_max=%ums jank=%u g=%u gy=%u",
             in->rec, grav_deg, fused_deg, deg, gz_now, (unsigned long long)vdis_us,
             (unsigned long long)sin_us, (unsigned long long)avg_w,
             (unsigned long long)in->win_warp_max, (unsigned long long)in->win_sync_max,
             in->win_fdt_max, in->win_jank, gcnt, gycnt);
        in->win_warp_sum = in->win_warp_max = in->win_sync_max = 0;
        in->win_n = in->win_fdt_max = in->win_jank = 0;
    }
    return 0;
}

static int v_set(void *self, int cmd, void *p) {
    uint8_t *b = (uint8_t *)self;
    if (!p) return -22;
    inst_t *in = get_inst(self, 1);
    void *vs = in ? in->vs : NULL;
    switch (cmd) {
    case 0x00: {
        uint32_t bt = *(uint32_t *)((uint8_t *)p + 4);
        if (bt == 2) {
            if (in) in->b2++;
            int newS = *(int32_t *)((uint8_t *)p + 0x74);
            if (newS >= 1 && in && newS != in->outS) {
                in->outS = newS;
                if (in->isHalfStride) in->rawOutS = newS;
                if (vs && p_vsSetOutStrideWidth) p_vsSetOutStrideWidth(vs, newS);
            }
            memcpy(b + 0x08, p, 0xb0);
        } else {
            if (in) in->b0++;
            uint64_t inP[2] = { *(uint64_t *)((uint8_t *)p + 0x08), *(uint64_t *)((uint8_t *)p + 0x10) };
            uint64_t outP[2] = { *(uint64_t *)((uint8_t *)p + 0x20), *(uint64_t *)((uint8_t *)p + 0x28) };
            if (vs && p_vsSetPreviewBufInfo)
                p_vsSetPreviewBufInfo(vs, inP, outP, *(int32_t *)((uint8_t *)p + 0x38), *(int32_t *)((uint8_t *)p + 0x44));
        }
        return 0;
    }
    case 0x01: if (vs && p_vsSetPreviewBufSize) p_vsSetPreviewBufSize(vs, p, (uint8_t *)p + 0x0c); return 0;
    case 0x09: memcpy(b + 0xb8, p, 0x20); return 0;
    case 0x0b: *(int32_t *)(b + 0x2f8) = *(int32_t *)p; return 0;
    case 0x0c: memcpy(b + 0x218, p, 0x74); return 0;
    case 0x0f: {
        int n = *(int32_t *)p;
        *(int32_t *)(b + 0x2fc) = n;
        if (vs && p_vsSetFacePos) p_vsSetFacePos(vs, b + 0xd8, n);
        return 0;
    }
    case 0x10: memcpy(b + 0xd8, p, 0x140); return 0;
    case 0x14: memcpy(b + 0x2a0, p, 0x10); return 0;
    case 0x18: *(int32_t *)(b + 0x304) = *(int32_t *)p; return 0;
    case 0x24: memcpy(b + 0x310, p, 0x20); return 0;
    case 0x27: memcpy(b + 0x2b0, p, 0x48); return 0;
    case 0x3a: {
        int v = (*(int32_t *)p == 1) ? 1 : 0;
        *(int32_t *)(b + 0x308) = v; *(int32_t *)p = v;
        if (vs && p_vsSetAttribute) p_vsSetAttribute(vs, 4, p);
        return 0;
    }
    case 0x151: memcpy(b + 0x290, p, 0x10); return 0;
    default: return -22;
    }
}

static int v_get(void *self, int cmd, void *p) {
    if (!p) return -22;
    inst_t *in = get_inst(self, 0);
    void *vs = in ? in->vs : NULL;
    switch (cmd) {
    case 0x00: if (vs && p_vsGetRecordBufInfo) p_vsGetRecordBufInfo(vs, (uint8_t *)p + 0x68, (uint8_t *)p + 0x78); return 0;
    case 0x11: { uint64_t z = 0; if (vs && p_vsGetOffset) p_vsGetOffset(vs, p, (uint8_t *)p + 4, &z); return 0; }
    case 0x18: if (vs && p_vsGetAttribute) p_vsGetAttribute(vs, 3, p); return 0;
    case 0x25: if (vs && p_vsGetMotionState) p_vsGetMotionState(vs, p); return 0;
    case 0x3d: *(int32_t *)p = 0; return 0;
    default: return -22;
    }
}

static void *g_vtbl[7] = {
    (void *)v_d2, (void *)v_d0, (void *)v_init,
    (void *)v_deinit, (void *)v_process, (void *)v_set, (void *)v_get
};

__attribute__((visibility("default")))
void *create_plugin_handle(void) {
    LOGI("create_plugin_handle");
    resolve_vdis();
    uint8_t *obj = (uint8_t *)calloc(1, 0x338);
    if (!obj) return NULL;
    *(void **)obj = g_vtbl;
    *(void **)(obj + 0x330) = calloc(1, 0x60);
    get_inst(obj, 1);
    return obj;
}
