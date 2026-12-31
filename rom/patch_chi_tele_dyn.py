#!/usr/bin/env python3
"""Patch vendor com.qti.chi.override.so for r8q multi-camera unlocks (v7).

On r8q (SM-G781B), applies five dynamic, offset-free patches for Stock Camera
17.x and Expert RAW 6.x:

1. availableMinDigitalZoomList + ANDROID_JPEG_MAX_SIZE (T1, 112 B):
   - ChiCameraType == 4 (Camera 52, Pro / Pro Video T & Expert RAW T):
     Sets indices [5..6] to 1.0015f (0x3F803127) so Tele avoids dedup against
     Main (1.0f) without applying a 3x digital crop on top of the 3x optical
     lens (SCALER_CROP_REGION = Rect(2, 1 - 3262, 2447), ~0.12% crop).
   - ChiCameraType == 14 (Camera 21, Portrait Photo 3x):
     Sets indices [5..6] to 3.0f (0x40400000) to preserve the '1 | 3x' button
     and ARCSOFT_DUAL_CAMERA zoomRatio = 3.0.
   - Both types 4 and 14: sets ANDROID_JPEG_MAX_SIZE (0x00070008) = 36440436
     (exact TotalSize used by CamX ProYuv2Jpeg_JPEG_Aggregator0).

2. "Special supported size" filter (T2, 24 B):
   - Allows ChiCameraType 4 and 14 alongside 5 (CAM_REAR_TELE_BINNING),
     doubling sensor bounds (3264x2448 -> 6528x4896) so 4032x3024 JPEG is
     exposed for Pro T and Portrait 3x.

3. FindBestSensorMode() HI847 redirect (T3, 76 B):
   - On Camera 52 Portrait Video 3x, redirects HI847 modeIndex:1 (3264x1836,
     prev 3264x2448) -> modeIndex:0 (3264x2448) to prevent frame error: type 3
     -> SIGABRT under Pipeline[VideoBeauty].

4. availablePictureStreamConfigurations Expert RAW fix (T4, 48 B):
   - Expert RAW's ScalerCapability.a() skips its SCALER_STREAM_CONFIGURATION_MAP
     fallback for 3264x2448 once 4032x3024/4000x3000 appear in 80720004, then
     rejects its own firstPicCbImgSize(3264x2448) request.
   - For ChiCameraType == 4 only, runs one extra loop iteration pushing
     (33, 3264, 2448, 0) via the function's own std::vector<int>::push_back
     path, leaving Camera 0, 2, and 21 untouched.

5. availableFeatures VIDEO_BOKEH unlock for Portrait Video 3x (T5, 116 B):
   - Camera 52's samsung.android.control.availableFeatures (806e0027) omits
     17 (AvailableFeature.VIDEO_BOKEH), causing BokehEffectController to drop
     effect/strength updates on Portrait Video 3x (Glitch, Colour point,
     Big circle, Blur strength).
   - For ChiCameraType == 4 only, copies the int32 array onto an aligned
     144-byte stack buffer (bounds-checked <= 0x80 bytes, 4-byte aligned,
     duplicate-safe) and appends 17 before calling update_metadata.

Uses dynamic RO cstring / ADRP+ADD / instruction-signature lookup (no fixed
offsets), validates zero-padding, upgrades an existing v6-patched binary in
place (applying T5 only), and composes cleanly when run after
patch_chi_mfev.py (UN1CA / ROM build-time integration). Note: re-running
patch_chi_mfev.py after v7 exceeds mfev's 256-byte tail window check.

Exit codes:
  0  patched (or already patched when --allow-already-patched is given)
  2  already patched (without --allow-already-patched)
  1  aborted without writing output
"""

from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys
from pathlib import Path

SECTION_NAME = b"samsung.android.scaler"
SECTION_CONTROL = b"samsung.android.control"
TAG_MIN_ZOOM = b"availableMinDigitalZoomList"
TAG_AVAIL_FEATURES = b"availableFeatures"
TAG_SPECIAL_SIZE = b"[OFFLINE_DBG][ID:%d] Special supported size(%dx%d -> %dx%d)"
TAG_FIND_BEST_SENSOR_MODE = b"FindBestSensorMode"

# AvailableFeature.VIDEO_BOKEH appended to Camera 52's availableFeatures (806e0027).
VIDEO_BOKEH_FEATURE_ID = 17  # 0x11

# Exact TotalSize used by CamX ProYuv2Jpeg_JPEG_Aggregator0 for Camera 52 4032x3024.
TELE_JPEG_MAX_SIZE = 36440436  # 0x022C0974
ANDROID_JPEG_MAX_SIZE_TAG = 0x00070008
MIN_ZOOM_TELE_BITS = 0x3F803127  # 1.0015f (Cam 52, avoids 1.0f dedup & 3x over-zoom)
MIN_ZOOM_P3X_BITS = 0x40400000   # 3.0f    (Cam 21, keeps Portrait '1 | 3x')
ERAW_NATIVE_ENTRY = (33, 3264, 2448, 0)  # HAL_PIXEL_FORMAT_BLOB, 3264x2448, OUTPUT

