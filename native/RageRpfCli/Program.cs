using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using CodeWalker.GameFiles;

namespace RageRpfCli
{
    public class ArchiveLangEntry
    {
        public string ArchiveId { get; set; }
        public string OuterRpfRelPath { get; set; }
        public string ChildRpfInternalPath { get; set; }
        public string ChildRpfName { get; set; }
        public long ChildRpfSize { get; set; }
        public int Gxt2Count { get; set; }
        public List<string> Gxt2Files { get; set; } = new List<string>();
    }

    public class LangManifest
    {
        public string GameDir { get; set; }
        public bool IsEnhanced { get; set; }
        public string ExtractedAtUtc { get; set; }
        public List<ArchiveLangEntry> Archives { get; set; } = new List<ArchiveLangEntry>();
    }

    public class BackupItem
    {
        public string ArchiveId { get; set; }
        public string OuterRpfRelPath { get; set; }
        public string ChildRpfInternalPath { get; set; }
        public string ChildRpfName { get; set; }
        public string BackupFileName { get; set; }
        public string Sha256 { get; set; }
        public long SizeBytes { get; set; }
        public long OriginalOuterSizeBytes { get; set; }
    }

    public class BackupManifest
    {
        public string GameDir { get; set; }
        public string Mode { get; set; }
        public string CreatedAtUtc { get; set; }
        public List<BackupItem> Items { get; set; } = new List<BackupItem>();
    }

    internal static class Program
    {
        private const uint ENCRYPT_CACHE_MAGIC = 0x3143474E; // 'NGC1'

        public static int Main(string[] args)
        {
            Console.OutputEncoding = Encoding.UTF8;
            if (args.Length < 2)
            {
                PrintUsage();
                return 1;
            }

            string cmd = args[0].ToLowerInvariant();
            try
            {
                switch (cmd)
                {
                    case "scan":
                        return RunScan(args);
                    case "extract-lang":
                        return RunExtractLang(args);
                    case "inject-lang":
                        return RunInjectLang(args);
                    case "restore-lang":
                        return RunRestoreLang(args);
                    case "test-roundtrip":
                        return RunTestRoundtrip(args);
                    default:
                        Console.Error.WriteLine("Unknown command: " + cmd);
                        PrintUsage();
                        return 1;
                }
            }
            catch (Exception ex)
            {
                var errObj = new Dictionary<string, object>
                {
                    ["ok"] = false,
                    ["error"] = ex.Message,
                    ["detail"] = ex.ToString()
                };
                Console.WriteLine(JsonSerializer.Serialize(errObj));
                return 2;
            }
        }

        private static void PrintUsage()
        {
            Console.Error.WriteLine("RageRpfCli - ReplikAI Studio Native RAGE RPF7 Engine");
            Console.Error.WriteLine("Commands:");
            Console.Error.WriteLine("  scan <gta5_dir> [--include-dlc]");
            Console.Error.WriteLine("  extract-lang <gta5_dir> <out_dir> [--include-dlc]");
            Console.Error.WriteLine("  inject-lang <gta5_dir> <patched_dir> <backup_dir> <keys_cache_dir> [--mode direct|mods]");
            Console.Error.WriteLine("  restore-lang <gta5_dir> <backup_dir> <keys_cache_dir>");
            Console.Error.WriteLine("  test-roundtrip <gta5_dir> <temp_dir> <keys_cache_dir>");
        }

        private static bool DetectGen9(string gtaDir)
        {
            string legacyExe = Path.Combine(gtaDir, "GTA5.exe");
            string enhancedExe = Path.Combine(gtaDir, "GTA5_Enhanced.exe");
            if (File.Exists(legacyExe)) return false;
            if (File.Exists(enhancedExe)) return true;
            throw new FileNotFoundException("Neither GTA5.exe nor GTA5_Enhanced.exe found in: " + gtaDir);
        }

        private static void InitDecryptKeys(string gtaDir, out bool isEnhanced)
        {
            isEnhanced = DetectGen9(gtaDir);
            GTA5Keys.LoadFromPath(gtaDir, isEnhanced);
            if (GTA5Keys.PC_AES_KEY == null || GTA5Keys.PC_NG_KEYS == null || GTA5Keys.PC_NG_DECRYPT_TABLES == null)
            {
                throw new InvalidOperationException("Failed to initialize RPF7 keys from game executable.");
            }
        }

