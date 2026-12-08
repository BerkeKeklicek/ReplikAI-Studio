"""Rockstar RAGE Engine GXT2 ('2TXG') Binary Localization Codec (GTA 5 / RDR 2).

Binary Specification (Little-Endian):
- Bytes 0..4   : Magic b'2TXG' (0x47585432)
- Bytes 4..8   : entry_count (uint32)
- Next N*8 B   : Index records of (key_hash: uint32, byte_offset: uint32), sorted ascending by unsigned key_hash
- Next 4 B     : Magic b'2TXG'
- Next 4 B     : end_offset (uint32, total byte size of file)
- Data blob    : Null-terminated UTF-8 strings referenced by byte_offset from start of file.

Includes:
- joaat_hash(label): Rockstar Jenkins One-At-A-Time case-insensitive uint32 hash
- encode_turkish_font_mode(text, mode):
    * 'efigs_safe' (Default): Preserves ö, Ö, ü, Ü, ç, Ç natively (supported by vanilla font_lib_efigs.gfx)
      and converts ğ->g, Ğ->G, ş->s, Ş->S, ı->i, İ->I so ZERO missing-glyph '□' boxes ever appear!
    * 'full_utf8': Preserves all UTF-8 Turkish glyphs (for custom .gfx font patches).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Tuple


GXT2_MAGIC = b"2TXG"

# EFIGS vanilla font supports Latin-1 (Western European: ö, Ö, ü, Ü, ç, Ç, é, è, ñ, ß, etc.)
# Only Latin-Extended-A Turkish letters (ğ, Ğ, ş, Ş, ı, İ) and smart typography need clean fallback.
_EFIGS_SAFE_TABLE = str.maketrans(
    {
        "ğ": "g",
        "Ğ": "G",
        "ş": "s",
        "Ş": "S",
        "ı": "i",
        "İ": "I",
        "â": "a",
        "Â": "A",
        "î": "i",
        "Î": "I",
        "û": "u",
        "Û": "U",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2026": "...",
        "\u00a0": " ",
    }
)


@dataclass
class Gxt2Entry:
    key_hash: int
    text: str


def joaat_hash(key: str) -> int:
    """Computes Rockstar's unsigned 32-bit Jenkins One-At-A-Time (JOAAT) hash."""
    h = 0
    for ch in key.lower().encode("utf-8"):
        h = (h + ch) & 0xFFFFFFFF
        h = (h + ((h << 10) & 0xFFFFFFFF)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + ((h << 3) & 0xFFFFFFFF)) & 0xFFFFFFFF
    h ^= h >> 11
    h = (h + ((h << 15) & 0xFFFFFFFF)) & 0xFFFFFFFF
    return h


def encode_turkish_for_rage(text: str, font_mode: str = "efigs_safe") -> str:
    """Encodes Turkish text according to selected GTA 5 / RAGE font compatibility mode."""
    if not text:
        return ""
    if font_mode == "full_utf8":
        return text
    return text.translate(_EFIGS_SAFE_TABLE)


def parse_gxt2_bytes(data: bytes) -> List[Gxt2Entry]:
    """Parses a binary .gxt2 file into an ordered list of (key_hash, text) entries."""
    if len(data) < 16:
        raise ValueError(f"GXT2 verisi çok kısa ({len(data)} bayt).")
    if data[:4] != GXT2_MAGIC:
        raise ValueError(f"Geçersiz GXT2 başlığı: {data[:4]!r} (beklenen b'2TXG').")

    (entry_count,) = struct.unpack_from("<I", data, 4)
    table_end = 8 + entry_count * 8
    if len(data) < table_end + 8:
        raise ValueError(
            f"Bozuk GXT2 indeks tablosu: {entry_count} kayıt için yeterli bayt yok ({len(data)})."
        )

    second_magic = data[table_end : table_end + 4]
    if second_magic != GXT2_MAGIC:
        raise ValueError(f"İkinci GXT2 sihirli baytı geçersiz: {second_magic!r}.")

    entries: List[Gxt2Entry] = []
    data_len = len(data)
    for i in range(entry_count):
        key_hash, str_offset = struct.unpack_from("<II", data, 8 + i * 8)
        if str_offset >= data_len:
            entries.append(Gxt2Entry(key_hash=key_hash, text=""))
            continue
        nul_pos = data.find(b"\x00", str_offset)
        raw_slice = data[str_offset:] if nul_pos == -1 else data[str_offset:nul_pos]
        try:
            decoded = raw_slice.decode("utf-8")
        except UnicodeDecodeError:
            decoded = raw_slice.decode("cp1252", errors="replace")
        entries.append(Gxt2Entry(key_hash=key_hash, text=decoded))

    return entries


def parse_gxt2_file(path: Path | str) -> List[Gxt2Entry]:
    return parse_gxt2_bytes(Path(path).read_bytes())


def build_gxt2_bytes(
    entries: Iterable[Tuple[int, str] | Gxt2Entry],
    font_mode: str = "efigs_safe",
    deduplicate_strings: bool = True,
) -> bytes:
    """Compiles (key_hash, text) pairs into a binary Rockstar RAGE .gxt2 file.

    Entries are strictly sorted by unsigned 32-bit key_hash as required by GTA5.exe binary search!
    """
    normalized_map: Dict[int, str] = {}
    for item in entries:
        if isinstance(item, Gxt2Entry):
            kh, txt = item.key_hash & 0xFFFFFFFF, item.text
        else:
            kh, txt = int(item[0]) & 0xFFFFFFFF, str(item[1])
        normalized_map[kh] = encode_turkish_for_rage(txt, font_mode=font_mode)

    sorted_items = sorted(normalized_map.items(), key=lambda kv: kv[0])
    count = len(sorted_items)

    # Header (8 B) + Index Table (count * 8 B) + Second Header (8 B)
    data_start = 16 + count * 8
    string_pool = bytearray()
    offset_cache: Dict[bytes, int] = {}
    records: List[Tuple[int, int]] = []

    for kh, txt in sorted_items:
        encoded = txt.encode("utf-8") + b"\x00"
        if deduplicate_strings and encoded in offset_cache:
            abs_offset = offset_cache[encoded]
        else:
            abs_offset = data_start + len(string_pool)
            if deduplicate_strings:
                offset_cache[encoded] = abs_offset
            string_pool.extend(encoded)
        records.append((kh, abs_offset))

    total_size = data_start + len(string_pool)
    out = bytearray(total_size)
    out[0:4] = GXT2_MAGIC
    struct.pack_into("<I", out, 4, count)

    pos = 8
    for kh, abs_offset in records:
        struct.pack_into("<II", out, pos, kh, abs_offset)
        pos += 8

    out[pos : pos + 4] = GXT2_MAGIC
    struct.pack_into("<I", out, pos + 4, total_size)
    out[data_start:] = string_pool
    return bytes(out)


def write_gxt2_file(
    path: Path | str,
    entries: Iterable[Tuple[int, str] | Gxt2Entry],
    font_mode: str = "efigs_safe",
) -> int:
    raw = build_gxt2_bytes(entries, font_mode=font_mode)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
    return len(raw)