# Hook 1 signature (availableMinDigitalZoomList updateMetadata call):
#   ldr x22, [x20, #0x8]
#   mov x2,  x23          <-- replaced with `b tramp1`
#   ldr w1,  [sp, #0x150]
#   mov x3,  x25
#   ldr x0,  [sp, #0x58]
#   blr x22
HOOK1_PREV = 0xF9400696
HOOK1_ORIG = 0xAA1703E2
HOOK1_NEXT = (
    0xB94153E1,
    0xAA1903E3,
    0xF9402FE0,
    0xD63F02C0,
)
TRAMP1_SIZE = 112  # 28 * 4 bytes

# Hook 2 signature (availablePictureStreamConfigurations "Special supported size"):
#   ldr  w15, [sp, #0x6c]   (ChiCameraType)
#   cmp  w15, #5            <-- replaced with `b tramp2`
#   b.ne skip_va
#   ldr  w22, [sp, #0x68]   (sensorH)
HOOK2_PREV = 0xB9406FEF
HOOK2_ORIG = 0x710015FF
HOOK2_NEXT_LDR = 0xB9406BF6
TRAMP2_SIZE = 24  # 6 * 4 bytes

# Hook 3 signature (FindBestSensorMode epilogue, HI847 modeIndex 1 -> 0):
#   bl   <log/helper>
#   mov  x0, x27            <-- replaced with `b tramp3`
#   ldp  x20, x19, [sp, #0x100]
#   ldp  x22, x21, [sp, #0xf0]
#   ldp  x24, x23, [sp, #0xe0]
#   ldp  x26, x25, [sp, #0xd0]
#   ldp  x28, x27, [sp, #0xc0]
#   ldp  x29, x30, [sp, #0xb0]
HOOK3_ORIG = 0xAA1B03E0
HOOK3_NEXT = (
    0xA9504FF4,
    0xA94F57F6,
    0xA94E5FF8,
    0xA94D67FA,
    0xA94C6FFC,
    0xA94B7BFD,
)
TRAMP3_SIZE = 76  # 19 * 4 bytes

# Hook 4 signature (0xa2c70 picture-stream table loop exit, after Hook 2):
#   add  x21, x21, #1
#   add  x26, x26, #0x10
#   cmp  x21, #0x12         <-- replaced with `b tramp4`
#   b.eq exit_va
#   ldur w20, [x26, #-0x8]
HOOK4_PREV = (
    0x910006B5,
    0x9100435A,
)
HOOK4_ORIG = 0xF1004ABF
HOOK4_BODY_LDR = 0xB85F8354
TRAMP4_SIZE = 48  # 8 insns (32 B) + 4 u32 literal (16 B)

# Hook 5 signature (availableFeatures updateMetadata call):
#   ldr  w1,  [sp, #0x150]
#   ldr  x0,  [sp, #0x58]
#   mov  x2,  x21           <-- replaced with `b tramp5`
#   mov  x3,  x23
#   ldr  x26, [x16, #0x8]
#   blr  x26
HOOK5_PREV = (
    0xB94153E1,
    0xF9402FE0,
)
HOOK5_ORIG = 0xAA1503E2
HOOK5_ARG3 = 0xAA1703E3
HOOK5_NEXT = (
    0xF940061A,
    0xD63F0340,
)
TRAMP5_SIZE = 116  # 29 * 4 bytes


def enc_b(src: int, dst: int) -> int:
    diff = dst - src
    if diff % 4 != 0 or not (-0x8000000 <= diff < 0x8000000):
        raise ValueError(f"b out of range: {src:#x} -> {dst:#x}")
    return 0x14000000 | ((diff >> 2) & 0x03FFFFFF)


def enc_bcond(src: int, dst: int, cond: int) -> int:
    diff = dst - src
    if diff % 4 != 0 or not (-0x100000 <= diff < 0x100000):
        raise ValueError(f"b.cond out of range: {src:#x} -> {dst:#x}")
    return 0x54000000 | (((diff >> 2) & 0x7FFFF) << 5) | (cond & 0xF)


def enc_adr(src: int, dst: int, rd: int) -> int:
    diff = dst - src
    if not (-0x100000 <= diff < 0x100000):
        raise ValueError(f"adr out of range: {src:#x} -> {dst:#x}")
    immlo = diff & 0x3
    immhi = (diff >> 2) & 0x7FFFF
    return (immlo << 29) | (0x10 << 24) | (immhi << 5) | (rd & 0x1F)


def decode_b_target(pc: int, ins: int) -> int | None:
    if (ins >> 26) != 0x05:
        return None
    imm = ins & 0x03FFFFFF
    if imm >= 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


def decode_bcond_target(pc: int, ins: int, cond: int | None = None) -> int | None:
    if (ins & 0xFF000010) != 0x54000000:
        return None
    if cond is not None and (ins & 0xF) != cond:
        return None
    imm = (ins >> 5) & 0x7FFFF
    if imm >= 0x40000:
        imm -= 0x80000
    return pc + imm * 4


def is_bcond_ne(ins: int) -> bool:
    return (ins & 0xFF00001F) == 0x54000001


