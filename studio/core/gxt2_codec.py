"""Rockstar RAGE Engine GXT2 ('2TXG') Binary Localization Codec (GTA 5 / RDR 2).

Binary Specification (Little-Endian):
- Bytes 0..4   : Magic b'2TXG' (0x47585432)
- Bytes 4..8   : entry_count (uint32)
- Next N*8 B   : Index records of (key_hash: uint32, byte_offset: uint32), sorted ascending by unsigned key_hash
- Next 4 B     : Magic b'2TXG'
- Next 4 B     : end_offset (uint32, total byte size of file — or data blob size if detected from source)
- Data blob    : Sequentially laid out null-terminated UTF-8 strings.

CRITICAL RAGE CText INVARIANT:
- String offsets in the index table MUST be strictly monotonically increasing:
  offset[0] < offset[1] < ... < offset[N-1] < end_offset!
  Because GTA5.exe calculates entry buffer spans via (next_offset - current_offset), sharing/deduplicating
  an earlier offset for a higher hash causes an unsigned 32-bit subtraction underflow (~4.29 GB allocation)
  and immediately crashes with ERR_MEM_EMBEDDEDALLOC_ALLOC (Out of game memory)!
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Tuple


GXT2_MAGIC = b"2TXG"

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

_LEFTOVER_TOKEN_RE = re.compile(r"\[\[?\s*(?:#RPLK#|#NL#|[TG]\d+)\s*\]?\]", re.IGNORECASE)
_TILDE_TAG_RE = re.compile(r"~([^~]*)~")
_RUNTIME_PARAM_RE = re.compile(r"~(?:1|a)~")

_KNOWN_SAFE_RAGE_TAGS = {
    "s", "w", "y", "r", "b", "g", "o", "p", "m", "u", "c", "q", "l", "t", "v",
    "n", "z", "h", "bold", "italic", "ex_r*",
}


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


def sanitize_rage_translation(orig_text: str, candidate_text: str) -> str:
    """Validates and sanitizes a translated string against original RAGE CText invariants."""
    if not candidate_text or candidate_text == orig_text:
        return orig_text

    cleaned = candidate_text.replace("\x00", "").replace("\r", "")
    cleaned = _LEFTOVER_TOKEN_RE.sub("", cleaned).strip()
    if not cleaned:
        return orig_text

    # 1. Guard C++ CText format specifiers (~1~ = integer, ~a~ = string pointer)
    orig_params = _RUNTIME_PARAM_RE.findall(orig_text)
    cand_params = _RUNTIME_PARAM_RE.findall(cleaned)
    if orig_params != cand_params:
        return orig_text

    # 2. Guard all ~tag~ tokens
    orig_tags = set(_TILDE_TAG_RE.findall(orig_text))

    def _check_tilde_tag(m: re.Match) -> str:
        inner = m.group(1)
        if inner in orig_tags or inner.lower() in _KNOWN_SAFE_RAGE_TAGS:
            return m.group(0)
        if inner.startswith(("INPUT_", "BLIP_", "HUD_COLOUR_", "HC_")) and re.fullmatch(r"[A-Za-z0-9_]+", inner):
            return m.group(0)
        return inner

    cleaned = _TILDE_TAG_RE.sub(_check_tilde_tag, cleaned)

    # 3. Ensure balanced even number of '~' characters
    if cleaned.count("~") % 2 != 0:
        valid_spans = [m.span() for m in re.finditer(r"~[A-Za-z0-9_*]+~", cleaned)]
        cleaned = "".join(
            ch for idx, ch in enumerate(cleaned)
            if ch != "~" or any(st <= idx < en for st, en in valid_spans)
        )
        if cleaned.count("~") % 2 != 0:
            return orig_text

    # 4. Guard HTML/Scaleform angle brackets (<C>...</C>, <font ...>)
    if cleaned.count("<") != cleaned.count(">"):
        return orig_text

    # 5. Guard against runaway MT hallucinations
    max_allowed_chars = max(int(len(orig_text) * 2.2) + 48, 160)
    if len(cleaned) > max_allowed_chars:
        return orig_text

    return cleaned


def detect_gxt2_second_header_is_relative(orig_raw: bytes) -> bool:
    """Inspects an original Rockstar .gxt2 binary to check if second 2TXG uint32 is relative data size."""
    if len(orig_raw) < 16 or orig_raw[:4] != GXT2_MAGIC:
        return False
    (count,) = struct.unpack_from("<I", orig_raw, 4)
    table_end = 8 + count * 8
    if len(orig_raw) < table_end + 8:
        return False
    (second_val,) = struct.unpack_from("<I", orig_raw, table_end + 4)
    data_start = table_end + 8
    if second_val == len(orig_raw):
        return False
    if second_val == (len(orig_raw) - data_start):
        return True
    return False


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
    deduplicate_strings: bool = False,
    relative_second_size: bool = False,
) -> bytes:
    """Compiles (key_hash, text) pairs into a binary Rockstar RAGE .gxt2 file.

    IMPORTANT: deduplicate_strings defaults to False so offsets are STRICTLY monotonically
    increasing (preventing unsigned 32-bit offset-delta underflow in GTA5.exe CText loader!).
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

    if not deduplicate_strings and len(records) > 1:
        for i in range(len(records) - 1):
            if records[i + 1][1] <= records[i][1]:
                raise AssertionError("GXT2 offset monotonicity invariant violated!")

    total_size = data_start + len(string_pool)
    second_header_u32 = len(string_pool) if relative_second_size else total_size

    out = bytearray(total_size)
    out[0:4] = GXT2_MAGIC
    struct.pack_into("<I", out, 4, count)

    pos = 8
    for kh, abs_offset in records:
        struct.pack_into("<II", out, pos, kh, abs_offset)
        pos += 8

    out[pos : pos + 4] = GXT2_MAGIC
    struct.pack_into("<I", out, pos + 4, second_header_u32)
    out[data_start:] = string_pool
    return bytes(out)


