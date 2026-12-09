"""Transparent local compiler helper for open-source C# and optional C++ components.

Security Guarantee:
- ZERO precompiled third-party .exe or .dll downloads from the internet.
- Compiles native/RageRpfCli locally from open-source C# using Microsoft .NET SDK.
- Optionally compiles native/ModsRedirector/dinput8_redirector.cpp if Visual C++ Build Tools exist.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional, Tuple


STUDIO_ROOT = Path(__file__).resolve().parents[2]
NATIVE_DIR = STUDIO_ROOT / "native"
RAGE_CLI_PROJECT = NATIVE_DIR / "RageRpfCli" / "RageRpfCli.csproj"
RAGE_CLI_OUT_DIR = NATIVE_DIR / "bin" / "RageRpfCli"
RAGE_CLI_EXE = RAGE_CLI_OUT_DIR / "RageRpfCli.exe"
RAGE_CLI_DLL = RAGE_CLI_OUT_DIR / "RageRpfCli.dll"

MODS_CPP_SRC = NATIVE_DIR / "ModsRedirector" / "dinput8_redirector.cpp"
MODS_DLL_OUT = NATIVE_DIR / "bin" / "dinput8.dll"


def find_dotnet_exe() -> Optional[Path]:
    which_dotnet = shutil.which("dotnet")
    if which_dotnet:
        return Path(which_dotnet)
    default_win = Path(r"C:\Program Files\dotnet\dotnet.exe")
    if default_win.exists():
        return default_win
    return None


def find_vcvars64() -> Optional[Path]:
    vs_roots = [
        Path(r"C:\Program Files\Microsoft Visual Studio"),
        Path(r"C:\Program Files (x86)\Microsoft Visual Studio"),
    ]
    for root in vs_roots:
        if not root.exists():
            continue
        for match in root.rglob("vcvars64.bat"):
            return match
    return None


def _is_rage_cli_stale() -> bool:
    if not RAGE_CLI_EXE.exists() or not RAGE_CLI_DLL.exists():
        return True
    dll_mtime = RAGE_CLI_DLL.stat().st_mtime
    src_dir = RAGE_CLI_PROJECT.parent
    for pattern in ("*.cs", "*.csproj"):
        for src_file in src_dir.glob(pattern):
            if src_file.stat().st_mtime > dll_mtime:
                return True
    return False


def ensure_rage_cli_built(force: bool = False) -> Path:
    """Ensures RageRpfCli.exe is compiled locally and up-to-date with open-source C# files."""
    if not force and not _is_rage_cli_stale():
        return RAGE_CLI_EXE

    dotnet = find_dotnet_exe()
    if dotnet is None:
        raise RuntimeError(
            "Microsoft .NET SDK (dotnet.exe) bulunamadı. RageRpfCli yerel açık kaynaktan "
            "derlenemedi. Lütfen .NET SDK kurulu olduğundan emin olun."
        )

    RAGE_CLI_OUT_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(dotnet),
        "build",
        "--no-incremental",
        str(RAGE_CLI_PROJECT),
        "-c",
        "Release",
        "-o",
        str(RAGE_CLI_OUT_DIR),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode != 0 or not RAGE_CLI_EXE.exists():
        raise RuntimeError(
            f"RageRpfCli yerel derleme hatası (kod {proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
        )
    return RAGE_CLI_EXE


def try_build_mods_redirector(force: bool = False) -> Tuple[Optional[Path], str]:
    """Optionally compiles dinput8_redirector.cpp if MSVC C++ compiler is installed."""
    if MODS_DLL_OUT.exists() and not force:
        return MODS_DLL_OUT, "Yerel açık kaynaktan derlenmiş dinput8.dll hazır."

    vcvars = find_vcvars64()
    if vcvars is None or not MODS_CPP_SRC.exists():
        return (
            None,
            "C++ Build Tools (cl.exe) kurulu değil — Sıfır-DLL Doğrudan Güvenli NG Şifreleme + Otomatik Yedek modu aktif.",
        )

    MODS_DLL_OUT.parent.mkdir(parents=True, exist_ok=True)
    build_cmd = (
        f'call "{vcvars}" >nul && '
        f'cl.exe /nologo /O2 /MT /EHsc /LD "{MODS_CPP_SRC}" '
        f'/Fe:"{MODS_DLL_OUT}" /Fo:"{MODS_DLL_OUT.parent}\\" user32.lib kernel32.lib'
    )
    proc = subprocess.run(
        ["cmd.exe", "/c", build_cmd],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode == 0 and MODS_DLL_OUT.exists():
        return MODS_DLL_OUT, "dinput8.dll yerel C++ kaynağından başarıyla derlendi."
    return None, f"Opsiyonel C++ derlemesi atlandı: {proc.stdout.strip()}"
