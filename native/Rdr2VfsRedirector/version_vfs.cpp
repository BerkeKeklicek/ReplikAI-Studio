// ReplikAI Studio — 100% Open-Source RDR 2 VFS Redirector (version.dll proxy)
//
// Purpose:
// - Transparently forwards all 17 Windows version.dll exports to System32\version.dll.
// - When loaded by RDR2.exe and <RDR2>\replikai_turkce\yldb\ exists:
//   1. Indexes all locally compiled Turkish .yldb files by 32-bit RAGE name hash.
//   2. Waits until RDR2.exe finishes unpacking, then locates rage::fiPackfile vtable.
//   3. Hooks fiPackfile vtable entries (zero .text code bytes modified) to redirect
//      requested .yldb files (both by filename and by OpenHashExt(hash, 76)) to our
//      locally compiled Turkish .yldb files on disk — leaving all RSA-2048 signed
//      .rpf archives 100% untouched.
//
// Security & Transparency:
// - Zero network calls, zero telemetry, zero obfuscation, zero external binaries.
// - Compiled locally on the user's PC from this exact source file.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <psapi.h>

#include <atomic>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <mutex>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

// ---------------------------------------------------------------------------
// 1. Clean System32\version.dll Proxy
// ---------------------------------------------------------------------------
static HMODULE g_realVersion = nullptr;

static void EnsureRealVersionLoaded()
{
    if (g_realVersion)
        return;
    wchar_t sysDir[MAX_PATH] = {};
    UINT len = GetSystemDirectoryW(sysDir, MAX_PATH);
    if (len > 0 && len < MAX_PATH - 16)
    {
        std::wstring path(sysDir);
        path += L"\\version.dll";
        g_realVersion = LoadLibraryW(path.c_str());
    }
}

template <typename Fn>
static Fn ResolveVersionProc(const char* name, Fn& cache)
{
    if (!cache)
    {
        EnsureRealVersionLoaded();
        if (g_realVersion)
            cache = reinterpret_cast<Fn>(GetProcAddress(g_realVersion, name));
    }
    return cache;
}

extern "C" {

BOOL WINAPI GetFileVersionInfoA(LPCSTR a, DWORD b, DWORD c, LPVOID d)
{
    using Fn = BOOL(WINAPI*)(LPCSTR, DWORD, DWORD, LPVOID);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("GetFileVersionInfoA", p);
    return fn ? fn(a, b, c, d) : FALSE;
}

int WINAPI GetFileVersionInfoByHandle(int a, LPCWSTR b, int c, LPVOID d)
{
    using Fn = int(WINAPI*)(int, LPCWSTR, int, LPVOID);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("GetFileVersionInfoByHandle", p);
    return fn ? fn(a, b, c, d) : 0;
}

BOOL WINAPI GetFileVersionInfoExA(DWORD a, LPCSTR b, DWORD c, DWORD d, LPVOID e)
{
    using Fn = BOOL(WINAPI*)(DWORD, LPCSTR, DWORD, DWORD, LPVOID);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("GetFileVersionInfoExA", p);
    return fn ? fn(a, b, c, d, e) : FALSE;
}

BOOL WINAPI GetFileVersionInfoExW(DWORD a, LPCWSTR b, DWORD c, DWORD d, LPVOID e)
{
    using Fn = BOOL(WINAPI*)(DWORD, LPCWSTR, DWORD, DWORD, LPVOID);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("GetFileVersionInfoExW", p);
    return fn ? fn(a, b, c, d, e) : FALSE;
}

DWORD WINAPI GetFileVersionInfoSizeA(LPCSTR a, LPDWORD b)
{
    using Fn = DWORD(WINAPI*)(LPCSTR, LPDWORD);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("GetFileVersionInfoSizeA", p);
    return fn ? fn(a, b) : 0;
}

DWORD WINAPI GetFileVersionInfoSizeExA(DWORD a, LPCSTR b, LPDWORD c)
{
    using Fn = DWORD(WINAPI*)(DWORD, LPCSTR, LPDWORD);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("GetFileVersionInfoSizeExA", p);
    return fn ? fn(a, b, c) : 0;
}

DWORD WINAPI GetFileVersionInfoSizeExW(DWORD a, LPCWSTR b, LPDWORD c)
{
    using Fn = DWORD(WINAPI*)(DWORD, LPCWSTR, LPDWORD);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("GetFileVersionInfoSizeExW", p);
    return fn ? fn(a, b, c) : 0;
}

DWORD WINAPI GetFileVersionInfoSizeW(LPCWSTR a, LPDWORD b)
{
    using Fn = DWORD(WINAPI*)(LPCWSTR, LPDWORD);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("GetFileVersionInfoSizeW", p);
    return fn ? fn(a, b) : 0;
}

BOOL WINAPI GetFileVersionInfoW(LPCWSTR a, DWORD b, DWORD c, LPVOID d)
{
    using Fn = BOOL(WINAPI*)(LPCWSTR, DWORD, DWORD, LPVOID);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("GetFileVersionInfoW", p);
    return fn ? fn(a, b, c, d) : FALSE;
}

DWORD WINAPI VerFindFileA(DWORD a, LPSTR b, LPSTR c, LPSTR d, LPSTR e, PUINT f, LPSTR g, PUINT h)
{
    using Fn = DWORD(WINAPI*)(DWORD, LPSTR, LPSTR, LPSTR, LPSTR, PUINT, LPSTR, PUINT);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("VerFindFileA", p);
    return fn ? fn(a, b, c, d, e, f, g, h) : 0;
}

DWORD WINAPI VerFindFileW(DWORD a, LPWSTR b, LPWSTR c, LPWSTR d, LPWSTR e, PUINT f, LPWSTR g, PUINT h)
{
    using Fn = DWORD(WINAPI*)(DWORD, LPWSTR, LPWSTR, LPWSTR, LPWSTR, PUINT, LPWSTR, PUINT);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("VerFindFileW", p);
    return fn ? fn(a, b, c, d, e, f, g, h) : 0;
}

DWORD WINAPI VerInstallFileA(DWORD a, LPSTR b, LPSTR c, LPSTR d, LPSTR e, LPSTR f, LPSTR g, PUINT h)
{
    using Fn = DWORD(WINAPI*)(DWORD, LPSTR, LPSTR, LPSTR, LPSTR, LPSTR, LPSTR, PUINT);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("VerInstallFileA", p);
    return fn ? fn(a, b, c, d, e, f, g, h) : 0;
}

DWORD WINAPI VerInstallFileW(DWORD a, LPWSTR b, LPWSTR c, LPWSTR d, LPWSTR e, LPWSTR f, LPWSTR g, PUINT h)
{
    using Fn = DWORD(WINAPI*)(DWORD, LPWSTR, LPWSTR, LPWSTR, LPWSTR, LPWSTR, LPWSTR, PUINT);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("VerInstallFileW", p);
    return fn ? fn(a, b, c, d, e, f, g, h) : 0;
}

DWORD WINAPI VerLanguageNameA(DWORD a, LPSTR b, DWORD c)
{
    using Fn = DWORD(WINAPI*)(DWORD, LPSTR, DWORD);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("VerLanguageNameA", p);
    return fn ? fn(a, b, c) : 0;
}

DWORD WINAPI VerLanguageNameW(DWORD a, LPWSTR b, DWORD c)
{
    using Fn = DWORD(WINAPI*)(DWORD, LPWSTR, DWORD);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("VerLanguageNameW", p);
    return fn ? fn(a, b, c) : 0;
}

BOOL WINAPI VerQueryValueA(LPCVOID a, LPCSTR b, LPVOID* c, PUINT d)
{
    using Fn = BOOL(WINAPI*)(LPCVOID, LPCSTR, LPVOID*, PUINT);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("VerQueryValueA", p);
    return fn ? fn(a, b, c, d) : FALSE;
}

BOOL WINAPI VerQueryValueW(LPCVOID a, LPCWSTR b, LPVOID* c, PUINT d)
{
    using Fn = BOOL(WINAPI*)(LPCVOID, LPCWSTR, LPVOID*, PUINT);
    static Fn p = nullptr;
    auto fn = ResolveVersionProc("VerQueryValueW", p);
    return fn ? fn(a, b, c, d) : FALSE;
}

} // extern "C"