        private static void EnsureEncryptTables(string keysCacheDir)
        {
            if (GTA5Keys.PC_NG_ENCRYPT_TABLES != null && GTA5Keys.PC_NG_ENCRYPT_LUTs != null)
                return;

            Directory.CreateDirectory(keysCacheDir);
            string cachePath = Path.Combine(keysCacheDir, "gtav_ng_encrypt_cache_v1.bin");

            if (File.Exists(cachePath))
            {
                try
                {
                    LoadEncryptCache(cachePath);
                    return;
                }
                catch
                {
                    // Recompute if cache file was corrupted
                }
            }

            GTA5Keys.PC_NG_ENCRYPT_TABLES = new uint[17][][];
            for (int i = 0; i < 17; i++)
            {
                GTA5Keys.PC_NG_ENCRYPT_TABLES[i] = new uint[16][];
                for (int j = 0; j < 16; j++)
                    GTA5Keys.PC_NG_ENCRYPT_TABLES[i][j] = new uint[256];
            }

            GTA5Keys.PC_NG_ENCRYPT_LUTs = new GTA5NGLUT[17][];
            for (int i = 0; i < 17; i++)
            {
                GTA5Keys.PC_NG_ENCRYPT_LUTs[i] = new GTA5NGLUT[16];
                for (int j = 0; j < 16; j++)
                    GTA5Keys.PC_NG_ENCRYPT_LUTs[i][j] = new GTA5NGLUT();
            }

            Console.Error.WriteLine("[RageRpfCli] Generating RPF7 NG inverse encryption tables (first-time setup)...");
            GTA5Keys.PC_NG_ENCRYPT_TABLES[0] = RandomGauss.Solve(GTA5Keys.PC_NG_DECRYPT_TABLES[0]);
            GTA5Keys.PC_NG_ENCRYPT_TABLES[1] = RandomGauss.Solve(GTA5Keys.PC_NG_DECRYPT_TABLES[1]);
            for (int k = 2; k <= 15; k++)
            {
                Console.Error.WriteLine($"[RageRpfCli] Building NG LUT round {k + 1}/17...");
                GTA5Keys.PC_NG_ENCRYPT_LUTs[k] = LookUpTableGenerator.BuildLUTs2(GTA5Keys.PC_NG_DECRYPT_TABLES[k]);
            }
            GTA5Keys.PC_NG_ENCRYPT_TABLES[16] = RandomGauss.Solve(GTA5Keys.PC_NG_DECRYPT_TABLES[16]);

            SaveEncryptCache(cachePath);
            Console.Error.WriteLine("[RageRpfCli] Cached NG encryption tables to: " + cachePath);
        }

        private static void SaveEncryptCache(string cachePath)
        {
            string tmp = cachePath + ".tmp";
            using (var fs = new FileStream(tmp, FileMode.Create, FileAccess.Write, FileShare.None, 65536))
            using (var bw = new BinaryWriter(fs))
            {
                bw.Write(ENCRYPT_CACHE_MAGIC);
                int[] tableRounds = new[] { 0, 1, 16 };
                foreach (int r in tableRounds)
                {
                    for (int j = 0; j < 16; j++)
                    {
                        uint[] arr = GTA5Keys.PC_NG_ENCRYPT_TABLES[r][j];
                        for (int k = 0; k < 256; k++)
                            bw.Write(arr[k]);
                    }
                }
                for (int r = 2; r <= 15; r++)
                {
                    for (int j = 0; j < 16; j++)
                    {
                        var lut = GTA5Keys.PC_NG_ENCRYPT_LUTs[r][j];
                        for (int k = 0; k < 256; k++)
                            bw.Write(lut.LUT0[k]);
                        for (int k = 0; k < 256; k++)
                            bw.Write(lut.LUT1[k]);
                        bw.Write(lut.Indices);
                    }
                }
            }
            if (File.Exists(cachePath)) File.Delete(cachePath);
            File.Move(tmp, cachePath);
        }

