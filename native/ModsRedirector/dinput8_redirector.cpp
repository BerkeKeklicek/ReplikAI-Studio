/*
 * ReplikAI Türkçe Yama Stüdyosu — %100 Açık Kaynak, Şeffaf `mods\` Klasörü Yönlendiricisi (dinput8.dll Proxy)
 *
 * Güvenlik Prensibi:
 * - İnternetten indirilen kapalı kutu DLL'lere güvenmemek için sıfırdan açık C++ olarak yazılmıştır ve
 *   doğrudan kullanıcının kendi bilgisayarındaki resmi Microsoft Visual Studio (cl.exe) ile yerel derlenir.
 * - Orijinal GTA 5 dosyalarına (update.rpf, x64b.rpf) tek bir bayt bile dokunmaz!
 * - Oyun `update\update2.rpf` veya `x64b.rpf` dosyasını okumak istediğinde, eğer `mods\update\update2.rpf`
 *   mevcutsa dosya yolunu şeffaf biçimde `mods\` klasörüne yönlendirir.
 * - `DirectInput8Create` çağrısını Windows'un orijinal `System32\dinput8.dll` kütüphanesine iletir.
 */

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shlwapi.h>
#include <wchar.h>

#pragma comment(lib, "shlwapi.lib")
#pragma comment(lib, "user32.lib")

typedef HRESULT(WINAPI* PFN_DirectInput8Create)(HINSTANCE, DWORD, REFIID, LPVOID*, LPUNKNOWN);
typedef HANDLE(WINAPI* PFN_CreateFileW)(LPCWSTR, DWORD, DWORD, LPSECURITY_ATTRIBUTES, DWORD, DWORD, HANDLE);

static HMODULE g_realDinput8 = nullptr;
static PFN_DirectInput8Create g_realDirectInput8Create = nullptr;
static PFN_CreateFileW g_origCreateFileW = nullptr;
static wchar_t g_gameRoot[MAX_PATH] = { 0 };
static size_t g_gameRootLen = 0;

extern "C" __declspec(dllexport) HRESULT WINAPI DirectInput8Create(
    HINSTANCE hinst, DWORD dwVersion, REFIID riidltf, LPVOID* ppvOut, LPUNKNOWN punkOuter)
{
    if (!g_realDirectInput8Create) {
        wchar_t sysDir[MAX_PATH] = { 0 };
        GetSystemDirectoryW(sysDir, MAX_PATH);
        wcscat_s(sysDir, L"\\dinput8.dll");
        g_realDinput8 = LoadLibraryW(sysDir);
        if (g_realDinput8) {
            g_realDirectInput8Create = (PFN_DirectInput8Create)GetProcAddress(g_realDinput8, "DirectInput8Create");
        }
    }
    if (g_realDirectInput8Create) {
        return g_realDirectInput8Create(hinst, dwVersion, riidltf, ppvOut, punkOuter);
    }
    return E_FAIL;
}

static bool BuildModsCandidate(LPCWSTR lpFileName, wchar_t* outBuf, size_t outCap) {
    if (!lpFileName || g_gameRootLen == 0) return false;

    const wchar_t* rel = nullptr;
    if (_wcsnicmp(lpFileName, g_gameRoot, g_gameRootLen) == 0) {
        rel = lpFileName + g_gameRootLen;
        while (*rel == L'\\' || *rel == L'/') rel++;
    } else if (lpFileName[0] != L'\\' && lpFileName[1] != L':') {
        rel = lpFileName;
    }
    if (!rel || *rel == L'\0') return false;
    if (_wcsnicmp(rel, L"mods\\", 5) == 0 || _wcsnicmp(rel, L"mods/", 5) == 0) return false;

    // Yalnızca .rpf arşivlerini yönlendir
    size_t rlen = wcslen(rel);
    if (rlen < 5 || _wcsicmp(rel + rlen - 4, L".rpf") != 0) return false;

    swprintf_s(outBuf, outCap, L"%s\\mods\\%s", g_gameRoot, rel);
    for (wchar_t* p = outBuf; *p; ++p) {
        if (*p == L'/') *p = L'\\';
    }
    DWORD attr = GetFileAttributesW(outBuf);
    return (attr != INVALID_FILE_ATTRIBUTES) && !(attr & FILE_ATTRIBUTE_DIRECTORY);
}

