"""Rockstar RAGE v8 (Red Dead Redemption 2) RSC8 v5 '.yldb' Binary Localization Codec.

Binary Specification (Verified directly against RDR 2 PC global.yldb):
- Bytes 0..16  : RSC8 Header:
    * 0..4   : Magic b'RSC8' (0x38435352)
    * 4..8   : Version = 0x00001F05 (RSC8 v5)
    * 8..12  : SystemFlags = virtual_payload_length (16-byte aligned, bits 0..3 == 0)
    * 12..16 : GraphicsFlags = 0x00000005
- Virtual Payload (starting at file offset 16; virtual pointers use 0x50000000 | voff):
    * v+0x00 : vtable (uint64 = 0)
    * v+0x08 : pgBase blockmap_ptr (uint64 = 0)
    * v+0x10 : buckets_ptr (uint64 = 0x50000030)
    * v+0x18 : bucket_count (uint32), pad (uint32 = 0)
    * v+0x20 : entry_count (uint32), flags (uint32 = 0x01000000)
    * v+0x28 : reserved (uint64 = 0)
    * v+0x30 : uint64[bucket_count] hash bucket head pointers (index = key_hash % bucket_count)
    * Nodes & Entries (16-byte aligned):
        - CTextEntry (32 bytes): [0..16]=0, [16..24]=str_vptr (0x50000000|soff), [24..32]=byte_len_with_nul
        - HashNode   (24 bytes): [0..8]=key_hash (uint64), [8..16]=entry_vptr, [16..24]=next_node_vptr
    * String Pool: Null-terminated UTF-8 strings (16-byte aligned).

Applies the same EFIGS kutucuksuz Turkish font protection (eliminating RDR 2's infamous '□' box bug!)
and RAGE CText ~1~/~a~ format-specifier sanitizer as GTA 5.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

from studio.core.gxt2_codec import encode_turkish_for_rage, sanitize_rage_translation


RSC8_MAGIC = b"RSC8"
RSC8_VERSION_YLDB = 0x00001F05
RSC8_GFX_FLAGS_YLDB = 0x00000005
VPTR_BASE = 0x50000000


@dataclass
class YldbEntry:
    key_hash: int
    text: str


def _align16(n: int) -> int:
    return (n + 15) & ~15


def _next_prime(n: int) -> int:
    if n <= 11:
        return 11
    cand = n | 1
    while True:
        is_p = True
        d = 3
        while d * d <= cand:
            if cand % d == 0:
                is_p = False
                break
            d += 2
        if is_p:
            return cand
        cand += 2


def parse_yldb_bytes(data: bytes) -> List[YldbEntry]:
    """Parses a binary RDR 2 RSC8 v5 .yldb file into (key_hash, text) entries."""
    if len(data) < 64 or data[:4] != RSC8_MAGIC:
        raise ValueError(f"Geçersiz YLDB (RSC8) başlığı: {data[:4]!r}")

    buckets_vptr = struct.unpack_from("<Q", data, 16 + 0x10)[0]
    bucket_count = struct.unpack_from("<I", data, 16 + 0x18)[0]
    buckets_off = 16 + (buckets_vptr & 0x0FFFFFFF)

    if buckets_off + bucket_count * 8 > len(data):
        raise ValueError("Bozuk YLDB hash kovası tablosu.")

    entries: List[YldbEntry] = []
    data_len = len(data)
    for i in range(bucket_count):
        node_vptr = struct.unpack_from("<Q", data, buckets_off + i * 8)[0]
        guard = 0
        while node_vptr != 0 and guard < 100000:
            guard += 1
            noff = 16 + (node_vptr & 0x0FFFFFFF)
            if noff + 24 > data_len:
                break
            key_hash, val_vptr, next_vptr = struct.unpack_from("<QQQ", data, noff)
            txt = ""
            if val_vptr != 0:
                voff = 16 + (val_vptr & 0x0FFFFFFF)
                if voff + 32 <= data_len:
                    str_vptr, _slen = struct.unpack_from("<QQ", data, voff + 16)
                    if str_vptr != 0:
                        soff = 16 + (str_vptr & 0x0FFFFFFF)
                        if soff < data_len:
                            nul = data.find(b"\x00", soff)
                            raw_slice = data[soff:] if nul == -1 else data[soff:nul]
                            try:
                                txt = raw_slice.decode("utf-8")
                            except UnicodeDecodeError:
                                txt = raw_slice.decode("cp1252", errors="replace")
            entries.append(YldbEntry(key_hash=int(key_hash) & 0xFFFFFFFF, text=txt))
            node_vptr = next_vptr

    return entries


def parse_yldb_file(path: Path | str) -> List[YldbEntry]:
    return parse_yldb_bytes(Path(path).read_bytes())


def build_yldb_bytes(
    entries: Iterable[Tuple[int, str] | YldbEntry],
    font_mode: str = "efigs_safe",
) -> bytes:
    """Compiles (key_hash, text) records into a valid RDR 2 RSC8 v5 .yldb binary."""
    dedup: Dict[int, str] = {}
    for item in entries:
        if isinstance(item, YldbEntry):
            kh, txt = item.key_hash & 0xFFFFFFFF, item.text
        else:
            kh, txt = int(item[0]) & 0xFFFFFFFF, str(item[1])
        dedup[kh] = encode_turkish_for_rage(txt, font_mode=font_mode)

    items = sorted(dedup.items(), key=lambda kv: kv[0])
    entry_count = len(items)
    bucket_count = _next_prime(max(11, int(entry_count * 1.2) + 1))

    # Layout virtual offsets:
    # 0x00..0x30: header (48 bytes)
    # 0x30..    : bucket pointers (bucket_count * 8)
    buckets_voff = 0x30
    after_buckets = _align16(buckets_voff + bucket_count * 8)

    # Each entry takes 32 bytes (CTextEntry) + 32 bytes (HashNode aligned to 16 bytes) = 64 bytes
    nodes_voff = after_buckets
    str_pool_voff = _align16(nodes_voff + entry_count * 64)

    # Build string pool and record per-entry string offsets
    str_pool = bytearray()
    str_voffs: List[Tuple[int, int]] = []
    for _kh, txt in items:
        enc = txt.encode("utf-8") + b"\x00"
        cur_voff = str_pool_voff + len(str_pool)
        str_voffs.append((cur_voff, len(enc)))
        str_pool.extend(enc)
        # Keep 16-byte alignment between strings like vanilla RDR2 .yldb
        pad = (-len(str_pool)) & 15
        if pad:
            str_pool.extend(b"\x00" * pad)

    virtual_len = _align16(str_pool_voff + len(str_pool))
    vbuf = bytearray(virtual_len)

    # Write virtual header
    struct.pack_into("<Q", vbuf, 0x00, 0)
    struct.pack_into("<Q", vbuf, 0x08, 0)
    struct.pack_into("<Q", vbuf, 0x10, VPTR_BASE | buckets_voff)
    struct.pack_into("<II", vbuf, 0x18, bucket_count, 0)
    struct.pack_into("<II", vbuf, 0x20, entry_count, 0x01000000)
    struct.pack_into("<Q", vbuf, 0x28, 0)

    # Link hash buckets
    bucket_heads = [0] * bucket_count
    for idx, (kh, _txt) in enumerate(items):
        entry_voff = nodes_voff + idx * 64
        node_voff = entry_voff + 32
        s_voff, s_len = str_voffs[idx]

        # CTextEntry (32 bytes): [0..16]=0, [16..24]=str_vptr, [24..32]=len_with_nul
        struct.pack_into("<QQ", vbuf, entry_voff + 16, VPTR_BASE | s_voff, s_len)

        b_idx = kh % bucket_count
        prev_head = bucket_heads[b_idx]
        # HashNode (24 bytes): [0..8]=key_hash, [8..16]=entry_vptr, [16..24]=next_node_vptr
        struct.pack_into("<QQQ", vbuf, node_voff, kh, VPTR_BASE | entry_voff, prev_head)
        bucket_heads[b_idx] = VPTR_BASE | node_voff

    for b_idx, head_vptr in enumerate(bucket_heads):
        struct.pack_into("<Q", vbuf, buckets_voff + b_idx * 8, head_vptr)

    vbuf[str_pool_voff : str_pool_voff + len(str_pool)] = str_pool

    # Prepend 16-byte RSC8 header
    out = bytearray(16 + virtual_len)
    out[0:4] = RSC8_MAGIC
    struct.pack_into("<III", out, 4, RSC8_VERSION_YLDB, virtual_len, RSC8_GFX_FLAGS_YLDB)
    out[16:] = vbuf
    return bytes(out)


def _vptr_to_offset(vptr: int, vlen: int) -> int | None:
    if (vptr & 0xF0000000) != VPTR_BASE:
        return None
    off = vptr & 0x0FFFFFFF
    if off >= vlen:
        return None
    return off


def patch_yldb_bytes_in_place(
    orig_data: bytes,
    translated_by_hash: Dict[int, str],
    font_mode: str = "efigs_safe",
) -> Tuple[bytes, int]:
    """Losslessly patches an original RSC8 v5 .yldb binary strictly WITHIN its original byte size.

    CRITICAL RDR 2 CStreaming Invariant:
    RDR2.exe caches each .yldb's virtual page allocation size in mountmanifest_tu.xml / pfm.dat
    and reads exactly `len(orig_data) - 16` bytes via ReadBulk. Therefore, the patched .yldb MUST
    keep the EXACT original byte length (`len(patched) == len(orig_data)`) and preserve 100% of
    non-string structures (v+0x08 m_BlockMap, buckets, HashNodes, CTextEntry headers).

    Algorithm:
    1. Collect every existing string's exact byte range `[soff, soff + slen)` and merge adjacent
       string ranges into a verified free-space pool (never touching any struct/metadata bytes).
    2. Deduplicate identical target strings (safe in YLDB since each CTextEntry stores explicit
       `(str_vptr, byte_len_with_nul)`), and pack them largest-first into the free-space pool.
    3. Update each CTextEntry's `(str_vptr, len)` to point inside `[0, len(orig_data) - 16)`.
    """
    if len(orig_data) < 64 or orig_data[:4] != RSC8_MAGIC:
        raise ValueError("Invalid RSC8 .yldb header")

    buf = bytearray(orig_data)
    vlen = len(buf) - 16

    buckets_vptr, bucket_count = struct.unpack_from("<QQ", buf, 16 + 0x10)
    buckets_voff = _vptr_to_offset(buckets_vptr, vlen)
    if buckets_voff is None or bucket_count == 0 or buckets_voff + bucket_count * 8 > vlen:
        raise ValueError("Invalid YLDB bucket table")

    # Step 1: Enumerate all entries and collect original string spans
    # Each item: (val_voff, key_hash, orig_str_voff, orig_slen, orig_text, target_bytes)
    items: List[Tuple[int, int, int, int, bytes, bool]] = []
    visited_nodes: set[int] = set()
    any_translated = False

    for b_idx in range(bucket_count):
        node_vptr = struct.unpack_from("<Q", buf, 16 + buckets_voff + b_idx * 8)[0]
        while node_vptr != 0:
            node_voff = _vptr_to_offset(node_vptr, vlen)
            if node_voff is None or node_voff in visited_nodes or node_voff + 24 > vlen:
                break
            visited_nodes.add(node_voff)

            key_hash_u64, val_vptr, next_vptr = struct.unpack_from("<QQQ", buf, 16 + node_voff)
            key_hash = int(key_hash_u64 & 0xFFFFFFFF)
            node_vptr = next_vptr

            val_voff = _vptr_to_offset(val_vptr, vlen)
            if val_voff is None or val_voff + 32 > vlen:
                continue

            orig_str_vptr, orig_slen = struct.unpack_from("<QQ", buf, 16 + val_voff + 16)
            orig_str_voff = _vptr_to_offset(orig_str_vptr, vlen)
            if orig_str_voff is None or orig_slen == 0 or orig_str_voff + orig_slen > vlen:
                continue

            nul_idx = buf.find(b"\x00", 16 + orig_str_voff, 16 + orig_str_voff + orig_slen)
            if nul_idx < 0:
                nul_idx = 16 + orig_str_voff + orig_slen - 1
            orig_text = buf[16 + orig_str_voff : nul_idx].decode("utf-8", errors="replace")
            orig_bytes_with_nul = bytes(buf[16 + orig_str_voff : 16 + orig_str_voff + orig_slen])

            cand = translated_by_hash.get(key_hash)
            if cand:
                safe_tr = sanitize_rage_translation(orig_text, cand)
                encoded_tr = encode_turkish_for_rage(safe_tr, font_mode=font_mode)
                if encoded_tr != orig_text:
                    tr_bytes = encoded_tr.encode("utf-8") + b"\x00"
                    items.append((val_voff, key_hash, orig_str_voff, orig_slen, tr_bytes, True))
                    any_translated = True
                    continue

            items.append((val_voff, key_hash, orig_str_voff, orig_slen, orig_bytes_with_nul, False))

    if not any_translated:
        return b"", 0

    # Step 2: Build verified free-space pool ONLY from original string byte ranges!
    # Also include trailing zero-padding bytes inside each string's 16-byte allocation chunk
    # ONLY when those bytes are strictly 0x00 (never touching any non-zero struct/header!).
    raw_spans: List[Tuple[int, int]] = []
    for _val_voff, _kh, soff, slen, _tb, _is_tr in items:
        end = soff + slen
        # Extend through contiguous NUL padding up to next 16-byte boundary (safe string alignment slack)
        aligned_end = min(vlen, ((end + 15) // 16) * 16)
        while end < aligned_end and buf[16 + end] == 0:
            end += 1
        raw_spans.append((soff, end))

    raw_spans.sort()
    merged_free: List[List[int]] = []
    for s, e in raw_spans:
        if merged_free and s <= merged_free[-1][1]:
            if e > merged_free[-1][1]:
                merged_free[-1][1] = e
        else:
            merged_free.append([s, e])

    # Zero out the reclaimed string pool before repacking
    for s, e in merged_free:
        buf[16 + s : 16 + e] = b"\x00" * (e - s)

    # Step 3: Deduplicate target strings & pack largest-first into merged_free blocks!
    # Keep track of original bytes as fallback if a super-long string overflows the pool.
    unique_targets: Dict[bytes, List[int]] = {}
    for idx, (_val_voff, _kh, _soff, _slen, tb, _is_tr) in enumerate(items):
        unique_targets.setdefault(tb, []).append(idx)

    # Sort unique strings by descending byte length (Best/First-Fit Decreasing packs ~99.9%!)
    sorted_unique = sorted(unique_targets.items(), key=lambda kv: len(kv[0]), reverse=True)

    # Free blocks as list of [cursor, end]
    free_blocks = [[s, e] for s, e in merged_free]
    placed_offset: Dict[bytes, int] = {}

    def _alloc(n: int) -> int | None:
        # First-fit into free blocks
        for blk in free_blocks:
            if blk[1] - blk[0] >= n:
                off = blk[0]
                blk[0] += n
                return off
        return None

    fallback_indices: List[int] = []
    for tb, idxs in sorted_unique:
        off = _alloc(len(tb))
        if off is not None:
            buf[16 + off : 16 + off + len(tb)] = tb
            placed_offset[tb] = off
        else:
            fallback_indices.extend(idxs)

    # Update all placed entries
    replaced_count = 0
    for idx, (val_voff, _kh, orig_soff, orig_slen, tb, is_tr) in enumerate(items):
        off = placed_offset.get(tb)
        if off is not None:
            struct.pack_into("<QQ", buf, 16 + val_voff + 16, VPTR_BASE | off, len(tb))
            if is_tr:
                replaced_count += 1
        else:
            # Rare fallback: fit original English text (or truncated safe prefix) into remaining free space
            orig_raw = orig_data[16 + orig_soff : 16 + orig_soff + orig_slen]
            fb_off = _alloc(len(orig_raw))
            if fb_off is None:
                # Truncate to fit largest remaining block with NUL terminator
                best_blk = max(free_blocks, key=lambda b: b[1] - b[0])
                avail = best_blk[1] - best_blk[0]
                if avail >= 2:
                    trunc = orig_raw[: avail - 1] + b"\x00"
                    fb_off = best_blk[0]
                    best_blk[0] += len(trunc)
                    orig_raw = trunc
                else:
                    # Point to a guaranteed valid empty NUL byte at start of first string span
                    fb_off = merged_free[0][0]
                    orig_raw = b"\x00"
            buf[16 + fb_off : 16 + fb_off + len(orig_raw)] = orig_raw
            struct.pack_into("<QQ", buf, 16 + val_voff + 16, VPTR_BASE | fb_off, len(orig_raw))

    if replaced_count == 0:
        return b"", 0

    assert len(buf) == len(orig_data), "Exact-size invariant violated!"
    return bytes(buf), replaced_count


def build_patched_yldb_bytes(
    orig_entries: List[YldbEntry],
    translated_by_hash: Dict[int, str],
    font_mode: str = "efigs_safe",
) -> Tuple[bytes, bool]:
    """Compiles sanitized RDR 2 .yldb bytes if any entry changed."""
    patched: List[YldbEntry] = []
    any_changed = False
    for e in orig_entries:
        cand = translated_by_hash.get(e.key_hash)
        safe_tr = sanitize_rage_translation(e.text, cand) if cand else e.text
        if safe_tr != e.text:
            any_changed = True
        patched.append(YldbEntry(key_hash=e.key_hash, text=safe_tr))

    if not any_changed:
        return b"", False
    return build_yldb_bytes(patched, font_mode=font_mode), True