        private static void LoadEncryptCache(string cachePath)
        {
            using (var fs = new FileStream(cachePath, FileMode.Open, FileAccess.Read, FileShare.Read, 65536))
            using (var br = new BinaryReader(fs))
            {
                uint magic = br.ReadUInt32();
                if (magic != ENCRYPT_CACHE_MAGIC)
                    throw new InvalidDataException("Invalid NG encrypt cache magic.");

                GTA5Keys.PC_NG_ENCRYPT_TABLES = new uint[17][][];
                for (int i = 0; i < 17; i++)
                {
                    GTA5Keys.PC_NG_ENCRYPT_TABLES[i] = new uint[16][];
                    for (int j = 0; j < 16; j++)
                        GTA5Keys.PC_NG_ENCRYPT_TABLES[i][j] = new uint[256];
                }

                GTA5Keys.PC_NG_ENCRYPT_LUTs = new GTA5NGLUT[17][];
                for (int i = 0; i < 17; i++)
                {
                    GTA5Keys.PC_NG_ENCRYPT_LUTs[i] = new GTA5NGLUT[16];
                    for (int j = 0; j < 16; j++)
                        GTA5Keys.PC_NG_ENCRYPT_LUTs[i][j] = new GTA5NGLUT();
                }

                int[] tableRounds = new[] { 0, 1, 16 };
                foreach (int r in tableRounds)
                {
                    for (int j = 0; j < 16; j++)
                    {
                        uint[] arr = GTA5Keys.PC_NG_ENCRYPT_TABLES[r][j];
                        for (int k = 0; k < 256; k++)
                            arr[k] = br.ReadUInt32();
                    }
                }

                for (int r = 2; r <= 15; r++)
                {
                    for (int j = 0; j < 16; j++)
                    {
                        var lut = new GTA5NGLUT
                        {
                            LUT0 = new byte[256][],
                            LUT1 = new byte[256][]
                        };
                        for (int k = 0; k < 256; k++)
                            lut.LUT0[k] = br.ReadBytes(256);
                        for (int k = 0; k < 256; k++)
                            lut.LUT1[k] = br.ReadBytes(256);
                        lut.Indices = br.ReadBytes(65536);
                        GTA5Keys.PC_NG_ENCRYPT_LUTs[r][j] = lut;
                    }
                }
            }
        }

        private static List<string> GetCandidateOuterRpfs(string gtaDir, bool includeDlc)
        {
            var candidates = new List<string>
            {
                "x64b.rpf",
                @"update\update.rpf",
                @"update\update2.rpf"
            };

            if (includeDlc)
            {
                string dlcRoot = Path.Combine(gtaDir, "update", "x64", "dlcpacks");
                if (Directory.Exists(dlcRoot))
                {
                    foreach (string dir in Directory.GetDirectories(dlcRoot).OrderBy(d => d, StringComparer.OrdinalIgnoreCase))
                    {
                        string dlcRpf = Path.Combine(dir, "dlc.rpf");
                        if (File.Exists(dlcRpf))
                        {
                            string rel = Path.GetRelativePath(gtaDir, dlcRpf);
                            candidates.Add(rel);
                        }
                    }
                }
            }

            return candidates.Where(rel => File.Exists(Path.Combine(gtaDir, rel))).ToList();
        }

        private static void FindAmericanChildRpfs(RpfFile rpf, List<RpfFile> found)
        {
            if (rpf.Children == null) return;
            foreach (var child in rpf.Children)
            {
                string nl = child.NameLower ?? "";
                if (nl == "american_rel.rpf" || nl == "american.rpf" || nl == "americandlc.rpf")
                {
                    found.Add(child);
                }
                FindAmericanChildRpfs(child, found);
            }
        }

        private static string MakeArchiveId(string outerRelPath, string childInternalPath)
        {
            string raw = (outerRelPath + "__" + childInternalPath)
                .ToLowerInvariant()
                .Replace('\\', '_')
                .Replace('/', '_')
                .Replace(':', '_')
                .Replace('.', '_');
            return raw;
        }

        private static int RunScan(string[] args)
        {
            string gtaDir = Path.GetFullPath(args[1]);
            bool includeDlc = args.Any(a => a.Equals("--include-dlc", StringComparison.OrdinalIgnoreCase));

            var sw = Stopwatch.StartNew();
            InitDecryptKeys(gtaDir, out bool isEnhanced);

            var candidateRels = GetCandidateOuterRpfs(gtaDir, includeDlc);
            var archives = new List<ArchiveLangEntry>();
            int totalGxt2Files = 0;

            foreach (string rel in candidateRels)
            {
                string fullPath = Path.Combine(gtaDir, rel);
                var outer = new RpfFile(fullPath, rel);
                outer.ScanStructure(null, err => Console.Error.WriteLine("[WARN] " + err));

                var langChildren = new List<RpfFile>();
                FindAmericanChildRpfs(outer, langChildren);
                foreach (var child in langChildren)
                {
                    var gxt2Entries = child.AllEntries?
                        .OfType<RpfFileEntry>()
                        .Where(e => e.NameLower.EndsWith(".gxt2"))
                        .OrderBy(e => e.NameLower)
                        .ToList() ?? new List<RpfFileEntry>();

                    if (gxt2Entries.Count == 0) continue;

                    totalGxt2Files += gxt2Entries.Count;
                    archives.Add(new ArchiveLangEntry
                    {
                        ArchiveId = MakeArchiveId(rel, child.Path),
                        OuterRpfRelPath = rel,
                        ChildRpfInternalPath = child.Path,
                        ChildRpfName = child.Name,
                        ChildRpfSize = child.FileSize,
                        Gxt2Count = gxt2Entries.Count,
                        Gxt2Files = gxt2Entries.Select(e => e.Name).ToList()
                    });
                }
            }

            sw.Stop();
            var result = new Dictionary<string, object>
            {
                ["ok"] = true,
                ["game_dir"] = gtaDir,
                ["is_enhanced"] = isEnhanced,
                ["elapsed_ms"] = sw.ElapsedMilliseconds,
                ["total_lang_archives"] = archives.Count,
                ["total_gxt2_files"] = totalGxt2Files,
                ["archives"] = archives
            };
            Console.WriteLine(JsonSerializer.Serialize(result, new JsonSerializerOptions { WriteIndented = true }));
            return 0;
        }

