using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;

namespace RageRpf8Cli
{
    public sealed class Tfit2Block
    {
        public ulong[] Masks;
        public int Xor;
    }

    public sealed class Tfit2Round
    {
        public ulong[] Lookup;
        public Tfit2Block[] Blocks;
    }

    public sealed class Tfit2Keys
    {
        private const string Alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz!#$%&()*+-;<=>?@^_`{|}~";
        private const uint Factor = 0x9E3779B1u;

        public Dictionary<ushort, ulong[]> Keys { get; } = new Dictionary<ushort, ulong[]>();
        public ulong[] Init;
        public Tfit2Round[] Rounds;
        public ulong[] Masks;
        public byte[] End;
        public byte[] Xor;
        public byte[] Iv;

        private static readonly ulong[] Crc64Table = BuildCrc64Table();

        private static ulong[] BuildCrc64Table()
        {
            var table = new ulong[256];
            for (ulong i = 0; i < 256; i++)
            {
                ulong crc = i;
                for (int b = 0; b < 8; b++)
                    crc = (crc >> 1) ^ (0xC96C5795D7870F42UL & (0UL - (crc & 1UL)));
                table[i] = crc;
            }
            return table;
        }

        public static byte[] DecodeId(string id)
        {
            byte[] res = new byte[16];
            for (int c = 0; c < 4; c++)
            {
                uint n = 0;
                for (int i = 0; i < 5; i++)
                {
                    int pos = Alphabet.IndexOf(id[c * 5 + i]);
                    if (pos < 0) throw new InvalidDataException("Invalid base85 character in ID: " + id);
                    n = unchecked(n * 85u + (uint)pos);
                }
                res[c * 4 + 0] = (byte)(n >> 24);
                res[c * 4 + 1] = (byte)(n >> 16);
                res[c * 4 + 2] = (byte)(n >> 8);
                res[c * 4 + 3] = (byte)(n & 0xFF);
            }
            return res;
        }

        public static byte[] Fingerprint(ReadOnlySpan<byte> bytes)
        {
            uint hash = 0;
            ulong crc = ulong.MaxValue;
            for (int i = 0; i < bytes.Length; i++)
            {
                byte b = bytes[i];
                hash = unchecked((hash + b) * Factor);
                crc = (crc >> 8) ^ Crc64Table[(crc ^ b) & 0xFF];
            }
            crc = ~crc;
            byte[] id = new byte[16];
            BitConverter.TryWriteBytes(id.AsSpan(0, 4), (uint)bytes.Length);
            BitConverter.TryWriteBytes(id.AsSpan(4, 4), hash);
            BitConverter.TryWriteBytes(id.AsSpan(8, 8), crc);
            return id;
        }

        private static string FpKey(byte[] fp) => Convert.ToHexString(fp);

        private static uint PowU32(uint baseVal, uint exp)
        {
            uint result = 1;
            uint b = baseVal;
            uint e = exp;
            while (e > 0)
            {
                if ((e & 1u) != 0) result = unchecked(result * b);
                b = unchecked(b * b);
                e >>= 1;
            }
            return result;
        }

        public static List<byte[]> GetAllTargetIds()
        {
            var list = new List<byte[]>(Rdr2Ids.KeyIds.Length + Rdr2Ids.ContextIds.Length + 1);
            foreach (var k in Rdr2Ids.KeyIds) list.Add(DecodeId(k));
            foreach (var c in Rdr2Ids.ContextIds) list.Add(DecodeId(c));
            list.Add(DecodeId(Rdr2Ids.IvId));
            return list;
        }

        public static int ScanBufferForSecrets(byte[] data, List<byte[]> ids, ConcurrentDictionary<string, byte[]> foundMap)
        {
            var bySize = new Dictionary<int, Dictionary<uint, List<byte[]>>>();
            foreach (var id in ids)
            {
                string fk = FpKey(id);
                if (foundMap.ContainsKey(fk)) continue;
                int size = (int)BitConverter.ToUInt32(id, 0);
                uint hash = BitConverter.ToUInt32(id, 4);
                if (!bySize.TryGetValue(size, out var hmap))
                {
                    hmap = new Dictionary<uint, List<byte[]>>();
                    bySize[size] = hmap;
                }
                if (!hmap.TryGetValue(hash, out var list))
                {
                    list = new List<byte[]>();
                    hmap[hash] = list;
                }
                list.Add(id);
            }

            Parallel.ForEach(bySize, kv =>
            {
                int size = kv.Key;
                var wanted = kv.Value;
                if (size <= 0 || size > data.Length) return;

                uint factorPow = PowU32(Factor, (uint)size);
                uint hash = 0;
                for (int i = 0; i < size; i++)
                    hash = unchecked((hash + data[i]) * Factor);

                int limit = data.Length - size;
                int remaining = wanted.Count;
                for (int start = 0; start <= limit; start++)
                {
                    if (wanted.TryGetValue(hash, out var candidates))
                    {
                        var span = data.AsSpan(start, size);
                        byte[] fp = Fingerprint(span);
                        foreach (var cand in candidates)
                        {
                            if (fp.AsSpan().SequenceEqual(cand))
                            {
                                foundMap.TryAdd(FpKey(fp), span.ToArray());
                                wanted.Remove(hash);
                                remaining--;
                                break;
                            }
                        }
                        if (remaining <= 0) break;
                    }
                    if (start < limit)
                    {
                        hash = unchecked((hash - data[start] * factorPow + data[start + size]) * Factor);
                    }
                }
            });

            return foundMap.Count;
        }

