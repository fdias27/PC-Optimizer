// Executed only by the administrative component installer / uninstaller.
// No caller-supplied paths, service names, accounts or commands.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Principal;
using System.ServiceProcess;
using Microsoft.Win32;

[assembly: AssemblyTitle("PC Optimizer CPU Service Setup")]


internal static class CpuSetup
{
    const string Name = "PCOptimizerCpuReader";
    static readonly string Folder = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "PC Optimizer", "CPU");
    static readonly string Reader = Path.Combine(Folder, "CpuReader.exe");

    internal static string CreateArguments()
    {
        return "create " + Name + " type= own start= demand binPath= \"\\\"" + Reader +
               "\\\"\" DisplayName= \"PC Optimizer CPU Reader\"";
    }

    private static void Configure(string arguments)
    {
        var info = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "sc.exe"), arguments);
        info.UseShellExecute = false;
        info.CreateNoWindow = true;
        info.WorkingDirectory = Environment.SystemDirectory;
        using (var process = Process.Start(info)) {
            if (!process.WaitForExit(15000) || process.ExitCode != 0)
                throw new InvalidOperationException("Windows service configuration failed");
        }
    }

    private static bool Installed()
    {
        using (var key = Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Services\" + Name)) {
            if (key == null) return false;
            // Only manage a standalone Win32 service, never a shared host.
            if (!Object.Equals(key.GetValue("Type"), (int)ServiceType.Win32OwnProcess) ||
                !String.Equals(key.GetValue("ImagePath") as string, "\"" + Reader + "\"",
                               StringComparison.OrdinalIgnoreCase) ||
                !String.Equals(key.GetValue("ObjectName") as string, "LocalSystem",
                               StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Service name in use");
            return true;
        }
    }

    private static void StopReader()
    {
        using (var service = new ServiceController(Name)) {
            var limit = TimeSpan.FromSeconds(15);
            if (service.Status == ServiceControllerStatus.StartPending)
                service.WaitForStatus(ServiceControllerStatus.Running, limit);
            if (service.Status == ServiceControllerStatus.Stopped) return;
            if (service.Status != ServiceControllerStatus.StopPending) {
                if (service.DependentServices.Length != 0)
                    throw new InvalidOperationException("Unexpected service dependency");
                try { service.Stop(); }
                catch (InvalidOperationException) {
                    service.Refresh();
                    if (service.Status != ServiceControllerStatus.Stopped &&
                        service.Status != ServiceControllerStatus.StopPending) throw;
                }
            }
            service.WaitForStatus(ServiceControllerStatus.Stopped, limit);
        }
    }

    private static void Register(bool exists)
    {
        if (!File.Exists(Reader)) throw new FileNotFoundException();
        if (!exists) Configure(CreateArguments());
        try {
            if (!Installed()) throw new InvalidOperationException();
            // PawnIO itself can be demand-start. Let Windows order both starts.
            Configure("config " + Name + " start= demand depend= PawnIO");
            Configure("description " + Name + " \"Supplies CPU temperature and power to PC Optimizer on demand.\"");
            Configure("privs " + Name + " SeChangeNotifyPrivilege/SeCreateGlobalPrivilege");
            // Administrators and SYSTEM manage the service. Interactive users
            // receive just SERVICE_QUERY_STATUS (4) and SERVICE_START (16).
            Configure("sdset " + Name + " D:(A;;0xf01ff;;;SY)(A;;0xf01ff;;;BA)(A;;0x14;;;IU)");
        }
        catch {
            if (!exists) Configure("delete " + Name);
            throw;
        }
    }

    public static int Main(string[] args)
    {
        if (args.Length != 1 || (args[0] != "stop" && args[0] != "register" && args[0] != "remove"))
            return 2;
        try {
            var principal = new WindowsPrincipal(WindowsIdentity.GetCurrent());
            if (!principal.IsInRole(WindowsBuiltInRole.Administrator)) return 5;
            if (args[0] != "stop" && !String.Equals(
                AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\'), Folder, StringComparison.OrdinalIgnoreCase))
                return 3;
            bool exists = Installed();
            if (exists) StopReader();
            if (args[0] == "register") Register(exists);
            if (args[0] == "remove" && exists) Configure("delete " + Name);
            return 0;
        }
        catch (Exception) { return 1; }
    }
}

