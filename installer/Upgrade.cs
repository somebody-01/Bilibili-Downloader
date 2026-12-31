// .NET Framework 4.x, x64. The confirmed version selects an embedded manifest.
// The registration and installed files must independently match that manifest.
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;

internal sealed class Upgrade
{
    const int Unsafe = 10, Registration = 11, Busy = 12, Conflict = 13;
    const int Payload = 14, Failure = 15, Recovery = 16, CleanupWarning = 17;
    const string ScratchPrefix = ".upgrade-";
    const string Uninstaller = "Uninstall.exe";
    const string Presets = @"personal-defaults\";
    static readonly StringComparer Names = StringComparer.OrdinalIgnoreCase;

    sealed class Rejected : Exception
    {
        public readonly int Code;
        public Rejected(int code) { Code = code; }
    }

    static void Require(bool ok, int code)
    {
        if (!ok) throw new Rejected(code);
    }

    static int Status(Exception ex)
    {
        if (ex is Rejected) return ((Rejected)ex).Code;
        int error = ex is Win32Exception ? ((Win32Exception)ex).NativeErrorCode : ex.HResult & 65535;
        if (error == 32 || error == 33 || error == 1224) return Busy;
        return Failure;
    }

    // Hold directory handles without delete sharing. Pin each parent before
    // descending into it and open the leaf itself without following links.
    const uint Read = 0x80000000, Write = 0x40000000, Delete = 0x10000;
    const uint OpenLink = 0x200000, BackupSemantics = 0x2000000;
    const uint CreateNew = 1, OpenExisting = 3, ShareRead = 1, ShareWrite = 2;
    const uint DirectoryBit = 0x10, ReparseBit = 0x400;

    [StructLayout(LayoutKind.Sequential)]
    struct FileInfo
    {
        public uint Attributes;
        public System.Runtime.InteropServices.ComTypes.FILETIME Creation, Access, LastWrite;
        public uint Volume, HighSize, LowSize, Links, HighIndex, LowIndex;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern SafeFileHandle CreateFile(string path, uint access, uint share, IntPtr sa,
                                            uint mode, uint flags, IntPtr template);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool CreateDirectory(string name, IntPtr sa);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool GetFileInformationByHandle(SafeFileHandle file, out FileInfo info);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern uint GetFinalPathNameByHandle(SafeFileHandle file, StringBuilder path,
                                                uint size, uint flags);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern uint GetFileAttributes(string path);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool SetFileInformationByHandle(SafeFileHandle file, int kind,
                                                  byte[] buffer, uint size);

    static SafeFileHandle Open(string path, uint access, uint share, bool create,
                               bool directory, int missing)
    {
        Require(path.Length < 260, Unsafe);
        var handle = CreateFile(path, access, share, IntPtr.Zero, create ? CreateNew : OpenExisting,
                                OpenLink | (directory ? BackupSemantics : 0), IntPtr.Zero);
        try
        {
            if (handle.IsInvalid)
            {
                int error = Marshal.GetLastWin32Error();
                if (error == 2 || error == 3) throw new Rejected(missing);
                if (error == 5 && !directory && missing == Conflict) throw new Rejected(Busy);
                throw new Win32Exception(error);
            }
            FileInfo info;
            if (!GetFileInformationByHandle(handle, out info)) throw new Win32Exception();
            Require((info.Attributes & ReparseBit) == 0 &&
                    ((info.Attributes & DirectoryBit) != 0) == directory, Unsafe);
            Require(directory || info.Links == 1, Unsafe);
            return handle;
        }
        catch { handle.Dispose(); throw; }
    }

    static FileStream OpenFile(string path, int missing, bool modify, bool exclusive, bool create)
    {
        var handle = Open(path, Read | (modify ? Write | Delete : exclusive ? Write : 0),
                          exclusive ? 0 : ShareRead, create, false, missing);
        try { return new FileStream(handle, modify ? FileAccess.ReadWrite : FileAccess.Read); }
        catch { handle.Dispose(); throw; }
    }