def find_unique_cstring_va(buf: bytes, ro_off: int, ro_va: int, ro_fs: int, text: bytes) -> int:
    needle = b"\x00" + text + b"\x00"
    region = buf[ro_off : ro_off + ro_fs]
    hits = []
    if region.startswith(text + b"\x00"):
        hits.append(0)
    start = 0
    while True:
        idx = region.find(needle, start)
        if idx == -1:
            break
        hits.append(idx + 1)
        start = idx + 1
    if len(hits) != 1:
        raise ValueError(f"expected 1 exact cstring match for {text.decode()!r}, found {len(hits)}")
    return ro_va + hits[0]


def has_adrp_add_ref(words: tuple[int, ...], tx_va: int, start: int, end: int, target_va: int, rd_want: int) -> bool:
    tpage = target_va & ~0xFFF
    tlo = target_va & 0xFFF
    for i in range(max(0, start), min(len(words), end)):
        ins = words[i]
        if (ins & 0x9F000000) != 0x90000000:  # adrp
            continue
        immlo = (ins >> 29) & 0x3
        immhi = (ins >> 5) & 0x7FFFF
        imm = (immhi << 2) | immlo
        if imm & (1 << 20):
            imm -= 1 << 21
        pc = tx_va + i * 4
        page = (pc & ~0xFFF) + (imm << 12)
        if page != tpage:
            continue
        rd = ins & 0x1F
        if rd != rd_want:
            continue
        for j in range(i + 1, min(len(words), end, i + 8)):
            ins2 = words[j]
            if (ins2 & 0xFFC00000) == 0x91000000:  # add imm
                rn = (ins2 >> 5) & 0x1F
                rd2 = ins2 & 0x1F
                imm12 = (ins2 >> 10) & 0xFFF
                if rn == rd and rd2 == rd_want and imm12 == tlo:
                    return True
    return False


def make_tramp1_words(tramp_va: int, ret_va: int) -> list[int]:
    tele_va = tramp_va + 9 * 4
    store_va = tramp_va + 13 * 4
    skip_minzoom_va = tramp_va + 15 * 4
    skip_all_va = tramp_va + 26 * 4
    tele_lo = MIN_ZOOM_TELE_BITS & 0xFFFF
    tele_hi = (MIN_ZOOM_TELE_BITS >> 16) & 0xFFFF
    jmax_lo = TELE_JPEG_MAX_SIZE & 0xFFFF
    jmax_hi = (TELE_JPEG_MAX_SIZE >> 16) & 0xFFFF
    tag_lo = ANDROID_JPEG_MAX_SIZE_TAG & 0xFFFF
    tag_hi = (ANDROID_JPEG_MAX_SIZE_TAG >> 16) & 0xFFFF
    return [
        0xB9406FF0,                                      # 00: ldr  w16, [sp, #0x6c]  (ChiCameraType)
        0x7100121F,                                      # 04: cmp  w16, #4           (CAM_REAR_TELE)
        enc_bcond(tramp_va + 0x08, tele_va, 0x0),        # 08: b.eq tele
        0x71003A1F,                                      # 0c: cmp  w16, #14          (BACK_TELE_DUAL_PORTRAIT)
        enc_bcond(tramp_va + 0x10, skip_all_va, 0x1),    # 10: b.ne skip_all
        0xF100733F,                                      # 14: cmp  x25, #0x1c        (>= 7 floats)
        enc_bcond(tramp_va + 0x18, skip_minzoom_va, 0x3),# 18: b.lo skip_minzoom
        0x52800010 | (((MIN_ZOOM_P3X_BITS >> 16) & 0xFFFF) << 5) | 0x00200000,  # 1c: mov w16, #0x40400000 (3.0f)
        enc_b(tramp_va + 0x20, store_va),                # 20: b    store
        # tele: 1.0015f (0x3F803127)
        0xF100733F,                                      # 24: cmp  x25, #0x1c        (>= 7 floats)
        enc_bcond(tramp_va + 0x28, skip_minzoom_va, 0x3),# 28: b.lo skip_minzoom
        0x52800010 | (tele_lo << 5),                     # 2c: movz w16, #0x3127
        0x72A00010 | (tele_hi << 5),                     # 30: movk w16, #0x3f80, lsl #16
        # store:
        0xB90016F0,                                      # 34: str  w16, [x23, #0x14] (index 5)
        0xB9001AF0,                                      # 38: str  w16, [x23, #0x18] (index 6)
        # skip_minzoom: update ANDROID_JPEG_MAX_SIZE = 36440436
        0xF9402FE0,                                      # 3c: ldr  x0, [sp, #0x58]
        0xD10043FF,                                      # 40: sub  sp, sp, #0x10
        0x52800010 | (jmax_lo << 5),                     # 44: movz w16, #jmax_lo
        0x72A00010 | (jmax_hi << 5),                     # 48: movk w16, #jmax_hi, lsl #16
        0xB90003F0,                                      # 4c: str  w16, [sp]
        0x52800001 | (tag_lo << 5),                      # 50: movz w1, #tag_lo
        0x72A00001 | (tag_hi << 5),                      # 54: movk w1, #tag_hi, lsl #16
        0x910003E2,                                      # 58: mov  x2, sp
        0x52800083,                                      # 5c: movz w3, #4
        0xD63F02C0,                                      # 60: blr  x22
        0x910043FF,                                      # 64: add  sp, sp, #0x10
        # skip_all: resume original instruction sequence
        HOOK1_ORIG,                                      # 68: mov  x2, x23
        enc_b(skip_all_va + 4, ret_va),                  # 6c: b    hook1_va + 4
    ]


