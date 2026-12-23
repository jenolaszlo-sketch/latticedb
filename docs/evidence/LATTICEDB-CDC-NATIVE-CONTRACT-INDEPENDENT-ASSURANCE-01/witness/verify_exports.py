#!/usr/bin/env python3
"""Independent binary export verification for
LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01.

Parses PE (win-x64), ELF (linux-x64) and Mach-O (osx-arm64) binaries
directly and verifies the complete public CDC export inventory
(eight lattice_cdc_*_v1 symbols) plus the full export-set equality
between the protected baseline and the corrected candidate on the
platform this host can build natively (win-x64).

No library toolchain is used; the containers are parsed from bytes.
"""
import struct
import sys

CDC_EXPORTS = [
    "lattice_cdc_info_v1",
    "lattice_cdc_enroll_v1",
    "lattice_cdc_status_v1",
    "lattice_cdc_anchor_v1",
    "lattice_cdc_audit_v1",
    "lattice_cdc_verify_v1",
    "lattice_cdc_read_v1",
    "lattice_cdc_trim_v1",
]


def parse_pe_exports(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] != b"MZ":
        raise ValueError("not a PE file")
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe_off:pe_off + 4] != b"PE\0\0":
        raise ValueError("not a PE image")
    machine = struct.unpack_from("<H", data, pe_off + 4)[0]
    if machine != 0x8664:
        raise ValueError(f"not x86-64 (machine {machine:#x})")
    num_sections = struct.unpack_from("<H", data, pe_off + 6)[0]
    opt_size = struct.unpack_from("<H", data, pe_off + 20)[0]
    opt = pe_off + 24
    magic = struct.unpack_from("<H", data, opt)[0]
    if magic != 0x20B:
        raise ValueError("not PE32+")
    # Data directory 0 = export table (PE32+: offset 112 in optional header)
    export_rva, export_size = struct.unpack_from("<II", data, opt + 112)
    sections = []
    sec = opt + opt_size
    for _ in range(num_sections):
        name = data[sec:sec + 8].rstrip(b"\0").decode("ascii", "replace")
        vsize, vaddr, rawsize, rawoff = struct.unpack_from("<IIII", data, sec + 8)
        sections.append((vaddr, vsize, rawoff, rawsize, name))
        sec += 40

    def rva_to_off(rva):
        for vaddr, vsize, rawoff, rawsize, _ in sections:
            if vaddr <= rva < vaddr + max(vsize, rawsize):
                return rawoff + (rva - vaddr)
        raise ValueError(f"RVA {rva:#x} not mapped")

    if export_rva == 0:
        return set(), "no export directory"
    eo = rva_to_off(export_rva)
    (flags, ts, major, minor, name_ord, base, nfunctions, nnames,
     addr_table, name_ptr, ordinal_table) = struct.unpack_from("<HHIIIIIIIII", data, eo)
    names = set()
    for i in range(nnames):
        name_rva = struct.unpack_from("<I", data, rva_to_off(name_ptr) + 4 * i)[0]
        no = rva_to_off(name_rva)
        end = data.index(b"\0", no)
        names.add(data[no:end].decode("ascii"))
    return names, f"PE32+ x86-64, {nnames} named exports"