    static string Canonical(SafeFileHandle directory)
    {
        var path = new StringBuilder(1024);
        uint n = GetFinalPathNameByHandle(directory, path, (uint)path.Capacity, 0);
        if (n == 0) throw new Win32Exception();
        Require(n < path.Capacity && path.ToString().StartsWith(@"\\?\", StringComparison.Ordinal), Unsafe);
        return path.ToString(4, (int)n - 4);
    }

    // FILE_RENAME_INFO on x64: flags, padding, null root handle, byte length,
    // then a UTF-16 absolute path. Never allow overwriting an existing name.
    // Renaming by handle keeps exclusive locks through commit or rollback.
    static void Move(FileStream file, string destination)
    {
        byte[] name = Encoding.Unicode.GetBytes(destination);
        byte[] data = new byte[24 + name.Length];
        Buffer.BlockCopy(BitConverter.GetBytes(name.Length), 0, data, 16, 4);
        Buffer.BlockCopy(name, 0, data, 20, name.Length);
        if (!SetFileInformationByHandle(file.SafeFileHandle, 3, data, (uint)data.Length))
            throw new Win32Exception();
    }

    static bool Discard(SafeFileHandle handle)
    {
        // FileDispositionInfo addresses exactly this open item. A directory
        // must be empty; never recurse into, or delete, unlisted contents.
        return SetFileInformationByHandle(handle, 4, new byte[] { 1, 0, 0, 0 }, 4);
    }

    static void CheckParts(string relative)
    {
        foreach (string part in relative.Split('\\'))
        {
            Require(part.Length > 0 && part.IndexOfAny(Path.GetInvalidFileNameChars()) < 0 &&
                    part[part.Length - 1] != '.' && part[part.Length - 1] != ' ', Unsafe);
            string stem = part.Split('.')[0].TrimEnd().ToUpperInvariant();
            Require(stem != "NUL" && stem != "CON" && stem != "PRN" && stem != "AUX" &&
                    !(stem.Length == 4 && (stem.StartsWith("COM", StringComparison.Ordinal) ||
                      stem.StartsWith("LPT", StringComparison.Ordinal)) &&
                      "0123456789¹²³".IndexOf(stem[3]) >= 0), Unsafe);
        }
    }

    static bool Within(string path, string parent)
    {
        return parent.Length > 0 && (Names.Equals(path, parent) ||
                path.StartsWith(parent + "\\", StringComparison.OrdinalIgnoreCase));
    }

    static void CheckRoot(string path)
    {
        Require(path.Length > 3 && path.Length < 248 && path[1] == ':' && path[2] == '\\' &&
                ((path[0] >= 'a' && path[0] <= 'z') || (path[0] >= 'A' && path[0] <= 'Z')), Unsafe);
        CheckParts(path.Substring(3));
        Require(Names.Equals(path, Path.GetFullPath(path)) &&
                new DriveInfo(path.Substring(0, 3)).DriveType == DriveType.Fixed, Unsafe);
    }

    sealed class Entry
    {
        public string Before, After, Name;
        public bool Changed { get { return Before != After; } }
    }

    readonly string scope, root, stage, title, launcher, oldVersion, newVersion;
    readonly string appKey, arpKey, marker, identity, section;
    readonly bool personal, machine;
    readonly int size;
    readonly List<Entry> entries = new List<Entry>();

    Upgrade(string[] args)
    {
        Require(Environment.Is64BitProcess && args.Length == 4 &&
                (args[0] == "AllUsers" || args[0] == "CurrentUser"), Unsafe);
        scope = args[0];
        machine = scope == "AllUsers";
        root = args[1];
        stage = args[2];
        CheckRoot(root);
        CheckRoot(stage);

        var resource = Assembly.GetExecutingAssembly().GetManifestResourceStream("Upgrade.Inventory." + args[3]);
        Require(resource != null, Registration);
        using (var input = new StreamReader(resource))
        {
            string[] header = input.ReadLine().Split('\t');
            Require(header.Length == 6 && header[3] == args[3], Registration);
            string id = header[0];
            title = header[1];
            launcher = header[2];
            oldVersion = header[3];
            newVersion = header[4];
            size = Int32.Parse(header[5], System.Globalization.CultureInfo.InvariantCulture);
            personal = id == "XournalPP-Personal";
            appKey = personal ? @"Software\XournalPP-Personal" : @"Software\LocalApps\" + id;
            arpKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\" +
                     (personal ? id : "LocalApps." + id);
            section = personal ? "Personal" : "LocalApps";
            identity = personal ? "XournalPP.Personal.1" : "LocalApps." + id + ".1";
            marker = personal ? ".xopp-personal-install.ini" : "." + id + "-nsis.ini";
            string line;
            var seen = new HashSet<string>(Names);
            while ((line = input.ReadLine()) != null)
            {
                string[] row = line.Split('\t');
                Require(row.Length == 3 && seen.Add(row[2]) && !Names.Equals(row[2], marker), Payload);
                CheckParts(row[2]);
                entries.Add(new Entry { Before = row[0], After = row[1], Name = row[2] });
            }
        }
    }

    static string Value(RegistryKey key, string name)
    {
        object item = key.GetValue(name, null, RegistryValueOptions.DoNotExpandEnvironmentNames);
        Require(item is string && key.GetValueKind(name) == RegistryValueKind.String, Registration);
        return (string)item;
    }

    void CheckArp(RegistryKey arp)
    {
        Require(arp != null && Names.Equals(Value(arp, "InstallLocation"), root) &&
                Value(arp, "DisplayName") == title && Value(arp, "DisplayVersion") == oldVersion &&
                Names.Equals(Value(arp, "DisplayIcon"), "\"" + Path.Combine(root, launcher) + "\",0") &&
                Names.Equals(Value(arp, "UninstallString"), "\"" + Path.Combine(root, Uninstaller) +
                             "\" /" + scope) && arp.GetValue("EstimatedSize") is int, Registration);
    }

    RegistryKey Hive(bool allUsers)
    {
        return RegistryKey.OpenBaseKey(allUsers ? RegistryHive.LocalMachine : RegistryHive.CurrentUser,
                                       RegistryView.Registry64);
    }

    bool CheckRegistration()
    {
        using (var opposite = Hive(!machine))
        using (var otherApp = opposite.OpenSubKey(appKey))
        using (var otherArp = opposite.OpenSubKey(arpKey))
        {
            Require((otherApp == null || otherApp.GetValue("InstallDir") == null) &&
                    (otherArp == null || otherArp.GetValue("InstallLocation") == null), Registration);
        }
        using (var hive = Hive(machine))
        using (var app = hive.OpenSubKey(appKey))
        using (var arp = hive.OpenSubKey(arpKey))
        {
            Require(app != null && Names.Equals(Value(app, "InstallDir"), root), Registration);
            CheckArp(arp);
            if (!personal) return false;
            string settings = Value(app, "HasSettings");
            Require(settings == "0" || settings == "1", Registration);
            return settings == "1";
        }
    }

    void CheckMarker()
    {
        var file = OpenFile(Path.Combine(root, marker), Registration, false, true, false);
        held.Add(file);
        Require(file.Length <= 4096, Registration);
        var expected = new Dictionary<string, string>(StringComparer.Ordinal);
        using (var reader = new StreamReader(file, Encoding.UTF8, true, 1024, true))
        {
            Require(reader.ReadLine() == "[" + section + "]", Registration);
            string line;
            while ((line = reader.ReadLine()) != null)
            {
                if (line.Length == 0) continue;
                string[] pair = line.Split('=');
                Require(pair.Length == 2 && !expected.ContainsKey(pair[0]), Registration);
                expected.Add(pair[0], pair[1]);
            }
        }
        string value;
        Require(expected.Count == 3 && expected.TryGetValue("Identity", out value) && value == identity &&
                expected.TryGetValue("Scope", out value) && value == scope &&
                expected.TryGetValue("CreatedRoot", out value) && (value == "0" || value == "1"), Registration);
    }

    [DllImport("ktmw32.dll", SetLastError = true)]
    static extern SafeFileHandle CreateTransaction(IntPtr sa, IntPtr guid, uint options,
        uint isolation, uint flags, uint timeout, IntPtr description);
    [DllImport("ktmw32.dll", SetLastError = true)]
    static extern bool CommitTransaction(SafeFileHandle transaction);
    [DllImport("advapi32.dll", CharSet = CharSet.Unicode)]
    static extern int RegOpenKeyTransacted(SafeRegistryHandle parent, string name, uint options,
        uint access, out SafeRegistryHandle key, SafeFileHandle transaction, IntPtr reserved);

    void CommitRegistration(bool settings)
    {
        // Keep the original ARP key and all shortcut/association choices.
        // Closing an uncommitted transaction aborts both value updates.
        Require(CheckRegistration() == settings, Registration);
        using (var hive = Hive(machine))
        using (var tx = CreateTransaction(IntPtr.Zero, IntPtr.Zero, 0, 0, 0, 0, IntPtr.Zero))
        {
            if (tx.IsInvalid) throw new Win32Exception();
            SafeRegistryHandle handle;
            // KEY_QUERY_VALUE | KEY_SET_VALUE | KEY_WOW64_64KEY
            int result = RegOpenKeyTransacted(hive.Handle, arpKey, 0, 0x103, out handle, tx, IntPtr.Zero);
            if (result != 0) throw new Win32Exception(result);
            using (var arp = RegistryKey.FromHandle(handle, RegistryView.Registry64))
            {
                CheckArp(arp);
                arp.SetValue("EstimatedSize", size, RegistryValueKind.DWord);
                arp.SetValue("DisplayVersion", newVersion, RegistryValueKind.String);
            }
            if (!CommitTransaction(tx)) throw new Win32Exception();
            committed = true;
        }
    }

    readonly Dictionary<string, SafeFileHandle> pins = new Dictionary<string, SafeFileHandle>(Names);
    readonly List<string> created = new List<string>();
    readonly HashSet<string> oldPresetFolders = new HashSet<string>(Names);
    bool committed, madeScratch;
    readonly List<FileStream> held = new List<FileStream>();
    string scratch;
    SafeFileHandle scratchDir;
    FileStream recoveryMap;

    SafeFileHandle Pin(string path, int missing, bool create)
    {
        SafeFileHandle handle;
        if (pins.TryGetValue(path, out handle)) return handle;
        bool made = create && CreateDirectory(path, IntPtr.Zero);
        if (create && !made && Marshal.GetLastWin32Error() != 183) throw new Win32Exception();
        bool preset = oldPresetFolders.Contains(path);
        try
        {
            handle = Open(path, 0x80 | (made || preset ? Delete : 0), ShareRead | ShareWrite,
                          false, true, missing);
        }
        catch (Win32Exception)
        {
            // The old directory may be in use. Its removal is optional and
            // must never require a path-based retry after releasing this pin.
            if (!preset) throw;
            handle = Open(path, 0x80, ShareRead | ShareWrite, false, true, missing);
        }
        pins.Add(path, handle);
        if (made) created.Add(path);
        return handle;
    }

    string PinRoot(string path)
    {
        string current = path.Substring(0, 3);
        foreach (string component in path.Substring(3).Split('\\'))
        {
            current = Path.Combine(current, component);
            Pin(current, Unsafe, false);
        }
        string real = Canonical(pins[path]);
        CheckRoot(real);
        return real;
    }

    void PinRoots()
    {
        string installed = PinRoot(root);
        string source = PinRoot(stage);
        Require(!Within(installed, source) && !Within(source, installed), Unsafe);
        Require(installed.Length <= (personal ? 135 : 140), Unsafe);
        Require(!Within(installed, Environment.GetFolderPath(Environment.SpecialFolder.Windows)), Unsafe);
        var protectedFolders = new [] {
            Environment.SpecialFolder.ProgramFiles, Environment.SpecialFolder.ProgramFilesX86,
            Environment.SpecialFolder.UserProfile, Environment.SpecialFolder.CommonApplicationData,
            Environment.SpecialFolder.ApplicationData, Environment.SpecialFolder.LocalApplicationData,
            Environment.SpecialFolder.DesktopDirectory, Environment.SpecialFolder.CommonDesktopDirectory,
            Environment.SpecialFolder.MyDocuments, Environment.SpecialFolder.StartMenu,
            Environment.SpecialFolder.CommonStartMenu
        };
        foreach (var folder in protectedFolders)
            Require(!Names.Equals(installed, Environment.GetFolderPath(folder)), Unsafe);
        if (machine)
            Require(!Within(installed, Environment.GetFolderPath(Environment.SpecialFolder.UserProfile)), Unsafe);
        else
            Require(!Within(installed, Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles)) &&
                    !Within(installed, Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86)), Unsafe);
    }

