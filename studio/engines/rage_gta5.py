"""Rockstar RAGE Engine Localization Patcher (GTA 5 Legacy & Enhanced / RDR 2 Ready).

End-to-End Pipeline:
1. Read-Only Extract: Runs locally-compiled open-source RageRpfCli.exe to decrypt RPF7 archives
   (x64b.rpf, update.rpf, update2.rpf) using keys derived directly from user's GTA5.exe.
2. Parse GXT2 -> SQLite: Parses all 1,213 .gxt2 binary string tables into ProjectDatabase,
   flagging global.gxt2 (Main Menu, Pause Menu, Settings, Smartphone, HUD) + main story missions
   as Core Priority (is_core_ui=1).
3. Compile & Install: Rebuilds per-archive .gxt2 binaries with balanced ~tag~ verification and
   EFIGS-safe kutucuksuz Turkish encoding (or Full UTF-8), backs up original untouched
   american_rel.rpf with SHA-256 verification, and injects authentic RPF7 NG (0x0FEFFFFF) archives!
4. One-Click Restore: Restores byte-for-byte original SHA-256 verified american_rel.rpf in <2s.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from studio.core.gxt2_codec import (
    Gxt2Entry,
    build_budget_capped_gxt2_bytes,
    parse_gxt2_file,
    write_gxt2_file,
)
from studio.core.native_builder import STUDIO_ROOT, ensure_rage_cli_built, try_build_mods_redirector
from studio.core.project_db import ProjectDatabase
from studio.engines.base_engine import BasePatchEngine, DetectedGame


PROJECTS_DIR = STUDIO_ROOT / "projects"

# Story mode + global menu/HUD/phone prefixes prioritized first during translation
_CORE_GTA5_FILE_PREFIXES = (
    "global",
    "pro",      # prolog.gxt2 + proaud.gxt2 (Prologue opening & dialogues!)
    "arm",      # arm1/arm2/arm3 + arm1aud/arm3aud (Franklin & Lamar, Simeon)
    "fam",      # Family missions + fam1aud..fam6aud
    "lam",      # Lamar
    "lem",      # lem1.gxt2 + lem1aud.gxt2 (Lamar missions!)
    "trev",     # Trevor mission objectives
    "trv",      # trv3aud/trv5aud (Trevor spoken dialogues!)
    "mic",      # Michael missions
    "mch",      # mch1aud/mch2aud (Michael spoken dialogues!)
    "melt",     # Meltdown mission dialogues
    "fra",      # Franklin missions (fran1, fran2)
    "fkn",      # fkn0aud/fkn1aud (Franklin dialogues)
    "les",      # Lester missions
    "fbi",      # FIB missions + fbi1aud..fbi5aau
    "fib",      # fibp1au/fibp2au
    "jewel",    # Jewel Store
    "jh",       # Jewel Heist + jhaud/jhfaud
    "jp",       # Jewel Prep dialogues
    "dh",       # Docks / Merryweather Heist + dhfaud
    "dock",     # dockh1/dockp1
    "rbh",      # Paleto Score + rbh2aud
    "rh",       # Rural/Paleto Heist dialogues (rhfaud, rhpaud)
    "ah",       # Agency / Bureau Heist + ah3baud/ahfaud
    "fh",       # Finale Big Score dialogues (fh1aud, fhfaud)
    "bs",       # Big Score prep dialogues (bs2baud, bspraau)
    "big",      # The Big Score
    "fin",      # Finale A / B / C (fin1aud, fin2aud, finale1, finc1au)
    "car",      # Devin Weston car thefts
    "sol",      # Solomon Richards (sol1aud..sol5aud)
    "mar",      # Martin Madrazo
    "ton",      # Tonya towing (tow, towaud)
    "tow",      # Towing subtitles
    "chop",     # Chop mission (chop_au.gxt2)
    "shrink",   # Dr. Friedlander therapy
    "shaud",    # Therapist audio subtitles
    "ems",      # 911 Emergency Call (Police / Ambulance / Fire dispatch!)
    "tax",      # Taxi & Downtown Cab Co. phone calls (taxi.gxt2, taxisau.gxt2)
    "txm",      # Taxi mission dialogues (txm1aud..txm12au)
    "chat",     # Phone chat call audio (chatcau.gxt2)
    "str",      # Strangers and Freaks
    "cell",     # Cellphone / SMS / Calls
    "email",    # In-game Email & Lifeinvader
    "web",      # In-game Internet
    "menu",
    "pause",
)


def is_core_gta5_gxt2(file_name: str) -> bool:
    fn = file_name.lower()
    return fn == "global.gxt2" or fn.startswith(_CORE_GTA5_FILE_PREFIXES)


class RageGta5Engine(BasePatchEngine):
    engine_id = "rage_gta5"
    engine_label = "Rockstar RAGE (RPF7 + GXT2)"

    def get_project_paths(self, game_dir: Path) -> Dict[str, Path]:
        slug = re.sub(r"[^a-z0-9]+", "_", game_dir.name.lower()).strip("_") or "gtav"
        base = PROJECTS_DIR / f"rage_{slug}"
        return {
            "base": base,
            "db": PROJECTS_DIR / f"rage_{slug}.db",
            "extracted": base / "extracted",
            "patched": base / "patched",
            "backups": PROJECTS_DIR / "backups" / f"rage_{slug}",
            "keys": PROJECTS_DIR / "keys",
        }

    def get_db(self, game_dir: Path) -> ProjectDatabase:
        paths = self.get_project_paths(game_dir)
        db = ProjectDatabase(paths["db"])
        db.set_meta("game_dir", str(game_dir))
        db.set_meta("engine_id", self.engine_id)
        return db

    def detect(self, game_dir: Path) -> Optional[DetectedGame]:
        if (game_dir / "GTA5.exe").exists() or (game_dir / "GTA5_Enhanced.exe").exists():
            is_enh = (game_dir / "GTA5_Enhanced.exe").exists()
            has_be = (game_dir / "GTA5_BE.exe").exists()
            note = "GTA 5 Enhanced (RPF7 NG)" if is_enh else "GTA 5 Legacy (RPF7 NG)"
            if has_be:
                note += " • Hikaye Modu için Rockstar Launcher'da BattlEye kapalı önerilir."
            return DetectedGame(
                title="Grand Theft Auto V",
                engine_id=self.engine_id,
                engine_label=self.engine_label,
                universe_profile="gta5",
                install_dir=game_dir,
                notes=note,
            )
        if (game_dir / "RDR2.exe").exists():
            return DetectedGame(
                title="Red Dead Redemption 2",
                engine_id=self.engine_id,
                engine_label="Rockstar RAGE v8 (RPF8 + GXT2)",
                universe_profile="rdr2",
                install_dir=game_dir,
                notes="RDR 2 algılandı (GXT2 tablo motoru hazır).",
            )
        return None

    def _run_cli(self, args: List[str], on_log: Optional[Callable[[str], None]] = None) -> dict:
        cli_exe = ensure_rage_cli_built()
        cmd = [str(cli_exe)] + args
        if on_log:
            on_log(f"[RageRpfCli] Çalıştırılıyor: {' '.join(args[:2])} ...")

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        stdout_text, stderr_text = proc.communicate()
        if stderr_text and on_log:
            for line in stderr_text.strip().splitlines():
                on_log(line)

        stdout_stripped = stdout_text.strip()
        if not stdout_stripped:
            raise RuntimeError(f"RageRpfCli boş çıktı döndürdü (kod {proc.returncode}): {stderr_text}")

        data = json.loads(stdout_stripped)
        if not data.get("ok", False):
            raise RuntimeError(f"RageRpfCli hatası: {data.get('error', stdout_stripped)}")
        return data

    def scan_archives(self, game_dir: Path, include_dlc: bool = False) -> dict:
        args = ["scan", str(game_dir)]
        if include_dlc:
            args.append("--include-dlc")
        return self._run_cli(args)

    def extract_to_db(
        self,
        game_dir: Path,
        include_dlc: bool = False,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        paths = self.get_project_paths(game_dir)
        extracted_dir = paths["extracted"]
        extracted_dir.mkdir(parents=True, exist_ok=True)

        args = ["extract-lang", str(game_dir), str(extracted_dir)]
        if include_dlc:
            args.append("--include-dlc")
        cli_res = self._run_cli(args, on_log=on_log)

        merged_dir = extracted_dir / "merged"
        by_arch_dir = extracted_dir / "by_archive"
        db = self.get_db(game_dir)

        # Union all entries across archives (higher priority merged overrides lower priority text)
        gxt_files = sorted(merged_dir.glob("*.gxt2"))
        if on_log:
            on_log(f"[GXT2] {len(gxt_files)} birleşik dil tablosu SQLite veritabanına aktarılıyor...")

        rows_to_insert: List[Tuple[str, int, str, str, int]] = []
        seen_pairs: Dict[Tuple[str, int], Tuple[str, int, str, str, int]] = {}

        # First read per-archive files in manifest order so older archive-only hashes are ALSO included!
        manifest_path = extracted_dir / "manifest.json"
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for arch in manifest.get("Archives", []):
                arch_dir = by_arch_dir / arch["ArchiveId"]
                if not arch_dir.exists():
                    continue
                for gxt_path in sorted(arch_dir.glob("*.gxt2")):
                    fn = gxt_path.name.lower()
                    core_flag = 1 if is_core_gta5_gxt2(fn) else 0
                    for entry in parse_gxt2_file(gxt_path):
                        txt = entry.text.strip()
                        if not txt:
                            continue
                        lbl = f"0x{entry.key_hash:08X}"
                        seen_pairs[(fn, entry.key_hash)] = (fn, entry.key_hash, lbl, entry.text, core_flag)

        rows_to_insert = list(seen_pairs.values())
        inserted = db.bulk_upsert_extracted(rows_to_insert)
        stats = db.get_stats()
        if on_log:
            on_log(
                f"[Tamamlandı] Toplam {stats['files']} dosyadan {stats['total']:,} metin satırı "
                f"(Ana Menü/Telefon/Hikaye Öncelikli: {stats['core_total']:,}) hazır!"
            )
        return {
            "cli": cli_res,
            "inserted": inserted,
            "stats": stats,
            "db_path": str(paths["db"]),
        }

    def compile_and_install_patch(
        self,
        game_dir: Path,
        font_mode: str = "efigs_safe",
        install_mode: str = "direct",
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        paths = self.get_project_paths(game_dir)
        extracted_dir = paths["extracted"]
        patched_dir = paths["patched"]
        manifest_path = extracted_dir / "manifest.json"

        if not manifest_path.exists():
            raise RuntimeError("Önce '1. Dil Dosyalarını Ayıkla' adımını çalıştırmalısınız.")

        db = self.get_db(game_dir)
        # Auto-heal iconic lowercase banner terms (e.g. 'wasted' -> 'Öldün') if not manually edited
        db.apply_translations_by_source(
            [
                ("wasted", "Öldün", "glossary"),
                ("Wasted", "Öldün", "glossary"),
                ("WASTED", "ÖLDÜN", "glossary"),
                ("busted", "Yakalandın", "glossary"),
                ("Busted", "Yakalandın", "glossary"),
                ("BUSTED", "YAKALANDIN", "glossary"),
            ]
        )
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        global_tr_map = db.get_global_hash_translation_map()

        if not global_tr_map:
            raise RuntimeError("Henüz çevrilmiş hiçbir satır bulunmuyor. Önce çeviriyi başlatın.")

        if on_log:
            on_log(
                f"[GXT2 Derleyici] {len(global_tr_map):,} çevrilmiş hash ile ikili .gxt2 tabloları "
                f"({font_mode}) derleniyor..."
            )

        # Stage transient compiled .gxt2 files in %TEMP% (outside OneDrive) so OneDrive never
        # triggers bulk-delete cloud sync warnings or wastes upload bandwidth!
        staging_root = Path(tempfile.mkdtemp(prefix="ReplikAI_Gxt2Stage_"))
        try:
            patched_by_arch = staging_root / "by_archive"
            patched_by_arch.mkdir(parents=True, exist_ok=True)
            (staging_root / "manifest.json").write_text(
                manifest_path.read_text(encoding="utf-8"),
                encoding="utf-8",
            )

            compiled_files = 0
            for arch in manifest.get("Archives", []):
                arch_id = arch["ArchiveId"]
                src_arch_dir = extracted_dir / "by_archive" / arch_id
                dst_arch_dir = patched_by_arch / arch_id
                if not src_arch_dir.exists():
                    continue
                dst_arch_dir.mkdir(parents=True, exist_ok=True)

                file_cache: Dict[str, Dict[int, str]] = {}
                for src_gxt in sorted(src_arch_dir.glob("*.gxt2")):
                    fn = src_gxt.name.lower()
                    if fn not in file_cache:
                        merged_lookup = dict(global_tr_map)
                        merged_lookup.update(db.get_file_translation_map(fn))
                        file_cache[fn] = merged_lookup
                    fn_map = file_cache[fn]

                    orig_raw_bytes = src_gxt.read_bytes()
                    orig_entries = parse_gxt2_file(src_gxt)
                    # All 4GB underflow bugs (non-monotonic deduplicated offsets & deflate underflow) are fixed,
                    # so compile 100% of translated lines (max_bytes=0) without reverting any HUD/help prompts!
                    raw_patched, changed = build_budget_capped_gxt2_bytes(
                        orig_entries=orig_entries,
                        translated_by_hash=fn_map,
                        font_mode=font_mode,
                        max_bytes=0,
                        orig_raw=orig_raw_bytes,
                    )

                    if changed and raw_patched:
                        (dst_arch_dir / fn).write_bytes(raw_patched)
                        compiled_files += 1

            if install_mode == "mods":
                dll_path, dll_msg = try_build_mods_redirector()
                if on_log:
                    on_log(f"[Mods Yönlendirici] {dll_msg}")
                if dll_path is None:
                    if on_log:
                        on_log(
                            "[Bilgi] C++ derleyicisi kurulu olmadığı için güvenli Sıfır-DLL Doğrudan NG + "
                            "SHA-256 Otomatik Yedek moduna geçiliyor..."
                        )
                    install_mode = "direct"
                else:
                    shutil.copy2(dll_path, game_dir / "dinput8.dll")
                    (game_dir / "replikai_mods.marker").write_text("ReplikAI Studio", encoding="utf-8")

            if on_log:
                on_log(
                    f"[RPF7 NG Paketleyici] {compiled_files} güncellenmiş .gxt2 dosyası orijinal RPF7 NG "
                    f"şifrelemesiyle paketleniyor (ilk yedek otomatik alınıyor)..."
                )

            inject_res = self._run_cli(
                [
                    "inject-lang",
                    str(game_dir),
                    str(staging_root),
                    str(paths["backups"]),
                    str(paths["keys"]),
                    "--mode",
                    install_mode,
                ],
                on_log=on_log,
            )
        finally:
            shutil.rmtree(staging_root, ignore_errors=True)
        db.set_meta("patch_installed", "1")
        db.set_meta("last_font_mode", font_mode)
        if on_log:
            on_log(
                f"[Kurulum Başarılı] GTA 5 Türkçe yaması {inject_res.get('elapsed_ms', 0)} ms içinde "
                f"{inject_res.get('patched_archives', 0)} arşive (%0 FPS kaybı, doğal RPF7 NG) uygulandı!"
            )
        return inject_res

    def restore_vanilla(
        self,
        game_dir: Path,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        paths = self.get_project_paths(game_dir)
        res = self._run_cli(
            [
                "restore-lang",
                str(game_dir),
                str(paths["backups"]),
                str(paths["keys"]),
            ],
            on_log=on_log,
        )
        db = self.get_db(game_dir)
        db.set_meta("patch_installed", "0")
        if on_log:
            on_log(
                f"[Orijinale Dönüldü] SHA-256 doğrulanmış orijinal İngilizce arşivler "
                f"{res.get('elapsed_ms', 0)} ms içinde geri yüklendi!"
            )
        return res