        private static int RunExtractLang(string[] args)
        {
            if (args.Length < 3)
                throw new ArgumentException("extract-lang requires <gta5_dir> <out_dir>");

            string gtaDir = Path.GetFullPath(args[1]);
            string outDir = Path.GetFullPath(args[2]);
            bool includeDlc = args.Any(a => a.Equals("--include-dlc", StringComparison.OrdinalIgnoreCase));

            var sw = Stopwatch.StartNew();
            InitDecryptKeys(gtaDir, out bool isEnhanced);

            string byArchiveRoot = Path.Combine(outDir, "by_archive");
            string mergedRoot = Path.Combine(outDir, "merged");
            Directory.CreateDirectory(byArchiveRoot);
            Directory.CreateDirectory(mergedRoot);

            var manifest = new LangManifest
            {
                GameDir = gtaDir,
                IsEnhanced = isEnhanced,
                ExtractedAtUtc = DateTime.UtcNow.ToString("O")
            };

            int extractedCount = 0;
            var candidateRels = GetCandidateOuterRpfs(gtaDir, includeDlc);

            foreach (string rel in candidateRels)
            {
                string fullPath = Path.Combine(gtaDir, rel);
                var outer = new RpfFile(fullPath, rel);
                outer.ScanStructure(null, err => Console.Error.WriteLine("[WARN] " + err));

                var langChildren = new List<RpfFile>();
                FindAmericanChildRpfs(outer, langChildren);

                using (var br = new BinaryReader(File.OpenRead(fullPath)))
                {
                    foreach (var child in langChildren)
                    {
                        var gxt2Entries = child.AllEntries?
                            .OfType<RpfBinaryFileEntry>()
                            .Where(e => e.NameLower.EndsWith(".gxt2"))
                            .OrderBy(e => e.NameLower)
                            .ToList() ?? new List<RpfBinaryFileEntry>();

                        if (gxt2Entries.Count == 0) continue;

                        string archiveId = MakeArchiveId(rel, child.Path);
                        string archiveOutDir = Path.Combine(byArchiveRoot, archiveId);
                        Directory.CreateDirectory(archiveOutDir);

                        var archEntry = new ArchiveLangEntry
                        {
                            ArchiveId = archiveId,
                            OuterRpfRelPath = rel,
                            ChildRpfInternalPath = child.Path,
                            ChildRpfName = child.Name,
                            ChildRpfSize = child.FileSize
                        };

                        foreach (var gxt in gxt2Entries)
                        {
                            byte[] raw = child.ExtractFileBinary(gxt, br);
                            if (raw == null || raw.Length == 0) continue;

                            File.WriteAllBytes(Path.Combine(archiveOutDir, gxt.NameLower), raw);
                            // Later archives in priority order (x64b -> update -> update2 -> dlc) override merged view
                            File.WriteAllBytes(Path.Combine(mergedRoot, gxt.NameLower), raw);
                            archEntry.Gxt2Files.Add(gxt.NameLower);
                            extractedCount++;
                        }

                        archEntry.Gxt2Count = archEntry.Gxt2Files.Count;
                        manifest.Archives.Add(archEntry);
                    }
                }
            }

            string manifestPath = Path.Combine(outDir, "manifest.json");
            File.WriteAllText(manifestPath, JsonSerializer.Serialize(manifest, new JsonSerializerOptions { WriteIndented = true }));

            sw.Stop();
            var res = new Dictionary<string, object>
            {
                ["ok"] = true,
                ["extracted_files"] = extractedCount,
                ["unique_merged_files"] = Directory.GetFiles(mergedRoot, "*.gxt2").Length,
                ["manifest_path"] = manifestPath,
                ["elapsed_ms"] = sw.ElapsedMilliseconds
            };
            Console.WriteLine(JsonSerializer.Serialize(res, new JsonSerializerOptions { WriteIndented = true }));
            return 0;
        }

        private static string ComputeSha256(byte[] data)
        {
            using (var sha = SHA256.Create())
            {
                byte[] h = sha.ComputeHash(data);
                return BitConverter.ToString(h).Replace("-", "").ToLowerInvariant();
            }
        }