    string Resolve(string parent, string relative, int missing, bool create)
    {
        string path = Path.Combine(parent, relative);
        Require(path.Length < 260, Unsafe);
        string current = parent;
        string[] parts = relative.Split('\\');
        for (int i = 0; i < parts.Length - 1; ++i)
        {
            current = Path.Combine(current, parts[i]);
            Pin(current, missing, create);
        }
        return path;
    }

    static void RequireMissing(string path)
    {
        if (GetFileAttributes(path) != UInt32.MaxValue) throw new Rejected(Conflict);
        int error = Marshal.GetLastWin32Error();
        if (error != 2 && error != 3) throw new Win32Exception(error);
    }

    static string Hash(FileStream file)
    {
        file.Position = 0;
        using (var sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(file)).Replace("-", "").ToLowerInvariant();
    }

    static bool IsUninstaller(FileStream file)
    {
        // The generated uninstaller is not part of the build-time payload.
        // Require a PE image with an aligned NSIS uninstaller header.
        if (file.Length < 540 || file.Length > 128L * 1024 * 1024) return false;
        file.Position = 0;
        using (var reader = new BinaryReader(file, Encoding.ASCII, true))
        {
            if (reader.ReadUInt16() != 0x5a4d) return false;
            file.Position = 60;
            uint pe = reader.ReadUInt32();
            if (pe < 64 || pe > file.Length - 4) return false;
            file.Position = pe;
            if (reader.ReadUInt32() != 0x4550) return false;
            for (long offset = 512; offset <= file.Length - 28; offset += 512)
            {
                file.Position = offset;
                if ((reader.ReadUInt32() & 1) != 0 && reader.ReadUInt32() == 0xdeadbeef &&
                    Encoding.ASCII.GetString(reader.ReadBytes(12)) == "NullsoftInst") return true;
            }
        }
        return false;
    }

