"""End-to-end unit and read-only GTA 5 integration tests for ReplikAI Türkçe Yama Stüdyosu."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from studio.core.glossary import AutoLoreGlossary
from studio.core.gxt2_codec import (
    Gxt2Entry,
    build_budget_capped_gxt2_bytes,
    build_gxt2_bytes,
    encode_turkish_for_rage,
    joaat_hash,
    parse_gxt2_bytes,
    sanitize_rage_translation,
)
from studio.core.locres_codec import (
    LocresEntry,
    UE_PAK_MAGIC,
    build_locres_v2_bytes,
    build_unreal_override_pak,
    build_unreal_override_pak_v11,
    parse_locres_bytes,
    patch_locres_bytes,
)
from studio.core.native_builder import find_dotnet_exe
from studio.core.project_db import ProjectDatabase
from studio.core.re_msg_codec import encrypt_re_string_pool, xor_re_string_pool
from studio.core.tag_locker import lock_tags, unlock_and_verify_tags
from studio.core.ue_pak_reader import extract_locres_from_pak_folder, save_ue_aes_key, win_aes_ecb_decrypt, win_aes_ecb_encrypt
from studio.core.yldb_codec import build_patched_yldb_bytes, parse_yldb_bytes
from studio.engines.other_engines import UnrealLocresEngine
from studio.engines.rage_gta5 import RageGta5Engine
from studio.engines.rage_rdr2 import RageRdr2Engine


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


def test_sanitize_rage_translation_and_byte_budget_cap() -> None:
    # Swapped ~1~ (int) and ~a~ (const char*) must safely fall back to orig to prevent CText crash
    orig_fmt = "Pay $~1~ to ~a~ now."
    bad_swapped = "~a~ kisisine simdi $~1~ ode."
    assert sanitize_rage_translation(orig_fmt, bad_swapped) == orig_fmt

    good_same_order = "$~1~ tutarini ~a~ kisisine ode."
    assert sanitize_rage_translation(orig_fmt, good_same_order) == good_same_order

    # Budget cap must keep compiled size <= vanilla byte budget while keeping short UI lines Turkish
    orig_entries = [
        Gxt2Entry(0x10, "Story Mode"),
        Gxt2Entry(0x20, "Settings"),
        Gxt2Entry(0x30, "A" * 240),
    ]
    vanilla_raw = build_gxt2_bytes(orig_entries)
    tr_map = {
        0x10: "Hikaye Modu",
        0x20: "Ayarlar",
        0x30: "Çok uzun çevrilmiş çevrimiçi sözleşme açıklaması " * 9,
    }
    capped_raw, changed = build_budget_capped_gxt2_bytes(
        orig_entries=orig_entries,
        translated_by_hash=tr_map,
        font_mode="efigs_safe",
        max_bytes=len(vanilla_raw),
    )
    assert changed is True
    assert len(capped_raw) <= len(vanilla_raw)
    parsed = {e.key_hash: e.text for e in parse_gxt2_bytes(capped_raw)}
    assert parsed[0x10] == "Hikaye Modu"
    assert parsed[0x20] == "Ayarlar"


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

    # Verify Mafia: The Old Country & RDR 2 standalone character names NEVER get sent to MT
    gm = AutoLoreGlossary("mafia")
    for exact_name in ("Dutch", "Leo", "Fede", "Felice", "Costa", "Il Merlo", "Enzo...", "Don Torrisi.", "Cuvirnativi."):
        assert gm.lookup_exact(exact_name) == exact_name

    # Verify Hangar 13 H13Lexicon [delay:2.7] and UE5 </> RichText tags lock & restore cleanly
    h13_src = "[delay:2.7]Follow <BoldText>Leo</> to Villa Torrisi <input context='IMC_CQC' action='IA_DuelDodge'/>."
    h13_locked = lock_tags(h13_src)
    assert "[delay:2.7]" not in h13_locked.masked_text
    assert "</>" not in h13_locked.masked_text
    h13_restored = unlock_and_verify_tags(h13_locked.masked_text.replace("Follow", "Takip et:"), h13_locked.tags, h13_src)
    assert "[delay:2.7]" in h13_restored
    assert "<BoldText>Leo</>" in h13_restored
    assert "<input context='IMC_CQC' action='IA_DuelDodge'/>" in h13_restored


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
    by_file = db.get_translated_map_by_file()
    assert by_file["global.gxt2"][0x11111111] == "Hikaye Modu"
    assert by_file["arm1aud.gxt2"][0x22222222] == "~y~Lamar~s~'ı takip et."


@pytest.mark.skipif(
    not Path(r"C:\Program Files\Epic Games\GTAV\GTA5.exe").exists() or find_dotnet_exe() is None,
    reason="Local GTA 5 installation or .NET runtime not present on this test runner",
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


@pytest.mark.skipif(
    not Path(r"C:\Program Files\Epic Games\RedDeadRedemption2\RDR2.exe").exists() or find_dotnet_exe() is None,
    reason="Local RDR 2 installation or .NET runtime not present on this test runner",
)
def test_readonly_real_rdr2_rpf8_scan_and_yldb_roundtrip() -> None:
    """Strictly READ-ONLY verification against local RDR 2 + RSC8 v5 YLDB codec."""
    rdr2_dir = Path(r"C:\Program Files\Epic Games\RedDeadRedemption2")
    eng = RageRdr2Engine()
    det = eng.detect(rdr2_dir)
    assert det is not None
    assert det.title == "Red Dead Redemption 2"
    assert det.engine_id == "rage_rdr2"

    secrets_path = eng.get_project_paths(rdr2_dir)["secrets"]
    if secrets_path.exists():
        scan_res = eng.scan_archives(rdr2_dir)
        assert scan_res["ok"] is True
        assert scan_res["total_yldb_files"] >= 4000

    # Verify headless MainWindow also discovers RDR 2
    from PySide6.QtWidgets import QApplication
    from studio.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    assert any("Red Dead Redemption 2" in g.title for g in win.detected_games)
    win.close()
    _ = app


def test_yldb_rsc8_v5_synthetic_roundtrip() -> None:
    """Tests RSC8 v5 YLDB parser & compiler with a minimal synthetic RSC8 buffer."""
    import struct

    # Build a valid 2-bucket, 2-entry RSC8 v5 YLDB virtual payload
    # Header at v+0x00 (48 bytes): v+0x10=buckets_vptr(0x50000030), v+0x18=bucket_count(2), v+0x20=entry_count(2), v+0x24=0x01000000
    # Buckets at v+0x30 (2*8=16 bytes) -> v+0x40
    # Nodes at v+0x40 (2*24=48 bytes) -> v+0x70
    # Entries at v+0x70 (2*32=64 bytes) -> v+0xB0
    # Strings at v+0xB0
    vbase = 0x50000000
    s0 = b"Story Mode\x00"
    s1 = b"Mount Horse\x00"
    v_s0 = 0xB0
    v_s1 = v_s0 + len(s0)
    total_vlen = ((v_s1 + len(s1) + 15) // 16) * 16

    buf = bytearray(total_vlen)
    struct.pack_into("<QQII", buf, 0x10, vbase + 0x30, 2, 2, 0x01000000)
    # Bucket 0 -> node0 (0x40), Bucket 1 -> node1 (0x58)
    struct.pack_into("<QQ", buf, 0x30, vbase + 0x40, vbase + 0x58)
    # Node 0: key=0x00000002 (bucket 0), val=0x70, next=0
    struct.pack_into("<QQQ", buf, 0x40, 0x00000002, vbase + 0x70, 0)
    # Node 1: key=0x00000003 (bucket 1), val=0x90, next=0
    struct.pack_into("<QQQ", buf, 0x58, 0x00000003, vbase + 0x90, 0)
    # Entry 0 (v+0x70): str_vptr at +16, len at +24
    struct.pack_into("<QQ", buf, 0x70 + 16, vbase + v_s0, len(s0))
    # Entry 1 (v+0x90): str_vptr at +16, len at +24
    struct.pack_into("<QQ", buf, 0x90 + 16, vbase + v_s1, len(s1))
    buf[v_s0 : v_s0 + len(s0)] = s0
    buf[v_s1 : v_s1 + len(s1)] = s1

    rsc8 = struct.pack("<4sIII", b"RSC8", 0x00001F05, total_vlen, 0x00000005) + bytes(buf)
    parsed = parse_yldb_bytes(rsc8)
    assert len(parsed) == 2
    by_hash = {e.key_hash: e.text for e in parsed}
    assert by_hash[0x00000002] == "Story Mode"
    assert by_hash[0x00000003] == "Mount Horse"

    patched, any_changed = build_patched_yldb_bytes(
        parsed,
        {0x00000002: "Hikaye Modu", 0x00000003: "Ata Bin (Şükrü)"},
        font_mode="efigs_safe",
    )
    assert any_changed is True
    reparsed = parse_yldb_bytes(patched)
    re_by_hash = {e.key_hash: e.text for e in reparsed}
    assert re_by_hash[0x00000002] == "Hikaye Modu"
    assert re_by_hash[0x00000003] == "Ata Bin (Sükrü)"


def test_ue5_pak_v11_aes_roundtrip_and_replikai_package(tmp_path: Path) -> None:
    """Verifies bit-exact UE5 Pak v11 builder (with AES-256 index) -> reader roundtrip and .replikai sharing."""
    entries = [
        LocresEntry("UI", "StartGame", 0xABCD1234, 0x11223344, "Start Story", namespace_hash=0x99887766),
        LocresEntry("Subtitles", "Ch01_01", 0x55667788, 0x22334455, "Welcome to San Celeste, Enzo!", namespace_hash=0x77665544),
    ]
    orig_locres = build_locres_v2_bytes(entries, version=3)
    patched_locres, replaced = patch_locres_bytes(
        orig_locres,
        {
            "UI::StartGame": "Hikayeye Başla",
            "Subtitles::Ch01_01": "San Celeste'ye hoş geldin, Enzo!",
        },
        font_mode="full_utf8",
    )
    assert replaced == 2
    ver, reparsed = parse_locres_bytes(patched_locres)
    assert ver == 3
    assert reparsed[0].namespace_hash == 0x99887766
    assert reparsed[0].key_hash == 0xABCD1234
    assert reparsed[1].text == "San Celeste'ye hoş geldin, Enzo!"

    aes_key = bytes(range(32))
    assert win_aes_ecb_decrypt(aes_key, win_aes_ecb_encrypt(aes_key, b"0123456789ABCDEF")) == b"0123456789ABCDEF"

    paks_dir = tmp_path / "MyGame" / "Content" / "Paks"
    paks_dir.mkdir(parents=True)
    pak_bytes = build_unreal_override_pak_v11(
        {"MyGame/Content/Localization/Game/en/Game.locres": patched_locres},
        mount_point="../../../",
        pak_stem="pakchunk0-Windows",
        aes_key=aes_key,
    )
    (paks_dir / "pakchunk0-Windows.pak").write_bytes(pak_bytes)

    extracted, max_ver, needs_aes, _k = extract_locres_from_pak_folder(
        paks_dir=paks_dir,
        game_dir=tmp_path,
        game_slug="test_mygame_tmp",
        aes_key_override=aes_key,
    )
    assert max_ver == 11
    assert needs_aes is True
    assert extracted["MyGame/Content/Localization/Game/en/Game.locres"] == patched_locres

    # Test .replikai shareable package roundtrip between two DBs (friend-to-friend sharing)
    db_src = ProjectDatabase(tmp_path / "src.db")
    db_src.bulk_upsert_extracted([("Game.locres", 1, "UI::StartGame", "Start Story", 1)])
    db_src.apply_translations_by_source([("Start Story", "Hikayeye Başla", "human_edited")])
    db_src.upsert_glossary_term("Fratellanza", "Kardeşlik")

    pkg_path = tmp_path / "share.replikai"
    assert db_src.export_replikai_package(pkg_path, game_title="Mafia Test", engine_id="unreal_locres") == 1

    db_friend = ProjectDatabase(tmp_path / "friend.db")
    db_friend.bulk_upsert_extracted([("Game.locres", 1, "UI::StartGame", "Start Story", 1)])
    res = db_friend.import_replikai_package(pkg_path)
    assert int(res["updated"]) >= 1
    assert db_friend.get_translated_label_map("Game.locres")["UI::StartGame"] == "Hikayeye Başla"
    assert db_friend.get_custom_glossary()["Fratellanza"] == "Kardeşlik"


@pytest.mark.skipif(
    not Path(r"C:\Program Files (x86)\Steam\steamapps\common\Mafia The Old Country").exists(),
    reason="Local Mafia: The Old Country installation not present on this test runner",
)
def test_readonly_real_mafia_the_old_country_ue5_pak_v11() -> None:
    """Strictly READ-ONLY verification against local Mafia: The Old Country UE5 Pak v11 + Oodle."""
    mafia_dir = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Mafia The Old Country")
    ue = UnrealLocresEngine()
    det = ue.detect(mafia_dir)
    assert det is not None
    assert det.universe_profile == "mafia"
    assert "UE5" in det.engine_label

    from PySide6.QtWidgets import QApplication
    from studio.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    assert any("Mafia The Old Country" in g.title for g in win.detected_games)
    win.close()
    _ = app
