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
import sys
from pathlib import Path
from typing import Optional, Tuple


STUDIO_ROOT = Path(__file__).resolve().parents[2]
NATIVE_DIR = STUDIO_ROOT / "native"
RAGE_CLI_PROJECT = NATIVE_DIR / "RageRpfCli" / "RageRpfCli.csproj"
RAGE_CLI_OUT_DIR = NATIVE_DIR / "bin" / "RageRpfCli"
RAGE_CLI_EXE = RAGE_CLI_OUT_DIR / "RageRpfCli.exe"
RAGE_CLI_DLL = RAGE_CLI_OUT_DIR / "RageRpfCli.dll"

RAGE8_CLI_PROJECT = NATIVE_DIR / "RageRpf8Cli" / "RageRpf8Cli.csproj"
RAGE8_CLI_OUT_DIR = NATIVE_DIR / "bin" / "RageRpf8Cli"
RAGE8_CLI_EXE = RAGE8_CLI_OUT_DIR / "RageRpf8Cli.exe"
RAGE8_CLI_DLL = RAGE8_CLI_OUT_DIR / "RageRpf8Cli.dll"

MODS_CPP_SRC = NATIVE_DIR / "ModsRedirector" / "dinput8_redirector.cpp"
MODS_DLL_OUT = NATIVE_DIR / "bin" / "dinput8.dll"

RDR2_VFS_DIR = NATIVE_DIR / "Rdr2VfsRedirector"
RDR2_VFS_CPP = RDR2_VFS_DIR / "version_vfs.cpp"
RDR2_VFS_DEF = RDR2_VFS_DIR / "version.def"
RDR2_VFS_DLL_OUT = NATIVE_DIR / "bin" / "rdr2_version.dll"

OOZ_DIR = NATIVE_DIR / "OozDecompress"
OOZ_DLL_OUT = NATIVE_DIR / "bin" / "ooz.dll"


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


def _is_project_stale(project_file: Path, out_exe: Path, out_dll: Path) -> bool:
    if not out_exe.exists() or not out_dll.exists():
        return True
    dll_mtime = out_dll.stat().st_mtime
    src_dir = project_file.parent
    for pattern in ("*.cs", "*.csproj"):
        for src_file in src_dir.glob(pattern):
            if src_file.stat().st_mtime > dll_mtime:
                return True
    return False


def ensure_rage8_cli_built(force: bool = False) -> Path:
    """Ensures RageRpf8Cli.exe (RDR 2 RPF8 + TFIT2 + Oodle) is compiled locally from open-source C#."""
    if not force and not _is_project_stale(RAGE8_CLI_PROJECT, RAGE8_CLI_EXE, RAGE8_CLI_DLL):
        return RAGE8_CLI_EXE

    dotnet = find_dotnet_exe()
    if dotnet is None:
        raise RuntimeError(
            "Microsoft .NET SDK (dotnet.exe) bulunamadı. RageRpf8Cli yerel açık kaynaktan derlenemedi."
        )

    RAGE8_CLI_OUT_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(dotnet),
        "build",
        "--no-incremental",
        str(RAGE8_CLI_PROJECT),
        "-c",
        "Release",
        "-o",
        str(RAGE8_CLI_OUT_DIR),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode != 0 or not RAGE8_CLI_EXE.exists():
        raise RuntimeError(
            f"RageRpf8Cli yerel derleme hatası (kod {proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
        )
    return RAGE8_CLI_EXE


def _is_rdr2_vfs_stale() -> bool:
    if not RDR2_VFS_DLL_OUT.exists():
        return True
    dll_mtime = RDR2_VFS_DLL_OUT.stat().st_mtime
    for p in (RDR2_VFS_CPP, RDR2_VFS_DEF):
        if p.exists() and p.stat().st_mtime > dll_mtime:
            return True
    return False