def make_tramp2_words(tramp_va: int, hook2_va: int) -> list[int]:
    double_va = hook2_va + 8
    bne_va = hook2_va + 4
    return [
        0x710011FF,                                # 00: cmp  w15, #4     (CAM_REAR_TELE)
        enc_bcond(tramp_va + 0x04, double_va, 0x0),# 04: b.eq double_va
        0x710039FF,                                # 08: cmp  w15, #14    (BACK_TELE_DUAL_PORTRAIT)
        enc_bcond(tramp_va + 0x0C, double_va, 0x0),# 0c: b.eq double_va
        HOOK2_ORIG,                                # 10: cmp  w15, #5     (CAM_REAR_TELE_BINNING)
        enc_b(tramp_va + 0x14, bne_va),            # 14: b    hook2_va + 4 (original b.ne skip_va)
    ]


def make_tramp3_words(tramp_va: int, ret_va: int) -> list[int]:
    skip_va = tramp_va + 17 * 4
    return [
        0xB9400769,                               # 00: ldr  w9, [x27, #0x4]
        0x7100053F,                               # 04: cmp  w9, #1          (modeIndex == 1)
        enc_bcond(tramp_va + 0x08, skip_va, 0x1), # 08: b.ne skip
        0x2942AB69,                               # 0c: ldp  w9, w10, [x27, #0x14]
        0x5281980B,                               # 10: mov  w11, #3264
        0x6B0B013F,                               # 14: cmp  w9, w11
        enc_bcond(tramp_va + 0x18, skip_va, 0x1), # 18: b.ne skip
        0x5280E58C,                               # 1c: mov  w12, #1836
        0x6B0C015F,                               # 20: cmp  w10, w12
        enc_bcond(tramp_va + 0x24, skip_va, 0x1), # 24: b.ne skip
        0xD104836D,                               # 28: sub  x13, x27, #0x120
        0x2942A9A9,                               # 2c: ldp  w9, w10, [x13, #0x14]
        0x6B0B013F,                               # 30: cmp  w9, w11
        enc_bcond(tramp_va + 0x34, skip_va, 0x1), # 34: b.ne skip
        0x5281320C,                               # 38: mov  w12, #2448
        0x6B0C015F,                               # 3c: cmp  w10, w12
        0x9A9B01BB,                               # 40: csel x27, x13, x27, eq (modeIndex 1 -> 0)
        # skip:
        HOOK3_ORIG,                               # 44: mov  x0, x27
        enc_b(skip_va + 4, ret_va),               # 48: b    hook3_va + 4
    ]


def make_tramp4_words(tramp_va: int, body_va: int, exit_va: int) -> list[int]:
    lit_dir_va = tramp_va + 0x2C
    return [
        HOOK4_ORIG,                               # 00: cmp  x21, #0x12
        enc_bcond(tramp_va + 0x04, body_va, 0xB), # 04: b.lt body_va  (entries 0..17)
        enc_bcond(tramp_va + 0x08, exit_va, 0xC), # 08: b.gt exit_va  (after extra entry x21==19)
        0xB9406FF6,                               # 0c: ldr  w22, [sp, #0x6c]  (ChiCameraType)
        0x710012DF,                               # 10: cmp  w22, #4           (CAM_REAR_TELE only)
        enc_bcond(tramp_va + 0x14, exit_va, 0x1), # 14: b.ne exit_va
        enc_adr(tramp_va + 0x18, lit_dir_va, 26), # 18: adr  x26, lit+12
        enc_b(tramp_va + 0x1C, body_va),          # 1c: b    body_va
        *ERAW_NATIVE_ENTRY,                       # 20..2c: (33, 3264, 2448, 0)
    ]


