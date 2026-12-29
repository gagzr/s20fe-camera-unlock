#!/usr/bin/env python3
"""Patch vendor com.qti.chi.override.so for 3x Telephoto in Pro / Pro Video.

On r8q (SM-G781B), Camera 52 (CAM_REAR_TELE, ChiCameraType == 4, HI847 3264x2448)
needs three static-metadata fixes for Stock Camera 17.x Pro & Pro Video:

1. availableMinDigitalZoomList:
   Camera 52 emits [1, 1, 1, 1, 1, 1.0, 1.0]. Samsung Camera 17.x deduplicates
   Pro / Pro Video lens buttons by zoom level, so Tele (1.0) collides with Main
   (1.0) and is silently dropped.
   -> Sets indices [5] and [6] to 3.0f when ChiCameraType == 4 and len >= 0x1c.

2. availablePictureStreamConfigurations ("Special supported size" filter):
   Pro Photo requests BACK_CAMERA_RESOLUTION (4032x3024) on Camera 52, but the
   HAL filter only doubles the sensor bounds (3264x2448 -> 6528x4896) for
   ChiCameraType == 5 (CAM_REAR_TELE_BINNING), dropping all 4032/4000 JPEG entries
   and causing PrepareMakerRequest to throw IllegalArgumentException (hang).
   -> Allows ChiCameraType == 4 in addition to 5 (leaving Camera 21 untouched).

3. ANDROID_JPEG_MAX_SIZE (0x00070008):
   Camera 52's static android.jpeg.maxSize stays at 23970824 (3264x2448*3 + 8),
   while CamX's ProYuv2Jpeg_JPEG_Aggregator0 uses TotalSize = 36440436 for
   4032x3024. That mismatch first fails ValidateBufferSize() ("Camera failed"),
   and if set to 36578312 instead of 36440436, ImageReader misses the
   camera3_jpeg_blob_t trailer and saves ~34 MB of trailing zeros (~36.5 MB JPG).
   -> Calls SetMetadata(meta, 0x00070008, &36440436, 4) for ChiCameraType == 4.

Uses dynamic RO cstring / ADRP+ADD / instruction-signature lookup (no fixed
offsets), validates zero-padding, and composes cleanly with patch_chi_mfev.py
in either order.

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
TAG_MIN_ZOOM = b"availableMinDigitalZoomList"
TAG_SPECIAL_SIZE = b"[OFFLINE_DBG][ID:%d] Special supported size(%dx%d -> %dx%d)"

# Exact TotalSize used by CamX ProYuv2Jpeg_JPEG_Aggregator0 for Camera 52 4032x3024.
TELE_JPEG_MAX_SIZE = 36440436  # 0x022C0974
ANDROID_JPEG_MAX_SIZE_TAG = 0x00070008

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
TRAMP1_SIZE = 84  # 21 * 4 bytes

# Hook 2 signature (availablePictureStreamConfigurations "Special supported size"):
#   ldr  w15, [sp, #0x6c]   (ChiCameraType)
#   cmp  w15, #5            <-- replaced with `b tramp2`
#   b.ne skip_va
#   ldr  w22, [sp, #0x68]   (sensorH)
HOOK2_PREV = 0xB9406FEF
HOOK2_ORIG = 0x710015FF
HOOK2_NEXT_LDR = 0xB9406BF6
TRAMP2_SIZE = 16  # 4 * 4 bytes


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


def decode_b_target(pc: int, ins: int) -> int | None:
    if (ins >> 26) != 0x05:
        return None
    imm = ins & 0x03FFFFFF
    if imm >= 0x02000000:
        imm -= 0x04000000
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
    skip_minzoom_va = tramp_va + 8 * 4
    skip_all_va = tramp_va + 19 * 4
    jmax_lo = TELE_JPEG_MAX_SIZE & 0xFFFF
    jmax_hi = (TELE_JPEG_MAX_SIZE >> 16) & 0xFFFF
    tag_lo = ANDROID_JPEG_MAX_SIZE_TAG & 0xFFFF
    tag_hi = (ANDROID_JPEG_MAX_SIZE_TAG >> 16) & 0xFFFF
    return [
        0xB9406FF0,                                      # 00: ldr  w16, [sp, #0x6c]  (ChiCameraType)
        0x7100121F,                                      # 04: cmp  w16, #4           (CAM_REAR_TELE)
        enc_bcond(tramp_va + 0x08, skip_all_va, 0x1),    # 08: b.ne skip_all
        0xF100733F,                                      # 0c: cmp  x25, #0x1c        (>= 7 floats)
        enc_bcond(tramp_va + 0x10, skip_minzoom_va, 0x3),# 10: b.lo skip_minzoom
        0x52A80810,                                      # 14: mov  w16, #0x40400000  (3.0f)
        0xB90016F0,                                      # 18: str  w16, [x23, #0x14] (index 5)
        0xB9001AF0,                                      # 1c: str  w16, [x23, #0x18] (index 6)
        # skip_minzoom: update ANDROID_JPEG_MAX_SIZE = 36440436
        0xF9402FE0,                                      # 20: ldr  x0, [sp, #0x58]
        0xD10043FF,                                      # 24: sub  sp, sp, #0x10
        0x52800010 | (jmax_lo << 5),                     # 28: movz w16, #jmax_lo
        0x72A00010 | (jmax_hi << 5),                     # 2c: movk w16, #jmax_hi, lsl #16
        0xB90003F0,                                      # 30: str  w16, [sp]
        0x52800001 | (tag_lo << 5),                      # 34: movz w1, #tag_lo
        0x72A00001 | (tag_hi << 5),                      # 38: movk w1, #tag_hi, lsl #16
        0x910003E2,                                      # 3c: mov  x2, sp
        0x52800083,                                      # 40: movz w3, #4
        0xD63F02C0,                                      # 44: blr  x22
        0x910043FF,                                      # 48: add  sp, sp, #0x10
        # skip_all: resume original instruction sequence
        HOOK1_ORIG,                                      # 4c: mov  x2, x23
        enc_b(skip_all_va + 4, ret_va),                  # 50: b    hook1_va + 4
    ]


def make_tramp2_words(tramp_va: int, hook2_va: int) -> list[int]:
    double_va = hook2_va + 8
    bne_va = hook2_va + 4
    return [
        0x710011FF,                                # 00: cmp  w15, #4     (CAM_REAR_TELE)
        enc_bcond(tramp_va + 0x04, double_va, 0x0),# 04: b.eq double_va
        HOOK2_ORIG,                                # 08: cmp  w15, #5     (CAM_REAR_TELE_BINNING)
        enc_b(tramp_va + 0x0C, bne_va),            # 0c: b    hook2_va + 4 (original b.ne skip_va)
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
    tag_va = find_unique_cstring_va(data, ro_off, ro_va, ro_fs, TAG_MIN_ZOOM)
    spec_va = find_unique_cstring_va(data, ro_off, ro_va, ro_fs, TAG_SPECIAL_SIZE)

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

    # Locate Hook 2 (Special supported size filter: allow ChiCameraType 4 and 5)
    h2_matches = []
    h2_already = 0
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
                    h2_already += 1

    if h1_already == 1 and h2_already == 1 and not h1_matches and not h2_matches:
        return "already_patched", {}
    if len(h1_matches) != 1 or len(h2_matches) != 1:
        raise ValueError(
            f"unexpected hook counts: h1={len(h1_matches)} (already={h1_already}), "
            f"h2={len(h2_matches)} (already={h2_already})"
        )

    h1_off = tx_off + h1_matches[0]
    h1_va = tx_va + h1_matches[0]
    h2_off = tx_off + h2_matches[0]
    h2_va = tx_va + h2_matches[0]

    align16 = ((tx_off + tx_fs + 15) // 16) * 16
    tramp1_off = align16 + 16 if align16 + 16 + TRAMP1_SIZE + 16 + TRAMP2_SIZE <= next_off else align16
    tramp2_off = ((tramp1_off + TRAMP1_SIZE + 15) // 16) * 16
    total_end = tramp2_off + TRAMP2_SIZE
    if total_end > next_off:
        raise ValueError("insufficient zero-padding space in RX PT_LOAD tail")
    if any(data[tramp1_off:total_end]):
        raise ValueError("RX PT_LOAD tail trampoline area is not zeroed")

    tramp1_va = tx_va + (tramp1_off - tx_off)
    tramp2_va = tx_va + (tramp2_off - tx_off)
    new_tx_sz = total_end - tx_off

    t1_words = make_tramp1_words(tramp1_va, h1_va + 4)
    t2_words = make_tramp2_words(tramp2_va, h2_va)
    assert len(t1_words) * 4 == TRAMP1_SIZE
    assert len(t2_words) * 4 == TRAMP2_SIZE

    struct.pack_into("<I", data, h1_off, enc_b(h1_va, tramp1_va))
    struct.pack_into("<I", data, h2_off, enc_b(h2_va, tramp2_va))
    struct.pack_into(f"<{len(t1_words)}I", data, tramp1_off, *t1_words)
    struct.pack_into(f"<{len(t2_words)}I", data, tramp2_off, *t2_words)

    phsz_off = e_phoff + tx_idx * e_phentsize + 32
    struct.pack_into("<QQ", data, phsz_off, new_tx_sz, new_tx_sz)

    return "patched", {
        "h1": h1_off,
        "t1": tramp1_off,
        "h2": h2_off,
        "t2": tramp2_off,
        "sec": sec_va,
        "tag": tag_va,
        "spec": spec_va,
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
    print(
        f"Patched tele Pro/ProVideo in {args.target}: "
        f"h1=0x{info['h1']:x}->0x{info['t1']:x} "
        f"h2=0x{info['h2']:x}->0x{info['t2']:x} "
        f"sec=0x{info['sec']:x} tag=0x{info['tag']:x} spec=0x{info['spec']:x} "
        f"new_tx_sz=0x{info['new_tx_sz']:x} sha256={sha}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