def ensure_rdr2_vfs_dll_built(force: bool = False) -> Path:
    """Compiles native/Rdr2VfsRedirector/version_vfs.cpp locally into native/bin/rdr2_version.dll.

    Uses official PyPI `ziglang` (LLVM/Clang Win64 C++ compiler) or MSVC `cl.exe` —
    zero precompiled third-party DLL downloads.
    """
    if not force and not _is_rdr2_vfs_stale():
        return RDR2_VFS_DLL_OUT

    if not RDR2_VFS_CPP.exists() or not RDR2_VFS_DEF.exists():
        raise RuntimeError(f"RDR 2 VFS C++ kaynak dosyaları eksik: {RDR2_VFS_DIR}")

    RDR2_VFS_DLL_OUT.parent.mkdir(parents=True, exist_ok=True)

    # Prefer official PyPI ziglang (self-contained Clang/LLD for x86_64-windows-gnu)
    zig_cmd = [
        sys.executable,
        "-m",
        "ziglang",
        "c++",
        "-target",
        "x86_64-windows-gnu",
        "-shared",
        "-O2",
        "-std=c++17",
        "-static-libgcc",
        "-static-libstdc++",
        "-s",
        str(RDR2_VFS_CPP),
        str(RDR2_VFS_DEF),
        "-o",
        str(RDR2_VFS_DLL_OUT),
        "-lkernel32",
        "-luser32",
        "-lpsapi",
    ]
    proc = subprocess.run(
        zig_cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode == 0 and RDR2_VFS_DLL_OUT.exists():
        return RDR2_VFS_DLL_OUT

    # Fallback to MSVC cl.exe if installed
    vcvars = find_vcvars64()
    if vcvars is not None:
        build_cmd = (
            f'call "{vcvars}" >nul && '
            f'cl.exe /nologo /O2 /MT /EHsc /std:c++17 /LD "{RDR2_VFS_CPP}" '
            f'/Fe:"{RDR2_VFS_DLL_OUT}" /Fo:"{RDR2_VFS_DLL_OUT.parent}\\" '
            f'/link /DEF:"{RDR2_VFS_DEF}" kernel32.lib user32.lib psapi.lib'
        )
        mproc = subprocess.run(
            ["cmd.exe", "/c", build_cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if mproc.returncode == 0 and RDR2_VFS_DLL_OUT.exists():
            return RDR2_VFS_DLL_OUT
        raise RuntimeError(f"RDR 2 VFS DLL derleme hatası (MSVC):\n{mproc.stdout}\n{mproc.stderr}")

    raise RuntimeError(
        "RDR 2 yerel C++ VFS yönlendirici derlenemedi. Resmi PyPI 'ziglang' paketi "
        "(pip install ziglang) veya Visual C++ Build Tools gereklidir.\n"
        f"Detay:\n{proc.stdout}\n{proc.stderr}"
    )


def _is_ooz_stale() -> bool:
    if not OOZ_DLL_OUT.exists():
        return True
    dll_mtime = OOZ_DLL_OUT.stat().st_mtime
    for src in OOZ_DIR.glob("*.*"):
        if src.suffix.lower() in (".cpp", ".h") and src.stat().st_mtime > dll_mtime:
            return True
    return False


def ensure_ooz_dll_built(force: bool = False) -> Path:
    """Compiles 100% open-source native/OozDecompress (Kraken/Mermaid/Selkie/Leviathan) into ooz.dll."""
    if not force and not _is_ooz_stale():
        return OOZ_DLL_OUT

    srcs = [OOZ_DIR / "kraken.cpp", OOZ_DIR / "bitknit.cpp", OOZ_DIR / "lzna.cpp"]
    if not all(p.exists() for p in srcs):
        raise RuntimeError(f"Açık kaynak Ooz kaynak dosyaları eksik: {OOZ_DIR}")

    OOZ_DLL_OUT.parent.mkdir(parents=True, exist_ok=True)
    zig_cmd = [
        sys.executable,
        "-m",
        "ziglang",
        "c++",
        "-target",
        "x86_64-windows-gnu",
        "-shared",
        "-O2",
        "-msse4.1",
        "-DOOZ_BUILD_DLL=1",
        "-Wno-everything",
        "-static-libgcc",
        "-static-libstdc++",
        "-s",
        "-I",
        str(OOZ_DIR),
        *[str(p) for p in srcs],
        "-o",
        str(OOZ_DLL_OUT),
    ]
    proc = subprocess.run(
        zig_cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode == 0 and OOZ_DLL_OUT.exists():
        return OOZ_DLL_OUT

    vcvars = find_vcvars64()
    if vcvars is not None:
        src_args = " ".join(f'"{p}"' for p in srcs)
        build_cmd = (
            f'call "{vcvars}" >nul && '
            f'cl.exe /nologo /O2 /MT /EHsc /DOOZ_BUILD_DLL=1 /I"{OOZ_DIR}" /LD {src_args} '
            f'/Fe:"{OOZ_DLL_OUT}" /Fo:"{OOZ_DLL_OUT.parent}\\"'
        )
        mproc = subprocess.run(
            ["cmd.exe", "/c", build_cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if mproc.returncode == 0 and OOZ_DLL_OUT.exists():
            return OOZ_DLL_OUT

    raise RuntimeError(
        f"Açık kaynak Ooz (Oodle) C++ çözücü derlenemedi:\n{proc.stdout}\n{proc.stderr}"
    )