    sealed class Change
    {
        public string Target, Backup, Incoming;
        public FileStream Old, Fresh;
        public bool MovedOld, MovedFresh;
    }
    readonly List<Change> changes = new List<Change>();

    void Prepare(Entry item)
    {
        bool adding = item.Before == "-";
        if (personal && !adding && item.After == "-" &&
            item.Name.StartsWith(Presets, StringComparison.OrdinalIgnoreCase))
        {
            // Called only for selected presets. Record manifest parents only.
            for (string part = Path.GetDirectoryName(item.Name); !String.IsNullOrEmpty(part);
                 part = Path.GetDirectoryName(part))
                oldPresetFolders.Add(Path.Combine(root, part));
        }
        string target = Resolve(root, item.Name, Conflict, adding);
        FileStream original = null;
        if (adding) RequireMissing(target);
        else
        {
            // Request write access to executable images even if their contents
            // stay the same. A mapped program (including xournalpp.exe) blocks it.
            bool binary = item.Name.EndsWith(".exe", StringComparison.OrdinalIgnoreCase) ||
                          item.Name.EndsWith(".dll", StringComparison.OrdinalIgnoreCase) ||
                          item.Name.EndsWith(".pyd", StringComparison.OrdinalIgnoreCase);
            original = OpenFile(target, Conflict, item.Changed, item.Changed || binary, false);
            held.Add(original);
            Require(Hash(original) == item.Before, Conflict);
        }
        Change change = null;
        if (item.Changed)
        {
            string stem = Path.Combine(scratch, changes.Count.ToString("D6"));
            change = new Change { Target = target, Old = original,
                                  Backup = stem + ".old", Incoming = stem + ".new" };
            changes.Add(change);
        }
        if (item.After == "-") return;
        string path = Resolve(stage, item.Name, Payload, false);
        using (var source = OpenFile(path, Payload, false, false, false))
        {
            if (item.Changed)
            {
                change.Fresh = OpenFile(change.Incoming, Failure, true, true, true);
                held.Add(change.Fresh);
                source.CopyTo(change.Fresh);
                change.Fresh.Flush(true);
            }
            FileStream verify = item.Changed ? change.Fresh : source;
            if (item.After == "*")
                Require(Names.Equals(item.Name, Uninstaller) && IsUninstaller(verify), Payload);
            else
                Require(Hash(verify) == item.After, Payload);
        }
    }

