"""Extract official 7-language Alan Wake 2 strings from data_pack2/pc/base-*.rmdtoc & .rmdblob."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "plugin/py_modules"))
from ddsaves._engines import SaveFormatError, bounded_read_bytes

LANG_ARCHIVES = {
    "en": "en",
    "ru": "ru",
    "uk": "uk",
    "de": "de",
    "es": "es",
    "pt-br": "ptbr",
    "zh-cn": "zhcn",
}

SELECTED_KEYS = (
    # Chapters (Return 0..9, Initiation 1..9, Night Springs 1..3, The Lake House 1..7)
    *[f"SAVE_SLOT_RETURN_{i}" for i in range(10)],
    *[f"SAVE_SLOT_INITIATION_{i}" for i in range(1, 10)],
    *[f"SAVE_SLOT_NIGHTSPRINGS_{i}" for i in range(1, 4)],
    *[f"SAVE_SLOT_THELAKEHOUSE_{i}" for i in range(1, 8)],
    # Locations
    "LOCATION_TITLE_BRIGHT_FALLS",
    "LOCATION_TITLE_CAULDRON_LAKE",
    "LOCATION_TITLE_WATERY",
    "LOCATION_TITLE_DP_HOTEL",
    "NIGHT_SPRINGS",
    # Mind Place Case Board cases
    "CASE_MAIN_FIND_TOR",
    "CASE_MAIN_MURDER_AT_CL",
    "CASE_MAIN_NO_WAY_OUT",
    "CASE_MAIN_SAVE_WAKE",
    "CASE_MAIN_STOP_CULT",
    "CASE_META_ANDERSON_FAMILY",
    "CASE_META_CULT_TREE",
    "CASE_META_FBC",
    "CASE_META_PREVIOUS_MURDERS",
    "CASE_META_RETURN",
    "CASE_POI_CULT_STASH",
    "CASE_POI_NURSERY_RHYMES",
    "CASE_POI_ROSE_STASH",
    # Difficulties
    "MENU_DIFFICULTY_STORY",
    "MENU_DIFFICULTY_MEDIUM",
    "MENU_DIFFICULTY_HARD",
    "MENU_DIFFICULTY_NIGHTMARE",
    "MENU_DIFFICULTY_CUSTOM",
)


def _lz4_decompress(src: bytes, uncompressed_size: int) -> bytes:
    if uncompressed_size < 0 or uncompressed_size > 64 * 1024 * 1024:
        raise SaveFormatError("unreasonable LZ4 uncompressed size")
    out = bytearray()
    pos = 0
    n = len(src)
    while pos < n and len(out) < uncompressed_size:
        token = src[pos]
        pos += 1
        lit_len = token >> 4
        if lit_len == 15:
            while pos < n:
                b = src[pos]
                pos += 1
                lit_len += b
                if b != 255:
                    break
        if pos + lit_len > n:
            raise SaveFormatError("truncated LZ4 literal")
        out.extend(src[pos:pos + lit_len])
        pos += lit_len
        if pos >= n or len(out) >= uncompressed_size:
            break
        if pos + 2 > n:
            raise SaveFormatError("truncated LZ4 offset")
        offset = src[pos] | (src[pos + 1] << 8)
        pos += 2
        if offset <= 0 or offset > len(out):
            raise SaveFormatError("invalid LZ4 match offset")
        match_len = (token & 0x0F) + 4
        if (token & 0x0F) == 15:
            while pos < n:
                b = src[pos]
                pos += 1
                match_len += b
                if b != 255:
                    break
        start = len(out) - offset
        for k in range(match_len):
            out.append(out[start + k])
    if len(out) != uncompressed_size:
        raise SaveFormatError("LZ4 size mismatch")
    return bytes(out)


def _read_cinfo(buf: bytes, off: int) -> tuple[int, int, int, int, int]:
    is_comp, fidx, _u2, boff_lo, u3, usize, bsize = struct.unpack_from("<BBBIbii", buf, off)
    return is_comp, fidx, boff_lo + ((u3 & 0xFF) << 32), usize, bsize


def extract_string_table(pc_dir: Path, arch_code: str) -> tuple[dict[str, str], list[dict[str, str]]]:
    toc_rel = f"data_pack2/pc/base-{arch_code}.rmdtoc"
    toc_path = pc_dir / f"base-{arch_code}.rmdtoc"
    toc_raw = bounded_read_bytes(toc_path, max_bytes=4 * 1024 * 1024)
    if len(toc_raw) < 88 or toc_raw[:4] != b"COTR":
        raise SaveFormatError(f"invalid COTR header in {toc_rel}")
    hdr = struct.unpack_from("<22i", toc_raw, 0)
    comp_off, comp_sz = hdr[2], hdr[3]
    blob_off, blob_cnt = hdr[4], hdr[5]
    t2_off, t2_cnt = hdr[8], hdr[9]
    names_off, names_sz = hdr[10], hdr[11]
    t5_off = hdr[20]

    bs_buf = bytearray()
    for i in range(comp_sz // 16):
        is_comp, _fidx, boff, usize, bsize = _read_cinfo(toc_raw, comp_off + i * 16)
        chunk = toc_raw[boff:boff + (usize if (bsize == 0 or is_comp == 0) else bsize)]
        bs_buf.extend(chunk if (bsize == 0 or is_comp == 0) else _lz4_decompress(chunk, usize))
    bs = bytes(bs_buf)
    names = bs[names_off:names_off + names_sz]

    blobs = []
    for i in range(blob_cnt):
        noff, nlen, _h = struct.unpack_from("<iiQ", bs, blob_off + i * 16)
        blobs.append(names[noff:noff + nlen].decode("utf-8", "strict").rstrip("\x00").replace("../pc/", ""))

    for i in range(t2_cnt):
        c_off, c_sz, _fid, noff, nlen, _dsz, _doff, _dsz2 = struct.unpack_from("<8i", bs, t2_off + i * 32)
        fname = names[noff:noff + nlen].decode("utf-8", "strict").rstrip("\x00")
        if fname == "string_table.bin":
            out = bytearray()
            seen_blobs: dict[str, str] = {}
            for j in range(c_sz // 16):
                is_comp, fidx, boff, usize, bsize = _read_cinfo(bs, t5_off + c_off + j * 16)
                bname = blobs[fidx]
                bp = pc_dir / bname
                with bp.open("rb") as bf:
                    bf.seek(boff)
                    chunk = bf.read(usize if (bsize == 0 or is_comp == 0) else bsize)
                if bname not in seen_blobs:
                    # Record exact slice hash + rmdtoc hash so 500MB audio blobs don't stall CI
                    h = hashlib.sha256()
                    with bp.open("rb") as hf:
                        while blk := hf.read(1024 * 1024):
                            h.update(blk)
                    seen_blobs[bname] = h.hexdigest()
                out.extend(chunk if (bsize == 0 or is_comp == 0) else _lz4_decompress(chunk, usize))
            st_raw = bytes(out)
            count, _, _ = struct.unpack_from("<III", st_raw, 0)
            pos = 12
            n = len(st_raw)
            parsed: dict[str, str] = {}
            wanted = set(SELECTED_KEYS)
            for _ in range(count):
                if pos + 4 > n:
                    break
                kl = struct.unpack_from("<I", st_raw, pos)[0]
                pos += 4
                key = st_raw[pos:pos + kl].decode("utf-8", "ignore").lstrip("\t")
                pos += kl
                vl = struct.unpack_from("<I", st_raw, pos)[0]
                pos += 4
                if key in wanted:
                    val = st_raw[pos:pos + vl * 2].decode("utf-16-le", "strict").replace("\xa0", " ").strip()
                    parsed[key] = val
                pos += vl * 2
            prov = [{"path": toc_rel, "sha256": hashlib.sha256(toc_raw).hexdigest()}]
            for bname, bsha in seen_blobs.items():
                prov.append({"path": f"data_pack2/pc/{bname}", "sha256": bsha})
            return parsed, prov
    raise SaveFormatError(f"string_table.bin not found in {toc_rel}")


def generate(game_dir: Path, output_file: Path) -> Path:
    gdir = Path(game_dir).resolve()
    out_p = Path(output_file).resolve()
    if out_p == gdir or gdir in out_p.parents:
        raise SaveFormatError("refusing to write inside game directory")
    pc_dir = gdir / "data_pack2" / "pc"
    strings_by_lang: dict[str, dict[str, str]] = {}
    files_prov: list[dict[str, str]] = []
    seen_paths: set[str] = set()
    for lang_key, arch in LANG_ARCHIVES.items():
        parsed, prov = extract_string_table(pc_dir, arch)
        strings_by_lang[lang_key] = {k: parsed[k] for k in SELECTED_KEYS if k in parsed}
        for item in prov:
            if item["path"] not in seen_paths:
                files_prov.append(item)
                seen_paths.add(item["path"])
    doc = {
        "_source": {
            "game": "Alan Wake 2",
            "generator": "research/games/alan_wake_2/tables.py",
            "files": files_prov,
            "fallbacks": {},
        },
        "languages": strings_by_lang,
    }
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return out_p


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--game-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    generate(args.game_dir, args.out)