        public static (int foundCount, int totalCount, bool complete) ExtractFromExeFile(string exePath, string outSecretsPath)
        {
            var ids = GetAllTargetIds();
            var foundMap = new ConcurrentDictionary<string, byte[]>();
            byte[] data = File.ReadAllBytes(exePath);
            ScanBufferForSecrets(data, ids, foundMap);
            return SaveIfComplete(foundMap, ids.Count, outSecretsPath);
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct MEMORY_BASIC_INFORMATION
        {
            public IntPtr BaseAddress;
            public IntPtr AllocationBase;
            public uint AllocationProtect;
            public ushort PartitionId;
            public IntPtr RegionSize;
            public uint State;
            public uint Protect;
            public uint Type;
        }

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern IntPtr OpenProcess(uint dwDesiredAccess, bool bInheritHandle, int dwProcessId);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool CloseHandle(IntPtr hObject);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern UIntPtr VirtualQueryEx(IntPtr hProcess, IntPtr lpAddress, out MEMORY_BASIC_INFORMATION lpBuffer, UIntPtr dwLength);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool ReadProcessMemory(IntPtr hProcess, IntPtr lpBaseAddress, byte[] lpBuffer, IntPtr nSize, out IntPtr lpNumberOfBytesRead);

        public static (int foundCount, int totalCount, bool complete) ExtractFromRunningProcess(string outSecretsPath)
        {
            var procs = Process.GetProcessesByName("RDR2");
            if (procs.Length == 0)
                throw new InvalidOperationException("RDR2.exe çalışmıyor. Canlı bellek anahtar taraması için RDR 2'yi ana menüye kadar açın.");

            var ids = GetAllTargetIds();
            var foundMap = new ConcurrentDictionary<string, byte[]>();
            // Pre-populate context tables from RDR2.exe on disk if available so live RAM scan only searches for 288-byte keys!
            try
            {
                string exePath = procs[0].MainModule?.FileName;
                if (!string.IsNullOrEmpty(exePath) && File.Exists(exePath))
                {
                    ScanBufferForSecrets(File.ReadAllBytes(exePath), ids, foundMap);
                }
            }
            catch { }
            const uint PROCESS_VM_READ = 0x0010;
            const uint PROCESS_QUERY_INFORMATION = 0x0400;
            const uint MEM_COMMIT = 0x1000;
            const uint PAGE_GUARD = 0x100;
            const uint PAGE_NOACCESS = 0x01;

            IntPtr hProc = OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_INFORMATION, false, procs[0].Id);
            if (hProc == IntPtr.Zero)
                throw new UnauthorizedAccessException("RDR2.exe bellek okumasına erişilemedi (Yönetici izni gerekebilir).");

            try
            {
                long addr = 0;
                long maxAddr = 0x7FFFFFFFFFFFL;
                while (addr < maxAddr && foundMap.Count < ids.Count)
                {
                    UIntPtr q = VirtualQueryEx(hProc, (IntPtr)addr, out MEMORY_BASIC_INFORMATION mbi, (UIntPtr)Marshal.SizeOf<MEMORY_BASIC_INFORMATION>());
                    if (q == UIntPtr.Zero) break;

                    long regionSize = mbi.RegionSize.ToInt64();
                    if (regionSize <= 0) break;

                    bool readable = mbi.State == MEM_COMMIT
                        && (mbi.Protect & PAGE_GUARD) == 0
                        && (mbi.Protect & PAGE_NOACCESS) == 0
                        && regionSize <= 2L * 1024 * 1024 * 1024;

                    if (readable)
                    {
                        const long CHUNK = 32L * 1024 * 1024;
                        const long OVERLAP = 4096L;
                        for (long off = 0; off < regionSize; off += (CHUNK - OVERLAP))
                        {
                            long toRead = Math.Min(CHUNK, regionSize - off);
                            byte[] buf = new byte[toRead];
                            if (ReadProcessMemory(hProc, (IntPtr)(mbi.BaseAddress.ToInt64() + off), buf, (IntPtr)toRead, out IntPtr read) && read.ToInt64() > 0)
                            {
                                if (read.ToInt64() < buf.Length)
                                    Array.Resize(ref buf, (int)read.ToInt64());
                                ScanBufferForSecrets(buf, ids, foundMap);
                            }
                            if (off + toRead >= regionSize) break;
                        }
                    }

                    long next = mbi.BaseAddress.ToInt64() + regionSize;
                    if (next <= addr) break;
                    addr = next;
                }
            }
            finally
            {
                CloseHandle(hProc);
            }

            return SaveIfComplete(foundMap, ids.Count, outSecretsPath);
        }