// ---------------------------------------------------------------------------
// 2. Diagnostic Logger & YLDB Override Table
// ---------------------------------------------------------------------------
namespace replikai
{

static std::wstring g_logPath;
static std::mutex g_logMutex;

static void Log(const char* fmt, ...)
{
    if (g_logPath.empty())
        return;
    std::lock_guard<std::mutex> lock(g_logMutex);
    FILE* fp = _wfopen(g_logPath.c_str(), L"a");
    if (!fp)
        return;
    SYSTEMTIME st = {};
    GetLocalTime(&st);
    std::fprintf(fp, "[%02u:%02u:%02u.%03u] ", st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    va_list args;
    va_start(args, fmt);
    std::vfprintf(fp, fmt, args);
    va_end(args);
    std::fputc('\n', fp);
    std::fclose(fp);
}

static uint32_t JoaatLower(const char* s, size_t len)
{
    uint32_t h = 0;
    for (size_t i = 0; i < len; ++i)
    {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c >= 'A' && c <= 'Z')
            c = static_cast<unsigned char>(c - 'A' + 'a');
        h += c;
        h += (h << 10);
        h ^= (h >> 6);
    }
    h += (h << 3);
    h ^= (h >> 11);
    h += (h << 15);
    return h;
}

static bool ParseHexHash8(const char* s, size_t len, uint32_t& out)
{
    if (len != 8)
        return false;
    uint32_t val = 0;
    for (size_t i = 0; i < 8; ++i)
    {
        char c = s[i];
        uint32_t d = 0;
        if (c >= '0' && c <= '9')
            d = static_cast<uint32_t>(c - '0');
        else if (c >= 'a' && c <= 'f')
            d = static_cast<uint32_t>(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F')
            d = static_cast<uint32_t>(c - 'A' + 10);
        else
            return false;
        val = (val << 4) | d;
    }
    out = val;
    return true;
}

struct OverrideEntry
{
    std::wstring path;
    uint64_t size = 0;
};

static std::unordered_map<uint32_t, OverrideEntry> g_yldbOverrides;
static std::atomic<uint32_t> g_diagLogCount{0};

static bool ContainsIgnoreCase(const char* haystack, const char* needle)
{
    if (!haystack || !needle)
        return false;
    size_t nlen = std::strlen(needle);
    if (nlen == 0)
        return true;
    for (const char* p = haystack; *p; ++p)
    {
        size_t i = 0;
        while (i < nlen && p[i] &&
               std::tolower(static_cast<unsigned char>(p[i])) ==
                   std::tolower(static_cast<unsigned char>(needle[i])))
        {
            ++i;
        }
        if (i == nlen)
            return true;
    }
    return false;
}

static void DiagLogPath(const char* tag, const char* fileName)
{
    if (!fileName)
        return;
    bool interesting = ContainsIgnoreCase(fileName, "yldb") ||
                       ContainsIgnoreCase(fileName, "american") ||
                       ContainsIgnoreCase(fileName, "lang");
    uint32_t c = g_diagLogCount.load();
    if (interesting || c < 15)
    {
        if (g_diagLogCount.fetch_add(1) < 60)
            Log("TRACE %s: %s", tag, fileName);
    }
}

static bool ReadRsc8Header(const std::wstring& path, uint32_t hdr[4])
{
    std::ifstream ifs(path.c_str(), std::ios::binary);
    if (!ifs)
        return false;
    return static_cast<bool>(ifs.read(reinterpret_cast<char*>(hdr), 16));
}

static bool TryLookupByPath(const char* fileName, OverrideEntry& outEntry, uint32_t& outHash)
{
    if (!fileName || !fileName[0] || g_yldbOverrides.empty())
        return false;

    const char* lastSlash = fileName;
    for (const char* p = fileName; *p; ++p)
    {
        if (*p == '/' || *p == '\\' || *p == ':')
            lastSlash = p + 1;
    }
    size_t nameLen = std::strlen(lastSlash);
    if (nameLen < 6)
        return false;

    // Check ".yldb" extension (case-insensitive)
    const char* ext = lastSlash + (nameLen - 5);
    if (std::tolower(static_cast<unsigned char>(ext[0])) != '.' ||
        std::tolower(static_cast<unsigned char>(ext[1])) != 'y' ||
        std::tolower(static_cast<unsigned char>(ext[2])) != 'l' ||
        std::tolower(static_cast<unsigned char>(ext[3])) != 'd' ||
        std::tolower(static_cast<unsigned char>(ext[4])) != 'b')
    {
        return false;
    }

    size_t stemLen = nameLen - 5;
    uint32_t hash = 0;
    if (ParseHexHash8(lastSlash, stemLen, hash))
    {
        auto it = g_yldbOverrides.find(hash);
        if (it != g_yldbOverrides.end())
        {
            outEntry = it->second;
            outHash = hash;
            return true;
        }
    }

    hash = JoaatLower(lastSlash, stemLen);
    auto it = g_yldbOverrides.find(hash);
    if (it != g_yldbOverrides.end())
    {
        outEntry = it->second;
        outHash = hash;
        return true;
    }
    return false;
}

// ---------------------------------------------------------------------------
// 3. Tagged In-Memory Handle Manager ("REPL" upper 32-bit signature)
// ---------------------------------------------------------------------------
static constexpr uint64_t kHandleTagMask = 0xFFFFFFFF00000000ULL;
static constexpr uint64_t kHandleTagVal  = 0x5245504C00000000ULL; // "REPL"

struct VirtualFileHandle
{
    std::vector<uint8_t> data;
    uint64_t cursor = 0;
    uint32_t hash = 0;
};

static std::mutex g_handleMutex;
static std::unordered_map<uint64_t, VirtualFileHandle> g_openHandles;
static std::atomic<uint32_t> g_nextHandleId{1};
static std::atomic<uint32_t> g_redirectCount{0};

static bool IsOurHandle(uint64_t handle)
{
    return (handle & kHandleTagMask) == kHandleTagVal;
}

static uint64_t OpenOverrideHandle(const OverrideEntry& entry, uint32_t hash, const char* via)
{
    std::ifstream ifs(entry.path.c_str(), std::ios::binary | std::ios::ate);
    if (!ifs)
        return ~0ULL;

    std::streamsize sz = ifs.tellg();
    if (sz <= 0)
        return ~0ULL;

    VirtualFileHandle vfh;
    vfh.data.resize(static_cast<size_t>(sz));
    vfh.cursor = 0;
    vfh.hash = hash;
    ifs.seekg(0, std::ios::beg);
    if (!ifs.read(reinterpret_cast<char*>(vfh.data.data()), sz))
        return ~0ULL;

    uint32_t id = g_nextHandleId.fetch_add(1);
    uint64_t handle = kHandleTagVal | static_cast<uint64_t>(id);
    {
        std::lock_guard<std::mutex> lock(g_handleMutex);
        g_openHandles.emplace(handle, std::move(vfh));
    }

    uint32_t count = g_redirectCount.fetch_add(1) + 1;
    if (count <= 25 || hash == 0xDB982272u)
    {
        Log("REDIRECT #%u via %s: 0x%08X.yldb (%llu bytes)", count, via, hash,
            static_cast<unsigned long long>(sz));
    }
    return handle;
}

// ---------------------------------------------------------------------------
// 4. RAGE fiPackfile VTable Hooks (Zero .text patches!)
// ---------------------------------------------------------------------------
struct ResourceFlags
{
    uint32_t magic;
    uint32_t version;
    uint32_t virtPages;
    uint32_t physPages;
    uint64_t fileSize;
    uint64_t fileTime;
};

using FnOpenFlags           = uint64_t (*)(void*, const char*, bool, uint32_t, uint32_t);
using FnOpenHash            = uint64_t (*)(void*, uint32_t*);
using FnOpenHashExt         = uint64_t (*)(void*, uint32_t*, int);
using FnOpen                = uint64_t (*)(void*, const char*, bool);
using FnOpenBulk            = uint64_t (*)(void*, const char*, uint64_t*);
using FnOpenBulkWrap        = uint64_t (*)(void*, const char*, uint64_t*, void*);
using FnRead                = uint32_t (*)(void*, uint64_t, void*, uint32_t);
using FnReadBulk            = uint32_t (*)(void*, uint64_t, uint64_t, void*, uint32_t);
using FnSeek                = uint32_t (*)(void*, uint64_t, int32_t, uint32_t);
using FnSeekLong            = uint64_t (*)(void*, uint64_t, int64_t, uint32_t);
using FnClose               = int32_t  (*)(void*, uint64_t);
using FnGetFileLength       = int      (*)(void*, uint64_t);
using FnGetFileLengthU64    = uint64_t (*)(void*, uint64_t);
using FnGetFileLengthLong   = uint64_t (*)(void*, const char*);
using FnReadFull            = bool     (*)(void*, uint64_t, void*, uint32_t);
using FnGetResourceVersion  = int32_t  (*)(void*, const char*, ResourceFlags*);
using FnOpenBulkByIndex     = uint64_t (*)(void*, uint32_t, uint64_t*);
using FnGetEntryCount       = uint32_t (*)(void*);

static FnOpenFlags          g_origOpenFlags          = nullptr;
static FnOpenHash           g_origOpenHash           = nullptr;
static FnOpenHashExt        g_origOpenHashExt        = nullptr;
static FnOpen               g_origOpen               = nullptr;
static FnOpenBulk           g_origOpenBulk           = nullptr;
static FnOpenBulkWrap       g_origOpenBulkWrap       = nullptr;
static FnRead               g_origRead               = nullptr;
static FnReadBulk           g_origReadBulk           = nullptr;
static FnReadBulk           g_origReadBulkOverlapped = nullptr;
static FnSeek               g_origSeek               = nullptr;
static FnSeekLong           g_origSeekLong           = nullptr;
static FnClose              g_origClose              = nullptr;
static FnClose              g_origCloseBulk          = nullptr;
static FnClose              g_origCloseBulkOverlapped = nullptr;
static FnGetFileLength      g_origGetFileLength      = nullptr;
static FnGetFileLengthU64   g_origGetFileLengthU64   = nullptr;
static FnGetFileLengthLong  g_origGetFileLengthLong  = nullptr;
static FnReadFull           g_origReadFull           = nullptr;
static FnGetResourceVersion g_origGetResourceVersion = nullptr;
static FnOpenBulkByIndex    g_origOpenBulkByIndex    = nullptr;
static FnGetEntryCount      g_origGetEntryCount      = nullptr;

#pragma pack(push, 1)
struct Rpf8TocEntry
{
    uint32_t nameHash;
    uint8_t  cipherConfig;
    uint8_t  cipherTag;
    uint8_t  extId;
    uint8_t  isResource;
    uint64_t B;
    uint64_t C;
};
#pragma pack(pop)

static std::mutex g_patchedPackMutex;
static std::unordered_set<void*> g_patchedPackfiles;

static void PatchPackfile8TocIfNeeded(void* self)
{
    if (!self || g_yldbOverrides.empty())
        return;
    uint8_t* hdr = *reinterpret_cast<uint8_t**>(reinterpret_cast<uintptr_t>(self) + 0x78);
    if (!hdr)
        return;

    {
        std::lock_guard<std::mutex> lock(g_patchedPackMutex);
        if (!g_patchedPackfiles.insert(hdr).second)
            return;
    }

    uint32_t entryCount = *reinterpret_cast<uint32_t*>(hdr + 4);
    if (entryCount == 0 || entryCount > 200000)
        return;

    auto* entries = reinterpret_cast<Rpf8TocEntry*>(hdr + 0x110);
    uint32_t patchedCount = 0;
    for (uint32_t i = 0; i < entryCount; ++i)
    {
        Rpf8TocEntry& e = entries[i];
        if (e.extId != 76) // 76 == .yldb
            continue;
        auto it = g_yldbOverrides.find(e.nameHash);
        if (it == g_yldbOverrides.end())
            continue;

        uint32_t hdr16[4] = {};
        if (!ReadRsc8Header(it->second.path, hdr16) || hdr16[0] != 0x38435352u)
            continue;

        e.cipherConfig = 0;
        e.cipherTag = 0xFF; // Unencrypted
        e.isResource = 1;   // Resource, no trailing signature
        uint64_t diskSizeBlocks = (it->second.size + 15ULL) >> 4;
        uint64_t offsetBits = e.B & 0x07FFFFFFF0000000ULL;
        e.B = (diskSizeBlocks & 0x0FFFFFFFULL) | offsetBits; // Compressor = 0 (uncompressed)
        e.C = (static_cast<uint64_t>(hdr16[3]) << 32) | static_cast<uint64_t>(hdr16[2]);
        ++patchedCount;
    }

    if (patchedCount > 0)
    {
        Log("PATCHED RPF8 TOC (hdr=0x%llX, entries=%u): %u Turkish .yldb entries registered!",
            static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(hdr)),
            entryCount, patchedCount);
    }
}

static uint32_t Hook_GetEntryCount(void* self)
{
    PatchPackfile8TocIfNeeded(self);
    return g_origGetEntryCount(self);
}

static uint64_t Hook_OpenBulkByIndex(void* self, uint32_t index, uint64_t* ptr)
{
    if (self && !g_yldbOverrides.empty())
    {
        PatchPackfile8TocIfNeeded(self);
        uint8_t* hdr = *reinterpret_cast<uint8_t**>(reinterpret_cast<uintptr_t>(self) + 0x78);
        if (hdr)
        {
            uint32_t entryCount = *reinterpret_cast<uint32_t*>(hdr + 4);
            uint32_t idx = index & 0xFFFFu;
            if (idx < entryCount)
            {
                const Rpf8TocEntry& e = reinterpret_cast<const Rpf8TocEntry*>(hdr + 0x110)[idx];
                if (e.extId == 76)
                {
                    auto it = g_yldbOverrides.find(e.nameHash);
                    if (it != g_yldbOverrides.end())
                    {
                        uint64_t h = OpenOverrideHandle(it->second, e.nameHash, "OpenBulkByIndex");
                        if (h != ~0ULL)
                        {
                            if (ptr)
                                *ptr = 0;
                            return h;
                        }
                    }
                }
            }
        }
    }
    return g_origOpenBulkByIndex(self, index, ptr);
}

static uint64_t Hook_OpenFlags(void* self, const char* fileName, bool readOnly, uint32_t shareFlags, uint32_t openFlags)
{
    DiagLogPath("Pack.OpenFlags", fileName);
    OverrideEntry entry;
    uint32_t hash = 0;
    if (readOnly && TryLookupByPath(fileName, entry, hash))
    {
        uint64_t h = OpenOverrideHandle(entry, hash, "OpenFlags");
        if (h != ~0ULL)
            return h;
    }
    return g_origOpenFlags(self, fileName, readOnly, shareFlags, openFlags);
}

static uint64_t Hook_OpenHash(void* self, uint32_t* hashValue)
{
    if (hashValue)
    {
        if (g_diagLogCount.fetch_add(1) < 15)
            Log("TRACE Pack.OpenHash: 0x%08X", *hashValue);
    }
    return g_origOpenHash(self, hashValue);
}

static uint64_t Hook_OpenHashExt(void* self, uint32_t* hashValue, int extension)
{
    if (hashValue)
    {
        if (extension == 76 || g_diagLogCount.load() < 15)
        {
            if (g_diagLogCount.fetch_add(1) < 60)
                Log("TRACE Pack.OpenHashExt: 0x%08X ext=%d", *hashValue, extension);
        }
        if (extension == 76) // 76 == .yldb
        {
            auto it = g_yldbOverrides.find(*hashValue);
            if (it != g_yldbOverrides.end())
            {
                uint64_t h = OpenOverrideHandle(it->second, *hashValue, "OpenHashExt");
                if (h != ~0ULL)
                    return h;
            }
        }
    }
    return g_origOpenHashExt(self, hashValue, extension);
}

static uint64_t Hook_Open(void* self, const char* fileName, bool readOnly)
{
    DiagLogPath("Pack.Open", fileName);
    OverrideEntry entry;
    uint32_t hash = 0;
    if (readOnly && TryLookupByPath(fileName, entry, hash))
    {
        uint64_t h = OpenOverrideHandle(entry, hash, "Open");
        if (h != ~0ULL)
            return h;
    }
    return g_origOpen(self, fileName, readOnly);
}

static uint64_t Hook_OpenBulk(void* self, const char* fileName, uint64_t* ptr)
{
    DiagLogPath("Pack.OpenBulk", fileName);
    OverrideEntry entry;
    uint32_t hash = 0;
    if (TryLookupByPath(fileName, entry, hash))
    {
        uint64_t h = OpenOverrideHandle(entry, hash, "OpenBulk");
        if (h != ~0ULL)
        {
            if (ptr)
                *ptr = 0;
            return h;
        }
    }
    return g_origOpenBulk(self, fileName, ptr);
}

static uint64_t Hook_OpenBulkWrap(void* self, const char* fileName, uint64_t* ptr, void* ov)
{
    DiagLogPath("Pack.OpenBulkWrap", fileName);
    OverrideEntry entry;
    uint32_t hash = 0;
    if (TryLookupByPath(fileName, entry, hash))
    {
        uint64_t h = OpenOverrideHandle(entry, hash, "OpenBulkWrap");
        if (h != ~0ULL)
        {
            if (ptr)
                *ptr = 0;
            return h;
        }
    }
    return g_origOpenBulkWrap(self, fileName, ptr, ov);
}

static uint32_t Hook_Read(void* self, uint64_t handle, void* buffer, uint32_t toRead)
{
    if (IsOurHandle(handle))
    {
        std::lock_guard<std::mutex> lock(g_handleMutex);
        auto it = g_openHandles.find(handle);
        if (it == g_openHandles.end() || !buffer)
            return 0;
        auto& vf = it->second;
        if (vf.cursor >= vf.data.size())
            return 0;
        uint64_t avail = vf.data.size() - vf.cursor;
        uint32_t n = (toRead < avail) ? toRead : static_cast<uint32_t>(avail);
        std::memcpy(buffer, vf.data.data() + vf.cursor, n);
        vf.cursor += n;
        return n;
    }
    return g_origRead(self, handle, buffer, toRead);
}

static std::atomic<uint32_t> g_readBulkLogCount{0};

static uint32_t ReadBulkCommon(uint64_t handle, uint64_t ptr, void* buffer, uint32_t toRead, const char* via)
{
    std::lock_guard<std::mutex> lock(g_handleMutex);
    auto it = g_openHandles.find(handle);
    if (it == g_openHandles.end() || !buffer)
        return 0;
    auto& vf = it->second;
    if (ptr >= vf.data.size())
        return 0;
    uint64_t avail = vf.data.size() - ptr;
    uint32_t n = (toRead < avail) ? toRead : static_cast<uint32_t>(avail);
    std::memcpy(buffer, vf.data.data() + ptr, n);
    if (g_readBulkLogCount.fetch_add(1) < 10)
    {
        Log("READ %s 0x%08X: ptr=%llu toRead=%u size=%zu -> returned=%u",
            via, vf.hash, static_cast<unsigned long long>(ptr), toRead, vf.data.size(), n);
    }
    return n;
}

static uint32_t Hook_ReadBulk(void* self, uint64_t handle, uint64_t ptr, void* buffer, uint32_t toRead)
{
    if (IsOurHandle(handle))
        return ReadBulkCommon(handle, ptr, buffer, toRead, "ReadBulk");
    return g_origReadBulk(self, handle, ptr, buffer, toRead);
}

static uint32_t Hook_ReadBulkOverlapped(void* self, uint64_t handle, uint64_t ptr, void* buffer, uint32_t toRead)
{
    if (IsOurHandle(handle))
        return ReadBulkCommon(handle, ptr, buffer, toRead, "ReadBulkOverlapped");
    return g_origReadBulkOverlapped(self, handle, ptr, buffer, toRead);
}

static uint64_t SeekCommon(uint64_t handle, int64_t distance, uint32_t method)
{
    std::lock_guard<std::mutex> lock(g_handleMutex);
    auto it = g_openHandles.find(handle);
    if (it == g_openHandles.end())
        return ~0ULL;
    auto& vf = it->second;
    int64_t base = 0;
    if (method == 1)
        base = static_cast<int64_t>(vf.cursor);
    else if (method == 2)
        base = static_cast<int64_t>(vf.data.size());
    int64_t next = base + distance;
    if (next < 0)
        next = 0;
    if (static_cast<uint64_t>(next) > vf.data.size())
        next = static_cast<int64_t>(vf.data.size());
    vf.cursor = static_cast<uint64_t>(next);
    return vf.cursor;
}

static uint32_t Hook_Seek(void* self, uint64_t handle, int32_t distance, uint32_t method)
{
    if (IsOurHandle(handle))
        return static_cast<uint32_t>(SeekCommon(handle, distance, method));
    return g_origSeek(self, handle, distance, method);
}

static uint64_t Hook_SeekLong(void* self, uint64_t handle, int64_t distance, uint32_t method)
{
    if (IsOurHandle(handle))
        return SeekCommon(handle, distance, method);
    return g_origSeekLong(self, handle, distance, method);
}

static int32_t CloseCommon(uint64_t handle)
{
    std::lock_guard<std::mutex> lock(g_handleMutex);
    g_openHandles.erase(handle);
    return 0;
}

static int32_t Hook_Close(void* self, uint64_t handle)
{
    if (IsOurHandle(handle))
        return CloseCommon(handle);
    return g_origClose(self, handle);
}

static int32_t Hook_CloseBulk(void* self, uint64_t handle)
{
    if (IsOurHandle(handle))
        return CloseCommon(handle);
    return g_origCloseBulk(self, handle);
}

static int32_t Hook_CloseBulkOverlapped(void* self, uint64_t handle)
{
    if (IsOurHandle(handle))
        return CloseCommon(handle);
    return g_origCloseBulkOverlapped(self, handle);
}

static int Hook_GetFileLength(void* self, uint64_t handle)
{
    if (IsOurHandle(handle))
    {
        std::lock_guard<std::mutex> lock(g_handleMutex);
        auto it = g_openHandles.find(handle);
        return (it != g_openHandles.end()) ? static_cast<int>(it->second.data.size()) : 0;
    }
    return g_origGetFileLength(self, handle);
}

static uint64_t Hook_GetFileLengthU64(void* self, uint64_t handle)
{
    if (IsOurHandle(handle))
    {
        std::lock_guard<std::mutex> lock(g_handleMutex);
        auto it = g_openHandles.find(handle);
        return (it != g_openHandles.end()) ? static_cast<uint64_t>(it->second.data.size()) : 0;
    }
    return g_origGetFileLengthU64(self, handle);
}

static uint64_t Hook_GetFileLengthLong(void* self, const char* fileName)
{
    OverrideEntry entry;
    uint32_t hash = 0;
    if (TryLookupByPath(fileName, entry, hash))
        return entry.size;
    return g_origGetFileLengthLong(self, fileName);
}

static bool Hook_ReadFull(void* self, uint64_t handle, void* buffer, uint32_t length)
{
    if (IsOurHandle(handle))
    {
        uint32_t n = Hook_Read(self, handle, buffer, length);
        return n == length;
    }
    return g_origReadFull(self, handle, buffer, length);
}

static int32_t Hook_GetResourceVersion(void* self, const char* fileName, ResourceFlags* flags)
{
    DiagLogPath("Pack.GetResourceVersion", fileName);
    OverrideEntry entry;
    uint32_t hash = 0;
    if (TryLookupByPath(fileName, entry, hash))
    {
        uint32_t hdr[4] = {0x38435352u, 0x00001F05u, 0u, 0x00000005u};
        ReadRsc8Header(entry.path, hdr);
        if (flags)
        {
            flags->magic = hdr[0];
            flags->version = hdr[1];
            flags->virtPages = hdr[2];
            flags->physPages = hdr[3];
            flags->fileSize = entry.size;
            flags->fileTime = 0;
        }
        return static_cast<int32_t>(hdr[1] & 0xFFu);
    }
    return g_origGetResourceVersion(self, fileName, flags);
}

// ---------------------------------------------------------------------------
// 5. Pattern Scanner & VTable Installer
// ---------------------------------------------------------------------------
static uintptr_t FindFiPackfileVtable(uintptr_t base, size_t imageSize)
{
    // CitizenFX rage-device-rdr3 signature:
    // "48 63 FA 48 89 01 48 8B D9 48 8D 0D" -> rel32 at -4 points to fiPackfile vtable
    static const uint8_t pat[] = {0x48, 0x63, 0xFA, 0x48, 0x89, 0x01, 0x48, 0x8B, 0xD9, 0x48, 0x8D, 0x0D};
    const uint8_t* mem = reinterpret_cast<const uint8_t*>(base);

    // Scan executable/readable sections safely via VirtualQuery
    uintptr_t addr = base;
    uintptr_t end = base + imageSize;
    while (addr < end)
    {
        MEMORY_BASIC_INFORMATION mbi = {};
        if (!VirtualQuery(reinterpret_cast<LPCVOID>(addr), &mbi, sizeof(mbi)))
            break;
        uintptr_t regionEnd = reinterpret_cast<uintptr_t>(mbi.BaseAddress) + mbi.RegionSize;
        bool readable = (mbi.State == MEM_COMMIT) &&
                        !(mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) &&
                        (mbi.Protect & (PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_READONLY | PAGE_READWRITE));
        if (readable && mbi.RegionSize >= sizeof(pat) + 16)
        {
            const uint8_t* p = reinterpret_cast<const uint8_t*>(mbi.BaseAddress);
            size_t limit = mbi.RegionSize - sizeof(pat);
            for (size_t i = 4; i < limit; ++i)
            {
                if (p[i] == pat[0] && std::memcmp(p + i, pat, sizeof(pat)) == 0)
                {
                    int32_t rel32 = *reinterpret_cast<const int32_t*>(p + i - 4);
                    uintptr_t vtable = reinterpret_cast<uintptr_t>(p + i) + rel32;
                    if (vtable >= base && vtable < end - 55 * sizeof(uintptr_t))
                    {
                        return vtable;
                    }
                }
            }
        }
        if (regionEnd <= addr)
            break;
        addr = regionEnd;
    }
    return 0;
}

static uintptr_t FindFiPackfile8Vtable(uintptr_t vtPf7, uintptr_t base, size_t imageSize)
{
    const uintptr_t* p7 = reinterpret_cast<const uintptr_t*>(vtPf7);
    uintptr_t s7 = p7[7];
    uintptr_t s8 = p7[8];
    uintptr_t s11 = p7[11];

    uintptr_t scanStart = vtPf7 + 0x100;
    uintptr_t scanEnd = vtPf7 + 0x2000;
    if (scanEnd > base + imageSize - 55 * sizeof(uintptr_t))
        scanEnd = base + imageSize - 55 * sizeof(uintptr_t);

    for (uintptr_t addr = scanStart; addr < scanEnd; addr += sizeof(uintptr_t))
    {
        const uintptr_t* cand = reinterpret_cast<const uintptr_t*>(addr);
        if (cand[7] == s7 && cand[8] == s8 && cand[11] == s11 &&
            cand[3] != s7 && cand[4] != s7 && cand[5] != s7)
        {
            return addr;
        }
    }
    return 0;
}

static void LoadOverrideIndex(const std::wstring& yldbDir)
{
    std::wstring pattern = yldbDir + L"\\*.yldb";
    WIN32_FIND_DATAW ffd = {};
    HANDLE hFind = FindFirstFileW(pattern.c_str(), &ffd);
    if (hFind == INVALID_HANDLE_VALUE)
        return;

    do
    {
        if (ffd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)
            continue;
        std::wstring wname(ffd.cFileName);
        if (wname.size() < 6)
            continue;

        // Convert ASCII stem
        std::string stem;
        stem.reserve(wname.size() - 5);
        for (size_t i = 0; i < wname.size() - 5; ++i)
            stem.push_back(static_cast<char>(wname[i] & 0x7F));

        uint32_t hash = 0;
        if (!ParseHexHash8(stem.c_str(), stem.size(), hash))
            hash = JoaatLower(stem.c_str(), stem.size());

        std::wstring fullPath = yldbDir + L"\\" + wname;
        OverrideEntry entry;
        entry.path = fullPath;
        entry.size = (static_cast<uint64_t>(ffd.nFileSizeHigh) << 32) | ffd.nFileSizeLow;
        g_yldbOverrides[hash] = std::move(entry);
    } while (FindNextFileW(hFind, &ffd));

    FindClose(hFind);
}

static bool InstallVtableHooks(uintptr_t vtableAddr, bool isPackfile8)
{
    uintptr_t* vt = reinterpret_cast<uintptr_t*>(vtableAddr);
    size_t slotCount = isPackfile8 ? 90 : 55;
    DWORD oldProt = 0;
    if (!VirtualProtect(vt, slotCount * sizeof(uintptr_t), PAGE_READWRITE, &oldProt))
    {
        Log("ERROR: VirtualProtect failed on fiPackfile vtable (err=%lu)", GetLastError());
        return false;
    }

    auto swapSlot = [&](size_t idx, void* hookFn, auto& origOut) {
        origOut = reinterpret_cast<decltype(origOut)>(vt[idx]);
        vt[idx] = reinterpret_cast<uintptr_t>(hookFn);
    };

    swapSlot(1,  reinterpret_cast<void*>(&Hook_OpenFlags),          g_origOpenFlags);
    swapSlot(2,  reinterpret_cast<void*>(&Hook_OpenHash),           g_origOpenHash);
    swapSlot(3,  reinterpret_cast<void*>(&Hook_OpenHashExt),        g_origOpenHashExt);
    swapSlot(4,  reinterpret_cast<void*>(&Hook_Open),               g_origOpen);
    swapSlot(5,  reinterpret_cast<void*>(&Hook_OpenBulk),           g_origOpenBulk);
    swapSlot(6,  reinterpret_cast<void*>(&Hook_OpenBulkWrap),       g_origOpenBulkWrap);
    swapSlot(10, reinterpret_cast<void*>(&Hook_Read),               g_origRead);
    swapSlot(12, reinterpret_cast<void*>(&Hook_ReadBulk),           g_origReadBulk);
    swapSlot(13, reinterpret_cast<void*>(&Hook_ReadBulkOverlapped), g_origReadBulkOverlapped);
    swapSlot(16, reinterpret_cast<void*>(&Hook_Seek),               g_origSeek);
    swapSlot(17, reinterpret_cast<void*>(&Hook_SeekLong),           g_origSeekLong);
    swapSlot(18, reinterpret_cast<void*>(&Hook_Close),              g_origClose);
    swapSlot(19, reinterpret_cast<void*>(&Hook_CloseBulk),          g_origCloseBulk);
    swapSlot(20, reinterpret_cast<void*>(&Hook_CloseBulkOverlapped), g_origCloseBulkOverlapped);
    swapSlot(21, reinterpret_cast<void*>(&Hook_GetFileLength),      g_origGetFileLength);
    swapSlot(22, reinterpret_cast<void*>(&Hook_GetFileLengthU64),   g_origGetFileLengthU64);
    swapSlot(32, reinterpret_cast<void*>(&Hook_GetFileLengthLong),  g_origGetFileLengthLong);
    swapSlot(47, reinterpret_cast<void*>(&Hook_ReadFull),           g_origReadFull);
    swapSlot(49, reinterpret_cast<void*>(&Hook_GetResourceVersion), g_origGetResourceVersion);
    if (isPackfile8)
    {
        swapSlot(78, reinterpret_cast<void*>(&Hook_OpenBulkByIndex), g_origOpenBulkByIndex);
        swapSlot(80, reinterpret_cast<void*>(&Hook_GetEntryCount),   g_origGetEntryCount);
    }

    DWORD dummy = 0;
    VirtualProtect(vt, slotCount * sizeof(uintptr_t), oldProt, &dummy);
    Log("OK: fiPackfile%s vtable hooked cleanly at 0x%llX (%s).",
        isPackfile8 ? "8" : "",
        static_cast<unsigned long long>(vtableAddr),
        isPackfile8 ? "21 VFS+Streaming slots active" : "19 VFS slots active");
    return true;
}

static DWORD WINAPI InitThread(LPVOID)
{
    wchar_t exePath[MAX_PATH] = {};
    if (!GetModuleFileNameW(nullptr, exePath, MAX_PATH))
        return 0;

    std::wstring exeStr(exePath);
    size_t slash = exeStr.find_last_of(L"\\/");
    if (slash == std::wstring::npos)
        return 0;

    std::wstring exeName = exeStr.substr(slash + 1);
    std::wstring exeDir = exeStr.substr(0, slash);

    // Only activate inside RDR2.exe (ignore Rockstar Launcher helper processes)
    if (_wcsicmp(exeName.c_str(), L"RDR2.exe") != 0)
        return 0;

    std::wstring patchRoot = exeDir + L"\\replikai_turkce";
    std::wstring yldbDir = patchRoot + L"\\yldb";
    DWORD attr = GetFileAttributesW(yldbDir.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES || !(attr & FILE_ATTRIBUTE_DIRECTORY))
        return 0;

    g_logPath = patchRoot + L"\\vfs.log";
    // Truncate log at each launch
    if (FILE* fp = _wfopen(g_logPath.c_str(), L"w"))
        std::fclose(fp);

    Log("ReplikAI Studio Open-Source RDR 2 VFS Redirector started.");
    LoadOverrideIndex(yldbDir);
    Log("Indexed %zu compiled Turkish .yldb files.", g_yldbOverrides.size());
    if (g_yldbOverrides.empty())
        return 0;

    HMODULE hMain = GetModuleHandleW(nullptr);
    MODULEINFO mi = {};
    if (!GetModuleInformation(GetCurrentProcess(), hMain, &mi, sizeof(mi)))
    {
        Log("ERROR: GetModuleInformation failed.");
        return 0;
    }

    uintptr_t base = reinterpret_cast<uintptr_t>(mi.lpBaseOfDll);
    size_t imageSize = mi.SizeOfImage;
    Log("RDR2.exe base=0x%llX size=0x%zX. Waiting for unpack...",
        static_cast<unsigned long long>(base), imageSize);

    // Poll up to 45 seconds for Arxan unpack to finish
    for (int attempt = 0; attempt < 900; ++attempt)
    {
        uintptr_t vtPf7 = FindFiPackfileVtable(base, imageSize);
        if (vtPf7 != 0)
        {
            uintptr_t vtPf8 = FindFiPackfile8Vtable(vtPf7, base, imageSize);
            if (vtPf8 != 0)
            {
                Log("Found fiPackfile (RPF7)=0x%llX -> fiPackfile8 (RPF8)=0x%llX",
                    static_cast<unsigned long long>(vtPf7),
                    static_cast<unsigned long long>(vtPf8));
                InstallVtableHooks(vtPf8, true);
                return 0;
            }
            Log("WARN: fiPackfile8 not found near 0x%llX, falling back to fiPackfile.",
                static_cast<unsigned long long>(vtPf7));
            InstallVtableHooks(vtPf7, false);
            return 0;
        }
        Sleep(50);
    }

    Log("WARN: Timed out waiting for fiPackfile vtable pattern.");
    return 0;
}

} // namespace replikai

BOOL APIENTRY DllMain(HMODULE hModule, DWORD ulReason, LPVOID)
{
    if (ulReason == DLL_PROCESS_ATTACH)
    {
        DisableThreadLibraryCalls(hModule);
        // Do NOT call LoadLibraryW inside DllMain (avoids Windows Loader Lock deadlock);
        // ResolveVersionProc loads System32\version.dll lazily on first API call.
        HANDLE hThread = CreateThread(nullptr, 0, replikai::InitThread, nullptr, 0, nullptr);
        if (hThread)
            CloseHandle(hThread);
    }
    return TRUE;
}
