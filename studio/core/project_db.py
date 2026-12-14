"""SQLite Localization Project Store & Translation Memory (CAT Studio Database).

Stores every extracted game string with its file name, key hash/ID, source text,
translated text, status ('untranslated', 'glossary', 'ai_translated', 'human_edited'),
and supports instant search, filtering, batch checkpointing, deduplicated hash translation,
and JSON export/import.
"""

from __future__ import annotations

import gzip
import json
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple


@dataclass
class LocalizationRow:
    row_id: int
    file_name: str
    key_hash: int
    key_label: str
    source_text: str
    translated_text: str
    status: str


class ProjectDatabase:
    """Thread-safe SQLite database for a game localization project."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_name TEXT NOT NULL,
                    key_hash INTEGER NOT NULL,
                    key_label TEXT NOT NULL DEFAULT '',
                    source_text TEXT NOT NULL,
                    translated_text TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'untranslated',
                    is_core_ui INTEGER NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL DEFAULT 0,
                    UNIQUE(file_name, key_hash, key_label)
                );

                CREATE INDEX IF NOT EXISTS idx_entries_status ON entries(status);
                CREATE INDEX IF NOT EXISTS idx_entries_file ON entries(file_name);
                CREATE INDEX IF NOT EXISTS idx_entries_core ON entries(is_core_ui);
                CREATE INDEX IF NOT EXISTS idx_entries_src ON entries(source_text);

                CREATE TABLE IF NOT EXISTS custom_glossary (
                    source_term TEXT PRIMARY KEY,
                    target_term TEXT NOT NULL
                );
                """
            )

    def set_meta(self, key: str, value: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def get_meta(self, key: str, default: str = "") -> str:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
            return row[0] if row else default

    def bulk_upsert_extracted(
        self,
        rows: Iterable[Tuple[str, int, str, str, int]],
    ) -> int:
        """Inserts extracted (file_name, key_hash, key_label, source_text, is_core_ui).

        Preserves existing human_edited / ai_translated translations if source_text hasn't changed!
        """
        now = time.time()
        batch = [
            (fn, int(kh), lbl, src, int(core), now)
            for fn, kh, lbl, src, core in rows
            if src and src.strip()
        ]
        if not batch:
            return 0
        with self._lock, self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO entries(file_name, key_hash, key_label, source_text, is_core_ui, updated_at)
                VALUES(?, ?, ?, ?, ?, ?)
                ON CONFLICT(file_name, key_hash, key_label) DO UPDATE SET
                    source_text=excluded.source_text,
                    is_core_ui=excluded.is_core_ui,
                    translated_text=CASE
                        WHEN entries.source_text = excluded.source_text THEN entries.translated_text
                        ELSE ''
                    END,
                    status=CASE
                        WHEN entries.source_text = excluded.source_text THEN entries.status
                        ELSE 'untranslated'
                    END
                """,
                batch,
            )
        return len(batch)

    def get_stats(self) -> Dict[str, int]:
        with self._lock, self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
            translated = conn.execute(
                "SELECT COUNT(*) FROM entries WHERE status != 'untranslated' AND translated_text != ''"
            ).fetchone()[0]
            human = conn.execute(
                "SELECT COUNT(*) FROM entries WHERE status = 'human_edited'"
            ).fetchone()[0]
            files = conn.execute("SELECT COUNT(DISTINCT file_name) FROM entries").fetchone()[0]
            core_total = conn.execute(
                "SELECT COUNT(*) FROM entries WHERE is_core_ui = 1"
            ).fetchone()[0]
            core_done = conn.execute(
                "SELECT COUNT(*) FROM entries WHERE is_core_ui = 1 AND status != 'untranslated' AND translated_text != ''"
            ).fetchone()[0]
        return {
            "total": total,
            "translated": translated,
            "untranslated": max(0, total - translated),
            "human_edited": human,
            "files": files,
            "core_total": core_total,
            "core_done": core_done,
        }

    def fetch_untranslated_unique_sources(self, core_only: bool = False) -> List[str]:
        """Returns unique untranslated source_text strings, prioritizing core UI & mission files first!"""
        where = "WHERE status = 'untranslated' OR translated_text = ''"
        if core_only:
            where = "WHERE is_core_ui = 1 AND (status = 'untranslated' OR translated_text = '')"
        sql = f"""
            SELECT source_text
            FROM entries
            {where}
            GROUP BY source_text
            ORDER BY MAX(is_core_ui) DESC, MIN(id) ASC
        """
        with self._lock, self._connect() as conn:
            return [r[0] for r in conn.execute(sql).fetchall()]

    def apply_translations_by_source(
        self,
        pairs: Iterable[Tuple[str, str, str]],
    ) -> int:
        """Applies (source_text, translated_text, status) across ALL matching untranslated rows!"""
        now = time.time()
        params = [(tr, st, now, src) for src, tr, st in pairs if tr]
        if not params:
            return 0
        with self._lock, self._connect() as conn:
            cur = conn.executemany(
                """
                UPDATE entries
                SET translated_text = ?, status = ?, updated_at = ?
                WHERE source_text = ? AND status != 'human_edited'
                """,
                params,
            )
            return cur.rowcount

    def update_single_row(self, row_id: int, translated_text: str, status: str = "human_edited") -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE entries SET translated_text = ?, status = ?, updated_at = ? WHERE id = ?",
                (translated_text, status, time.time(), row_id),
            )

    def query_rows(
        self,
        search: str = "",
        status_filter: str = "all",
        file_filter: str = "",
        limit: int = 500,
        offset: int = 0,
    ) -> List[LocalizationRow]:
        clauses = []
        args: List[object] = []

        if status_filter and status_filter != "all":
            if status_filter == "translated":
                clauses.append("status != 'untranslated' AND translated_text != ''")
            else:
                clauses.append("status = ?")
                args.append(status_filter)

        if file_filter:
            clauses.append("file_name = ?")
            args.append(file_filter)

        if search.strip():
            q = f"%{search.strip()}%"
            clauses.append("(source_text LIKE ? OR translated_text LIKE ? OR file_name LIKE ? OR key_label LIKE ?)")
            args.extend([q, q, q, q])

        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"""
            SELECT id, file_name, key_hash, key_label, source_text, translated_text, status
            FROM entries
            {where_sql}
            ORDER BY is_core_ui DESC, file_name ASC, id ASC
            LIMIT ? OFFSET ?
        """
        args.extend([int(limit), int(offset)])

        with self._lock, self._connect() as conn:
            rows = conn.execute(sql, args).fetchall()
        return [
            LocalizationRow(
                row_id=r[0],
                file_name=r[1],
                key_hash=r[2],
                key_label=r[3],
                source_text=r[4],
                translated_text=r[5],
                status=r[6],
            )
            for r in rows
        ]

    def list_distinct_files(self) -> List[str]:
        with self._lock, self._connect() as conn:
            return [
                r[0]
                for r in conn.execute(
                    "SELECT DISTINCT file_name FROM entries ORDER BY file_name ASC"
                ).fetchall()
            ]

    def get_file_translation_map(self, file_name: str) -> Dict[int, str]:
        """Returns {key_hash: translated_or_source_text} for compiling a .gxt2 file."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT key_hash, source_text, translated_text FROM entries WHERE file_name = ?",
                (file_name,),
            ).fetchall()
        return {int(kh): (tr if tr else src) for kh, src, tr in rows}

    def get_global_hash_translation_map(self) -> Dict[int, str]:
        """Returns unified {key_hash: translated_text} across all files where translated_text != ''."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT key_hash, translated_text FROM entries WHERE translated_text != ''"
            ).fetchall()
        return {int(kh): tr for kh, tr in rows}

    def get_translated_map_by_file(self) -> Dict[str, Dict[int, str]]:
        """Returns {file_name: {key_hash: translated_text}} for all translated entries."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT file_name, key_hash, translated_text FROM entries WHERE translated_text != ''"
            ).fetchall()
        by_file: Dict[str, Dict[int, str]] = {}
        for fn, kh, tr in rows:
            by_file.setdefault(str(fn).lower(), {})[int(kh)] = tr
        return by_file

    def get_translated_label_map(self, file_name: str) -> Dict[str, str]:
        """Returns {key_label: translated_text} for a specific localization file (used by UE .locres)."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT key_label, translated_text FROM entries WHERE file_name = ? AND translated_text != ''",
                (file_name,),
            ).fetchall()
        return {str(lbl): str(tr) for lbl, tr in rows if lbl and tr}

    def get_custom_glossary(self) -> Dict[str, str]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT source_term, target_term FROM custom_glossary ORDER BY source_term"
            ).fetchall()
        return {r[0]: r[1] for r in rows}

    def upsert_glossary_term(self, source_term: str, target_term: str) -> None:
        s = source_term.strip()
        t = target_term.strip()
        if not s or not t:
            return
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO custom_glossary(source_term, target_term) VALUES(?, ?) "
                "ON CONFLICT(source_term) DO UPDATE SET target_term=excluded.target_term",
                (s, t),
            )

    def delete_glossary_term(self, source_term: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM custom_glossary WHERE source_term = ?", (source_term,))

    def export_json(self, out_path: Path | str) -> int:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT file_name, key_hash, key_label, source_text, translated_text, status "
                "FROM entries WHERE translated_text != ''"
            ).fetchall()
        payload = [
            {
                "file_name": r[0],
                "key_hash": f"0x{int(r[1]) & 0xFFFFFFFF:08X}",
                "key_label": r[2],
                "source_text": r[3],
                "translated_text": r[4],
                "status": r[5],
            }
            for r in rows
        ]
        Path(out_path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return len(payload)

    def import_json(self, in_path: Path | str) -> int:
        data = json.loads(Path(in_path).read_text(encoding="utf-8"))
        now = time.time()
        updates = []
        for item in data:
            tr = str(item.get("translated_text", "")).strip()
            src = str(item.get("source_text", ""))
            st = str(item.get("status", "human_edited"))
            if tr and src:
                updates.append((tr, st, now, src))
        if not updates:
            return 0
        with self._lock, self._connect() as conn:
            cur = conn.executemany(
                "UPDATE entries SET translated_text = ?, status = ?, updated_at = ? WHERE source_text = ?",
                updates,
            )
            return cur.rowcount

    def export_replikai_package(
        self,
        out_path: Path | str,
        game_title: str = "",
        engine_id: str = "",
    ) -> int:
        """Exports a compact, copyright-free `.replikai` shareable Turkish translation package."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT file_name, key_hash, key_label, source_text, translated_text, status "
                "FROM entries WHERE translated_text != ''"
            ).fetchall()
            gloss = conn.execute(
                "SELECT source_term, target_term FROM custom_glossary ORDER BY source_term"
            ).fetchall()

        pkg = {
            "format": "replikai-patch-v1",
            "game_title": game_title or self.get_meta("game_title", ""),
            "engine_id": engine_id or self.get_meta("engine_id", ""),
            "exported_at": int(time.time()),
            "entry_count": len(rows),
            "custom_glossary": {r[0]: r[1] for r in gloss},
            "entries": [
                [r[0], int(r[1]), r[2], r[3], r[4], r[5]]
                for r in rows
            ],
        }
        raw_bytes = json.dumps(pkg, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        with gzip.open(Path(out_path), "wb", compresslevel=6) as gf:
            gf.write(raw_bytes)
        return len(rows)

    def import_replikai_package(self, in_path: Path | str) -> Dict[str, int | str]:
        """Imports a `.replikai` (or legacy `.json`) translation package into the current game DB."""
        p = Path(in_path)
        raw = p.read_bytes()
        if raw[:2] == b"\x1f\x8b":
            text = gzip.decompress(raw).decode("utf-8")
        else:
            text = raw.decode("utf-8")

        data = json.loads(text)
        if isinstance(data, list):
            count = self.import_json(p)
            return {"updated": count, "glossary_added": 0, "game_title": ""}

        if not isinstance(data, dict) or data.get("format") != "replikai-patch-v1":
            raise ValueError("Geçersiz .replikai yama paketi formatı.")

        gloss = data.get("custom_glossary", {})
        gloss_added = 0
        if isinstance(gloss, dict):
            for k, v in gloss.items():
                self.upsert_glossary_term(str(k), str(v))
                gloss_added += 1

        now = time.time()
        by_label_updates = []
        by_source_updates = []
        for item in data.get("entries", []):
            if not isinstance(item, list) or len(item) < 6:
                continue
            fn, _kh, lbl, src, tr, st = item[0], item[1], item[2], item[3], item[4], item[5]
            tr_str = str(tr).strip()
            if not tr_str:
                continue
            st_str = str(st or "human_edited")
            if fn and lbl:
                by_label_updates.append((tr_str, st_str, now, str(fn), str(lbl)))
            if src:
                by_source_updates.append((tr_str, st_str, now, str(src)))

        updated = 0
        with self._lock, self._connect() as conn:
            if by_source_updates:
                cur = conn.executemany(
                    "UPDATE entries SET translated_text = ?, status = ?, updated_at = ? WHERE source_text = ?",
                    by_source_updates,
                )
                updated += max(0, cur.rowcount)
            if by_label_updates:
                conn.executemany(
                    "UPDATE entries SET translated_text = ?, status = ?, updated_at = ? WHERE file_name = ? AND key_label = ?",
                    by_label_updates,
                )

        return {
            "updated": updated,
            "glossary_added": gloss_added,
            "game_title": str(data.get("game_title", "")),
        }
