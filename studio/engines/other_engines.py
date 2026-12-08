"""Unreal Engine 4/5 (.locres -> _P.pak) & Capcom RE Engine (.msg) Modular Patch Engines.

Enables the same ReplikAI Türkçe Yama Stüdyosu workflow (Extract -> Edit/Translate -> 1-Click Patch)
for Unreal Engine 4/5 story games (Mafia: The Old Country, UE4/UE5 AAA & indie titles) and
detects Capcom RE Engine titles (Resident Evil 2/3/4 Remake, RE7, Village).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from studio.core.locres_codec import (
    LocresEntry,
    build_locres_v2_bytes,
    build_unreal_override_pak,
    parse_locres_bytes,
    ue_str_crc32,
)
from studio.core.native_builder import STUDIO_ROOT
from studio.core.project_db import ProjectDatabase
from studio.engines.base_engine import BasePatchEngine, DetectedGame


PROJECTS_DIR = STUDIO_ROOT / "projects"


class UnrealLocresEngine(BasePatchEngine):
    engine_id = "unreal_locres"
    engine_label = "Unreal Engine 4/5 (.locres + ~mods/_P.pak)"

    def _slug(self, game_dir: Path) -> str:
        return re.sub(r"[^a-z0-9]+", "_", game_dir.name.lower()).strip("_") or "ue_game"

    def get_db(self, game_dir: Path) -> ProjectDatabase:
        db = ProjectDatabase(PROJECTS_DIR / f"ue_{self._slug(game_dir)}.db")
        db.set_meta("game_dir", str(game_dir))
        db.set_meta("engine_id", self.engine_id)
        return db

    def _find_paks_dir(self, game_dir: Path) -> Optional[Path]:
        for p in game_dir.rglob("Paks"):
            if p.is_dir() and p.parent.name.lower() == "content":
                return p
        return None

    def detect(self, game_dir: Path) -> Optional[DetectedGame]:
        paks_dir = self._find_paks_dir(game_dir)
        if paks_dir is None:
            return None
        profile = "mafia" if "mafia" in game_dir.name.lower() else "gta5"
        return DetectedGame(
            title=game_dir.name,
            engine_id=self.engine_id,
            engine_label=self.engine_label,
            universe_profile=profile,
            install_dir=game_dir,
            notes=f"Unreal Paks klasörü bulundu: {paks_dir.relative_to(game_dir)}",
        )

    def extract_to_db(
        self,
        game_dir: Path,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        locres_files = list(game_dir.rglob("*.locres"))
        if not locres_files:
            raise RuntimeError(
                "Bu Unreal Engine oyununda açık .locres dosyası bulunamadı. "
                "Eğer .locres dosyası şifreli .pak içindeyse proje klasörüne çıkartıp içe aktarabilirsiniz."
            )
        db = self.get_db(game_dir)
        rows: List[Tuple[str, int, str, str, int]] = []
        for lf in locres_files:
            rel = str(lf.relative_to(game_dir)).replace("\\", "/")
            ver, entries = parse_locres_bytes(lf.read_bytes())
            db.set_meta(f"locres_ver:{rel}", str(ver))
            for e in entries:
                if not e.text.strip():
                    continue
                lbl = f"{e.namespace}::{e.key}"
                kh = e.key_hash or ue_str_crc32(lbl)
                rows.append((rel, kh, lbl, e.text, 1))
        inserted = db.bulk_upsert_extracted(rows)
        stats = db.get_stats()
        if on_log:
            on_log(f"[Unreal .locres] {len(locres_files)} dosyadan {stats['total']:,} satır aktarıldı.")
        return {"inserted": inserted, "stats": stats}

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
        db = self.get_db(game_dir)
        pak_entries: Dict[str, bytes] = {}
        for rel in db.list_distinct_files():
            orig_path = game_dir / rel
            if not orig_path.exists():
                continue
            ver, orig_entries = parse_locres_bytes(orig_path.read_bytes())
            tr_rows = {
                r.key_label: (r.translated_text or r.source_text)
                for r in db.query_rows(file_filter=rel, limit=500000)
            }
            rebuilt: List[LocresEntry] = []
            for e in orig_entries:
                lbl = f"{e.namespace}::{e.key}"
                rebuilt.append(
                    LocresEntry(
                        namespace=e.namespace,
                        key=e.key,
                        key_hash=e.key_hash,
                        source_string_hash=e.source_string_hash,
                        text=tr_rows.get(lbl, e.text),
                    )
                )
            pak_entries[rel] = build_locres_v2_bytes(rebuilt, version=ver)

        mods_dir = paks_dir / "~mods"
        mods_dir.mkdir(parents=True, exist_ok=True)
        pak_path = mods_dir / f"{self._slug(game_dir)}_ReplikAI_Turkish_P.pak"
        pak_path.write_bytes(build_unreal_override_pak(pak_entries))
        db.set_meta("patch_installed", "1")
        if on_log:
            on_log(f"[Unreal _P.pak] Türkçe yama paketi oluşturuldu: {pak_path}")
        return {"ok": True, "pak_path": str(pak_path)}

    def restore_vanilla(
        self,
        game_dir: Path,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        paks_dir = self._find_paks_dir(game_dir)
        removed = 0
        if paks_dir and (paks_dir / "~mods").exists():
            for f in (paks_dir / "~mods").glob("*_ReplikAI_Turkish_P.pak"):
                f.unlink()
                removed += 1
        self.get_db(game_dir).set_meta("patch_installed", "0")
        if on_log:
            on_log(f"[Orijinale Dönüldü] {removed} adet _P.pak yama dosyası kaldırıldı.")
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