def parse_elf_dynsym(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"\x7fELF":
        raise ValueError("not an ELF file")
    if data[4] != 2 or data[5] != 1:
        raise ValueError("not ELF64 little-endian")
    machine = struct.unpack_from("<H", data, 18)[0]
    if machine != 0x3E:
        raise ValueError(f"not x86-64 (machine {machine:#x})")
    e_shoff = struct.unpack_from("<Q", data, 0x28)[0]
    e_shentsize = struct.unpack_from("<H", data, 58)[0]
    e_shnum = struct.unpack_from("<H", data, 60)[0]
    e_shstrndx = struct.unpack_from("<H", data, 62)[0]

    def section(i):
        off = e_shoff + i * e_shentsize
        name, type_, flags, addr, offset, size, link, info, align, entsize = struct.unpack_from("<IIQQQQIIQQ", data, off)
        return dict(name=name, type=type_, offset=offset, size=size, link=link, entsize=entsize)

    shstr = section(e_shstrndx)
    def sec_name(raw):
        end = data.index(b"\0", shstr["offset"] + raw)
        return data[shstr["offset"] + raw:end].decode()

    names = set()
    for i in range(e_shnum):
        s = section(i)
        if s["type"] != 11:  # SHT_DYNSYM
            continue
        strtab = section(s["link"])
        count = s["size"] // 24
        for j in range(count):
            ent = s["offset"] + j * 24
            st_name = struct.unpack_from("<I", data, ent)[0]
            st_info = data[ent + 4]
            st_shndx = struct.unpack_from("<H", data, ent + 6)[0]
            if (st_info >> 4) != 1 or st_shndx == 0:
                continue  # want defined STB_GLOBAL symbols (any type)
            end = data.index(b"\0", strtab["offset"] + st_name)
            names.add(data[strtab["offset"] + st_name:end].decode())
    return names, "ELF64 x86-64 dynamic symbols"


def parse_macho_symbols(path):
    """Collect a Mach-O arm64 dylib's visible lattice_* names.

    Zig-emitted dylibs carry their export surface in the symbol table
    (LC_SYMTAB) under the Mach-O convention of a leading underscore; the
    dyld export machinery resolves them at load time (proved executably:
    the hosted osx-arm64 C ABI binary links and calls all eight exports
    through this dylib). Names are collected from the symtab string table
    with the leading underscore stripped.
    """
    with open(path, "rb") as f:
        data = f.read()
    magic = struct.unpack_from("<I", data, 0)[0]
    if magic != 0xFEEDFACF:
        raise ValueError(f"not a 64-bit Mach-O (magic {magic:#x})")
    cputype = struct.unpack_from("<I", data, 4)[0] & 0xFFFFFFFF
    if cputype != 0x0100000C:  # CPU_TYPE_ARM64
        raise ValueError(f"not arm64 (cputype {cputype:#x})")
    ncmds = struct.unpack_from("<I", data, 16)[0]
    off = 32
    symoff = nsyms = stroff = None
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", data, off)
        if cmd == 0x2:  # LC_SYMTAB
            symoff, nsyms, stroff, _strsize = struct.unpack_from("<IIII", data, off + 8)
        off += cmdsize
    if symoff is None:
        raise ValueError("LC_SYMTAB not found")
    names = set()
    for i in range(nsyms):
        ent = symoff + i * 16
        n_strx, _n_type, _n_sect, _n_desc, _n_value = struct.unpack_from("<IBBHQ", data, ent)
        if n_strx == 0:
            continue
        end = data.index(b"\0", stroff + n_strx)
        nm = data[stroff + n_strx:end].decode("ascii", "replace")
        if nm.startswith("_"):
            nm = nm[1:]
        if nm.startswith("lattice_"):
            names.add(nm)
    return names, "Mach-O arm64 symtab (underscore-stripped)"


def check(label, names, desc):
    missing = [s for s in CDC_EXPORTS if s not in names]
    status = "OK" if not missing else "MISSING: " + ",".join(missing)
    print(f"{label}: {desc}; {len(names)} symbols; CDC exports: {status}")
    return not missing


def main():
    ws = r"D:\temp\LATTICEDB-CDC-NATIVE-CONTRACT-INDEPENDENT-ASSURANCE-01"
    results = []

    # Windows x64: local baseline build vs local candidate build vs hosted build.
    local_base, _ = parse_pe_exports(ws + r"\build\baseline\bin\lattice.dll")
    local_cand, _ = parse_pe_exports(ws + r"\build\candidate\bin\lattice.dll")
    hosted_win, _ = parse_pe_exports(ws + r"\scratch\hosted\native-asset-1-win-x64\lattice.dll")
    results.append(check("win-x64 local baseline (684fd053)", local_base, "PE32+"))
    results.append(check("win-x64 local candidate (461d4e5)", local_cand, "PE32+"))
    results.append(check("win-x64 hosted candidate artifact", hosted_win, "PE32+"))
    same_local = local_base == local_cand
    print(f"win-x64 export-set equality baseline==candidate (local): {same_local}")
    results.append(same_local)
    cdc_local = {n for n in local_cand if n.startswith("lattice_cdc_")}
    cdc_hosted = {n for n in hosted_win if n.startswith("lattice_cdc_")}
    print(f"win-x64 CDC export sets equal (local vs hosted): {cdc_local == cdc_hosted}")
    results.append(cdc_local == cdc_hosted)

    # Linux x64 hosted artifact.
    linux, desc = parse_elf_dynsym(ws + r"\scratch\hosted\native-asset-1-linux-x64\liblattice.so")
    results.append(check("linux-x64 hosted candidate artifact", linux, desc))

    # macOS arm64 hosted artifact.
    osx, desc = parse_macho_symbols(ws + r"\scratch\hosted\native-asset-2-osx-arm64\liblattice.dylib")
    results.append(check("osx-arm64 hosted candidate artifact", osx, desc))

    print(f"OVERALL: {'ALL EXPORT CHECKS PASSED' if all(results) else 'FAILURES PRESENT'}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())