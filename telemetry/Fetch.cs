// Setup-time only. Obtain fixed NuGet versions, verify the catalog SHA-512,
// and stage only .NET Framework assemblies. Never run package scripts.
using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;
using System.Xml.Linq;

internal static class Fetch
{
    const string Api = "https://api.nuget.org/v3/";
    const string PackagesUrl = "https://api.nuget.org/v3-flatcontainer/";
    static readonly string[] Packages = {
        "LibreHardwareMonitorLib/0.9.6", "HidSharp/2.6.4", "DiskInfoToolkit/1.1.2",
        "RAMSPDToolkit-NDD/1.4.2", "BlackSharp.Core/1.0.7", "System.Memory/4.6.3",
        "System.Buffers/4.6.1", "System.Numerics.Vectors/4.6.1",
        "System.Runtime.CompilerServices.Unsafe/6.1.2", "System.Threading.AccessControl/10.0.3",
        "System.Security.AccessControl/6.0.0", "System.Security.Principal.Windows/5.0.0"
    };
    // System.Management is included with .NET Framework on Windows.
    static readonly string[] Targets = {
        "net48","net472","net471","net47","net462","net461","net46","net452","net451",
        "net45","net40","net35","net20","netstandard2.0"
    };
    static byte[] Download(string url)
    {
        if (!url.StartsWith(Api, StringComparison.Ordinal) &&
            !url.StartsWith(PackagesUrl, StringComparison.Ordinal)) throw new InvalidDataException();
        var request = (HttpWebRequest)WebRequest.Create(url);
        request.AutomaticDecompression = DecompressionMethods.GZip | DecompressionMethods.Deflate;
        request.AllowAutoRedirect = false;
        request.Timeout = 30000;
        request.ReadWriteTimeout = 30000;
        request.UserAgent = "PCOptimizerSetup/1.0";
        using (var response = (HttpWebResponse)request.GetResponse())
        using (var stream = response.GetResponseStream())
        using (var dest = new MemoryStream()) {
            if (response.StatusCode != HttpStatusCode.OK) throw new InvalidDataException();
            byte[] buf = new byte[65536];
            int len;
            while ((len = stream.Read(buf,0,buf.Length)) > 0) {
                if (dest.Length + len > 32*1024*1024) throw new InvalidDataException();
                dest.Write(buf,0,len);
            }
            return dest.ToArray();
        }
    }

    static Dictionary<string,object> Metadata(string url)
    {
        return new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(
            Encoding.UTF8.GetString(Download(url)).TrimStart('\uFEFF'));
    }

    static void GetPackage(string spec, string folder)
    {
        string path = spec.ToLowerInvariant();
        string id = path.Split('/')[0], version = path.Split('/')[1];
        var registration = Metadata(Api + "registration5-gz-semver2/" + path + ".json");
        var entry = registration["catalogEntry"];
        string catalogUrl = entry as string ?? (string)((Dictionary<string,object>)entry)["@id"];
        if (!catalogUrl.StartsWith(Api + "catalog0/", StringComparison.Ordinal))
            throw new InvalidDataException();
        var meta = Metadata(catalogUrl);
        if (!id.Equals((string)meta["id"], StringComparison.OrdinalIgnoreCase) ||
            version != (string)meta["version"] || (string)meta["packageHashAlgorithm"] != "SHA512")
            throw new InvalidDataException();
        byte[] zip = Download(PackagesUrl + path + "/" + id + "." + version + ".nupkg");
        using (var hash = SHA512.Create()) {
            if (Convert.ToBase64String(hash.ComputeHash(zip)) != (string)meta["packageHash"])
                throw new InvalidDataException("Invalid package digest");
        }
        Extract(zip, folder, id);
    }

    internal static void Extract(byte[] zip, string folder, string id)
    {
        using (var archive = new ZipArchive(new MemoryStream(zip), ZipArchiveMode.Read)) {
            foreach (var item in archive.Entries) {
                if (item.FullName.IndexOf('/') >= 0 ||
                    !System.Text.RegularExpressions.Regex.IsMatch(item.Name, @"(?i)^(license|third-party-notices|thirdpartynotices)(\.[a-z]+)?$")) continue;
                File.WriteAllBytes(Path.Combine(folder, id+"-"+item.Name+".txt"), ReadEntry(item));
            }
            foreach (var target in Targets) {
                string prefix = "lib/" + target + "/";
                var dlls = archive.Entries.Where(x =>
                    x.FullName.StartsWith(prefix,StringComparison.OrdinalIgnoreCase) &&
                    x.FullName.Substring(prefix.Length) == x.Name &&
                    System.Text.RegularExpressions.Regex.IsMatch(x.Name, @"(?i)^[a-z0-9._-]+\.dll$")).ToList();
                if (dlls.Count == 0) continue;
                foreach (var dll in dlls)
                    File.WriteAllBytes(Path.Combine(folder, dll.Name),ReadEntry(dll));
                return;
            }
            if (archive.Entries.Any(e => e.FullName.StartsWith("lib/net4") && e.Name == "_._")) return;
            throw new InvalidDataException("No compatible assembly");
        }
    }

    static byte[] ReadEntry(ZipArchiveEntry e)
    {
        if (e.Length > 32*1024*1024) throw new InvalidDataException();
        using (var input = e.Open())
        using (var buffer = new MemoryStream()) {
            input.CopyTo(buffer);
            return buffer.ToArray();
        }
    }

    static void Configure(string folder)
    {
        XNamespace ns = "urn:schemas-microsoft-com:asm.v1";
        var bindings = new XElement(ns+"assemblyBinding");
        foreach (var file in Directory.GetFiles(folder, "*.dll")) {
            var name = AssemblyName.GetAssemblyName(file);
            var token = name.GetPublicKeyToken();
            if (token == null || token.Length == 0) continue;
            bindings.Add(new XElement(ns+"dependentAssembly",
                new XElement(ns+"assemblyIdentity", new XAttribute("name", name.Name),
                    new XAttribute("publicKeyToken", BitConverter.ToString(token).Replace("-","").ToLowerInvariant()),
                    new XAttribute("culture", "neutral")),
                new XElement(ns+"bindingRedirect", new XAttribute("oldVersion", "0.0.0.0-"+name.Version),
                    new XAttribute("newVersion", name.Version.ToString()))));
        }
        new XDocument(new XElement("configuration",new XElement("runtime", bindings)))
            .Save(Path.Combine(folder, "CpuReader.exe.config"));
    }

    public static int Main()
    {
        string folder = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "payload");
        string step = "initialization";
        try {
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            Directory.CreateDirectory(folder);
            foreach (var spec in Packages) {
                step = spec;
                GetPackage(spec, folder);
            }
            step = "assembly validation";
            if (!File.Exists(Path.Combine(folder,"LibreHardwareMonitorLib.dll"))) return 3;
            Configure(folder);
            File.WriteAllLines(Path.Combine(folder,"Sources.txt"), Packages.Select(
                x => "https://www.nuget.org/packages/"+x).Concat(new[] {
                "LibreHardwareMonitorLib (MPL-2.0): https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/tree/v0.9.6",
                "PawnIO: https://github.com/namazso/PawnIO.Setup/releases/tag/2.2.0" }));
            return 0;
        }
        catch (Exception ex) {
            File.WriteAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"sensor-error.txt"),
                               step + " (" + ex.GetType().Name + ")");
            return 1;
        }
    }
}
