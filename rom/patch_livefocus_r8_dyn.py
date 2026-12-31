#!/usr/bin/env python3
"""Patch R8Param T-W sensor size table in Samsung LiveFocus engines (r8q).

Works dynamically (zero hardcoded offsets) on both:
  - /vendor/lib64/liblivefocus_preview_engine.so
  - /vendor/lib64/liblivefocus_capture_engine.so

Root cause:
  On Galaxy S20 FE 5G (r8q / SM-G781B), R8Param's constructor loads the stale
  2016x1512 table (4032/2 x 3024/2) into the T-W (telephoto-wide) sensor slot
  (+0x88/+0x98), while both the live HI847 stream (chxpipeline.cpp) and the
  factory calibration (TripleZTCalibration_wt.bin) are 3264x2448. That makes
  ArcSoft_DualCamRefocus return nRet=0x10007 (depthResult=1, "Find a subject
  to focus on.") in Portrait Photo 3x.

Fix:
  Both libraries already carry the matching (3264, 3264, 3264, 2448) and
  (2448, 1836, 1506, 2448) tables in .rodata. Because the 2016x1512 entries are
  shared with another device constructor in liblivefocus_preview_engine.so,
  this patcher redirects only the ADRP (if the page differs) and LDR qN loads
  inside R8Param's constructor — zero .rodata overwrites, zero code caves, and
  zero PT_LOAD growth.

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

OLD_W = (2016, 2016, 2016, 1512)
OLD_H = (1512, 1134, 908, 1512)
NEW_W = (3264, 3264, 3264, 2448)
NEW_H = (2448, 1836, 1506, 2448)

R8_VTABLE_SYM = b"_ZTV7R8Param"
R_AARCH64_GLOB_DAT = 1025


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_elf64(data: bytes):
    if len(data) < 64 or data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise RuntimeError("Not an ELF64 little-endian binary")
    e_machine = struct.unpack_from("<H", data, 18)[0]
    if e_machine != 183:
        raise RuntimeError(f"Expected AArch64 (183), got e_machine={e_machine}")

    e_phoff, e_shoff = struct.unpack_from("<QQ", data, 32)
    e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHHHH", data, 54)

    loads = []
    for i in range(e_phnum):
        p_type, _p_flags, p_offset, p_vaddr, _p_paddr, p_filesz, _p_memsz, _p_align = struct.unpack_from(
            "<IIQQQQQQ", data, e_phoff + i * e_phentsize
        )
        if p_type == 1:  # PT_LOAD
            loads.append((p_vaddr, p_vaddr + p_filesz, p_offset))

    sh_headers = []
    for i in range(e_shnum):
        sh = struct.unpack_from("<IIQQQQIIQQ", data, e_shoff + i * e_shentsize)
        sh_headers.append(sh)

    shstr_off = sh_headers[e_shstrndx][4]
    sections = {}
    for sh in sh_headers:
        name_off = sh[0]
        end = data.find(b"\x00", shstr_off + name_off)
        name = bytes(data[shstr_off + name_off : end])
        sections[name] = {
            "type": sh[1],
            "addr": sh[3],
            "off": sh[4],
            "size": sh[5],
            "link": sh[6],
            "entsize": sh[9],
        }
    return loads, sections


def va_to_off(loads, va: int) -> int:
    for a, b, off in loads:
        if a <= va < b:
            return off + (va - a)
    raise RuntimeError(f"VA 0x{va:x} not inside any PT_LOAD segment")


def read_cstr(data: bytes | bytearray, off: int) -> bytes:
    end = data.find(b"\x00", off)
    return bytes(data[off:end]) if end >= 0 else b""


def find_r8_vtable_got(data: bytes, sections: dict) -> int:
    dynsym = sections.get(b".dynsym")
    dynstr = sections.get(b".dynstr")
    rela_dyn = sections.get(b".rela.dyn")
    if not dynsym or not dynstr or not rela_dyn:
        raise RuntimeError("Missing .dynsym / .dynstr / .rela.dyn")

    sym_idx = None
    count = dynsym["size"] // dynsym["entsize"]
    for i in range(count):
        off = dynsym["off"] + i * dynsym["entsize"]
        st_name = struct.unpack_from("<I", data, off)[0]
        if read_cstr(data, dynstr["off"] + st_name) == R8_VTABLE_SYM:
            sym_idx = i
            break
    if sym_idx is None:
        raise RuntimeError(f"Symbol {R8_VTABLE_SYM.decode()} not found in .dynsym")

    rcount = rela_dyn["size"] // rela_dyn["entsize"]
    gots = []
    for i in range(rcount):
        r_offset, r_info, _r_addend = struct.unpack_from("<QQq", data, rela_dyn["off"] + i * rela_dyn["entsize"])
        r_sym = r_info >> 32
        r_type = r_info & 0xFFFFFFFF
        if r_sym == sym_idx and r_type == R_AARCH64_GLOB_DAT:
            gots.append(r_offset)
    if len(gots) != 1:
        raise RuntimeError(f"Expected 1 GOT slot for _ZTV7R8Param, found {[hex(g) for g in gots]}")
    return gots[0]


def sign_ext(val: int, bits: int) -> int:
    sign = 1 << (bits - 1)
    return (val & (sign - 1)) - (val & sign)


def dec_adrp(word: int, pc: int):
    if (word & 0x9F000000) != 0x90000000:
        return None
    rd = word & 0x1F
    immlo = (word >> 29) & 0x3
    immhi = (word >> 5) & 0x7FFFF
    imm = sign_ext((immhi << 2) | immlo, 21) << 12
    return rd, (pc & ~0xFFF) + imm


def enc_adrp(pc: int, target_page: int, rd: int) -> int:
    if target_page & 0xFFF:
        raise ValueError(f"Unaligned ADRP page 0x{target_page:x}")
    delta = (target_page - (pc & ~0xFFF)) >> 12
    if not (-(1 << 20) <= delta < (1 << 20)):
        raise ValueError(f"ADRP target 0x{target_page:x} out of range from 0x{pc:x}")
    immlo = delta & 0x3
    immhi = (delta >> 2) & 0x7FFFF
    return 0x90000000 | (immlo << 29) | (immhi << 5) | rd


def dec_ldr_x_uimm(word: int):
    if (word & 0xFFC00000) != 0xF9400000:
        return None
    rt = word & 0x1F
    rn = (word >> 5) & 0x1F
    imm12 = (word >> 10) & 0xFFF
    return rt, rn, imm12 * 8


def dec_ldr_q_uimm(word: int):
    if (word & 0xFFC00000) != 0x3DC00000:
        return None
    rt = word & 0x1F
    rn = (word >> 5) & 0x1F
    imm12 = (word >> 10) & 0xFFF
    return rt, rn, imm12 * 16


def enc_ldr_q_uimm(rn: int, rt: int, byte_off: int) -> int:
    if byte_off % 16 != 0 or not (0 <= byte_off // 16 < 0x1000):
        raise ValueError(f"LDR Q offset 0x{byte_off:x} out of range")
    return 0x3DC00000 | ((byte_off // 16) << 10) | (rn << 5) | rt


def dec_stur_q(word: int):
    # STUR Qt, [Xn, #simm9]: 0011_1100_100_simm9_00_Rn_Rt
    if (word & 0xFFE00C00) != 0x3C800000:
        return None
    rt = word & 0x1F
    rn = (word >> 5) & 0x1F
    simm9 = sign_ext((word >> 12) & 0x1FF, 9)
    return rt, rn, simm9


def find_r8_ctor_got_ref(data: bytes, text: dict, got_va: int) -> int:
    t_off = text["off"]
    t_va = text["addr"]
    t_size = text["size"]
    got_page = got_va & ~0xFFF
    got_lo = got_va & 0xFFF
    adrp_pages = {}
    hits = []

    for rel in range(0, t_size - 3, 4):
        pc = t_va + rel
        w = struct.unpack_from("<I", data, t_off + rel)[0]
        a = dec_adrp(w, pc)
        if a is not None:
            adrp_pages[a[0]] = a[1]
            continue
        lx = dec_ldr_x_uimm(w)
        if lx is not None:
            _rt, rn, off = lx
            if adrp_pages.get(rn) == got_page and off == got_lo:
                hits.append(pc)
    if len(hits) != 1:
        raise RuntimeError(f"Expected 1 R8Param GOT ref in .text, found {[hex(h) for h in hits]}")
    return hits[0]


def find_rodata_quad(data: bytes, rodata: dict, quad: tuple[int, int, int, int], prefer_page: int) -> int:
    pat = struct.pack("<4I", *quad)
    buf = data[rodata["off"] : rodata["off"] + rodata["size"]]
    matches = []
    pos = 0
    while True:
        idx = buf.find(pat, pos)
        if idx < 0:
            break
        va = rodata["addr"] + idx
        if va % 16 == 0:
            matches.append(va)
        pos = idx + 4
    if not matches:
        raise RuntimeError(f"Could not locate aligned quad {quad} in .rodata")
    matches.sort(key=lambda va: (0 if (va & ~0xFFF) == prefer_page else 1, abs(va - prefer_page)))
    return matches[0]


def locate_tw_loads(data: bytes, loads: list, text: dict, got_ref_va: int):
    # Scan the R8Param constructor window around got_ref_va for the ldr qN loads
    # feeding stur qN, [x0, #0x88] (mainW) and stur qN, [x0, #0x98] (mainH).
    win_start = max(text["addr"], got_ref_va - 0x40)
    win_end = min(text["addr"] + text["size"], got_ref_va + 0x100)

    # Track per-GPR adrp (value, pc) and per-Q register (target_va, ldr_va, ldr_rn, ldr_rt, adrp_va)
    gprs: dict[int, tuple[int, int]] = {}
    qregs: dict[int, tuple[int, int, int, int, int]] = {}
    found: dict[int, tuple[int, int, int, int, int]] = {}

    for pc in range(win_start, win_end, 4):
        w = struct.unpack_from("<I", data, va_to_off(loads, pc))[0]
        a = dec_adrp(w, pc)
        if a is not None:
            gprs[a[0]] = (a[1], pc)
            continue
        lq = dec_ldr_q_uimm(w)
        if lq is not None:
            rt, rn, off = lq
            if rn in gprs:
                page, adrp_pc = gprs[rn]
                qregs[rt] = (page + off, pc, rn, rt, adrp_pc)
            continue
        sq = dec_stur_q(w)
        if sq is not None:
            rt, rn, off = sq
            if rn == 0 and off in (0x88, 0x98) and rt in qregs:
                found[off] = qregs[rt]

    if 0x88 not in found or 0x98 not in found:
        raise RuntimeError(f"Failed to trace R8Param +0x88/+0x98 loads (found={list(found.keys())})")
    return found[0x88], found[0x98]


def patch_bytes(data: bytearray, allow_already_patched: bool = False) -> tuple[str, list[str]]:
    loads, sections = parse_elf64(data)
    text = sections.get(b".text")
    rodata = sections.get(b".rodata")
    if not text or not rodata:
        raise RuntimeError("Missing .text or .rodata section")

    got_va = find_r8_vtable_got(data, sections)
    got_ref_va = find_r8_ctor_got_ref(data, text, got_va)
    w_info, h_info = locate_tw_loads(data, loads, text, got_ref_va)

    w_cur_va, w_ldr_va, w_rn, w_rt, w_adrp_va = w_info
    h_cur_va, h_ldr_va, h_rn, h_rt, h_adrp_va = h_info
    cur_w = struct.unpack_from("<4I", data, va_to_off(loads, w_cur_va))
    cur_h = struct.unpack_from("<4I", data, va_to_off(loads, h_cur_va))

    if cur_w == NEW_W and cur_h == NEW_H:
        if allow_already_patched:
            return "already", [f"Already patched (W@0x{w_cur_va:x}={cur_w}, H@0x{h_cur_va:x}={cur_h})"]
        raise RuntimeError("already_patched")

    if cur_w != OLD_W or cur_h != OLD_H:
        raise RuntimeError(
            f"Unexpected R8Param T-W table: W@0x{w_cur_va:x}={cur_w} (exp {OLD_W}), "
            f"H@0x{h_cur_va:x}={cur_h} (exp {OLD_H})"
        )

    # Safety check: ensure ADRP register is only consumed by this single LDR Q in the constructor window.
    for adrp_va, ldr_va, rn in ((w_adrp_va, w_ldr_va, w_rn), (h_adrp_va, h_ldr_va, h_rn)):
        for pc in range(adrp_va + 4, ldr_va + 16, 4):
            if pc == ldr_va or pc >= text["addr"] + text["size"]:
                continue
            w = struct.unpack_from("<I", data, va_to_off(loads, pc))[0]
            if dec_adrp(w, pc) is not None and (w & 0x1F) == rn:
                break
            lq = dec_ldr_q_uimm(w)
            if lq is not None and lq[1] == rn:
                raise RuntimeError(f"ADRP @ 0x{adrp_va:x} (x{rn}) is reused by another LDR Q @ 0x{pc:x}")

    new_w_va = find_rodata_quad(data, rodata, NEW_W, w_cur_va & ~0xFFF)
    new_h_va = find_rodata_quad(data, rodata, NEW_H, new_w_va & ~0xFFF)

    # Ensure each LDR Q's ADRP isn't shared with anything else when changing page.
    notes = []
    for label, adrp_va, ldr_va, rn, rt, cur_va, new_va, new_q in (
        ("W", w_adrp_va, w_ldr_va, w_rn, w_rt, w_cur_va, new_w_va, NEW_W),
        ("H", h_adrp_va, h_ldr_va, h_rn, h_rt, h_cur_va, new_h_va, NEW_H),
    ):
        new_page = new_va & ~0xFFF
        cur_page = cur_va & ~0xFFF
        if new_page != cur_page:
            struct.pack_into("<I", data, va_to_off(loads, adrp_va), enc_adrp(adrp_va, new_page, rn))
            notes.append(f"{label} adrp @ 0x{adrp_va:x}: 0x{cur_page:x} -> 0x{new_page:x}")
        struct.pack_into("<I", data, va_to_off(loads, ldr_va), enc_ldr_q_uimm(rn, rt, new_va & 0xFFF))
        notes.append(f"{label} ldr  @ 0x{ldr_va:x}: 0x{cur_va:x} -> 0x{new_va:x} {new_q}")

    # Re-verify end-to-end by re-decoding the patched binary.
    vw_info, vh_info = locate_tw_loads(data, loads, text, got_ref_va)
    vw = struct.unpack_from("<4I", data, va_to_off(loads, vw_info[0]))
    vh = struct.unpack_from("<4I", data, va_to_off(loads, vh_info[0]))
    if vw != NEW_W or vh != NEW_H:
        raise RuntimeError(f"Post-patch verification failed: W={vw}, H={vh}")

    return "patched", notes


def main() -> int:
    ap = argparse.ArgumentParser(description="Dynamically patch R8Param T-W sensor size (2016x1512 -> 3264x2448).")
    ap.add_argument("input", type=Path, help="Input liblivefocus_preview_engine.so or liblivefocus_capture_engine.so")
    ap.add_argument("output", type=Path, nargs="?", help="Output path (default: patch in-place)")
    ap.add_argument("--allow-already-patched", action="store_true", help="Exit 0 instead of 2 if already patched")
    ap.add_argument("--dry-run", action="store_true", help="Verify and print changes without writing")
    args = ap.parse_args()

    out_path = args.output or args.input
    raw = bytearray(args.input.read_bytes())
    orig_sha = sha256_bytes(raw)

    try:
        status, notes = patch_bytes(raw, allow_already_patched=args.allow_already_patched)
    except RuntimeError as e:
        if str(e) == "already_patched":
            print(f"ALREADY PATCHED: {args.input} (sha256={orig_sha})")
            return 2
        print(f"ABORT: {e}", file=sys.stderr)
        return 1

    if status == "already":
        print(f"OK (already patched): {args.input} (sha256={orig_sha})")
        return 0

    new_sha = sha256_bytes(raw)
    print(f"PATCHED: {args.input.name} ({orig_sha[:12]} -> {new_sha[:12]})")
    for n in notes:
        print(f"  {n}")

    if args.dry_run:
        print("Dry-run: no file written.")
        return 0

    tmp = out_path.with_name(f".{out_path.name}.tmp")
    tmp.write_bytes(raw)
    os.replace(tmp, out_path)
    print(f"Wrote {out_path} ({len(raw)} bytes, sha256={new_sha})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