def build_budget_capped_gxt2_bytes(
    orig_entries: List[Gxt2Entry],
    translated_by_hash: Dict[int, str],
    font_mode: str = "efigs_safe",
    max_bytes: int = 0,
    orig_raw: bytes | None = None,
) -> Tuple[bytes, bool]:
    """Compiles sanitized, strictly-monotonic-offset GXT2 bytes within max_bytes budget."""
    rel_mode = detect_gxt2_second_header_is_relative(orig_raw) if orig_raw else False
    sanitized_pairs: List[Tuple[int, str, str]] = []
    any_changed = False

    for e in orig_entries:
        cand = translated_by_hash.get(e.key_hash)
        safe_tr = sanitize_rage_translation(e.text, cand) if cand else e.text
        if safe_tr != e.text:
            any_changed = True
        sanitized_pairs.append((e.key_hash, e.text, safe_tr))

    if not any_changed:
        return b"", False

    compiled = build_gxt2_bytes(
        [(kh, tr) for kh, _, tr in sanitized_pairs],
        font_mode=font_mode,
        deduplicate_strings=False,
        relative_second_size=rel_mode,
    )
    if max_bytes <= 0 or len(compiled) <= max_bytes:
        return compiled, True

    revert_candidates: List[Tuple[int, int, int]] = []
    for idx, (_kh, orig_t, tr_t) in enumerate(sanitized_pairs):
        if tr_t == orig_t:
            continue
        enc_orig = encode_turkish_for_rage(orig_t, font_mode).encode("utf-8")
        enc_tr = encode_turkish_for_rage(tr_t, font_mode).encode("utf-8")
        delta = len(enc_tr) - len(enc_orig)
        if delta > 0:
            tier = 0 if len(orig_t) >= 180 else (1 if len(orig_t) >= 85 else 2)
            revert_candidates.append((tier, -delta, idx))

    revert_candidates.sort()
    if not revert_candidates:
        return compiled, True

    lo, hi = 1, len(revert_candidates)
    best_bytes: bytes | None = None
    while lo <= hi:
        mid = (lo + hi) // 2
        reverted_indices = {revert_candidates[i][2] for i in range(mid)}
        trial_entries = [
            (kh, orig_t if i in reverted_indices else tr_t)
            for i, (kh, orig_t, tr_t) in enumerate(sanitized_pairs)
        ]
        trial_raw = build_gxt2_bytes(
            trial_entries,
            font_mode=font_mode,
            deduplicate_strings=False,
            relative_second_size=rel_mode,
        )
        if len(trial_raw) <= max_bytes:
            best_bytes = trial_raw
            hi = mid - 1
        else:
            lo = mid + 1

    if best_bytes is not None:
        return best_bytes, True
    return compiled, True


def write_gxt2_file(
    path: Path | str,
    entries: Iterable[Tuple[int, str] | Gxt2Entry],
    font_mode: str = "efigs_safe",
) -> int:
    raw = build_gxt2_bytes(entries, font_mode=font_mode, deduplicate_strings=False)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
    return len(raw)