static HANDLE WINAPI Hooked_CreateFileW(
    LPCWSTR lpFileName,
    DWORD dwDesiredAccess,
    DWORD dwShareMode,
    LPSECURITY_ATTRIBUTES lpSecurityAttributes,
    DWORD dwCreationDisposition,
    DWORD dwFlagsAndAttributes,
    HANDLE hTemplateFile)
{
    wchar_t modsPath[MAX_PATH * 2] = { 0 };
    if ((dwDesiredAccess & GENERIC_WRITE) == 0 && BuildModsCandidate(lpFileName, modsPath, MAX_PATH * 2)) {
        return g_origCreateFileW(
            modsPath, dwDesiredAccess, dwShareMode, lpSecurityAttributes,
            dwCreationDisposition, dwFlagsAndAttributes, hTemplateFile);
    }
    return g_origCreateFileW(
        lpFileName, dwDesiredAccess, dwShareMode, lpSecurityAttributes,
        dwCreationDisposition, dwFlagsAndAttributes, hTemplateFile);
}

static void PatchModuleIAT(HMODULE hMod) {
    if (!hMod) return;
    BYTE* base = (BYTE*)hMod;
    IMAGE_DOS_HEADER* dos = (IMAGE_DOS_HEADER*)base;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return;
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) return;

    IMAGE_DATA_DIRECTORY impDir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (!impDir.VirtualAddress || !impDir.Size) return;

    IMAGE_IMPORT_DESCRIPTOR* desc = (IMAGE_IMPORT_DESCRIPTOR*)(base + impDir.VirtualAddress);
    for (; desc->Name; ++desc) {
        const char* modName = (const char*)(base + desc->Name);
        if (_stricmp(modName, "kernel32.dll") != 0 && _stricmp(modName, "KernelBase.dll") != 0 &&
            _strnicmp(modName, "api-ms-win-core-file-", 21) != 0) {
            continue;
        }
        IMAGE_THUNK_DATA* origThunk = desc->OriginalFirstThunk
            ? (IMAGE_THUNK_DATA*)(base + desc->OriginalFirstThunk)
            : (IMAGE_THUNK_DATA*)(base + desc->FirstThunk);
        IMAGE_THUNK_DATA* iatThunk = (IMAGE_THUNK_DATA*)(base + desc->FirstThunk);

        for (; origThunk->u1.AddressOfData; ++origThunk, ++iatThunk) {
            if (IMAGE_SNAP_BY_ORDINAL(origThunk->u1.Ordinal)) continue;
            IMAGE_IMPORT_BY_NAME* impName = (IMAGE_IMPORT_BY_NAME*)(base + origThunk->u1.AddressOfData);
            if (strcmp((const char*)impName->Name, "CreateFileW") == 0) {
                DWORD oldProt = 0;
                if (VirtualProtect(&iatThunk->u1.Function, sizeof(ULONG_PTR), PAGE_READWRITE, &oldProt)) {
                    if (!g_origCreateFileW) {
                        g_origCreateFileW = (PFN_CreateFileW)iatThunk->u1.Function;
                    }
                    iatThunk->u1.Function = (ULONG_PTR)&Hooked_CreateFileW;
                    VirtualProtect(&iatThunk->u1.Function, sizeof(ULONG_PTR), oldProt, &oldProt);
                }
            }
        }
    }
}

BOOL APIENTRY DllMain(HMODULE hModule, DWORD ul_reason_for_call, LPVOID lpReserved) {
    if (ul_reason_for_call == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(hModule);
        GetModuleFileNameW(nullptr, g_gameRoot, MAX_PATH);
        PathRemoveFileSpecW(g_gameRoot);
        g_gameRootLen = wcslen(g_gameRoot);
        g_origCreateFileW = &CreateFileW;
        PatchModuleIAT(GetModuleHandleW(nullptr));
    }
    return TRUE;
}
