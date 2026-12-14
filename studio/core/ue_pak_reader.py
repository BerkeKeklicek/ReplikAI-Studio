"""Pure-Python + Windows BCrypt + Open-Source Ooz Unreal Engine 4/5 (.pak v3–v11) Reader.

Capabilities:
- Hardware-accelerated AES-256-ECB decryption & encryption via Windows built-in `bcrypt.dll`
  (zero external Python crypto dependencies).
- Decompresses Uncompressed, Zlib/Gzip, and Oodle (Kraken/Mermaid/Selkie/Leviathan) blocks
  using our locally-compiled 100% open-source `native/OozDecompress` (`ooz.dll`).
- Parses both legacy UE4 Pak indices (v3–v9) and modern UE4.26+/UE5 Pak v10/v11
  (`FullDirectoryIndex` + bit-packed `EncodedPakEntries`).
- Local git-ignored AES key store (`projects/keys/ue_aes_keys.json`) + automatic `.exe`
  `.rdata` high-entropy AES key scanner for non-Denuvo UE4/UE5 titles.
"""

from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import math
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from studio.core.native_builder import STUDIO_ROOT, ensure_ooz_dll_built


UE_PAK_MAGIC = 0x5A6F12E1
UE_KEYS_JSON = STUDIO_ROOT / "projects" / "keys" / "ue_aes_keys.json"


class UeAesKeyRequiredError(RuntimeError):
    """Raised when an Unreal Engine .pak has an AES-encrypted index and no local key is cached."""


# ---------------------------------------------------------------------------
# 1. Windows System32\bcrypt.dll AES-256-ECB (Zero External Crypto Packages)
# ---------------------------------------------------------------------------
_bcrypt = ctypes.windll.bcrypt
_ALG_HANDLE: Optional[ctypes.c_void_p] = None


def _get_aes_alg_handle() -> ctypes.c_void_p:
    global _ALG_HANDLE
    if _ALG_HANDLE is None:
        h_alg = ctypes.c_void_p()
        st = _bcrypt.BCryptOpenAlgorithmProvider(ctypes.byref(h_alg), "AES", None, 0)
        if st != 0:
            raise RuntimeError(f"BCryptOpenAlgorithmProvider(AES) hatası: 0x{st & 0xFFFFFFFF:X}")
        mode = "ChainingModeECB".encode("utf-16-le") + b"\x00\x00"
        st = _bcrypt.BCryptSetProperty(h_alg, "ChainingMode", mode, len(mode), 0)
        if st != 0:
            raise RuntimeError(f"BCryptSetProperty(ECB) hatası: 0x{st & 0xFFFFFFFF:X}")
        _ALG_HANDLE = h_alg
    return _ALG_HANDLE