def make_tramp5_words(tramp_va: int, hook5_va: int) -> list[int]:
    loop_va = tramp_va + 0x24
    append_va = tramp_va + 0x44
    pop_pass_va = tramp_va + 0x64
    pass_va = tramp_va + 0x68
    return [
        0xB9406FE9,                                    # 00: ldr  w9, [sp, #0x6c]  (ChiCameraType)
        0x7100113F,                                    # 04: cmp  w9, #4           (CAM_REAR_TELE)
        enc_bcond(tramp_va + 0x08, pass_va, 0x1),      # 08: b.ne pass
        0xF10202FF,                                    # 0c: cmp  x23, #0x80       (<= 32 int32s)
        enc_bcond(tramp_va + 0x10, pass_va, 0x8),      # 10: b.hi pass
        0xF24006FF,                                    # 14: tst  x23, #3          (4-byte aligned)
        enc_bcond(tramp_va + 0x18, pass_va, 0x1),      # 18: b.ne pass
        0xD10243FF,                                    # 1c: sub  sp, sp, #0x90
        0xAA1F03EA,                                    # 20: mov  x10, xzr
        # loop:
        0xEB17015F,                                    # 24: cmp  x10, x23
        enc_bcond(tramp_va + 0x28, append_va, 0x2),    # 28: b.hs append
        0xB86A6AAB,                                    # 2c: ldr  w11, [x21, x10]
        0x7100457F,                                    # 30: cmp  w11, #0x11       (VIDEO_BOKEH)
        enc_bcond(tramp_va + 0x34, pop_pass_va, 0x0),  # 34: b.eq pop_pass
        0xB82A6BEB,                                    # 38: str  w11, [sp, x10]
        0x9100114A,                                    # 3c: add  x10, x10, #4
        enc_b(tramp_va + 0x40, loop_va),               # 40: b    loop
        # append:
        0x5280000B | (VIDEO_BOKEH_FEATURE_ID << 5),    # 44: mov  w11, #0x11
        0xB8376BEB,                                    # 48: str  w11, [sp, x23]
        0x910003E2,                                    # 4c: mov  x2, sp
        0x910012E3,                                    # 50: add  x3, x23, #4
        HOOK5_NEXT[0],                                 # 54: ldr  x26, [x16, #8]
        HOOK5_NEXT[1],                                 # 58: blr  x26
        0x910243FF,                                    # 5c: add  sp, sp, #0x90
        enc_b(tramp_va + 0x60, hook5_va + 0x10),       # 60: b    hook5_va + 0x10 (mov w27, w0)
        # pop_pass:
        0x910243FF,                                    # 64: add  sp, sp, #0x90
        # pass:
        HOOK5_ORIG,                                    # 68: mov  x2, x21
        HOOK5_ARG3,                                    # 6c: mov  x3, x23
        enc_b(tramp_va + 0x70, hook5_va + 0x08),       # 70: b    hook5_va + 0x08 (ldr x26, [x16, #8])
    ]


