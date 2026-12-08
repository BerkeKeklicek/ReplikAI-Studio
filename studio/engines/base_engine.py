"""Base Engine Plugin Interface & Local PC Game Auto-Discovery Scanner."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional


@dataclass
class DetectedGame:
    title: str
    engine_id: str
    engine_label: str
    universe_profile: str
    install_dir: Path
    notes: str = ""


class BasePatchEngine:
    engine_id: str = "base"
    engine_label: str = "Generic Engine"

    def detect(self, game_dir: Path) -> Optional[DetectedGame]:
        raise NotImplementedError

    def extract_to_db(
        self,
        game_dir: Path,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        raise NotImplementedError

    def compile_and_install_patch(
        self,
        game_dir: Path,
        font_mode: str = "efigs_safe",
        install_mode: str = "direct",
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        raise NotImplementedError

    def restore_vanilla(
        self,
        game_dir: Path,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> dict:
        raise NotImplementedError


COMMON_LIBRARY_ROOTS = [
    Path(r"C:\Program Files\Epic Games"),
    Path(r"C:\Program Files (x86)\Steam\steamapps\common"),
    Path(r"C:\Program Files\Rockstar Games"),
    Path(r"D:\SteamLibrary\steamapps\common"),
    Path(r"D:\Epic Games"),
    Path(r"D:\Games"),
    Path(r"E:\SteamLibrary\steamapps\common"),
    Path(r"E:\Games"),
]


def discover_installed_games(engines: List[BasePatchEngine]) -> List[DetectedGame]:
    """Scans common Epic Games, Steam, and Rockstar library roots for supported story games."""
    found: List[DetectedGame] = []
    seen_dirs = set()

    for root in COMMON_LIBRARY_ROOTS:
        if not root.exists():
            continue
        try:
            subdirs = [d for d in root.iterdir() if d.is_dir()]
        except PermissionError:
            continue
        for sub in subdirs:
            resolved = str(sub.resolve()).lower()
            if resolved in seen_dirs:
                continue
            for eng in engines:
                det = eng.detect(sub)
                if det is not None:
                    seen_dirs.add(resolved)
                    found.append(det)
                    break
    return found