    void WriteRecoveryMap()
    {
        var lines = new StringBuilder();
        lines.AppendLine(root);
        lines.AppendLine("old backup\tincoming file\tdestination relative to install folder");
        foreach (var c in changes)
            lines.Append(c.Old == null ? "-" : Path.GetFileName(c.Backup)).Append('\t')
                 .Append(c.Fresh == null ? "-" : Path.GetFileName(c.Incoming)).Append('\t')
                 .AppendLine(c.Target.Substring(root.Length + 1));
        recoveryMap = OpenFile(Path.Combine(scratch, "rollback.txt"), Failure, true, true, true);
        held.Add(recoveryMap);
        byte[] data = Encoding.UTF8.GetBytes("\ufeff" + lines);
        recoveryMap.Write(data, 0, data.Length);
        recoveryMap.Flush(true);
    }

    void CheckForRecovery()
    {
        // Inspect top-level names only. A previous run may have stopped even
        // before writing rollback.txt. Never load or execute recovery files.
        foreach (string dir in Directory.EnumerateDirectories(root, ScratchPrefix + "*",
                                                               SearchOption.TopDirectoryOnly))
        {
            string name = Path.GetFileName(dir);
            if (!name.StartsWith(ScratchPrefix, StringComparison.OrdinalIgnoreCase)) continue;
            string id = name.Substring(ScratchPrefix.Length);
            Guid prior;
            if ((id.Length == 32 && Guid.TryParseExact(id, "N", out prior)) ||
                (id.Length == 36 && Guid.TryParseExact(id, "D", out prior)))
                throw new Rejected(Recovery);
        }
    }