        private static byte[] ExtractRawChildRpfBytes(string outerPath, RpfFile child)
        {
            using (var fs = File.OpenRead(outerPath))
            {
                fs.Position = child.StartPos;
                byte[] buf = new byte[child.FileSize];
                int read = 0;
                while (read < buf.Length)
                {
                    int n = fs.Read(buf, read, buf.Length - read);
                    if (n <= 0) break;
                    read += n;
                }
                return buf;
            }
        }

        private static void CopyDirectoryClean(
            RpfFile srcRpf,
            Stream srcRawStream,
            RpfDirectoryEntry srcDir,
            RpfDirectoryEntry dstDir,
            Dictionary<string, byte[]> patchedGxtMap,
            ref int patchedFilesCount)
        {
            if (srcDir.Files != null)
            {
                foreach (var fe in srcDir.Files.OrderBy(f => f.Name, StringComparer.Ordinal))
                {
                    byte[] payload;
                    if (patchedGxtMap.TryGetValue(fe.NameLower, out byte[] patchedBytes))
                    {
                        payload = patchedBytes;
                        patchedFilesCount++;
                    }
                    else if (fe is RpfBinaryFileEntry)
                    {
                        payload = srcRpf.ExtractFile(fe);
                        if (payload == null)
                            throw new InvalidDataException($"Failed to extract binary entry {fe.Name} from clean backup.");
                    }
                    else
                    {
                        long len = fe.GetFileSize();
                        payload = new byte[len];
                        srcRawStream.Position = srcRpf.StartPos + ((long)fe.FileOffset * 512L);
                        int read = 0;
                        while (read < payload.Length)
                        {
                            int n = srcRawStream.Read(payload, read, payload.Length - read);
                            if (n <= 0) break;
                            read += n;
                        }
                    }

                    RpfFile.CreateFile(dstDir, fe.Name, payload, overwrite: true);
                }
            }

            if (srcDir.Directories != null)
            {
                foreach (var sub in srcDir.Directories.OrderBy(d => d.Name, StringComparer.Ordinal))
                {
                    var createdSub = RpfFile.CreateDirectory(dstDir, sub.Name);
                    CopyDirectoryClean(srcRpf, srcRawStream, sub, createdSub, patchedGxtMap, ref patchedFilesCount);
                }
            }
        }

        private static byte[] BuildDefragmentedChildRpf(
            string tempSubDir,
            string childName,
            byte[] vanillaChildBytes,
            Dictionary<string, byte[]> patchedGxtMap,
            ref int patchedFilesTotal)
        {
            string srcDir = Path.Combine(tempSubDir, "src");
            string dstDir = Path.Combine(tempSubDir, "dst");
            Directory.CreateDirectory(srcDir);
            Directory.CreateDirectory(dstDir);

            // File name MUST equal childName (e.g. american_rel.rpf) for NG TOC key derivation!
            string srcChildPath = Path.Combine(srcDir, childName);
            string dstChildPath = Path.Combine(dstDir, childName);
            File.WriteAllBytes(srcChildPath, vanillaChildBytes);

            var srcChild = new RpfFile(srcChildPath, childName);
            srcChild.ScanStructure(null, err => throw new InvalidDataException("Backup child RPF scan error: " + err));

            var dstChild = RpfFile.CreateNew(dstDir, childName, srcChild.Encryption);
            using (var srcStream = File.OpenRead(srcChildPath))
            {
                CopyDirectoryClean(srcChild, srcStream, srcChild.Root, dstChild.Root, patchedGxtMap, ref patchedFilesTotal);
            }

            // Self-verify rebuilt NG archive before touching any game file
            var verifyChild = new RpfFile(dstChildPath, childName);
            verifyChild.ScanStructure(null, err => throw new InvalidDataException("Rebuilt child RPF NG verification failed: " + err));
            long diskLen = new FileInfo(dstChildPath).Length;
            if (diskLen != verifyChild.FileSize)
                throw new InvalidDataException($"Rebuilt child RPF size mismatch: disk={diskLen}, header={verifyChild.FileSize}");

            foreach (var binEntry in verifyChild.AllEntries.OfType<RpfBinaryFileEntry>())
            {
                if (binEntry.FileSize > 0 && binEntry.FileSize >= binEntry.FileUncompressedSize)
                    throw new InvalidDataException($"Invalid compressed entry {binEntry.Name}: comp={binEntry.FileSize} >= uncomp={binEntry.FileUncompressedSize}");
            }

            var sampleGxt = verifyChild.AllEntries.OfType<RpfBinaryFileEntry>().FirstOrDefault(e => e.NameLower.EndsWith(".gxt2"));
            if (sampleGxt != null)
            {
                byte[] checkBytes = verifyChild.ExtractFile(sampleGxt);
                if (checkBytes == null || checkBytes.Length < 16 || BitConverter.ToUInt32(checkBytes, 0) != 0x47585432u)
                    throw new InvalidDataException($"GXT2 roundtrip header check failed inside {childName}/{sampleGxt.Name}");
            }

            return File.ReadAllBytes(dstChildPath);
        }

