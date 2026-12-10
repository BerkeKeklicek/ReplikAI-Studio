using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;

namespace RageRpf8Cli
{
    public sealed class YldbItemInfo
    {
        public string OuterRpf { get; set; }
        public string NestedPath { get; set; }
        public string FileName { get; set; }
        public string NameHashHex { get; set; }
        public long SizeBytes { get; set; }
    }

    internal static class Program
    {
        public static int Main(string[] args)
        {
            Console.OutputEncoding = Encoding.UTF8;
            if (args.Length < 2)
            {
                Console.Error.WriteLine("RageRpf8Cli - ReplikAI Studio Open-Source RDR 2 RPF8/TFIT2 Engine");
                Console.Error.WriteLine("Commands:");
                Console.Error.WriteLine("  extract-keys <rdr2_dir> <secrets_out> [--live-process]");
                Console.Error.WriteLine("  scan <rdr2_dir> <secrets_path>");
                Console.Error.WriteLine("  extract-lang <rdr2_dir> <secrets_path> <out_dir>");
                return 1;
            }

            try
            {
                return args[0].ToLowerInvariant() switch
                {
                    "extract-keys" => RunExtractKeys(args),
                    "scan" => RunScan(args),
                    "probe-langs" => RunProbeLangs(args),
                    "extract-lang" => RunExtractLang(args),
                    _ => throw new ArgumentException("Unknown command: " + args[0])
                };
            }
            catch (Exception ex)
            {
                Console.WriteLine(JsonSerializer.Serialize(new Dictionary<string, object>
                {
                    ["ok"] = false,
                    ["error"] = ex.Message,
                    ["detail"] = ex.ToString()
                }));
                return 2;
            }
        }

        private static int RunExtractKeys(string[] args)
        {
            string rdr2Dir = Path.GetFullPath(args[1]);
            string outPath = Path.GetFullPath(args[2]);
            bool live = args.Any(a => a.Equals("--live-process", StringComparison.OrdinalIgnoreCase));

            var sw = Stopwatch.StartNew();
            var (found, total, complete) = live
                ? Tfit2Keys.ExtractFromRunningProcess(outPath)
                : Tfit2Keys.ExtractFromExeFile(Path.Combine(rdr2Dir, "RDR2.exe"), outPath);
            sw.Stop();

            Console.WriteLine(JsonSerializer.Serialize(new Dictionary<string, object>
            {
                ["ok"] = complete,
                ["source"] = live ? "live_process" : "exe_disk",
                ["found_secrets"] = found,
                ["total_secrets"] = total,
                ["secrets_path"] = complete ? outPath : "",
                ["elapsed_ms"] = sw.ElapsedMilliseconds
            }, new JsonSerializerOptions { WriteIndented = true }));
            return complete ? 0 : 3;
        }

        private static List<string> GetCandidateRpfs(string rdr2Dir)
        {
            string[] names =
            {
                "data_0.rpf",
                "common_0.rpf",
                "appdata0_update.rpf",
                "update_1.rpf",
                "update_2.rpf",
                "update_3.rpf",
                "update_4.rpf"
            };
            return names.Where(n => File.Exists(Path.Combine(rdr2Dir, n))).ToList();
        }

        private static readonly HashSet<uint> EnglishLangRpfHashes = new HashSet<uint>
        {
            0x86A95104u, // data/lang/american_rel
            0xC4EAC359u, // x64/data/lang/american_rel
            0x7904F5D3u, // x64/patch/data/lang/american_rel
            0x32B5542Eu, // american_rel
        };

        private static void CollectYldbRecursive(
            Stream stream,
            Rpf8Archive arch,
            string outerRpfName,
            string currentPath,
            Tfit2Keys keys,
            List<YldbItemInfo> found,
            string extractRoot,
            bool englishOnly)
        {
            foreach (var e in arch.Entries)
            {
                if (e.ExtId == 76) // .yldb
                {
                    var info = new YldbItemInfo
                    {
                        OuterRpf = outerRpfName,
                        NestedPath = currentPath,
                        FileName = e.DisplayName,
                        NameHashHex = $"0x{e.NameHash:X8}",
                        SizeBytes = e.UncompressedSize
                    };
                    found.Add(info);

                    if (!string.IsNullOrEmpty(extractRoot))
                    {
                        byte[] raw = arch.ExtractEntry(stream, e, keys);
                        string subDir = Path.Combine(extractRoot, "by_archive", outerRpfName.Replace(".rpf", ""));
                        string mergedDir = Path.Combine(extractRoot, "merged");
                        Directory.CreateDirectory(subDir);
                        Directory.CreateDirectory(mergedDir);
                        File.WriteAllBytes(Path.Combine(subDir, e.DisplayName), raw);
                        // Later archives (update_3) override earlier (data_0) in merged view
                        File.WriteAllBytes(Path.Combine(mergedDir, e.DisplayName), raw);
                    }
                }
                else if (e.ExtId == 0 && e.Compressor == 0 && e.CipherTag == 0xFF) // uncompressed nested .rpf
                {
                    if (englishOnly && !EnglishLangRpfHashes.Contains(e.NameHash))
                        continue;
                    try
                    {
                        long childOff = arch.BaseOffset + e.Offset;
                        long childLen = e.DiskSize;
                        var child = Rpf8Archive.Parse(stream, childOff, childLen, e.DisplayName, keys);
                        CollectYldbRecursive(stream, child, outerRpfName, currentPath + "\\" + e.DisplayName, keys, found, extractRoot, false);
                    }
                    catch
                    {
                        // Skip non-RPF8 or nested encrypted sub-archives
                    }
                }
            }
        }

