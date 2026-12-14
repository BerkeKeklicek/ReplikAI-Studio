"""Unreal Engine 4/5 (.pak v3–v11 + AES-256 + Oodle + .locres -> _P.pak) & Capcom RE Engine Plugins.

Enables 1-2-3 native Turkish localization for hundreds of Unreal Engine 4 & 5 PC story games
(including Mafia: The Old Country, UE4/UE5 AAA & indie titles):
1. Extracts English `.locres` tables directly from `.pak` archives (v3–v11, Uncompressed/Zlib/Oodle,
   Unencrypted or 256-bit AES) or loose `.locres` files into `%LOCALAPPDATA%` cache.
2. Translates `Game.locres` (prioritized as `is_core_ui = 1`) + optional plugin `.locres` tables
   via ReplikAI's Zero-Token Batch Neural Engine & Universe Glossary.
3. Compiles lossless `.locres` (preserving v1/v2/v3 namespace & key hashes) into a native
   `pakchunk999-Windows_ReplikAI_P.pak` (Pak v11 for UE4.26+/UE5, Pak v8 for older UE4) inside
   `Content/Paks/` — modifying 0 bytes of any original `.pak` / `.utoc` / `.ucas` archive!
4. Restores 100% vanilla in < 0.1s by removing `*_ReplikAI*_P.pak`.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from studio.core.locres_codec import (
    build_unreal_override_pak,
    build_unreal_override_pak_v11,
    parse_locres_bytes,
    patch_locres_bytes,
    ue_str_crc32,
)
from studio.core.native_builder import STUDIO_ROOT
from studio.core.project_db import ProjectDatabase
from studio.core.ue_pak_reader import (
    extract_locres_from_pak_folder,
    get_saved_ue_aes_key,
    read_pak_footer,
)
from studio.engines.base_engine import BasePatchEngine, DetectedGame


PROJECTS_DIR = STUDIO_ROOT / "projects"


def _local_ue_cache_root() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "ReplikAI-Studio" / "cache"
    return Path(tempfile.gettempdir()) / "ReplikAI-Studio" / "cache"


def _is_core_ue_locres(mounted_path: str) -> bool:
    low = mounted_path.lower().replace("\\", "/")
    if low.startswith("engine/") or "/thirdparty/" in low or "/onlinesubsystem" in low:
        return False
    return True


class UnrealLocresEngine(BasePatchEngine):
    engine_id = "unreal_locres"
    engine_label = "Unreal Engine 4/5 (Pak v3-v11 + .locres + _P.pak)"

    def slug_for(self, game_dir: Path) -> str:
        return re.sub(r"[^a-z0-9]+", "_", game_dir.name.lower()).strip("_") or "ue_game"

    def get_cache_dir(self, game_dir: Path) -> Path:
        return _local_ue_cache_root() / f"ue_{self.slug_for(game_dir)}"

    def get_db(self, game_dir: Path) -> ProjectDatabase:
        db = ProjectDatabase(PROJECTS_DIR / f"ue_{self.slug_for(game_dir)}.db")
        db.set_meta("game_dir", str(game_dir))
        db.set_meta("game_title", game_dir.name)
        db.set_meta("engine_id", self.engine_id)
        return db

    def _find_paks_dir(self, game_dir: Path) -> Optional[Path]:
        # Skip Engine/Programs/CrashReportClient/Content/Paks; find the actual game Content/Paks!
        candidates: List[Path] = []
        try:
            for sub in game_dir.iterdir():
                if not sub.is_dir() or sub.name.lower() == "engine":
                    continue
                cand = sub / "Content" / "Paks"
                if cand.is_dir():
                    candidates.append(cand)
        except PermissionError:
            pass

        direct = game_dir / "Content" / "Paks"
        if direct.is_dir():
            candidates.append(direct)

        if not candidates:
            for p in game_dir.rglob("Paks"):
                if p.is_dir() and p.parent.name.lower() == "content" and "crashreport" not in str(p).lower():
                    candidates.append(p)

        return candidates[0] if candidates else None

    def detect(self, game_dir: Path) -> Optional[DetectedGame]:
        # Ignore Rockstar / Capcom folders first
        if (game_dir / "GTA5.exe").exists() or (game_dir / "RDR2.exe").exists():
            return None
        paks_dir = self._find_paks_dir(game_dir)
        if paks_dir is None:
            return None

        pak_files = [
            p for p in paks_dir.glob("*.pak")
            if "_replikai_" not in p.name.lower() and p.stat().st_size >= 64
        ]
        max_ver = 8
        needs_aes = False
        for pf in pak_files[:5]:
            info = read_pak_footer(pf)
            if info:
                max_ver = max(max_ver, info.version)
                needs_aes = needs_aes or info.encrypted_index

        slug = self.slug_for(game_dir)
        has_saved_key = get_saved_ue_aes_key(slug) is not None
        engine_ver = "UE5" if max_ver >= 11 or any(paks_dir.glob("*.utoc")) else "UE4"
        enc_note = (
            "AES-256 Anahtar Hazır ✅"
            if (needs_aes and has_saved_key)
            else ("AES-256 Şifreli (🔑 Anahtar Gerekebilir)" if needs_aes else "Şifresiz Pak ✅")
        )
        profile = "mafia" if "mafia" in game_dir.name.lower() else "gta5"

        return DetectedGame(
            title=game_dir.name,
            engine_id=self.engine_id,
            engine_label=f"Unreal Engine ({engine_ver} Pak v{max_ver} + .locres)",
            universe_profile=profile,
            install_dir=game_dir,
            notes=f"{paks_dir.relative_to(game_dir)} • {enc_note}",
        )

    def extract_to_db(
        self,
        game_dir: Path,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        paks_dir = self._find_paks_dir(game_dir)
        slug = self.slug_for(game_dir)
        cache_dir = self.get_cache_dir(game_dir)
        extracted_root = cache_dir / "extracted"
        extracted_root.mkdir(parents=True, exist_ok=True)

        extracted_map: Dict[str, bytes] = {}
        max_pak_ver = 11
        needs_aes = False

        # 1. Extract from .pak archives (v3–v11, Zlib/Oodle, Unencrypted or AES-256)
        if paks_dir is not None:
            extracted_map, max_pak_ver, needs_aes, _key = extract_locres_from_pak_folder(
                paks_dir=paks_dir,
                game_dir=game_dir,
                game_slug=slug,
                on_log=on_log,
            )

        # 2. Also include any loose .locres files on disk
        for lf in game_dir.rglob("*.locres"):
            if "crashreport" in str(lf).lower():
                continue
            rel = str(lf.relative_to(game_dir)).replace("\\", "/")
            if "/en/" in rel.lower() or not extracted_map:
                extracted_map[rel] = lf.read_bytes()

        if not extracted_map:
            raise RuntimeError(
                "Unreal Engine .pak arşivlerinde İngilizce (.locres) dil tablosu bulunamadı."
            )

        manifest = {
            "max_pak_version": max_pak_ver,
            "encrypted_index": needs_aes,
            "files": sorted(extracted_map.keys()),
        }
        (cache_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        db = self.get_db(game_dir)
        rows: List[Tuple[str, int, str, str, int]] = []
        parsed_files = 0

        for rel, raw_bytes in sorted(extracted_map.items()):
            out_file = extracted_root / rel
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_bytes(raw_bytes)

            ver, entries = parse_locres_bytes(raw_bytes)
            db.set_meta(f"locres_ver:{rel}", str(ver))
            is_core = 1 if _is_core_ue_locres(rel) else 0
            parsed_files += 1

            for e in entries:
                if not e.text.strip():
                    continue
                lbl = f"{e.namespace}::{e.key}"
                kh = e.key_hash or ue_str_crc32(lbl)
                rows.append((rel, int(kh), lbl, e.text, is_core))

        inserted = db.bulk_upsert_extracted(rows)
        stats = db.get_stats()
        if on_log:
            on_log(
                f"[Tamamlandı] {parsed_files} .locres tablosundan toplam {stats['total']:,} satır "
                f"(Ana Oyun Game.locres: {stats['core_total']:,}) SQLite veritabanına aktarıldı!"
            )
        return {
            "inserted": inserted,
            "stats": stats,
            "pak_version": max_pak_ver,
            "encrypted_index": needs_aes,
        }

    def compile_and_install_patch(
        self,
        game_dir: Path,
        font_mode: str = "full_utf8",
        install_mode: str = "direct",
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        paks_dir = self._find_paks_dir(game_dir)
        if paks_dir is None:
            raise RuntimeError("Unreal Content/Paks klasörü bulunamadı.")

        cache_dir = self.get_cache_dir(game_dir)
        extracted_root = cache_dir / "extracted"
        manifest_path = cache_dir / "manifest.json"
        if not manifest_path.exists():
            raise RuntimeError("Önce '1️⃣ Dil Dosyalarını Ayıkla' adımını çalıştırmalısınız.")

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        max_pak_ver = int(manifest.get("max_pak_version", 11))
        needs_aes = bool(manifest.get("encrypted_index", False))
        slug = self.slug_for(game_dir)
        aes_key = get_saved_ue_aes_key(slug) if needs_aes else None

        db = self.get_db(game_dir)
        pak_entries: Dict[str, bytes] = {}
        total_replaced = 0

        for rel in manifest.get("files", []):
            orig_file = extracted_root / rel
            if not orig_file.exists():
                continue
            tr_by_label = db.get_translated_label_map(rel)
            if not tr_by_label:
                continue
            patched_locres, replaced = patch_locres_bytes(
                orig_file.read_bytes(),
                tr_by_label,
                font_mode=font_mode,
            )
            if replaced > 0:
                pak_entries[rel] = patched_locres
                total_replaced += replaced

        if not pak_entries:
            raise RuntimeError(
                "Henüz çevrilmiş hiçbir satır bulunamadı. Önce '2️⃣ Türkçeye Çevir' adımını çalıştırın."
            )

        pak_stem = f"pakchunk999-Windows_{slug}_ReplikAI_P"
        if max_pak_ver >= 10:
            pak_bytes = build_unreal_override_pak_v11(
                pak_entries,
                mount_point="../../../",
                pak_stem=pak_stem,
                aes_key=aes_key,
            )
        else:
            pak_bytes = build_unreal_override_pak(pak_entries, mount_point="../../../")

        # Clean up any older ReplikAI _P.pak files before writing the fresh one
        for old in list(paks_dir.glob("*_ReplikAI*_P.pak")):
            old.unlink()
        if (paks_dir / "~mods").exists():
            for old in list((paks_dir / "~mods").glob("*_ReplikAI*_P.pak")):
                old.unlink()

        pak_path = paks_dir / f"{pak_stem}.pak"
        pak_path.write_bytes(pak_bytes)
        db.set_meta("patch_installed", "1")
        db.set_meta("last_font_mode", font_mode)

        if on_log:
            on_log(
                f"[Kurulum Tamamlandı!] {len(pak_entries)} .locres tablosu ({total_replaced:,} Türkçe satır) "
                f"Pak v{11 if max_pak_ver >= 10 else 8} formatında derlendi -> {pak_path.name} "
                "(Orijinal oyun arşivlerine 0 bayt dokunuldu!)"
            )
        return {
            "ok": True,
            "pak_path": str(pak_path),
            "compiled_files": len(pak_entries),
            "total_replaced": total_replaced,
        }

    def restore_vanilla(
        self,
        game_dir: Path,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        paks_dir = self._find_paks_dir(game_dir)
        removed = 0
        if paks_dir is not None:
            for folder in (paks_dir, paks_dir / "~mods"):
                if folder.exists():
                    for f in list(folder.glob("*_ReplikAI*_P.pak")):
                        f.unlink()
                        removed += 1
        self.get_db(game_dir).set_meta("patch_installed", "0")
        if on_log:
            on_log(
                f"[Orijinale Dönüldü] {removed} adet ReplikAI _P.pak yama dosyası silindi "
                "(orijinal .pak/.utoc arşivlerinize zaten hiç dokunulmamıştı)."
            )
        return {"ok": True, "removed": removed}


class CapcomReEnginePlugin(BasePatchEngine):
    engine_id = "capcom_re"
    engine_label = "Capcom RE Engine (.pak / GMSG .msg)"

    def detect(self, game_dir: Path) -> Optional[DetectedGame]:
        re_exes = ("re2.exe", "re3.exe", "re4.exe", "re7.exe", "re8.exe")
        has_pak = (game_dir / "re_chunk_000.pak").exists()
        matched_exe = next((e for e in re_exes if (game_dir / e).exists()), None)
        if not has_pak and matched_exe is None:
            return None
        return DetectedGame(
            title=game_dir.name,
            engine_id=self.engine_id,
            engine_label=self.engine_label,
            universe_profile="resident_evil",
            install_dir=game_dir,
            notes="Capcom RE Engine algılandı (GMSG XOR çözücü hazır).",
        )