def win_aes_ecb_decrypt(key: bytes, data: bytes) -> bytes:
    if len(key) != 32:
        raise ValueError(f"UE AES-256 anahtarı 32 bayt olmalıdır (gelen: {len(key)} bayt).")
    if not data:
        return b""
    padded_len = ((len(data) + 15) // 16) * 16
    src = data if len(data) == padded_len else data.ljust(padded_len, b"\x00")

    h_alg = _get_aes_alg_handle()
    h_key = ctypes.c_void_p()
    st = _bcrypt.BCryptGenerateSymmetricKey(h_alg, ctypes.byref(h_key), None, 0, key, len(key), 0)
    if st != 0:
        raise RuntimeError(f"BCryptGenerateSymmetricKey hatası: 0x{st & 0xFFFFFFFF:X}")
    try:
        out = ctypes.create_string_buffer(padded_len)
        cb_res = ctypes.c_ulong()
        st = _bcrypt.BCryptDecrypt(
            h_key, src, padded_len, None, None, 0, out, padded_len, ctypes.byref(cb_res), 0
        )
        if st != 0:
            raise RuntimeError(f"BCryptDecrypt hatası: 0x{st & 0xFFFFFFFF:X}")
        return out.raw[: cb_res.value]
    finally:
        _bcrypt.BCryptDestroyKey(h_key)


def win_aes_ecb_encrypt(key: bytes, data: bytes) -> bytes:
    if len(key) != 32:
        raise ValueError(f"UE AES-256 anahtarı 32 bayt olmalıdır (gelen: {len(key)} bayt).")
    if not data:
        return b""
    padded_len = ((len(data) + 15) // 16) * 16
    src = data if len(data) == padded_len else data.ljust(padded_len, b"\x00")

    h_alg = _get_aes_alg_handle()
    h_key = ctypes.c_void_p()
    st = _bcrypt.BCryptGenerateSymmetricKey(h_alg, ctypes.byref(h_key), None, 0, key, len(key), 0)
    if st != 0:
        raise RuntimeError(f"BCryptGenerateSymmetricKey hatası: 0x{st & 0xFFFFFFFF:X}")
    try:
        out = ctypes.create_string_buffer(padded_len)
        cb_res = ctypes.c_ulong()
        st = _bcrypt.BCryptEncrypt(
            h_key, src, padded_len, None, None, 0, out, padded_len, ctypes.byref(cb_res), 0
        )
        if st != 0:
            raise RuntimeError(f"BCryptEncrypt hatası: 0x{st & 0xFFFFFFFF:X}")
        return out.raw[: cb_res.value]
    finally:
        _bcrypt.BCryptDestroyKey(h_key)


def parse_aes_key_string(raw_key: str) -> bytes:
    """Parses a 256-bit UE AES key from '0x...' hex, plain 64-char hex, or Base64."""
    s = raw_key.strip().strip('"').strip("'")
    if s.lower().startswith("0x"):
        s = s[2:]
    if re.fullmatch(r"[0-9a-fA-F]{64}", s):
        return bytes.fromhex(s)
    try:
        b = base64.b64decode(s)
        if len(b) == 32:
            return b
    except Exception:
        pass
    raise ValueError(
        "Geçersiz AES-256 anahtar formatı. Lütfen '0x...' ile başlayan 64 karakterlik "
        "hex anahtar (veya 32 bayt Base64) girin."
    )


# ---------------------------------------------------------------------------
# 2. Local Git-Ignored AES Key Cache & Automatic .exe Key Scanner
# ---------------------------------------------------------------------------
def _load_key_store() -> Dict[str, str]:
    if not UE_KEYS_JSON.exists():
        return {}
    try:
        data = json.loads(UE_KEYS_JSON.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_ue_aes_key(game_slug: str, key_bytes: bytes) -> None:
    UE_KEYS_JSON.parent.mkdir(parents=True, exist_ok=True)
    store = _load_key_store()
    store[game_slug] = "0x" + key_bytes.hex().upper()
    UE_KEYS_JSON.write_text(json.dumps(store, indent=2), encoding="utf-8")


def get_saved_ue_aes_key(game_slug: str) -> Optional[bytes]:
    store = _load_key_store()
    val = store.get(game_slug)
    if not val:
        return None
    try:
        return parse_aes_key_string(val)
    except ValueError:
        return None


def verify_aes_key_against_pak_index(
    key: bytes,
    encrypted_index_head: bytes,
    full_encrypted_index: Optional[bytes] = None,
    expected_sha1: Optional[bytes] = None,
) -> bool:
    """Cryptographically verifies a 32-byte AES key against a Pak's PrimaryIndex."""
    if len(encrypted_index_head) < 16 or len(key) != 32:
        return False
    block0 = win_aes_ecb_decrypt(key, encrypted_index_head[:16])
    mp_len = struct.unpack_from("<i", block0, 0)[0]
    if not (-128 <= mp_len <= 128 and mp_len != 0):
        return False
    if mp_len > 0:
        preview = block0[4 : 4 + min(12, mp_len - 1)]
        if not all(32 <= b < 127 for b in preview):
            return False

    if full_encrypted_index is not None and expected_sha1 is not None:
        dec_full = win_aes_ecb_decrypt(key, full_encrypted_index)
        return hashlib.sha1(dec_full).digest() == expected_sha1
    return True


def _shannon_entropy_32(chunk: bytes) -> float:
    counts = [0] * 256
    for b in chunk:
        counts[b] += 1
    ent = 0.0
    for c in counts:
        if c:
            p = c / 32.0
            ent -= p * math.log2(p)
    return ent


def scan_exe_for_pak_aes_key(
    game_dir: Path,
    encrypted_index_head: bytes,
    full_encrypted_index: bytes,
    expected_sha1: bytes,
) -> Optional[bytes]:
    """Scans shipping .exe .rdata sections for a 32-byte UE AES-256 key (non-Denuvo games)."""
    exes = sorted(
        (p for p in game_dir.rglob("*.exe") if "crashreport" not in p.name.lower()),
        key=lambda p: p.stat().st_size,
        reverse=True,
    )
    if not exes:
        return None
    main_exe = exes[0]
    sz = main_exe.stat().st_size
    if sz > 260_000_000:
        # Very large >260MB binaries are typically Denuvo-packed; skip slow full-disk brute scan
        return None

    data = main_exe.read_bytes()
    head16 = encrypted_index_head[:16]
    # Scan 16-byte aligned high-entropy 32-byte constants
    for off in range(0, len(data) - 32, 16):
        cand = data[off : off + 32]
        if cand[0] == cand[1] == cand[2] == cand[3]:
            continue
        if len(set(cand)) < 20:
            continue
        if _shannon_entropy_32(cand) < 4.2:
            continue
        if verify_aes_key_against_pak_index(cand, head16, full_encrypted_index, expected_sha1):
            return cand
    return None


# ---------------------------------------------------------------------------
# 3. Open-Source Ooz (Oodle) Native Decompressor Bridge
# ---------------------------------------------------------------------------
_OOZ_LIB: Optional[ctypes.CDLL] = None


def ooz_decompress(comp_bytes: bytes, uncomp_len: int) -> bytes:
    global _OOZ_LIB
    if _OOZ_LIB is None:
        dll_path = ensure_ooz_dll_built()
        lib = ctypes.CDLL(str(dll_path))
        lib.Ooz_Decompress.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        lib.Ooz_Decompress.restype = ctypes.c_int
        _OOZ_LIB = lib

    out_buf = ctypes.create_string_buffer(uncomp_len)
    res = _OOZ_LIB.Ooz_Decompress(comp_bytes, len(comp_bytes), out_buf, uncomp_len)
    if res != uncomp_len:
        raise RuntimeError(f"Ooz (Oodle) sıkıştırma açma hatası: beklenen {uncomp_len}, dönen {res}")
    return out_buf.raw[:uncomp_len]


# ---------------------------------------------------------------------------
# 4. Unreal Engine 4/5 Pak (v3–v11) Parser & .locres Extractor
# ---------------------------------------------------------------------------
@dataclass
class PakFooterInfo:
    pak_path: Path
    version: int
    encrypted_index: bool
    encryption_guid: bytes
    index_offset: int
    index_size: int
    index_sha1: bytes
    compression_methods: List[str]


def _read_fstring(buf: bytes, pos: int) -> Tuple[str, int]:
    length = struct.unpack_from("<i", buf, pos)[0]
    pos += 4
    if length == 0:
        return "", pos
    if length > 0:
        s = buf[pos : pos + length - 1].decode("utf-8", errors="replace")
        return s, pos + length
    chars = -length
    s = buf[pos : pos + chars * 2 - 2].decode("utf-16-le", errors="replace")
    return s, pos + chars * 2


def read_pak_footer(pak_path: Path) -> Optional[PakFooterInfo]:
    sz = pak_path.stat().st_size
    if sz < 64:
        return None
    tail_len = min(sz, 320)
    with open(pak_path, "rb") as f:
        f.seek(sz - tail_len)
        tail = f.read(tail_len)

    magic_bytes = struct.pack("<I", UE_PAK_MAGIC)
    mpos = tail.rfind(magic_bytes)
    if mpos < 0:
        return None

    ver, idx_off, idx_sz = struct.unpack_from("<Iqq", tail, mpos + 4)
    idx_sha1 = tail[mpos + 24 : mpos + 44]
    b_enc = bool(tail[mpos - 1]) if mpos >= 1 else False
    guid = tail[mpos - 17 : mpos - 1] if mpos >= 17 else (b"\x00" * 16)

    comp_methods: List[str] = ["None"]
    comp_raw = tail[mpos + 44 :]
    if ver >= 8:
        max_slots = min(5, len(comp_raw) // 32)
        for i in range(max_slots):
            cname = comp_raw[i * 32 : (i + 1) * 32].split(b"\x00", 1)[0].decode("ascii", "ignore").strip()
            if cname:
                comp_methods.append(cname)
    else:
        comp_methods.extend(["Zlib", "Gzip", "Oodle"])

    return PakFooterInfo(
        pak_path=pak_path,
        version=ver,
        encrypted_index=b_enc,
        encryption_guid=guid,
        index_offset=idx_off,
        index_size=idx_sz,
        index_sha1=idx_sha1,
        compression_methods=comp_methods,
    )


def _decode_encoded_pak_entry_offset(enc_entries: bytes, eoff: int) -> int:
    """Decodes pkg_offset from a UE4.26+/UE5 bit-packed FPakEntry in EncodedPakEntries."""
    flags = struct.unpack_from("<I", enc_entries, eoff)[0]
    p = eoff + 4
    if (flags & 0x3F) == 0x3F:
        p += 4
    off_32 = (flags >> 31) & 1
    pkg_offset = struct.unpack_from("<I" if off_32 else "<Q", enc_entries, p)[0]
    return int(pkg_offset)


def _extract_entry_at_offset(
    f,
    pkg_offset: int,
    pak_version: int,
    comp_methods: List[str],
    aes_key: Optional[bytes],
) -> bytes:
    """Reads, decrypts, and decompresses a file from its on-disk FPakEntry header at pkg_offset."""
    f.seek(pkg_offset)
    base_hdr = f.read(56)
    _d_off, d_csz, d_usz, d_cmeth = struct.unpack_from("<qqqI", base_hdr, 0)
    hp = 48  # 8 + 8 + 8 + 4 + 20(SHA1)

    blocks: List[Tuple[int, int]] = []
    if pak_version >= 3:
        if d_cmeth != 0:
            b_cnt = struct.unpack_from("<I", base_hdr, hp)[0]
            hp += 4
            f.seek(pkg_offset + hp)
            blk_raw = f.read(b_cnt * 16 + 5)
            for bi in range(b_cnt):
                blocks.append(struct.unpack_from("<qq", blk_raw, bi * 16))
            d_enc, d_bsz = struct.unpack_from("<BI", blk_raw, b_cnt * 16)
            data_start = pkg_offset + hp + b_cnt * 16 + 5
        else:
            f.seek(pkg_offset + hp)
            tail5 = f.read(5)
            d_enc, d_bsz = struct.unpack_from("<BI", tail5, 0)
            data_start = pkg_offset + hp + 5
    else:
        d_enc, d_bsz = 0, 0
        data_start = pkg_offset + hp

    if d_cmeth == 0:
        read_len = ((d_usz + 15) // 16) * 16 if d_enc else d_usz
        f.seek(data_start)
        raw = f.read(read_len)
        if d_enc:
            if not aes_key:
                raise UeAesKeyRequiredError("Şifreli .pak içeriğini çözmek için AES-256 anahtarı gereklidir.")
            raw = win_aes_ecb_decrypt(aes_key, raw)
        return raw[:d_usz]

    method_name = comp_methods[d_cmeth].lower() if d_cmeth < len(comp_methods) else "zlib"
    out = bytearray()
    rem = d_usz

    for bs, be in blocks:
        # Pak v8+ stores block offsets relative to pkg_offset; older versions store absolute offsets
        abs_start = (pkg_offset + bs) if pak_version >= 8 else bs
        raw_len = be - bs
        read_len = ((raw_len + 15) // 16) * 16 if d_enc else raw_len
        f.seek(abs_start)
        cchunk = f.read(read_len)
        if d_enc:
            if not aes_key:
                raise UeAesKeyRequiredError("Şifreli .pak bloğunu çözmek için AES-256 anahtarı gereklidir.")
            cchunk = win_aes_ecb_decrypt(aes_key, cchunk)[:raw_len]

        uchunk_len = min(d_bsz, rem) if d_bsz > 0 else rem
        if "oodle" in method_name:
            out.extend(ooz_decompress(cchunk, uchunk_len))
        elif "zlib" in method_name or "gzip" in method_name:
            out.extend(zlib.decompress(cchunk))
        else:
            raise RuntimeError(f"Desteklenmeyen Unreal Pak sıkıştırma yöntemi: {method_name}")
        rem -= uchunk_len

    return bytes(out[:d_usz])


def _normalize_mounted_path(mount_point: str, rel_path: str) -> str:
    mp = mount_point.replace("\\", "/")
    while mp.startswith("../"):
        mp = mp[3:]
    mp = mp.lstrip("/")
    rp = rel_path.replace("\\", "/").lstrip("/")
    if mp and not rp.startswith(mp):
        return (mp.rstrip("/") + "/" + rp).lstrip("/")
    return rp


def extract_locres_from_pak_folder(
    paks_dir: Path,
    game_dir: Path,
    game_slug: str,
    aes_key_override: Optional[bytes] = None,
    on_log: Optional[Callable[[str], None]] = None,
) -> Tuple[Dict[str, bytes], int, bool, Optional[bytes]]:
    """Extracts all English (or base) .locres files across all .pak archives in `paks_dir`.

    Returns: `(extracted_files_by_mounted_path, max_pak_version, uses_encrypted_index, resolved_aes_key)`
    """
    pak_files = sorted(
        p
        for p in paks_dir.rglob("*.pak")
        if "_replikai_" not in p.name.lower() and p.stat().st_size >= 64
    )
    if not pak_files:
        return {}, 8, False, None

    footers: List[PakFooterInfo] = []
    for pf in pak_files:
        info = read_pak_footer(pf)
        if info is not None and info.index_size > 0:
            footers.append(info)

    if not footers:
        return {}, 8, False, None

    max_ver = max(f.version for f in footers)
    needs_aes = any(f.encrypted_index for f in footers)
    aes_key = aes_key_override or get_saved_ue_aes_key(game_slug)

    # Verify or auto-discover AES key if any pak has bEncryptedIndex == 1
    if needs_aes:
        sample_f = next(f for f in footers if f.encrypted_index and f.index_size >= 16)
        with open(sample_f.pak_path, "rb") as fp:
            fp.seek(sample_f.index_offset)
            enc_idx_bytes = fp.read(sample_f.index_size)

        if aes_key is not None:
            if not verify_aes_key_against_pak_index(
                aes_key, enc_idx_bytes[:32], enc_idx_bytes, sample_f.index_sha1
            ):
                aes_key = None

        if aes_key is None:
            if on_log:
                on_log("[UE AES] Şifreli .pak algılandı; oyun yürütülebilir dosyasında yerel anahtar aranıyor...")
            aes_key = scan_exe_for_pak_aes_key(
                game_dir, enc_idx_bytes[:32], enc_idx_bytes, sample_f.index_sha1
            )
            if aes_key is not None:
                save_ue_aes_key(game_slug, aes_key)
                if on_log:
                    on_log("[UE AES] AES-256 anahtarı yerel .exe içerisinden otomatik bulundu ve kaydedildi!")

        if aes_key is None:
            raise UeAesKeyRequiredError(
                f"'{game_dir.name}' oyununun Unreal Engine .pak arşivleri 256-bit AES ile şifrelenmiş "
                "(Denuvo/korumalı yürütülebilir dosya). Lütfen üstteki '🔑 UE AES Anahtarı' butonundan "
                "oyunun 64 haneli (0x...) AES-256 anahtarını bir kez girin."
            )

    extracted: Dict[str, bytes] = {}

    for info in footers:
        with open(info.pak_path, "rb") as fp:
            fp.seek(info.index_offset)
            idx_raw = fp.read(info.index_size)
            if info.encrypted_index:
                assert aes_key is not None
                idx_dec = win_aes_ecb_decrypt(aes_key, idx_raw)
            else:
                idx_dec = idx_raw

            mount_point, pos = _read_fstring(idx_dec, 0)
            num_entries = struct.unpack_from("<i", idx_dec, pos)[0]
            pos += 4
            if num_entries <= 0:
                continue

            if info.version >= 10:
                _path_hash_seed = struct.unpack_from("<Q", idx_dec, pos)[0]
                pos += 8
                has_phi = struct.unpack_from("<i", idx_dec, pos)[0]
                pos += 4
                if has_phi:
                    pos += 8 + 8 + 20
                has_fdi = struct.unpack_from("<i", idx_dec, pos)[0]
                pos += 4
                fdi_off, fdi_sz = 0, 0
                if has_fdi:
                    fdi_off, fdi_sz = struct.unpack_from("<qq", idx_dec, pos)
                    pos += 8 + 8 + 20
                enc_sz = struct.unpack_from("<i", idx_dec, pos)[0]
                pos += 4
                enc_entries = idx_dec[pos : pos + enc_sz]

                if not has_fdi or fdi_sz <= 0:
                    continue
                fp.seek(fdi_off)
                fdi_raw = fp.read(fdi_sz)
                fdi = win_aes_ecb_decrypt(aes_key, fdi_raw) if info.encrypted_index and aes_key else fdi_raw

                dir_cnt = struct.unpack_from("<I", fdi, 0)[0]
                fpos = 4
                for _ in range(dir_cnt):
                    dname, fpos = _read_fstring(fdi, fpos)
                    fcnt = struct.unpack_from("<I", fdi, fpos)[0]
                    fpos += 4
                    for _ in range(fcnt):
                        fname, fpos = _read_fstring(fdi, fpos)
                        eoff = struct.unpack_from("<i", fdi, fpos)[0]
                        fpos += 4
                        if not fname.lower().endswith(".locres"):
                            continue
                        full_rel = _normalize_mounted_path(mount_point, dname + fname)
                        low_rel = full_rel.lower()
                        # Extract English (/en/ or /en-us/) localization tables (skip engine/thirdparty noise if Game exists, or keep all /en/!)
                        if "/en/" in low_rel or "/en-us/" in low_rel or "/english/" in low_rel:
                            pkg_offset = _decode_encoded_pak_entry_offset(enc_entries, eoff)
                            if on_log:
                                on_log(f"[UE Pak v{info.version}] Ayıklanıyor: {full_rel} ({info.pak_path.name})")
                            extracted[full_rel] = _extract_entry_at_offset(
                                fp, pkg_offset, info.version, info.compression_methods, aes_key
                            )
            else:
                # Legacy UE4 Pak v3–v9 inline index records
                for _ in range(num_entries):
                    rel_name, pos = _read_fstring(idx_dec, pos)
                    pkg_offset, _csz, _usz, cmeth = struct.unpack_from("<qqqI", idx_dec, pos)
                    pos += 28
                    if info.version <= 3:
                        pos += 8  # timestamp
                    pos += 20  # SHA-1
                    if info.version >= 3:
                        if cmeth != 0:
                            bcnt = struct.unpack_from("<I", idx_dec, pos)[0]
                            pos += 4 + bcnt * 16
                        pos += 5  # bEncrypted(1) + CompBlockSize(4)

                    if not rel_name.lower().endswith(".locres"):
                        continue
                    full_rel = _normalize_mounted_path(mount_point, rel_name)
                    low_rel = full_rel.lower()
                    if "/en/" in low_rel or "/en-us/" in low_rel or "/english/" in low_rel:
                        if on_log:
                            on_log(f"[UE Pak v{info.version}] Ayıklanıyor: {full_rel} ({info.pak_path.name})")
                        extracted[full_rel] = _extract_entry_at_offset(
                            fp, pkg_offset, info.version, info.compression_methods, aes_key
                        )

    return extracted, max_ver, needs_aes, aes_key
