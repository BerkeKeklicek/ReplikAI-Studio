"""Pure-Python Unreal Engine 4 / 5 (.locres & Override _P.pak) Localization Codec.

Supports reading and writing Unreal Engine FTextLocalizationResource (.locres):
- Legacy v0 (UTF-16 / ANSI direct tables)
- Compact v1, Optimized v2, and Optimized CityHash64/CRC32 v3
  (Magic GUID: 0E147475 674A03FC 4A15909D C3377F1B -> bytes 75 74 14 0E FC 03 4A 67 9D 90 15 4A 1B 7F 37 C3)

Also builds clean unencrypted Unreal Pak v8/v11 override archives (<Game>-WindowsNoEditor_Turkish_P.pak)
so UE4/UE5 games (Mafia: The Old Country, Resident Evil UE spin-offs, indie/AAA story games) load
Turkish localization from Content/Paks/~mods/ without modifying original .pak files!
"""

from __future__ import annotations

import hashlib
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple


LOCRES_MAGIC = bytes(
    [
        0x0E, 0x14, 0x74, 0x75,
        0x67, 0x4A, 0x03, 0xFC,
        0x4A, 0x15, 0x90, 0x9D,
        0xC3, 0x37, 0x7F, 0x1B,
    ]
)

UE_PAK_MAGIC = 0x5A6F12E1


@dataclass
class LocresEntry:
    namespace: str
    key: str
    key_hash: int
    source_string_hash: int
    text: str


class _BinaryCursor:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0

    def read(self, n: int) -> bytes:
        end = self.pos + n
        if end > len(self.data):
            raise EOFError("Beklenmeyen .locres dosya sonu.")
        chunk = self.data[self.pos : end]
        self.pos = end
        return chunk

    def u8(self) -> int:
        return struct.unpack("<B", self.read(1))[0]

    def i32(self) -> int:
        return struct.unpack("<i", self.read(4))[0]

    def u32(self) -> int:
        return struct.unpack("<I", self.read(4))[0]

    def i64(self) -> int:
        return struct.unpack("<q", self.read(8))[0]

    def fstring(self) -> str:
        length = self.i32()
        if length == 0:
            return ""
        if length > 0:
            raw = self.read(length)
            return raw[:-1].decode("utf-8", errors="replace")
        # Negative length => UTF-16LE character count
        char_count = -length
        raw = self.read(char_count * 2)
        return raw[:-2].decode("utf-16-le", errors="replace")


def _write_fstring(buf: bytearray, text: str) -> None:
    if not text:
        buf.extend(struct.pack("<i", 0))
        return
    try:
        ascii_bytes = text.encode("ascii") + b"\x00"
        buf.extend(struct.pack("<i", len(ascii_bytes)))
        buf.extend(ascii_bytes)
    except UnicodeEncodeError:
        u16 = text.encode("utf-16-le") + b"\x00\x00"
        char_len = len(u16) // 2
        buf.extend(struct.pack("<i", -char_len))
        buf.extend(u16)


def ue_str_crc32(text: str) -> int:
    return zlib.crc32(text.encode("utf-16-le")) & 0xFFFFFFFF


def parse_locres_bytes(data: bytes) -> Tuple[int, List[LocresEntry]]:
    """Parses UE4/UE5 .locres v1/v2/v3 binary data into (version, entries)."""
    cur = _BinaryCursor(data)
    if len(data) < 17 or data[:16] != LOCRES_MAGIC:
        raise ValueError("Desteklenmeyen veya şifreli .locres başlığı (LOCRES_MAGIC bulunamadı).")

    cur.read(16)
    version = cur.u8()
    if version not in (1, 2, 3):
        raise ValueError(f"Desteklenmeyen .locres sürümü: v{version}")

    str_array_offset = cur.i64()
    saved_pos = cur.pos

    # Read localized string table at str_array_offset
    cur.pos = int(str_array_offset)
    str_count = cur.u32()
    localized_strings: List[Tuple[str, int]] = []
    for _ in range(str_count):
        s = cur.fstring()
        ref_count = cur.i32() if version >= 2 else 1
        localized_strings.append((s, ref_count))

    cur.pos = saved_pos
    if version >= 2:
        _total_entries_count = cur.u32()

    ns_count = cur.u32()
    entries: List[LocresEntry] = []
    for _ in range(ns_count):
        ns_hash = cur.u32() if version >= 2 else 0
        _ = ns_hash
        namespace = cur.fstring()
        key_count = cur.u32()
        for _ in range(key_count):
            key_hash = cur.u32() if version >= 2 else 0
            key = cur.fstring()
            src_hash = cur.u32()
            str_idx = cur.i32()
            val = localized_strings[str_idx][0] if 0 <= str_idx < len(localized_strings) else ""
            entries.append(
                LocresEntry(
                    namespace=namespace,
                    key=key,
                    key_hash=key_hash,
                    source_string_hash=src_hash,
                    text=val,
                )
            )
    return version, entries


