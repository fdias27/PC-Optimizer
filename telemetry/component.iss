[Setup]
AppId={{E3C53B9F-0217-4FF3-A6DD-8F1D043C7C2C}
AppName=PC Optimizer CPU Sensors
AppVersion={#FileRead(FileOpen("..\version.txt"))}
AppPublisher=PC Optimizer
PrivilegesRequired=admin
DefaultDirName={commonpf64}\PC Optimizer\CPU
DisableDirPage=yes
DisableProgramGroupPage=yes
UsePreviousAppDir=no
UsePreviousTasks=no
AllowCancelDuringInstall=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=bin
OutputBaseFilename=PCOptimizerCpuSetup
SetupIconFile=..\assets\pc_optimizer.ico
UninstallDisplayIcon={app}\CpuReader.exe
WizardStyle=modern
[Files]
Source: "payload\CpuSetup.exe"; Flags: dontcopy
Source: "vendor\PawnIO_setup.exe"; Flags: dontcopy
Source: "payload\CpuReader.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "payload\CpuReader.exe.config"; DestDir: "{app}"; Flags: ignoreversion
Source: "notices\*.txt"; DestDir: "{app}\Notices"; Flags: ignoreversion
Source: "payload\BlackSharp.Core.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "payload\DiskInfoToolkit.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "payload\HidSharp.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "payload\LibreHardwareMonitorLib.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "payload\RAMSPDToolkit-NDD.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "payload\System.Buffers.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "payload\System.Memory.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "payload\System.Numerics.Vectors.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "payload\System.Runtime.CompilerServices.Unsafe.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "payload\CpuSetup.exe"; DestDir: "{app}"; Flags: ignoreversion; AfterInstall: RegisterReader
[Code]
var
  DriverRestart: Boolean;

function ManageReader(const Directory, Action: String): Boolean;
var
  Code: Integer;
begin
  Result := False;
  if not FileExists(Directory + '\CpuSetup.exe') then Exit;
  if CompareText(GetSHA256OfFile(Directory + '\CpuSetup.exe'),
      '{#GetSHA256OfFile("payload\CpuSetup.exe")}') <> 0 then begin
    Log('CPU service helper integrity check failed.');
    Exit;
  end;
  Result := Exec(Directory + '\CpuSetup.exe', Action, Directory, SW_HIDE, ewWaitUntilTerminated, Code)
            and (Code = 0);
  if not Result then Log('CPU service ' + Action + ' failed, code ' + IntToStr(Code));
end;

procedure RegisterReader;
begin
  if not ManageReader(ExpandConstant('{app}'), 'register') then
    RaiseException('Windows could not register the PC Optimizer CPU Reader service.');
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then begin
    if not ManageReader(ExpandConstant('{app}'), 'remove') then
      RaiseException('Could not remove the CPU service. Close PC Optimizer and try again.');
  end;
end;

function NeedRestart: Boolean;
begin
  Result := DriverRestart;
end;

function NeedPawn: Boolean;
var
  V: String;
  Parsed, Minimum: Int64;
begin
  Result := True;
  if RegQueryStringValue(HKLM64, 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\PawnIO', 'DisplayVersion', V)
    or RegQueryStringValue(HKLM32, 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\PawnIO', 'DisplayVersion', V) then
    if StrToVersion(V, Parsed) and StrToVersion('2.2.0.0', Minimum) then
      Result := ComparePackedVersion(Parsed, Minimum) < 0;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
  Driver: String;
begin
  Result := '';
  if CompareText(ExpandConstant('{app}'), ExpandConstant('{commonpf64}\PC Optimizer\CPU')) <> 0 then begin
    Result := 'Invalid sensor installation directory.';
    Exit;
  end;
  if not IsDotNetInstalled(net472, 0) then begin
    Result := 'CPU monitoring requires .NET Framework 4.7.2 or later.';
    Exit;
  end;
  if not FileExists(ExpandConstant('{tmp}\CpuSetup.exe')) then ExtractTemporaryFile('CpuSetup.exe');
  if not ManageReader(ExpandConstant('{tmp}'), 'stop') then begin
    Result := 'Close PC Optimizer before updating CPU monitoring.';
    Exit;
  end;
  if not NeedPawn then Exit;
  try
    Driver := ExpandConstant('{tmp}\PawnIO_setup.exe');
    if not FileExists(Driver) then ExtractTemporaryFile('PawnIO_setup.exe');
    if CompareText(GetSHA256OfFile(Driver),
        '1F519A22E47187F70A1379A48CA604981C4FCF694F4E65B734AAA74A9FBA3032') <> 0 then begin
      Result := 'The CPU driver could not be verified.';
      Exit;
    end;
    if not Exec(Driver, '-install -silent', ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, Code) then
      Result := 'Windows could not start the CPU driver installer.'
    else if Code = 3010 then DriverRestart := True
    else if Code <> 0 then Result := 'CPU driver setup failed. Code ' + IntToStr(Code);
  except
    Result := GetExceptionMessage;
  end;
end;
