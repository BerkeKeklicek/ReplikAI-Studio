using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Runtime.InteropServices;

namespace RageRpf8Cli
{
    public sealed class Rpf8Entry
    {
        public ulong A;
        public ulong B;
        public ulong C;
        public uint NameHash => (uint)(A & 0xFFFFFFFFUL);
        public byte CipherConfig => (byte)((A >> 32) & 0xFF);
        public byte CipherTag => (byte)((A >> 40) & 0xFF);
        public byte ExtId => (byte)((A >> 48) & 0xFF);
        public bool IsResource => (A & (1UL << 56)) != 0;
        public bool HasSignature => (A & (1UL << 57)) != 0;

        public long DiskSize => (long)((B & 0xFFFFFFFUL) << 4);
        public long Offset => (long)(((B >> 28) & 0x7FFFFFFFUL) << 4);
        public byte Compressor => (byte)(B >> 59);

        public long UncompressedSize => IsResource
            ? (long)((C & 0xFFFFFFF0UL) + ((C >> 32) & 0xFFFFFFF0UL))
            : (long)C;

        public string Extension => GetExtension(ExtId);
        public string DisplayName => $"{NameHash:x8}.{Extension}";

        private static readonly string[] BaseExts =
        {
            "rpf", "ymf", "ydr", "yft", "ydd", "ytd", "ybn", "ybd", "ypd", "ybs", "ysd", "ymt", "ysc", "ycs"
        };
        private static readonly string[] ExtraExts =
        {
            "mrf", "cut", "gfx", "ycd", "yld", "ypmd", "ypm", "yed", "ypt", "ymap", "ytyp", "ych",
            "yldb", "yjd", "yad", "ynv", "yhn", "ypl", "ynd", "yvr", "ywr", "ynh", "yfd", "yas"
        };

        public static string GetExtension(byte id)
        {
            if (id < BaseExts.Length) return BaseExts[id];
            int ex = id - 64;
            if (ex >= 0 && ex < ExtraExts.Length) return ExtraExts[ex];
            return "bin";
        }
    }

    public static class OodleNative
    {
        [UnmanagedFunctionPointer(CallingConvention.Winapi)]
        private delegate long OodleLZ_Decompress_Fn(
            byte[] compBuf, long compBufSize,
            byte[] rawBuf, long rawLen,
            int fuzzSafe, int checkCRC, int verbosity,
            IntPtr decBufBase, long decBufSize,
            IntPtr fpCallback, IntPtr callbackUserData,
            IntPtr decoderMemory, long decoderMemorySize,
            int threadPhase);

        private static IntPtr _libHandle = IntPtr.Zero;
        private static OodleLZ_Decompress_Fn _decompress;

        public static void LoadFromGameDir(string rdr2Dir)
        {
            if (_decompress != null) return;
            string dllPath = Path.Combine(rdr2Dir, "oo2core_5_win64.dll");
            if (!File.Exists(dllPath))
                throw new FileNotFoundException("Orijinal oo2core_5_win64.dll RDR 2 klasöründe bulunamadı: " + dllPath);
            _libHandle = NativeLibrary.Load(dllPath);
            IntPtr sym = NativeLibrary.GetExport(_libHandle, "OodleLZ_Decompress");
            _decompress = Marshal.GetDelegateForFunctionPointer<OodleLZ_Decompress_Fn>(sym);
        }

        public static byte[] Decompress(byte[] input, int uncompressedSize)
        {
            if (_decompress == null)
                throw new InvalidOperationException("OodleNative not initialized.");
            byte[] output = new byte[uncompressedSize];
            long res = _decompress(
                input, input.LongLength,
                output, uncompressedSize,
                1, 0, 0,
                IntPtr.Zero, 0,
                IntPtr.Zero, IntPtr.Zero,
                IntPtr.Zero, 0,
                0);
            if (res != uncompressedSize)
                throw new InvalidDataException($"OodleLZ_Decompress mismatch: expected {uncompressedSize}, got {res}");
            return output;
        }
    }

    public sealed class Rpf8Archive
    {
        public const uint RPF8_MAGIC = 0x52504638u; // 'RPF8'
        public const uint RSC8_MAGIC = 0x38435352u; // 'RSC8'

        public string Name { get; }
        public long BaseOffset { get; }
        public long ArchiveLength { get; }
        public ushort DecryptionTag { get; }
        public List<Rpf8Entry> Entries { get; } = new List<Rpf8Entry>();

        private Rpf8Archive(string name, long baseOffset, long length, ushort tag)
        {
            Name = name;
            BaseOffset = baseOffset;
            ArchiveLength = length;
            DecryptionTag = tag;
        }