        private static int RunInjectLang(string[] args)
        {
            if (args.Length < 5)
                throw new ArgumentException("inject-lang requires <gta5_dir> <patched_dir> <backup_dir> <keys_cache_dir> [--mode direct|mods]");

            string gtaDir = Path.GetFullPath(args[1]);
            string patchedDir = Path.GetFullPath(args[2]);
            string backupDir = Path.GetFullPath(args[3]);
            string keysCacheDir = Path.GetFullPath(args[4]);
            string mode = "direct";
            for (int i = 5; i < args.Length - 1; i++)
            {
                if (args[i].Equals("--mode", StringComparison.OrdinalIgnoreCase))
                    mode = args[i + 1].ToLowerInvariant();
            }

            var sw = Stopwatch.StartNew();
            InitDecryptKeys(gtaDir, out _);
            EnsureEncryptTables(keysCacheDir);

            string manifestPath = Path.Combine(patchedDir, "manifest.json");
            if (!File.Exists(manifestPath))
                throw new FileNotFoundException("Patched manifest.json not found: " + manifestPath);

            var langManifest = JsonSerializer.Deserialize<LangManifest>(File.ReadAllText(manifestPath));
            Directory.CreateDirectory(backupDir);
            string backupManifestPath = Path.Combine(backupDir, "backup_manifest.json");
            BackupManifest backupManifest = File.Exists(backupManifestPath)
                ? JsonSerializer.Deserialize<BackupManifest>(File.ReadAllText(backupManifestPath))
                : new BackupManifest
                {
                    GameDir = gtaDir,
                    Mode = mode,
                    CreatedAtUtc = DateTime.UtcNow.ToString("O")
                };

            int patchedArchives = 0;
            int patchedFilesTotal = 0;

            string tempWorkRoot = Path.Combine(Path.GetTempPath(), "ReplikAI_RpfWork_" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tempWorkRoot);

            try
            {
                foreach (var arch in langManifest.Archives)
                {
                    string patchedArchDir = Path.Combine(patchedDir, "by_archive", arch.ArchiveId);
                    if (!Directory.Exists(patchedArchDir)) continue;
                    string[] patchedGxtFiles = Directory.GetFiles(patchedArchDir, "*.gxt2");
                    if (patchedGxtFiles.Length == 0) continue;

                    string vanillaOuterPath = Path.Combine(gtaDir, arch.OuterRpfRelPath);
                    if (!File.Exists(vanillaOuterPath)) continue;

                    string targetOuterPath = vanillaOuterPath;
                    string targetRelPath = arch.OuterRpfRelPath;

                    if (mode == "mods")
                    {
                        targetRelPath = Path.Combine("mods", arch.OuterRpfRelPath);
                        targetOuterPath = Path.Combine(gtaDir, targetRelPath);
                        Directory.CreateDirectory(Path.GetDirectoryName(targetOuterPath));
                        if (!File.Exists(targetOuterPath))
                        {
                            File.Copy(vanillaOuterPath, targetOuterPath, overwrite: false);
                        }
                    }

                    var outerRpf = new RpfFile(targetOuterPath, targetRelPath);
                    outerRpf.ScanStructure(null, err => Console.Error.WriteLine("[WARN] " + err));

                    var langChildren = new List<RpfFile>();
                    FindAmericanChildRpfs(outerRpf, langChildren);
                    var childRpf = langChildren.FirstOrDefault(c =>
                        string.Equals(c.Path, arch.ChildRpfInternalPath, StringComparison.OrdinalIgnoreCase) ||
                        string.Equals(c.Name, arch.ChildRpfName, StringComparison.OrdinalIgnoreCase));

                    if (childRpf == null || childRpf.ParentFileEntry == null)
                        throw new InvalidOperationException($"Child RPF {arch.ChildRpfName} not found inside {targetOuterPath}");

                    // Save immutable vanilla backup of child RPF once before first direct patch
                    string bakFileName = arch.ArchiveId + "__" + childRpf.Name + ".bak";
                    string bakFullPath = Path.Combine(backupDir, bakFileName);
                    byte[] baseChildBytes;

                    if (!File.Exists(bakFullPath))
                    {
                        byte[] rawVanillaChild = ExtractRawChildRpfBytes(vanillaOuterPath, childRpf);
                        File.WriteAllBytes(bakFullPath, rawVanillaChild);
                        backupManifest.Items.RemoveAll(x => x.ArchiveId == arch.ArchiveId);
                        backupManifest.Items.Add(new BackupItem
                        {
                            ArchiveId = arch.ArchiveId,
                            OuterRpfRelPath = arch.OuterRpfRelPath,
                            ChildRpfInternalPath = arch.ChildRpfInternalPath,
                            ChildRpfName = childRpf.Name,
                            BackupFileName = bakFileName,
                            Sha256 = ComputeSha256(rawVanillaChild),
                            SizeBytes = rawVanillaChild.LongLength,
                            OriginalOuterSizeBytes = new FileInfo(vanillaOuterPath).Length
                        });
                        File.WriteAllText(backupManifestPath, JsonSerializer.Serialize(backupManifest, new JsonSerializerOptions { WriteIndented = true }));
                        baseChildBytes = rawVanillaChild;
                    }
                    else
                    {
                        // Always start from clean vanilla child RPF bytes so repeated patch updates never bloat/fragment!
                        baseChildBytes = File.ReadAllBytes(bakFullPath);
                    }

                    // Rebuild child RPF (e.g. american_rel.rpf) cleanly from scratch (0 dead holes, no deflate underflow!)
                    string tempSubDir = Path.Combine(tempWorkRoot, arch.ArchiveId);
                    Directory.CreateDirectory(tempSubDir);

                    var patchedMap = new Dictionary<string, byte[]>(StringComparer.OrdinalIgnoreCase);
                    foreach (string gxtFile in patchedGxtFiles)
                    {
                        string gxtNameLower = Path.GetFileName(gxtFile).ToLowerInvariant();
                        patchedMap[gxtNameLower] = File.ReadAllBytes(gxtFile);
                    }

                    byte[] rebuiltChildBytes = BuildDefragmentedChildRpf(
                        tempSubDir,
                        childRpf.Name,
                        baseChildBytes,
                        patchedMap,
                        ref patchedFilesTotal
                    );
                    RpfDirectoryEntry parentDir = childRpf.ParentFileEntry.Parent;
                    RpfFile.CreateFile(parentDir, childRpf.Name, rebuiltChildBytes, overwrite: true);

                    // Verify outer RPF NG header integrity immediately after write
                    var verifyOuter = new RpfFile(targetOuterPath, targetRelPath);
                    verifyOuter.ScanStructure(null, err => throw new InvalidDataException("Outer RPF NG verification failed: " + err));
                    patchedArchives++;
                }
            }
            finally
            {
                try { Directory.Delete(tempWorkRoot, recursive: true); } catch { }
            }

            sw.Stop();
            var outJson = new Dictionary<string, object>
            {
                ["ok"] = true,
                ["mode"] = mode,
                ["patched_archives"] = patchedArchives,
                ["patched_gxt2_files"] = patchedFilesTotal,
                ["backup_manifest"] = backupManifestPath,
                ["elapsed_ms"] = sw.ElapsedMilliseconds
            };
            Console.WriteLine(JsonSerializer.Serialize(outJson, new JsonSerializerOptions { WriteIndented = true }));
            return 0;
        }

