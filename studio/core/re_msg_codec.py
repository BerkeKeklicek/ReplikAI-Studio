"""Capcom RE Engine 'GMSG' (.msg.*) Binary Localization Codec Foundation.

Supports Resident Evil 2 Remake, Resident Evil 3 Remake, Resident Evil 4 Remake,
Resident Evil 7 Biohazard, and Resident Evil Village GMSG v12-v23 message tables.

Note: Newer RE Engine builds XOR-obfuscate the UTF-16LE string pool with a fixed 16-byte key:
CF CE FB F8 EC 0A 33 66 93 A9 1D 93 50 39 5F 09
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import List


GMSG_MAGIC = b"GMSG"
RE_MSG_XOR_KEY = bytes(
    [0xCF, 0xCE, 0xFB, 0xF8, 0xEC, 0x0A, 0x33, 0x66, 0x93, 0xA9, 0x1D, 0x93, 0x50, 0x39, 0x5F, 0x09]
)


@dataclass
class ReMsgHeaderInfo:
    version: int
    header_offset: int
    entry_count: int
    is_encrypted_pool: bool


def xor_re_string_pool(pool: bytes) -> bytes:
    """Applies Capcom RE Engine's symmetric 16-byte rolling XOR cipher on GMSG string pools."""
    out = bytearray(len(pool))
    prev = 0
    key_len = len(RE_MSG_XOR_KEY)
    for i, b in enumerate(pool):
        cur = b ^ prev ^ RE_MSG_XOR_KEY[i & (key_len - 1)]
        out[i] = cur
        prev = b
    return bytes(out)


def encrypt_re_string_pool(plain_pool: bytes) -> bytes:
    """Inverse of xor_re_string_pool for repacking RE Engine .msg.* files."""
    out = bytearray(len(plain_pool))
    prev = 0
    key_len = len(RE_MSG_XOR_KEY)
    for i, plain_b in enumerate(plain_pool):
        enc = plain_b ^ prev ^ RE_MSG_XOR_KEY[i & (key_len - 1)]
        out[i] = enc
        prev = enc
    return bytes(out)


def inspect_gmsg_header(data: bytes) -> ReMsgHeaderInfo:
    """Validates and parses the header of a Capcom RE Engine .msg.* file."""
    if len(data) < 32 or data[4:8] != GMSG_MAGIC:
        raise ValueError("Geçersiz RE Engine .msg başlığı (offset 4'te 'GMSG' bulunamadı).")
    version = struct.unpack_from("<I", data, 0)[0]
    hdr_offset = struct.unpack_from("<Q", data, 8)[0]
    entry_count = struct.unpack_from("<I", data, 16)[0]
    is_encrypted = version > 12 and version != 0x2022033D
    return ReMsgHeaderInfo(
        version=version,
        header_offset=hdr_offset,
        entry_count=entry_count,
        is_encrypted_pool=is_encrypted,
    )