        private static (int foundCount, int totalCount, bool complete) SaveIfComplete(
            ConcurrentDictionary<string, byte[]> foundMap,
            int totalCount,
            string outSecretsPath)
        {
            using var ms = new MemoryStream();
            using var bw = new BinaryWriter(ms);
            foreach (var bytes in foundMap.Values)
            {
                bw.Write((uint)bytes.Length);
                bw.Write(bytes);
            }
            byte[] store = ms.ToArray();
            try
            {
                var parsed = FromStore(store);
                if (parsed.Keys.Count >= 150)
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(outSecretsPath));
                    File.WriteAllBytes(outSecretsPath, store);
                    return (foundMap.Count, totalCount, true);
                }
            }
            catch
            {
                // Incomplete set
            }
            return (foundMap.Count, totalCount, false);
        }

        private static ulong[] ToUlongArray(byte[] data)
        {
            int count = data.Length / 8;
            var arr = new ulong[count];
            Buffer.BlockCopy(data, 0, arr, 0, count * 8);
            return arr;
        }

        public static Tfit2Keys Load(string path) => FromStore(File.ReadAllBytes(path));

        public static Tfit2Keys FromStore(byte[] data)
        {
            var store = new Dictionary<string, byte[]>();
            int pos = 0;
            while (pos < data.Length)
            {
                if (pos + 4 > data.Length) throw new InvalidDataException("Truncated RDR2 secret length.");
                int size = (int)BitConverter.ToUInt32(data, pos);
                pos += 4;
                if (size <= 0 || size > 32768 || pos + size > data.Length)
                    throw new InvalidDataException($"Invalid RDR2 secret size {size}.");
                byte[] chunk = new byte[size];
                Buffer.BlockCopy(data, pos, chunk, 0, size);
                pos += size;
                store[FpKey(Fingerprint(chunk))] = chunk;
            }

            byte[] GetRequired(string id)
            {
                string fk = FpKey(DecodeId(id));
                if (!store.TryGetValue(fk, out var b))
                    throw new InvalidDataException($"Missing RDR2 TFIT2 secret {id}");
                return b;
            }

            var tk = new Tfit2Keys();
            for (int i = 0; i < Rdr2Ids.KeyIds.Length; i++)
            {
                string fk = FpKey(DecodeId(Rdr2Ids.KeyIds[i]));
                if (store.TryGetValue(fk, out var kb))
                {
                    ushort tag = i switch
                    {
                        163 => 0xC0,
                        164 => 0xC5,
                        165 => 0xC6,
                        _ => (ushort)i
                    };
                    tk.Keys[tag] = ToUlongArray(kb);
                }
            }

            int ci = 0;
            byte[] NextCtx() => GetRequired(Rdr2Ids.ContextIds[ci++]);

            tk.Init = ToUlongArray(NextCtx());
            tk.Rounds = new Tfit2Round[17];
            for (int r = 0; r < 17; r++)
            {
                ulong[] lookup = ToUlongArray(NextCtx());
                var blocks = new Tfit2Block[16];
                for (int b = 0; b < 16; b++)
                {
                    ulong[] masks = ToUlongArray(NextCtx());
                    int xorVal = (int)BitConverter.ToUInt32(NextCtx(), 0);
                    if (xorVal < 0 || xorVal >= 4096)
                        throw new InvalidDataException("Invalid TFIT2 round xor.");
                    blocks[b] = new Tfit2Block { Masks = masks, Xor = xorVal };
                }
                tk.Rounds[r] = new Tfit2Round { Lookup = lookup, Blocks = blocks };
            }

            tk.Masks = ToUlongArray(NextCtx());
            tk.End = NextCtx();
            tk.Xor = NextCtx();
            tk.Iv = GetRequired(Rdr2Ids.IvId);
            if (tk.Iv.Length != 16) throw new InvalidDataException("Invalid RDR2 IV length.");
            return tk;
        }

        public void Decrypt(ushort tag, byte[] data)
        {
            DecryptRanges(tag, data, new List<(int, int)> { (0, data.Length) });
        }

        public void DecryptRanges(ushort tag, byte[] data, List<(int start, int end)> ranges)
        {
            if (tag == 0xFF) return;
            if (!Keys.TryGetValue(tag, out ulong[] key))
                throw new KeyNotFoundException($"RDR2 TFIT2 key 0x{tag:X2} missing.");

            byte[] iv = (byte[])Iv.Clone();
            byte[] ct = new byte[16];

            foreach (var (start, end) in ranges)
            {
                int len = end - start;
                int blocks = len / 16;
                for (int b = 0; b < blocks; b++)
                {
                    int off = start + b * 16;
                    Buffer.BlockCopy(data, off, ct, 0, 16);
                    byte[] plain = DecryptBlock(key, ct);
                    for (int i = 0; i < 16; i++)
                        data[off + i] = (byte)(plain[i] ^ iv[i]);
                    Buffer.BlockCopy(ct, 0, iv, 0, 16);
                }
            }
        }

        private static readonly int[] MixTable = { 0, 1, 1, 0, 0, 0, 1, 1, 1, 0, 0, 1, 1, 1, 0, 0 };

        private static void SplatHalf(ulong word, ulong[] dst)
        {
            for (int i = 0; i < 8; i++)
            {
                byte b = (byte)((word >> ((7 - i) * 8)) & 0xFF);
                dst[i] = 0x0101010101010101UL * b;
            }
        }

        private byte[] DecryptBlock(ulong[] key, byte[] data)
        {
            ulong s0 = 0, s1 = 0;
            for (int i = 0; i < 8; i++) s0 ^= Init[i * 256 + data[i]];
            for (int i = 8; i < 16; i++) s1 ^= Init[i * 256 + data[i]];

            ulong[] h0 = new ulong[8];
            ulong[] h1 = new ulong[8];

            for (int ri = 0; ri < 17; ri++)
            {
                SplatHalf(s0, h0);
                SplatHalf(s1, h1);
                s0 = key[(ri + 1) * 2];
                s1 = key[(ri + 1) * 2 + 1];
                var round = Rounds[ri];

                for (int i = 0; i < 16; i++)
                {
                    ulong[] half = (ri < 2 || ri == 16)
                        ? (i < 8 ? h0 : h1)
                        : (MixTable[i] == 0 ? h0 : h1);

                    var blk = round.Blocks[i];
                    ulong lo = 0, hi = 0;
                    for (int j = 0; j < 8; j++)
                    {
                        lo ^= blk.Masks[8 + j] & half[j];
                        hi ^= blk.Masks[j] & half[j];
                    }
                    lo ^= lo >> 1;
                    lo ^= lo >> 2;
                    lo ^= lo >> 4;
                    lo &= 0x0101010101010101UL;
                    lo |= lo >> 7;
                    lo |= lo >> 14;
                    lo |= lo >> 28;

                    hi ^= hi << 1;
                    hi ^= hi >> 2;
                    hi ^= hi >> 4;
                    hi &= 0x0202020202020202UL;
                    hi |= hi << 7;
                    hi |= hi >> 14;

                    int idx = ((int)((lo & 0xFFUL) ^ (hi & 0xF00UL))) ^ blk.Xor;
                    if (i < 8) s0 ^= round.Lookup[idx];
                    else s1 ^= round.Lookup[idx];
                }
            }

            SplatHalf(s0, h0);
            SplatHalf(s1, h1);
            byte[] outBytes = new byte[16];
            for (int i = 0; i < 16; i++)
            {
                ulong[] half = i < 8 ? h0 : h1;
                ulong v = 0;
                for (int j = 0; j < 8; j++)
                    v ^= Masks[i * 8 + j] & half[j];
                v ^= v >> 1;
                v ^= v >> 2;
                v ^= v >> 4;
                v &= 0x0101010101010101UL;
                v |= v >> 7;
                v |= v >> 14;
                v |= v >> 28;
                outBytes[i] = End[i * 256 + (((byte)v) ^ Xor[i])];
            }
            return outBytes;
        }
    }
}