        public static Rpf8Archive Parse(Stream stream, long baseOffset, long length, string name, Tfit2Keys keys)
        {
            if (length < 0x110) throw new InvalidDataException("RPF8 header truncated: " + name);
            stream.Position = baseOffset;
            byte[] hdr = new byte[16];
            ReadExact(stream, hdr, 0, 16);

            uint magic = BitConverter.ToUInt32(hdr, 0);
            if (magic != RPF8_MAGIC)
                throw new InvalidDataException($"Invalid RPF8 magic 0x{magic:X8} in {name}");

            uint count = BitConverter.ToUInt32(hdr, 4);
            ushort tag = BitConverter.ToUInt16(hdr, 12);
            ushort platform = BitConverter.ToUInt16(hdr, 14);
            if (platform != (ushort)'y')
                throw new InvalidDataException($"Unsupported RPF8 platform 0x{platform:X4} in {name}");

            long tocLen = (long)count * 24L;
            if (0x110L + tocLen > length)
                throw new InvalidDataException($"RPF8 TOC out of bounds in {name}");

            byte[] toc = new byte[tocLen];
            stream.Position = baseOffset + 0x110L;
            ReadExact(stream, toc, 0, (int)tocLen);

            if (tag != 0xFF)
                keys.Decrypt(tag, toc);

            var arch = new Rpf8Archive(name, baseOffset, length, tag);
            for (int i = 0; i < (int)count; i++)
            {
                int off = i * 24;
                var e = new Rpf8Entry
                {
                    A = BitConverter.ToUInt64(toc, off),
                    B = BitConverter.ToUInt64(toc, off + 8),
                    C = BitConverter.ToUInt64(toc, off + 16),
                };
                if (e.ExtId == 0xFE) continue;
                arch.Entries.Add(e);
            }
            return arch;
        }

        public byte[] ExtractEntry(Stream stream, Rpf8Entry e, Tfit2Keys keys)
        {
            long start = e.Offset;
            long raw = e.DiskSize;
            if (e.HasSignature) raw -= 0x100;
            if (e.IsResource)
            {
                start += 16;
                raw -= 16;
            }
            long uncompSize = e.UncompressedSize;
            long readLen = e.Compressor == 0 ? uncompSize : raw;
            if (readLen <= 0 || start + readLen > ArchiveLength)
                throw new InvalidDataException($"RPF8 entry {e.DisplayName} out of bounds.");

            byte[] input = new byte[readLen];
            stream.Position = BaseOffset + start;
            ReadExact(stream, input, 0, (int)readLen);

            if (e.CipherTag != 0xFF)
            {
                int chunk = e.IsResource
                    ? (e.Compressor != 0 ? 0x80000 : (int)uncompSize)
                    : (e.Compressor != 0 ? 0x2000 : 0x1000);
                var ranges = ComputeCipherRanges(e.CipherConfig, (int)raw, chunk);
                keys.DecryptRanges(e.CipherTag, input, ranges);
            }

            byte[] payload = Decompress(e.Compressor, input, (int)uncompSize);
            if (!e.IsResource) return payload;

            uint version = (uint)(((e.C & 0xFUL) << 4) | ((e.C >> 32) & 0xFUL));
            byte[] outBuf = new byte[16 + payload.Length];
            BitConverter.TryWriteBytes(outBuf.AsSpan(0, 4), RSC8_MAGIC);
            BitConverter.TryWriteBytes(outBuf.AsSpan(4, 4), version | 0x1F00u);
            BitConverter.TryWriteBytes(outBuf.AsSpan(8, 4), (uint)(e.C & 0xFFFFFFFFUL));
            BitConverter.TryWriteBytes(outBuf.AsSpan(12, 4), (uint)(e.C >> 32));
            Buffer.BlockCopy(payload, 0, outBuf, 16, payload.Length);
            return outBuf;
        }

        private static byte[] Decompress(byte compressor, byte[] input, int size)
        {
            switch (compressor)
            {
                case 0:
                    if (input.Length == size) return input;
                    byte[] rawCopy = new byte[size];
                    Buffer.BlockCopy(input, 0, rawCopy, 0, Math.Min(input.Length, size));
                    return rawCopy;
                case 1:
                    using (var ms = new MemoryStream(input))
                    using (var ds = new DeflateStream(ms, CompressionMode.Decompress))
                    using (var outMs = new MemoryStream(size))
                    {
                        ds.CopyTo(outMs);
                        return outMs.ToArray();
                    }
                case 2:
                    return OodleNative.Decompress(input, size);
                default:
                    throw new NotSupportedException($"Unsupported RPF8 compressor id {compressor}");
            }
        }

        private static List<(int start, int end)> ComputeCipherRanges(byte config, int size, int chunk)
        {
            int head = (config & 3) == 0 ? 0 : (0x400 << ((config & 3) * 2));
            int lenBits = (config >> 2) & 7;
            int length = lenBits == 0 ? 0 : (0x400 << lenBits);
            int stride = lenBits == 0 ? 0 : ((((config >> 5) & 7) + 1) << 16);
            int tail = Math.Max(0, size - 0x400);

            var result = new List<(int, int)>();
            int offset = Math.Min(head, size);
            if (offset > 0) result.Add((0, offset));

            if (head < tail)
            {
                if (stride != 0)
                {
                    if (stride == chunk && tail < stride && stride < size)
                    {
                        offset = stride;
                    }
                    else
                    {
                        int block = offset != 0 ? stride : 0;
                        while (block + length <= tail)
                        {
                            int s = Math.Max(block, offset);
                            int e = Math.Min(block + length, size);
                            if (s < e)
                            {
                                result.Add((s, e));
                                offset = e;
                            }
                            block += stride;
                        }
                    }
                }
                int tStart = Math.Max(tail, offset);
                if (tStart < size) result.Add((tStart, size));
            }
            return result;
        }

        private static void ReadExact(Stream s, byte[] buf, int offset, int count)
        {
            int read = 0;
            while (read < count)
            {
                int n = s.Read(buf, offset + read, count - read);
                if (n <= 0) throw new EndOfStreamException("Unexpected EOF while reading RPF8.");
                read += n;
            }
        }
    }
}