    void Install()
    {
        PinRoots();
        CheckMarker();
        CheckForRecovery();
        bool settings = CheckRegistration();
        scratch = Path.Combine(root, ScratchPrefix + Guid.NewGuid().ToString("N"));
        if (!CreateDirectory(scratch, IntPtr.Zero)) throw new Win32Exception();
        madeScratch = true;
        scratchDir = Open(scratch, 0x80 | Delete, ShareRead | ShareWrite, false, true, Failure);
        // Only embedded manifest paths participate in replacement. Unlisted
        // user files, links, downloads and generated caches remain untouched.
        foreach (var item in entries)
        {
            if (personal && !settings && item.Name.StartsWith(Presets, StringComparison.OrdinalIgnoreCase))
                continue;
            Prepare(item);
        }
        WriteRecoveryMap();
        foreach (var c in changes)
        {
            if (c.Old != null) { Move(c.Old, c.Backup); c.MovedOld = true; }
            if (c.Fresh != null) { Move(c.Fresh, c.Target); c.MovedFresh = true; }
        }
        CommitRegistration(settings);
    }

    bool Rollback()
    {
        bool restored = true;
        for (int i = changes.Count - 1; i >= 0; --i)
        {
            var c = changes[i];
            try
            {
                if (c.MovedFresh) Move(c.Fresh, c.Incoming);
                if (c.MovedOld) Move(c.Old, c.Target);
            }
            catch (Exception) { restored = false; }
        }
        return restored;
    }