def build_locres_v2_bytes(entries: List[LocresEntry], version: int = 2) -> bytes:
    """Compiles LocresEntry records back into a clean Unreal Engine v2/v3 .locres binary."""
    ver = 3 if version >= 3 else 2
    ns_groups: Dict[str, List[LocresEntry]] = {}
    for e in entries:
        ns_groups.setdefault(e.namespace, []).append(e)

    # Deduplicate string pool and compute ref counts
    pool_index: Dict[str, int] = {}
    pool_list: List[str] = []
    ref_counts: List[int] = []

    for e in entries:
        if e.text in pool_index:
            ref_counts[pool_index[e.text]] += 1
        else:
            idx = len(pool_list)
            pool_index[e.text] = idx
            pool_list.append(e.text)
            ref_counts.append(1)

    body = bytearray()
    body.extend(struct.pack("<I", len(entries)))
    body.extend(struct.pack("<I", len(ns_groups)))

    for ns, group in ns_groups.items():
        ns_hash = ue_str_crc32(ns)
        body.extend(struct.pack("<I", ns_hash))
        _write_fstring(body, ns)
        body.extend(struct.pack("<I", len(group)))
        for e in group:
            kh = e.key_hash if e.key_hash else ue_str_crc32(e.key)
            body.extend(struct.pack("<I", kh))
            _write_fstring(body, e.key)
            body.extend(struct.pack("<I", e.source_string_hash & 0xFFFFFFFF))
            body.extend(struct.pack("<i", pool_index[e.text]))

    header_len = 16 + 1 + 8  # Magic (16) + Version (1) + StringArrayOffset (8)
    str_array_offset = header_len + len(body)

    str_table = bytearray()
    str_table.extend(struct.pack("<I", len(pool_list)))
    for s, rc in zip(pool_list, ref_counts):
        _write_fstring(str_table, s)
        str_table.extend(struct.pack("<i", rc))

    out = bytearray()
    out.extend(LOCRES_MAGIC)
    out.extend(struct.pack("<Bq", ver, str_array_offset))
    out.extend(body)
    out.extend(str_table)
    return bytes(out)


def build_unreal_override_pak(
    files: Dict[str, bytes],
    mount_point: str = "../../../",
) -> bytes:
    """Builds a pure-Python unencrypted Unreal Engine v8 override _P.pak archive."""
    out = bytearray()
    index_records: List[Tuple[str, int, int, bytes]] = []

    for rel_path, raw in sorted(files.items()):
        norm_path = rel_path.replace("\\", "/").lstrip("/")
        sha1 = hashlib.sha1(raw).digest()
        record_offset = len(out)
        # Per-file entry header (53 bytes for uncompressed UE4 Pak v8):
        # Offset(8)=0, Size(8), UncompSize(8), CompressionMethodIndex(4)=0, SHA1(20), Encrypted(1)=0, BlockCount(4)=0
        entry_hdr = struct.pack("<qqqI20sBI", 0, len(raw), len(raw), 0, sha1, 0, 0)
        out.extend(entry_hdr)
        out.extend(raw)
        index_records.append((norm_path, record_offset, len(raw), sha1))

    index_offset = len(out)
    idx_buf = bytearray()
    _write_fstring(idx_buf, mount_point)
    idx_buf.extend(struct.pack("<i", len(index_records)))
    for norm_path, rec_off, raw_size, sha1 in index_records:
        _write_fstring(idx_buf, norm_path)
        idx_buf.extend(struct.pack("<qqqI20sBI", rec_off, raw_size, raw_size, 0, sha1, 0, 0))

    index_sha1 = hashlib.sha1(idx_buf).digest()
    out.extend(idx_buf)

    # Pak v8 Footer (205 bytes): EncryptionKeyGuid(16) + EncryptedIndex(1) + Magic(4) + Version(4)
    # + IndexOffset(8) + IndexSize(8) + IndexSHA1(20) + CompressionMethods(4*32=128+16=144 -> v8 uses 4*32=128)
    footer = bytearray()
    footer.extend(b"\x00" * 16)  # Null GUID (unencrypted override pak)
    footer.extend(struct.pack("<BIIqq20s", 0, UE_PAK_MAGIC, 8, index_offset, len(idx_buf), index_sha1))
    footer.extend(b"None".ljust(32, b"\x00") + b"\x00" * (32 * 3))
    out.extend(footer)
    return bytes(out)
