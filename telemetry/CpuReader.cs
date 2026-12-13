using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.MemoryMappedFiles;
using System.Reflection;
using System.Security.AccessControl;
using System.Security.Principal;
using System.ServiceProcess;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using LibreHardwareMonitor.Hardware;

[assembly: AssemblyTitle("PC Optimizer CPU Sensors")]
[assembly: AssemblyDescription("CPU temperature and package power for PC Optimizer")]
[assembly: AssemblyProduct("PC Optimizer")]


internal sealed class SensorFeed : IDisposable
{
    private readonly MemoryMappedFile map;
    private readonly MemoryMappedViewAccessor view;
    private readonly EventWaitHandle pulse;
    private readonly JavaScriptSerializer json = new JavaScriptSerializer();
    private int sequence;

    internal SensorFeed(string prefix)
    {
        var system = new SecurityIdentifier(WellKnownSidType.LocalSystemSid, null);
        var users = new SecurityIdentifier(WellKnownSidType.InteractiveSid, null);
        var memoryAcl = new MemoryMappedFileSecurity();
        memoryAcl.SetAccessRuleProtection(true, false);
        memoryAcl.AddAccessRule(new AccessRule<MemoryMappedFileRights>(
            system, MemoryMappedFileRights.FullControl, AccessControlType.Allow));
        memoryAcl.AddAccessRule(new AccessRule<MemoryMappedFileRights>(
            users, MemoryMappedFileRights.Read, AccessControlType.Allow));
        var eventAcl = new EventWaitHandleSecurity();
        eventAcl.SetAccessRuleProtection(true, false);
        eventAcl.AddAccessRule(new EventWaitHandleAccessRule(
            system, EventWaitHandleRights.FullControl, AccessControlType.Allow));
        eventAcl.AddAccessRule(new EventWaitHandleAccessRule(
            users, EventWaitHandleRights.Modify, AccessControlType.Allow));
        try {
            bool created;
            pulse = new EventWaitHandle(false, EventResetMode.AutoReset, prefix + ".Active",
                                        out created, eventAcl);
            if (!created) throw new IOException("Sensor event already exists.");
            // Never open an existing mapping or accept commands from a client.
            map = MemoryMappedFile.CreateNew(prefix + ".Readings", 65536,
                MemoryMappedFileAccess.ReadWrite, MemoryMappedFileOptions.None,
                memoryAcl, HandleInheritability.None);
            view = map.CreateViewAccessor(0, 65536, MemoryMappedFileAccess.Write);
        }
        catch { Dispose(); throw; }
    }

    internal void Publish(object sample)
    {
        byte[] bytes = Encoding.UTF8.GetBytes(json.Serialize(sample));
        if (bytes.Length > 65528) throw new InvalidDataException();
        view.Write(0, ++sequence);
        Thread.MemoryBarrier();
        view.Write(4, bytes.Length);
        view.WriteArray(8, bytes, 0, bytes.Length);
        Thread.MemoryBarrier();
        view.Write(0, ++sequence);
    }

    internal void Stream(WaitHandle stop, Func<object> readSample)
    {
        var idle = Stopwatch.StartNew();
        while (!stop.WaitOne(0)) {
            if (pulse.WaitOne(0)) idle.Restart();
            if (idle.Elapsed >= TimeSpan.FromSeconds(15)) break;
            try { Publish(readSample()); }
            catch (Exception) { Publish(new { error = "sensor" }); }
            if (stop.WaitOne(1000)) break;
        }
    }

    public void Dispose()
    {
        if (view != null) view.Dispose();
        if (map != null) map.Dispose();
        if (pulse != null) pulse.Dispose();
    }
}

internal sealed class CpuReader : ServiceBase
{
    private readonly ManualResetEvent stopping = new ManualResetEvent(false);
    private Thread worker;

    internal CpuReader()
    {
        ServiceName = "PCOptimizerCpuReader";
        AutoLog = false;
        CanStop = true;
        CanShutdown = true;
    }

    internal static object Sample(Computer computer)
    {
        var rows = new List<object[]>();
        foreach (IHardware device in computer.Hardware) {
            if (device.HardwareType != HardwareType.Cpu) continue;
            device.Update();
            foreach (ISensor reading in device.Sensors) {
                if (reading.SensorType != SensorType.Temperature &&
                    reading.SensorType != SensorType.Power) continue;
                float? value = reading.Value;
                if (!value.HasValue || float.IsNaN(value.Value) || float.IsInfinity(value.Value)) continue;
                rows.Add(new object[] { reading.Identifier.ToString(), reading.Name, value.Value });
            }
        }
        return new { rows = rows };
    }

    protected override void OnStart(string[] args)
    {
        // StartService arguments are ignored. Only the installed CPU code runs.
        worker = new Thread(RunReader) { IsBackground = true, Name = "CPU telemetry" };
        worker.Start();
    }

    private void RunReader()
    {
        try {
            using (var feed = new SensorFeed(@"Global\PCOptimizer.Cpu.v2")) {
                var computer = new Computer { IsCpuEnabled = true };
                try {
                    computer.Open();
                    feed.Stream(stopping, delegate { return Sample(computer); });
                }
                catch (Exception) {
                    feed.Publish(new { error = "startup" });
                    stopping.WaitOne(5000);
                }
                finally { computer.Close(); }
            }
        }
        catch (Exception) { ExitCode = 1064; }
        finally {
            if (!stopping.WaitOne(0))
                ThreadPool.QueueUserWorkItem(delegate { Stop(); });
        }
    }

    protected override void OnStop()
    {
        stopping.Set();
        if (worker != null) worker.Join(6000);
    }

    protected override void OnShutdown() { OnStop(); }

    public static void Main()
    {
        ServiceBase.Run(new CpuReader());
    }
}