    static bool Missing(string path)
    {
        if (GetFileAttributes(path) != UInt32.MaxValue) return false;
        int error = Marshal.GetLastWin32Error();
        return error == 2 || error == 3;
    }

    static bool Close(IDisposable item)
    {
        try { item.Dispose(); return true; }
        catch (Exception) { return false; }
    }

    static bool RemoveFile(FileStream file, string path)
    {
        if (file == null) return true;
        bool marked;
        try { marked = Discard(file.SafeFileHandle); }
        catch (Exception) { marked = false; }
        bool closed = Close(file);
        return marked && closed && Missing(path);
    }

    static bool RemoveDirectory(SafeFileHandle handle, string path, bool keepNonempty)
    {
        // Work solely on the pinned original directory. A user file or
        // subdirectory must never be removed to make a folder empty.
        bool marked = Discard(handle);
        int error = marked ? 0 : Marshal.GetLastWin32Error();
        if (!Close(handle)) return false;
        if (!marked) return keepNonempty && error == 145; // ERROR_DIR_NOT_EMPTY
        return Missing(path);
    }

    bool Cleanup(int status)
    {
        bool ok = true;
        if (status != Recovery)
        {
            foreach (var c in changes)
                ok &= committed ? RemoveFile(c.Old, c.Backup) : RemoveFile(c.Fresh, c.Incoming);
            // Keep the mapping if any verified backup could not be removed.
            if (ok && recoveryMap != null)
                ok = RemoveFile(recoveryMap, Path.Combine(scratch, "rollback.txt"));
        }
        foreach (var file in held) ok &= Close(file);
        if (scratchDir != null)
        {
            if (status == Recovery || !ok) ok &= Close(scratchDir);
            else ok &= RemoveDirectory(scratchDir, scratch, false);
        }
        else if (madeScratch) ok = false;
        if (committed)
        {
            var candidates = new List<string>(oldPresetFolders);
            candidates.Sort((a, b) => b.Length.CompareTo(a.Length));
            foreach (string path in candidates)
                ok &= RemoveDirectory(pins[path], path, true);
        }
        else if (status != Recovery)
        {
            for (int i = created.Count - 1; i >= 0; --i)
                ok &= RemoveDirectory(pins[created[i]], created[i], true);
        }
        foreach (var handle in pins.Values) ok &= Close(handle);
        return ok;
    }

    int Run()
    {
        int status = 0;
        try { Install(); }
        catch (Exception ex)
        {
            if (committed) status = CleanupWarning;
            else status = Rollback() ? Status(ex) : Recovery;
        }
        try { if (Cleanup(status)) return status; }
        catch (Exception) { }
        // An ARP commit is final. Never roll back after backup deletion starts.
        return committed ? CleanupWarning : Recovery;
    }

    static int Main(string[] args)
    {
        try { return new Upgrade(args).Run(); }
        catch (Exception ex) { return Status(ex); }
    }
}