        private static int RunProbeLangs(string[] args)
        {
            string rdr2Dir = Path.GetFullPath(args[1]);
            string secretsPath = Path.GetFullPath(args[2]);
            string sampleOutDir = Path.GetFullPath(args[3]);
            Directory.CreateDirectory(sampleOutDir);

            OodleNative.LoadFromGameDir(rdr2Dir);
            var keys = Tfit2Keys.Load(secretsPath);
            var summary = new List<Dictionary<string, object>>();

            foreach (string rpfName in GetCandidateRpfs(rdr2Dir))
            {
                string full = Path.Combine(rdr2Dir, rpfName);
                using var fs = File.OpenRead(full);
                var outer = Rpf8Archive.Parse(fs, 0, fs.Length, rpfName, keys);
                foreach (var e in outer.Entries)
                {
                    if (e.ExtId != 0 || e.Compressor != 0 || e.CipherTag != 0xFF) continue;
                    try
                    {
                        var child = Rpf8Archive.Parse(fs, outer.BaseOffset + e.Offset, e.DiskSize, e.DisplayName, keys);
                        var yldbs = child.Entries.Where(x => x.ExtId == 76).ToList();
                        if (yldbs.Count == 0) continue;
                        var biggest = yldbs.OrderByDescending(x => x.UncompressedSize).First();
                        byte[] raw = child.ExtractEntry(fs, biggest, keys);
                        string magicHex = BitConverter.ToString(raw, 0, Math.Min(32, raw.Length));
                        string outName = $"{rpfName.Replace(".rpf", "")}__{e.NameHash:x8}__{biggest.DisplayName}";
                        File.WriteAllBytes(Path.Combine(sampleOutDir, outName), raw);
                        summary.Add(new Dictionary<string, object>
                        {
                            ["outer"] = rpfName,
                            ["child_hash"] = $"0x{e.NameHash:X8}",
                            ["yldb_count"] = yldbs.Count,
                            ["biggest_yldb"] = biggest.DisplayName,
                            ["biggest_size"] = raw.Length,
                            ["header_hex"] = magicHex,
                            ["sample_file"] = outName
                        });
                    }
                    catch { }
                }
            }
            Console.WriteLine(JsonSerializer.Serialize(summary, new JsonSerializerOptions { WriteIndented = true }));
            return 0;
        }

        private static int RunScan(string[] args)
        {
            string rdr2Dir = Path.GetFullPath(args[1]);
            string secretsPath = Path.GetFullPath(args[2]);

            var sw = Stopwatch.StartNew();
            OodleNative.LoadFromGameDir(rdr2Dir);
            var keys = Tfit2Keys.Load(secretsPath);
            var found = new List<YldbItemInfo>();

            foreach (string rpfName in GetCandidateRpfs(rdr2Dir))
            {
                string full = Path.Combine(rdr2Dir, rpfName);
                using var fs = File.OpenRead(full);
                var arch = Rpf8Archive.Parse(fs, 0, fs.Length, rpfName, keys);
                CollectYldbRecursive(fs, arch, rpfName, rpfName, keys, found, null, true);
            }

            sw.Stop();
            Console.WriteLine(JsonSerializer.Serialize(new Dictionary<string, object>
            {
                ["ok"] = true,
                ["total_yldb_files"] = found.Count,
                ["elapsed_ms"] = sw.ElapsedMilliseconds,
                ["items"] = found.Take(50).ToList()
            }, new JsonSerializerOptions { WriteIndented = true }));
            return 0;
        }

        private static int RunExtractLang(string[] args)
        {
            string rdr2Dir = Path.GetFullPath(args[1]);
            string secretsPath = Path.GetFullPath(args[2]);
            string outDir = Path.GetFullPath(args[3]);

            var sw = Stopwatch.StartNew();
            OodleNative.LoadFromGameDir(rdr2Dir);
            var keys = Tfit2Keys.Load(secretsPath);
            var found = new List<YldbItemInfo>();
            Directory.CreateDirectory(outDir);

            foreach (string rpfName in GetCandidateRpfs(rdr2Dir))
            {
                string full = Path.Combine(rdr2Dir, rpfName);
                using var fs = File.OpenRead(full);
                var arch = Rpf8Archive.Parse(fs, 0, fs.Length, rpfName, keys);
                CollectYldbRecursive(fs, arch, rpfName, rpfName, keys, found, outDir, true);
            }

            string manifestPath = Path.Combine(outDir, "manifest.json");
            File.WriteAllText(manifestPath, JsonSerializer.Serialize(found, new JsonSerializerOptions { WriteIndented = true }));
            sw.Stop();

            Console.WriteLine(JsonSerializer.Serialize(new Dictionary<string, object>
            {
                ["ok"] = true,
                ["extracted_yldb_files"] = found.Count,
                ["manifest_path"] = manifestPath,
                ["elapsed_ms"] = sw.ElapsedMilliseconds
            }, new JsonSerializerOptions { WriteIndented = true }));
            return 0;
        }
    }
}