def patch_elf(data: bytearray) -> tuple[str, dict[str, int]]:
    if len(data) < 64 or data[:4] != b"\x7fELF":
        raise ValueError("not an ELF file")
    if data[4] != 2 or data[5] != 1:
        raise ValueError("not ELF64 little-endian")
    e_machine = struct.unpack_from("<H", data, 18)[0]
    if e_machine != 183:
        raise ValueError(f"not AArch64 (e_machine={e_machine})")

    e_phoff = struct.unpack_from("<Q", data, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", data, 54)
    if e_phentsize < 56 or e_phnum < 2:
        raise ValueError(f"invalid program header table: ent={e_phentsize}, num={e_phnum}")

    ro_seg = None
    tx_seg = None
    load_offsets = []
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        p_type, p_flags = struct.unpack_from("<II", data, off)
        p_offset, p_vaddr, _p_paddr, p_filesz, p_memsz, _p_align = struct.unpack_from("<QQQQQQ", data, off + 8)
        if p_type == 1:  # PT_LOAD
            load_offsets.append(p_offset)
            if p_flags == 4 and ro_seg is None:
                ro_seg = (i, p_offset, p_vaddr, p_filesz, p_memsz)
            elif p_flags == 5 and tx_seg is None:
                tx_seg = (i, p_offset, p_vaddr, p_filesz, p_memsz)

    if ro_seg is None:
        raise ValueError("missing RO PT_LOAD segment")
    if tx_seg is None:
        raise ValueError("missing RX PT_LOAD segment")

    _ro_idx, ro_off, ro_va, ro_fs, _ro_ms = ro_seg
    tx_idx, tx_off, tx_va, tx_fs, _tx_ms = tx_seg
    next_offs = [o for o in load_offsets if o > tx_off]
    if not next_offs:
        raise ValueError("no PT_LOAD segment after RX segment")
    next_off = min(next_offs)
    if tx_off % 4096 != 0 or tx_fs % 4 != 0:
        raise ValueError("RX segment offset/size not aligned")

    sec_va = find_unique_cstring_va(data, ro_off, ro_va, ro_fs, SECTION_NAME)
    ctl_va = find_unique_cstring_va(data, ro_off, ro_va, ro_fs, SECTION_CONTROL)
    tag_va = find_unique_cstring_va(data, ro_off, ro_va, ro_fs, TAG_MIN_ZOOM)
    feat_va = find_unique_cstring_va(data, ro_off, ro_va, ro_fs, TAG_AVAIL_FEATURES)
    spec_va = find_unique_cstring_va(data, ro_off, ro_va, ro_fs, TAG_SPECIAL_SIZE)
    fbsm_va = find_unique_cstring_va(data, ro_off, ro_va, ro_fs, TAG_FIND_BEST_SENSOR_MODE)

    tx_words = struct.unpack_from(f"<{tx_fs // 4}I", data, tx_off)

    # Locate Hook 1 (availableMinDigitalZoomList + jpeg.maxSize)
    h1_matches = []
    h1_already = 0
    for n in range(1, len(tx_words) - 4):
        if tx_words[n - 1] != HOOK1_PREV or tx_words[n + 1 : n + 5] != HOOK1_NEXT:
            continue
        if not (
            has_adrp_add_ref(tx_words, tx_va, n - 24, n, sec_va, 0)
            and has_adrp_add_ref(tx_words, tx_va, n - 24, n, tag_va, 1)
        ):
            continue
        w = tx_words[n]
        hook_va = tx_va + n * 4
        if w == HOOK1_ORIG:
            h1_matches.append(n * 4)
        else:
            tgt = decode_b_target(hook_va, w)
            if tgt is not None and tx_va <= tgt <= tx_va + tx_fs - TRAMP1_SIZE:
                tgt_off = tx_off + (tgt - tx_va)
                expected = struct.pack(f"<{TRAMP1_SIZE // 4}I", *make_tramp1_words(tgt, hook_va + 4))
                if bytes(data[tgt_off : tgt_off + TRAMP1_SIZE]) == expected:
                    h1_already += 1

    # Locate Hook 2 (Special supported size filter: allow ChiCameraType 4, 14, and 5)
    h2_matches = []
    h2_already_idxs = []
    for n in range(1, len(tx_words) - 3):
        if tx_words[n - 1] != HOOK2_PREV or not is_bcond_ne(tx_words[n + 1]) or tx_words[n + 2] != HOOK2_NEXT_LDR:
            continue
        if not has_adrp_add_ref(tx_words, tx_va, n + 2, n + 20, spec_va, 5):
            continue
        w = tx_words[n]
        hook_va = tx_va + n * 4
        if w == HOOK2_ORIG:
            h2_matches.append(n * 4)
        else:
            tgt = decode_b_target(hook_va, w)
            if tgt is not None and tx_va <= tgt <= tx_va + tx_fs - TRAMP2_SIZE:
                tgt_off = tx_off + (tgt - tx_va)
                expected = struct.pack(f"<{TRAMP2_SIZE // 4}I", *make_tramp2_words(tgt, hook_va))
                if bytes(data[tgt_off : tgt_off + TRAMP2_SIZE]) == expected:
                    h2_already_idxs.append(n)

    # Locate Hook 3 (FindBestSensorMode epilogue: HI847 modeIndex 1 -> 0)
    h3_matches = []
    h3_already = 0
    for n in range(1, len(tx_words) - len(HOOK3_NEXT)):
        if tx_words[n + 1 : n + 1 + len(HOOK3_NEXT)] != HOOK3_NEXT:
            continue
        if (tx_words[n - 1] & 0xFC000000) != 0x94000000:  # bl <log/helper>
            continue
        if not has_adrp_add_ref(tx_words, tx_va, n - 24, n, fbsm_va, 3):
            continue
        w = tx_words[n]
        hook_va = tx_va + n * 4
        if w == HOOK3_ORIG:
            h3_matches.append(n * 4)
        else:
            tgt = decode_b_target(hook_va, w)
            if tgt is not None and tx_va <= tgt <= tx_va + tx_fs - TRAMP3_SIZE:
                tgt_off = tx_off + (tgt - tx_va)
                expected = struct.pack(f"<{TRAMP3_SIZE // 4}I", *make_tramp3_words(tgt, hook_va + 4))
                if bytes(data[tgt_off : tgt_off + TRAMP3_SIZE]) == expected:
                    h3_already += 1

    # Locate Hook 4 (0xa2c70 picture-stream table loop exit right after Hook 2)
    h4_matches = []
    h4_already = 0
    h2_anchor_idxs = [m // 4 for m in h2_matches] + h2_already_idxs
    for h2_idx in h2_anchor_idxs:
        for n in range(h2_idx + 12, min(len(tx_words) - 3, h2_idx + 80)):
            if tx_words[n - 2 : n] != HOOK4_PREV or tx_words[n + 2] != HOOK4_BODY_LDR:
                continue
            hook_va = tx_va + n * 4
            exit_va = decode_bcond_target(hook_va + 4, tx_words[n + 1], cond=0x0)  # b.eq
            if exit_va is None:
                continue
            body_va = hook_va + 8
            w = tx_words[n]
            if w == HOOK4_ORIG:
                h4_matches.append((n * 4, body_va, exit_va))
            else:
                tgt = decode_b_target(hook_va, w)
                if tgt is not None and tx_va <= tgt <= tx_va + tx_fs - TRAMP4_SIZE:
                    tgt_off = tx_off + (tgt - tx_va)
                    expected = struct.pack(f"<{TRAMP4_SIZE // 4}I", *make_tramp4_words(tgt, body_va, exit_va))
                    if bytes(data[tgt_off : tgt_off + TRAMP4_SIZE]) == expected:
                        h4_already += 1

    # Locate Hook 5 (availableFeatures VIDEO_BOKEH=17 append for ChiCameraType == 4)
    h5_matches = []
    h5_already = 0
    for n in range(2, len(tx_words) - 3):
        if (
            tx_words[n - 2 : n] != HOOK5_PREV
            or tx_words[n + 1] != HOOK5_ARG3
            or tx_words[n + 2 : n + 4] != HOOK5_NEXT
        ):
            continue
        if not (
            has_adrp_add_ref(tx_words, tx_va, n - 24, n, ctl_va, 0)
            and has_adrp_add_ref(tx_words, tx_va, n - 24, n, feat_va, 1)
        ):
            continue
        w = tx_words[n]
        hook_va = tx_va + n * 4
        if w == HOOK5_ORIG:
            h5_matches.append(n * 4)
        else:
            tgt = decode_b_target(hook_va, w)
            if tgt is not None and tx_va <= tgt <= tx_va + tx_fs - TRAMP5_SIZE:
                tgt_off = tx_off + (tgt - tx_va)
                expected = struct.pack(f"<{TRAMP5_SIZE // 4}I", *make_tramp5_words(tgt, hook_va))
                if bytes(data[tgt_off : tgt_off + TRAMP5_SIZE]) == expected:
                    h5_already += 1

    h2_already = len(h2_already_idxs)
    if (
        h1_already == 1
        and h2_already == 1
        and h3_already == 1
        and h4_already == 1
        and h5_already == 1
        and not (h1_matches or h2_matches or h3_matches or h4_matches or h5_matches)
    ):
        return "already_patched", {}

    upgrade_v6 = (
        h1_already == 1
        and h2_already == 1
        and h3_already == 1
        and h4_already == 1
        and h5_already == 0
        and not (h1_matches or h2_matches or h3_matches or h4_matches)
        and len(h5_matches) == 1
    )
    if upgrade_v6:
        h5_off = tx_off + h5_matches[0]
        h5_va = tx_va + h5_matches[0]
        align16 = ((tx_off + tx_fs + 15) // 16) * 16
        tramp5_off = align16 + 16 if align16 + 16 + TRAMP5_SIZE <= next_off else align16
        total_end = tramp5_off + TRAMP5_SIZE
        if total_end > next_off:
            raise ValueError("insufficient zero-padding space in RX PT_LOAD tail")
        if any(data[tramp5_off:total_end]):
            raise ValueError("RX PT_LOAD tail trampoline area is not zeroed")
        tramp5_va = tx_va + (tramp5_off - tx_off)
        new_tx_sz = total_end - tx_off
        t5_words = make_tramp5_words(tramp5_va, h5_va)
        assert len(t5_words) * 4 == TRAMP5_SIZE
        struct.pack_into("<I", data, h5_off, enc_b(h5_va, tramp5_va))
        struct.pack_into(f"<{len(t5_words)}I", data, tramp5_off, *t5_words)
        phsz_off = e_phoff + tx_idx * e_phentsize + 32
        struct.pack_into("<QQ", data, phsz_off, new_tx_sz, new_tx_sz)
        return "patched_v6_to_v7", {
            "h5": h5_off,
            "t5": tramp5_off,
            "ctl": ctl_va,
            "feat": feat_va,
            "new_tx_sz": new_tx_sz,
        }

    if (
        len(h1_matches) != 1
        or len(h2_matches) != 1
        or len(h3_matches) != 1
        or len(h4_matches) != 1
        or len(h5_matches) != 1
    ):
        raise ValueError(
            f"unexpected hook counts: "
            f"h1={len(h1_matches)}(already={h1_already}) "
            f"h2={len(h2_matches)}(already={h2_already}) "
            f"h3={len(h3_matches)}(already={h3_already}) "
            f"h4={len(h4_matches)}(already={h4_already}) "
            f"h5={len(h5_matches)}(already={h5_already})"
        )

    h1_off = tx_off + h1_matches[0]
    h1_va = tx_va + h1_matches[0]
    h2_off = tx_off + h2_matches[0]
    h2_va = tx_va + h2_matches[0]
    h3_off = tx_off + h3_matches[0]
    h3_va = tx_va + h3_matches[0]
    h4_rel, h4_body_va, h4_exit_va = h4_matches[0]
    h4_off = tx_off + h4_rel
    h4_va = tx_va + h4_rel
    h5_off = tx_off + h5_matches[0]
    h5_va = tx_va + h5_matches[0]

    align16 = ((tx_off + tx_fs + 15) // 16) * 16
    total_need = TRAMP1_SIZE + 16 + TRAMP2_SIZE + 16 + TRAMP3_SIZE + 16 + TRAMP4_SIZE + 16 + TRAMP5_SIZE
    tramp1_off = align16 + 16 if align16 + 16 + total_need <= next_off else align16
    tramp2_off = ((tramp1_off + TRAMP1_SIZE + 15) // 16) * 16
    tramp3_off = ((tramp2_off + TRAMP2_SIZE + 15) // 16) * 16
    tramp4_off = ((tramp3_off + TRAMP3_SIZE + 15) // 16) * 16
    tramp5_align = ((tramp4_off + TRAMP4_SIZE + 15) // 16) * 16
    tramp5_off = tramp5_align + 16 if tramp5_align + 16 + TRAMP5_SIZE <= next_off else tramp5_align
    total_end = tramp5_off + TRAMP5_SIZE
    if total_end > next_off:
        raise ValueError("insufficient zero-padding space in RX PT_LOAD tail")
    if any(data[tramp1_off:total_end]):
        raise ValueError("RX PT_LOAD tail trampoline area is not zeroed")

    tramp1_va = tx_va + (tramp1_off - tx_off)
    tramp2_va = tx_va + (tramp2_off - tx_off)
    tramp3_va = tx_va + (tramp3_off - tx_off)
    tramp4_va = tx_va + (tramp4_off - tx_off)
    tramp5_va = tx_va + (tramp5_off - tx_off)
    new_tx_sz = total_end - tx_off

    t1_words = make_tramp1_words(tramp1_va, h1_va + 4)
    t2_words = make_tramp2_words(tramp2_va, h2_va)
    t3_words = make_tramp3_words(tramp3_va, h3_va + 4)
    t4_words = make_tramp4_words(tramp4_va, h4_body_va, h4_exit_va)
    t5_words = make_tramp5_words(tramp5_va, h5_va)
    assert len(t1_words) * 4 == TRAMP1_SIZE
    assert len(t2_words) * 4 == TRAMP2_SIZE
    assert len(t3_words) * 4 == TRAMP3_SIZE
    assert len(t4_words) * 4 == TRAMP4_SIZE
    assert len(t5_words) * 4 == TRAMP5_SIZE

    struct.pack_into("<I", data, h1_off, enc_b(h1_va, tramp1_va))
    struct.pack_into("<I", data, h2_off, enc_b(h2_va, tramp2_va))
    struct.pack_into("<I", data, h3_off, enc_b(h3_va, tramp3_va))
    struct.pack_into("<I", data, h4_off, enc_b(h4_va, tramp4_va))
    struct.pack_into("<I", data, h5_off, enc_b(h5_va, tramp5_va))
    struct.pack_into(f"<{len(t1_words)}I", data, tramp1_off, *t1_words)
    struct.pack_into(f"<{len(t2_words)}I", data, tramp2_off, *t2_words)
    struct.pack_into(f"<{len(t3_words)}I", data, tramp3_off, *t3_words)
    struct.pack_into(f"<{len(t4_words)}I", data, tramp4_off, *t4_words)
    struct.pack_into(f"<{len(t5_words)}I", data, tramp5_off, *t5_words)

    phsz_off = e_phoff + tx_idx * e_phentsize + 32
    struct.pack_into("<QQ", data, phsz_off, new_tx_sz, new_tx_sz)

    return "patched", {
        "h1": h1_off,
        "t1": tramp1_off,
        "h2": h2_off,
        "t2": tramp2_off,
        "h3": h3_off,
        "t3": tramp3_off,
        "h4": h4_off,
        "t4": tramp4_off,
        "h5": h5_off,
        "t5": tramp5_off,
        "sec": sec_va,
        "ctl": ctl_va,
        "tag": tag_va,
        "feat": feat_va,
        "spec": spec_va,
        "fbsm": fbsm_va,
        "new_tx_sz": new_tx_sz,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("target", type=Path, help="Path to com.qti.chi.override.so (patched in place)")
    ap.add_argument("--allow-already-patched", action="store_true", help="Exit 0 if already patched")
    args = ap.parse_args()

    if not args.target.is_file():
        print(f"ERROR: file not found: {args.target}", file=sys.stderr)
        return 1

    orig = args.target.read_bytes()
    data = bytearray(orig)
    try:
        status, info = patch_elf(data)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if status == "already_patched":
        print(f"Already patched: {args.target}")
        return 0 if args.allow_already_patched else 2

    if len(data) != len(orig):
        print("ERROR: output size changed unexpectedly", file=sys.stderr)
        return 1

    tmp = args.target.with_name(args.target.name + f".tmp.{os.getpid()}")
    tmp.write_bytes(data)
    os.chmod(tmp, args.target.stat().st_mode & 0o777)
    os.replace(tmp, args.target)

    sha = hashlib.sha256(data).hexdigest()
    if status == "patched_v6_to_v7":
        print(
            f"Upgraded r8q CHI v6->v7 in {args.target}: "
            f"h5=0x{info['h5']:x}->0x{info['t5']:x} "
            f"ctl=0x{info['ctl']:x} feat=0x{info['feat']:x} "
            f"new_tx_sz=0x{info['new_tx_sz']:x} sha256={sha}"
        )
        return 0
    print(
        f"Patched r8q CHI v7 in {args.target}: "
        f"h1=0x{info['h1']:x}->0x{info['t1']:x} "
        f"h2=0x{info['h2']:x}->0x{info['t2']:x} "
        f"h3=0x{info['h3']:x}->0x{info['t3']:x} "
        f"h4=0x{info['h4']:x}->0x{info['t4']:x} "
        f"h5=0x{info['h5']:x}->0x{info['t5']:x} "
        f"sec=0x{info['sec']:x} ctl=0x{info['ctl']:x} tag=0x{info['tag']:x} "
        f"feat=0x{info['feat']:x} spec=0x{info['spec']:x} fbsm=0x{info['fbsm']:x} "
        f"new_tx_sz=0x{info['new_tx_sz']:x} sha256={sha}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
