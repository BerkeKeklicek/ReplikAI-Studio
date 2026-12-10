"""Rockstar RAGE v8 Localization Patcher for Red Dead Redemption 2 (RPF8 + TFIT2 + Oodle + YLDB).

100% Open-Source & Zero-Untrusted-Download Architecture:
1. Local Key Extraction: Extracts TFIT2 keys locally from the user's own RDR2.exe process
   using locally-compiled open-source C# RageRpf8Cli.exe (zero keys stored in repo).
2. Read-Only RPF8 Extract: Decrypts data_0.rpf & update_3.rpf English language archives
   (american_rel) using TFIT2 + RDR 2's own oo2core_5_win64.dll into %LOCALAPPDATA% cache
   (outside OneDrive so zero OneDrive sync/delete popups).
3. Pure-Python RSC8 v5 YLDB Codec: Parses all .yldb string tables (including db982272.yldb /
   global.yldb with 52,242+ UI/HUD/Menu/Camp/Journal entries) into SQLite ProjectDatabase.
4. Zero-RPF-Modification Patching: Compiles translated .yldb files into
   <RDR2>\\replikai_turkce\\yldb\\<hash>.yldb and installs our locally-compiled open-source C++
   version.dll VFS redirector — leaving all RSA-2048 signed .rpf archives 100% untouched!
5. Instant One-Click Restore: Deletes replikai_turkce\\ and version.dll in < 0.5 seconds.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from studio.core.native_builder import (
    STUDIO_ROOT,
    ensure_rage8_cli_built,
    ensure_rdr2_vfs_dll_built,
)
from studio.core.project_db import ProjectDatabase
from studio.core.yldb_codec import build_patched_yldb_bytes, parse_yldb_file
from studio.engines.base_engine import BasePatchEngine, DetectedGame


PROJECTS_DIR = STUDIO_ROOT / "projects"

# joaat("global") = 0xDB982272 -> RDR 2 Main Menu, Pause Menu, Map, HUD, Camp, Journal, Weapon Wheel
RDR2_GLOBAL_YLDB = "db982272.yldb"


def _local_cache_root() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "ReplikAI-Studio" / "cache"
    return Path(tempfile.gettempdir()) / "ReplikAI-Studio" / "cache"


def is_core_rdr2_yldb(file_name: str) -> bool:
    return file_name.lower() == RDR2_GLOBAL_YLDB


class RageRdr2Engine(BasePatchEngine):
    engine_id = "rage_rdr2"
    engine_label = "Rockstar RAGE v8 (RPF8 + YLDB)"

    def get_project_paths(self, game_dir: Path) -> Dict[str, Path]:
        slug = re.sub(r"[^a-z0-9]+", "_", game_dir.name.lower()).strip("_") or "rdr2"
        cache_base = _local_cache_root() / f"rage8_{slug}"
        return {
            "base": PROJECTS_DIR / f"rage8_{slug}",
            "db": PROJECTS_DIR / f"rage8_{slug}.db",
            "extracted": cache_base / "extracted",
            "backups": PROJECTS_DIR / "backups" / f"rage8_{slug}",
            "secrets": PROJECTS_DIR / "keys" / "rdr2_secrets.bin",
        }

    def get_db(self, game_dir: Path) -> ProjectDatabase:
        paths = self.get_project_paths(game_dir)
        db = ProjectDatabase(paths["db"])
        db.set_meta("game_dir", str(game_dir))
        db.set_meta("engine_id", self.engine_id)
        return db

    def detect(self, game_dir: Path) -> Optional[DetectedGame]:
        if (game_dir / "RDR2.exe").exists():
            has_oodle = (game_dir / "oo2core_5_win64.dll").exists()
            secrets_ready = (PROJECTS_DIR / "keys" / "rdr2_secrets.bin").exists()
            note = "RPF8 + TFIT2 + Oodle + Yerel C++ VFS"
            if secrets_ready:
                note += " • TFIT2 anahtarları hazır!"
            elif has_oodle:
                note += " • İlk ayıklamada RDR 2 açıkken anahtar çıkarılır."
            return DetectedGame(
                title="Red Dead Redemption 2",
                engine_id=self.engine_id,
                engine_label=self.engine_label,
                universe_profile="rdr2",
                install_dir=game_dir,
                notes=note,
            )
        return None

    def _run_cli(self, args: List[str], on_log: Optional[Callable[[str], None]] = None) -> dict:
        cli_exe = ensure_rage8_cli_built()
        cmd = [str(cli_exe)] + args
        if on_log:
            on_log(f"[RageRpf8Cli] Çalıştırılıyor: {args[0]} ...")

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
            raise RuntimeError(f"RageRpf8Cli boş çıktı döndürdü (kod {proc.returncode}): {stderr_text}")

        data = json.loads(stdout_stripped)
        if not data.get("ok", False):
            raise RuntimeError(f"RageRpf8Cli hatası: {data.get('error', stdout_stripped)}")
        return data

    def ensure_secrets(
        self,
        game_dir: Path,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> Path:
        paths = self.get_project_paths(game_dir)
        secrets_path = paths["secrets"]
        if secrets_path.exists() and secrets_path.stat().st_size > 100_000:
            return secrets_path

        secrets_path.parent.mkdir(parents=True, exist_ok=True)
        if on_log:
            on_log("[TFIT2] RDR 2 şifre anahtarları yerel RDR2.exe üzerinden çıkarılıyor...")

        # Try live process first (fast & works on Arxan-packed Steam/Epic/Rockstar RDR2.exe)
        try:
            self._run_cli(
                ["extract-keys", str(game_dir), str(secrets_path), "--live-process"],
                on_log=on_log,
            )
            return secrets_path
        except Exception:
            pass

        # Fallback to disk scan (unpacked builds)
        try:
            self._run_cli(["extract-keys", str(game_dir), str(secrets_path)], on_log=on_log)
            return secrets_path
        except Exception as exc:
            raise RuntimeError(
                "RDR 2 TFIT2 şifre anahtarları henüz çıkarılmamış. "
                "Lütfen RDR 2'yi ana menüye kadar bir kez açın ve oyun açıkken "
                "'1. Dil Dosyalarını Ayıkla' butonuna basın (anahtarlar 15 saniyede "
                "yerel diske kaydedilir ve bir daha gerekmez).\n"
                f"Detay: {exc}"
            ) from exc

    def scan_archives(self, game_dir: Path, include_dlc: bool = False) -> dict:
        secrets_path = self.ensure_secrets(game_dir)
        return self._run_cli(["scan", str(game_dir), str(secrets_path)])

    def extract_to_db(
        self,
        game_dir: Path,
        include_dlc: bool = False,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        paths = self.get_project_paths(game_dir)
        secrets_path = self.ensure_secrets(game_dir, on_log=on_log)

        extracted_dir = paths["extracted"]
        extracted_dir.mkdir(parents=True, exist_ok=True)

        cli_res = self._run_cli(
            ["extract-lang", str(game_dir), str(secrets_path), str(extracted_dir)],
            on_log=on_log,
        )

        merged_dir = extracted_dir / "merged"
        yldb_files = sorted(merged_dir.glob("*.yldb"))
        if not yldb_files:
            raise RuntimeError("RDR 2 arşivlerinden hiçbir .yldb dil dosyası ayıklanamadı.")

        if on_log:
            on_log(
                f"[YLDB] {len(yldb_files):,} İngilizce dil tablosu (RSC8 v5) "
                "SQLite veritabanına aktarılıyor..."
            )

        db = self.get_db(game_dir)
        rows_to_insert: List[Tuple[str, int, str, str, int]] = []
        parse_errors = 0

        for idx, yldb_path in enumerate(yldb_files, 1):
            fn = yldb_path.name.lower()
            core_flag = 1 if is_core_rdr2_yldb(fn) else 0
            try:
                parsed = parse_yldb_file(yldb_path)
            except Exception:
                parse_errors += 1
                continue

            for entry in parsed:
                txt = entry.text.strip()
                if not txt:
                    continue
                lbl = f"0x{entry.key_hash:08X}"
                rows_to_insert.append((fn, entry.key_hash, lbl, entry.text, core_flag))

            if on_log and idx % 500 == 0:
                on_log(f"[YLDB] {idx:,}/{len(yldb_files):,} tablo okundu ({len(rows_to_insert):,} satır)...")

        inserted = db.bulk_upsert_extracted(rows_to_insert)
        stats = db.get_stats()
        if on_log:
            on_log(
                f"[Tamamlandı] {stats['files']:,} .yldb dosyasından {stats['total']:,} metin satırı "
                f"(Ana Menü/HUD/Kamp/Harita global.yldb: {stats['core_total']:,}, atlanan: {parse_errors}) hazır!"
            )

        return {
            "cli": cli_res,
            "inserted": inserted,
            "stats": stats,
            "db_path": str(paths["db"]),
            "parse_errors": parse_errors,
        }

    def compile_and_install_patch(
        self,
        game_dir: Path,
        font_mode: str = "efigs_safe",
        install_mode: str = "direct",
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        paths = self.get_project_paths(game_dir)
        merged_dir = paths["extracted"] / "merged"
        if not merged_dir.exists() or not any(merged_dir.glob("*.yldb")):
            raise RuntimeError("Önce '1. Dil Dosyalarını Ayıkla' adımını çalıştırmalısınız.")

        db = self.get_db(game_dir)
        by_file = db.get_translated_map_by_file()
        if not by_file:
            raise RuntimeError(
                "Henüz çevrilmiş satır bulunamadı. Önce '2. Toplu Çevir' adımını çalıştırın."
            )

        if on_log:
            on_log("[C++ VFS] Yerel açık kaynak RDR 2 VFS yönlendirici (version.dll) hazırlanıyor...")
        vfs_dll = ensure_rdr2_vfs_dll_built()

        patch_root = game_dir / "replikai_turkce"
        yldb_out_dir = patch_root / "yldb"
        yldb_out_dir.mkdir(parents=True, exist_ok=True)

        if on_log:
            on_log(
                f"[Derleyici] {len(by_file):,} çevrilmiş .yldb tablosu RSC8 v5 formatında derleniyor "
                f"(Font modu: {font_mode})..."
            )

        compiled_files = 0
        total_replaced = 0

        for fn, trans_map in sorted(by_file.items()):
            orig_path = merged_dir / fn
            if not orig_path.exists():
                continue
            orig_entries = parse_yldb_file(orig_path)
            patched_bytes, any_changed = build_patched_yldb_bytes(
                orig_entries,
                trans_map,
                font_mode=font_mode,
            )
            if any_changed:
                (yldb_out_dir / fn).write_bytes(patched_bytes)
                compiled_files += 1
                total_replaced += sum(1 for e in orig_entries if e.key_hash in trans_map)

        if compiled_files == 0:
            raise RuntimeError("Derlenecek değiştirilmiş .yldb dosyası bulunamadı.")

        # Backup any pre-existing non-ReplikAI version.dll before installing ours
        marker_path = game_dir / "replikai_rdr2.marker"
        target_dll = game_dir / "version.dll"
        backup_dir = paths["backups"]
        backup_dir.mkdir(parents=True, exist_ok=True)
        orig_dll_backup = backup_dir / "version.dll.orig"

        if target_dll.exists() and not marker_path.exists() and not orig_dll_backup.exists():
            shutil.copy2(target_dll, orig_dll_backup)
            if on_log:
                on_log(f"[Yedek] Mevcut version.dll yedeklendi -> {orig_dll_backup}")

        shutil.copy2(vfs_dll, target_dll)
        marker_data = {
            "studio": "ReplikAI-Studio",
            "engine": self.engine_id,
            "installed_at": int(time.time()),
            "font_mode": font_mode,
            "compiled_yldb_files": compiled_files,
            "translated_entries": total_replaced,
        }
        marker_path.write_text(json.dumps(marker_data, indent=2), encoding="utf-8")
        db.set_meta("patch_installed", "1")
        db.set_meta("last_font_mode", font_mode)

        if on_log:
            on_log(
                f"[Kurulum Tamamlandı!] {compiled_files:,} .yldb tablosu ({total_replaced:,} Türkçe satır) "
                "ve yerel açık kaynak version.dll VFS yönlendiricisi kuruldu! "
                "(Orijinal .rpf arşivlerinize 0 bayt dokunuldu.)"
            )

        return {
            "ok": True,
            "compiled_files": compiled_files,
            "total_replaced": total_replaced,
            "yldb_out_dir": str(yldb_out_dir),
            "vfs_dll": str(target_dll),
            "rpf_modified": False,
        }

    def restore_vanilla(
        self,
        game_dir: Path,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        paths = self.get_project_paths(game_dir)
        marker_path = game_dir / "replikai_rdr2.marker"
        target_dll = game_dir / "version.dll"
        patch_root = game_dir / "replikai_turkce"
        orig_dll_backup = paths["backups"] / "version.dll.orig"

        removed_items: List[str] = []

        if patch_root.exists():
            shutil.rmtree(patch_root)
            removed_items.append(str(patch_root))

        if marker_path.exists():
            if target_dll.exists():
                target_dll.unlink()
                removed_items.append(str(target_dll))
            marker_path.unlink()
            removed_items.append(str(marker_path))

        if orig_dll_backup.exists():
            shutil.copy2(orig_dll_backup, target_dll)
            orig_dll_backup.unlink()
            if on_log:
                on_log("[Geri Yükleme] Önceki version.dll geri yüklendi.")

        db = self.get_db(game_dir)
        db.set_meta("patch_installed", "0")

        if on_log:
            on_log(
                "[Orijinale Dönüldü] RDR 2 klasöründen ReplikAI Türkçe yama dosyaları temizlendi "
                "(orijinal .rpf dosyaları zaten hiç değiştirilmemişti)."
            )

        return {
            "ok": True,
            "restored": removed_items,
        }