        private static int RunRestoreLang(string[] args)
        {
            if (args.Length < 4)
                throw new ArgumentException("restore-lang requires <gta5_dir> <backup_dir> <keys_cache_dir>");

            string gtaDir = Path.GetFullPath(args[1]);
            string backupDir = Path.GetFullPath(args[2]);
            string keysCacheDir = Path.GetFullPath(args[3]);

            var sw = Stopwatch.StartNew();
            InitDecryptKeys(gtaDir, out _);
            EnsureEncryptTables(keysCacheDir);

            string backupManifestPath = Path.Combine(backupDir, "backup_manifest.json");
            int restoredArchives = 0;

            if (File.Exists(backupManifestPath))
            {
                var backupManifest = JsonSerializer.Deserialize<BackupManifest>(File.ReadAllText(backupManifestPath));
                foreach (var item in backupManifest.Items)
                {
                    string bakPath = Path.Combine(backupDir, item.BackupFileName);
                    string outerPath = Path.Combine(gtaDir, item.OuterRpfRelPath);
                    if (!File.Exists(bakPath) || !File.Exists(outerPath)) continue;

                    byte[] origChildBytes = File.ReadAllBytes(bakPath);
                    string actualSha = ComputeSha256(origChildBytes);
                    if (!string.Equals(actualSha, item.Sha256, StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException($"Backup SHA256 mismatch for {item.BackupFileName}");

                    var outerRpf = new RpfFile(outerPath, item.OuterRpfRelPath);
                    outerRpf.ScanStructure(null, err => Console.Error.WriteLine("[WARN] " + err));

                    var langChildren = new List<RpfFile>();
                    FindAmericanChildRpfs(outerRpf, langChildren);
                    var childRpf = langChildren.FirstOrDefault(c =>
                        string.Equals(c.Path, item.ChildRpfInternalPath, StringComparison.OrdinalIgnoreCase) ||
                        string.Equals(c.Name, item.ChildRpfName, StringComparison.OrdinalIgnoreCase));

                    if (childRpf != null && childRpf.ParentFileEntry != null)
                    {
                        RpfFile.CreateFile(childRpf.ParentFileEntry.Parent, childRpf.Name, origChildBytes, overwrite: true);
                        restoredArchives++;
                    }
                }
            }

            // Also clean any mods\ language copies or dinput8.dll if mods mode was ever used
            string dinputPath = Path.Combine(gtaDir, "dinput8.dll");
            string dinputMarker = Path.Combine(gtaDir, "replikai_mods. marker");
            if (File.Exists(dinputMarker) && File.Exists(dinputPath))
            {
                File.Delete(dinputPath);
                File.Delete(dinputMarker);
            }

            sw.Stop();
            var outJson = new Dictionary<string, object>
            {
                ["ok"] = true,
                ["restored_archives"] = restoredArchives,
                ["elapsed_ms"] = sw.ElapsedMilliseconds
            };
            Console.WriteLine(JsonSerializer.Serialize(outJson, new JsonSerializerOptions { WriteIndented = true }));
            return 0;
        }

        private static int RunTestRoundtrip(string[] args)
        {
            if (args.Length < 4)
                throw new ArgumentException("test-roundtrip requires <gta5_dir> <temp_dir> <keys_cache_dir>");

            string gtaDir = Path.GetFullPath(args[1]);
            string tempDir = Path.GetFullPath(args[2]);
            string keysCacheDir = Path.GetFullPath(args[3]);

            var sw = Stopwatch.StartNew();
            InitDecryptKeys(gtaDir, out _);
            EnsureEncryptTables(keysCacheDir);

            // Read-only extract american_rel.rpf from update2.rpf (or x64b.rpf) into tempDir, modify 1 gxt2 with NG encryption, and re-read!
            string srcRel = File.Exists(Path.Combine(gtaDir, @"update\update2.rpf")) ? @"update\update2.rpf" : "x64b.rpf";
            string srcOuterPath = Path.Combine(gtaDir, srcRel);
            var outer = new RpfFile(srcOuterPath, srcRel);
            outer.ScanStructure(null, null);

            var children = new List<RpfFile>();
            FindAmericanChildRpfs(outer, children);
            var child = children.First();
            byte[] rawChild = ExtractRawChildRpfBytes(srcOuterPath, child);

            Directory.CreateDirectory(tempDir);
            string tempChildPath = Path.Combine(tempDir, child.Name);
            File.WriteAllBytes(tempChildPath, rawChild);

            var standalone = new RpfFile(tempChildPath, child.Name);
            standalone.ScanStructure(null, null);
            var firstGxt = standalone.AllEntries.OfType<RpfBinaryFileEntry>().First(e => e.NameLower.EndsWith(".gxt2"));
            byte[] origGxtBytes = standalone.ExtractFile(firstGxt);

            // Re-inject into NG-encrypted standalone RPF
            RpfFile.CreateFile(standalone.Root, firstGxt.Name, origGxtBytes, overwrite: true);

            // Re-open from scratch and verify NG header decryption + binary decompression matches byte-for-byte!
            var reopened = new RpfFile(tempChildPath, child.Name);
            reopened.ScanStructure(null, err => throw new Exception("Reopen NG error: " + err));
            var reopenedGxt = reopened.AllEntries.OfType<RpfBinaryFileEntry>().First(e => e.NameLower == firstGxt.NameLower);
            byte[] roundtripBytes = reopened.ExtractFile(reopenedGxt);

            bool identical = origGxtBytes.Length == roundtripBytes.Length && origGxtBytes.SequenceEqual(roundtripBytes);
            bool keptNg = reopened.Encryption == RpfEncryption.NG;

            sw.Stop();
            var res = new Dictionary<string, object>
            {
                ["ok"] = identical && keptNg,
                ["encryption"] = reopened.Encryption.ToString(),
                ["tested_gxt2"] = firstGxt.Name,
                ["bytes_length"] = roundtripBytes.Length,
                ["byte_identical"] = identical,
                ["elapsed_ms"] = sw.ElapsedMilliseconds
            };
            Console.WriteLine(JsonSerializer.Serialize(res, new JsonSerializerOptions { WriteIndented = true }));
            return (identical && keptNg) ? 0 : 3;
        }
    }
}
