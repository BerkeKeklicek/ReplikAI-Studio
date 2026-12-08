"""End-to-end unit and read-only GTA 5 integration tests for ReplikAI Türkçe Yama Stüdyosu."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from studio.core.glossary import AutoLoreGlossary
from studio.core.gxt2_codec import (
    Gxt2Entry,
    build_gxt2_bytes,
    encode_turkish_for_rage,
    joaat_hash,
    parse_gxt2_bytes,
)
from studio.core.locres_codec import (
    LocresEntry,
    UE_PAK_MAGIC,
    build_locres_v2_bytes,
    build_unreal_override_pak,
    parse_locres_bytes,
)
from studio.core.project_db import ProjectDatabase
from studio.core.re_msg_codec import encrypt_re_string_pool, xor_re_string_pool
from studio.core.tag_locker import lock_tags, unlock_and_verify_tags
from studio.engines.rage_gta5 import RageGta5Engine


def test_gxt2_binary_roundtrip_and_efigs_turkish_encoding() -> None:
    sample = [
        (joaat_hash("HUD_STORY"), "Hikaye Modu Yükleniyor: Görev Başarılı, Ödül Çantası Açıldı!"),
        (0xFFFFFFFF, "Unsigned yüksek hash sıralama testi ~y~Lamar~s~ ~INPUT_CONTEXT~"),
        (0x00000001, "Düşük hash testi: ğĞşŞıİ -> kutucuksuz, öÖüÜçÇ -> tam korunur!"),
    ]
    raw = build_gxt2_bytes(sample, font_mode="efigs_safe")
    parsed = parse_gxt2_bytes(raw)

    # Must be strictly sorted ascending by unsigned 32-bit hash for GTA5.exe binary search
    hashes = [e.key_hash for e in parsed]
    assert hashes == sorted(hashes)
    assert hashes[0] == 0x00000001
    assert hashes[-1] == 0xFFFFFFFF

    by_hash = {e.key_hash: e.text for e in parsed}
    low_txt = by_hash[0x00000001]
    assert "öÖüÜçÇ" in low_txt
    assert "gGsSiI" in low_txt
    assert not any(ch in low_txt for ch in "ğĞşŞıİ")
    assert "~y~Lamar~s~ ~INPUT_CONTEXT~" in by_hash[0xFFFFFFFF]


def test_full_utf8_mode_keeps_all_turkish_letters() -> None:
    txt = "Şükrü ağabey ışığı açtı, gökyüzü çok güzel görünüyor."
    assert encode_turkish_for_rage(txt, font_mode="full_utf8") == txt


def test_tag_locker_preserves_and_repairs_rage_and_ue_tags() -> None:
    src = "Press ~INPUT_CONTEXT~ to talk to ~y~Lamar~s~ at <C>Vinewood</C> ({0}m)."
    locked = lock_tags(src)
    assert "~INPUT_CONTEXT~" not in locked.masked_text
    assert "[[T0]]" in locked.masked_text

    simulated_mt = "Vinewood'da ([[T5]]m) [[T1]]Lamar[[T2]] ile konuşmak için [[T0]] tuşuna basın [[T3]]Vinewood[[T4]]."
    restored = unlock_and_verify_tags(simulated_mt, locked.tags, src)
    assert "~INPUT_CONTEXT~" in restored
    assert "~y~Lamar~s~" in restored
    assert restored.count("~") % 2 == 0

    # Even if MT drops closing ~s~, verify_tags repairs missing tag & keeps even tilde count
    broken_mt = "Lamar ile konuş: [[T1]]Lamar"
    repaired = unlock_and_verify_tags(broken_mt, locked.tags, src)
    assert repaired.count("~") % 2 == 0
    assert "~s~" in repaired


def test_glossary_exact_ui_and_proper_nouns() -> None:
    g = AutoLoreGlossary("gta5")
    assert g.lookup_exact("Story Mode") == "Hikaye Modu"
    assert g.lookup_exact("Messages") == "Mesajlar"

    masked, saved = g.protect_nouns("Meet Franklin and Lamar outside Los Santos Customs in Vinewood.")
    assert "Los Santos Customs" in saved
    assert "Vinewood" in saved
    restored = g.restore_nouns(masked.replace("Meet", "Buluş:"), saved)
    assert "Los Santos Customs" in restored
    assert "Vinewood" in restored


def test_unreal_locres_v2_and_override_pak_roundtrip() -> None:
    entries = [
        LocresEntry("Menu", "Play", 0, 12345, "Hikaye Moduna Başla"),
        LocresEntry("Subtitles", "Intro_01", 0, 67890, "Empire Bay'e hoş geldin evlat!"),
    ]
    raw_locres = build_locres_v2_bytes(entries, version=2)
    ver, parsed = parse_locres_bytes(raw_locres)
    assert ver == 2
    assert len(parsed) == 2
    assert parsed[0].text == "Hikaye Moduna Başla"
    assert parsed[1].text == "Empire Bay'e hoş geldin evlat!"

    pak_bytes = build_unreal_override_pak({"Game/Content/Localization/Game/en/Game.locres": raw_locres})
    assert UE_PAK_MAGIC.to_bytes(4, "little") in pak_bytes[-220:]


def test_capcom_re_engine_xor_cipher_roundtrip() -> None:
    plain = "Leon, Raccoon City'den hemen çıkmalıyız!\x00".encode("utf-16-le")
    enc = encrypt_re_string_pool(plain)
    assert enc != plain
    dec = xor_re_string_pool(enc)
    assert dec == plain


def test_project_db_human_edit_protection_and_json_roundtrip(tmp_path: Path) -> None:
    db = ProjectDatabase(tmp_path / "test_proj.db")
    db.bulk_upsert_extracted(
        [
            ("global.gxt2", 0x11111111, "0x11111111", "Story Mode", 1),
            ("arm1aud.gxt2", 0x22222222, "0x22222222", "Follow ~y~Lamar~s~.", 1),
        ]
    )
    assert db.get_stats()["total"] == 2
    db.apply_translations_by_source([("Story Mode", "Hikaye Modu", "glossary")])

    rows = db.query_rows(search="Lamar")
    assert len(rows) == 1
    db.update_single_row(rows[0].row_id, "~y~Lamar~s~'ı takip et.", status="human_edited")

    # Subsequent AI batch updates MUST NOT overwrite human_edited lines!
    db.apply_translations_by_source([("Follow ~y~Lamar~s~.", "Yapay zeka üzerine yazmamalı", "ai_translated")])
    updated_row = db.query_rows(search="Lamar")[0]
    assert updated_row.translated_text == "~y~Lamar~s~'ı takip et."
    assert updated_row.status == "human_edited"

    json_file = tmp_path / "export.json"
    assert db.export_json(json_file) == 2


@pytest.mark.skipif(
    not Path(r"C:\Program Files\Epic Games\GTAV\GTA5.exe").exists(),
    reason="Local GTA 5 installation not present on this test runner",
)
def test_readonly_real_gta5_rpf7_scan_and_headless_ui() -> None:
    """Strictly READ-ONLY verification against local GTA 5 + headless Qt6 MainWindow."""
    gta_dir = Path(r"C:\Program Files\Epic Games\GTAV")
    eng = RageGta5Engine()
    det = eng.detect(gta_dir)
    assert det is not None
    assert det.title == "Grand Theft Auto V"

    scan_res = eng.scan_archives(gta_dir, include_dlc=False)
    assert scan_res["ok"] is True
    assert scan_res["total_lang_archives"] >= 2
    assert scan_res["total_gxt2_files"] >= 600

    from PySide6.QtWidgets import QApplication
    from studio.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    assert len(win.detected_games) >= 1
    assert any("Grand Theft Auto V" in g.title for g in win.detected_games)
    win.close()
    _ = app
