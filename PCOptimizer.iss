#define AppName "PC Optimizer"
#define AppVersion FileRead(FileOpen("version.txt"))
#define AppExe "PC Optimizer.exe"
[Setup]
AppId={{D6D0283B-8E45-4EC3-AE43-901CC2E17770}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=PC Optimizer
DefaultDirName={localappdata}\Programs\PC Optimizer
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=installer-output
OutputBaseFilename=PC-Optimizer-Offline-{#AppVersion}
SetupIconFile=assets\pc_optimizer.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
[Tasks]
Name: "cpusensors"; Description: "Show CPU temperature and power (includes the CPU Reader service and PawnIO driver)"; GroupDescription: "Approve once during setup. CPU monitoring stops automatically when idle."; Check: not WizardSilent
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Files]
Source: "telemetry\bin\PCOptimizerCpuSetup.exe"; Flags: dontcopy
Source: "telemetry\cpu-enabled.flag"; DestDir: "{app}"; Tasks: cpusensors; Check: CanReadCPU; Flags: ignoreversion
Source: "dist\PC Optimizer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "telemetry\cpu-enabled.flag"; DestDir: "{app}"; DestName: "cpu-installed.flag"; Check: OwnsCPU; Flags: ignoreversion
[InstallDelete]
Type: files; Name: "{app}\cpu-enabled.flag"; Check: not WizardSilent and not CanReadCPU
[Icons]
Name: "{userprograms}\PC Optimizer"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{userdesktop}\PC Optimizer"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon
[Run]
Filename: "{app}\{#AppExe}"; Description: "Launch PC Optimizer"; Check: CanLaunch; Flags: nowait postinstall skipifsilent

[Code]
var
  WasEnabled: Boolean;
  SensorsReady: Boolean;
  SkipSensors: Boolean;
  RestartPending: Boolean;

function CanReadCPU: Boolean;
begin
  Result := SensorsReady;
end;

function OwnsCPU: Boolean;
begin
  Result := SensorsReady or WasEnabled;
end;

function NeedRestart: Boolean;
begin
  Result := RestartPending;
end;

function CanLaunch: Boolean;
begin
  Result := not RestartPending;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Status: Integer;
  Exe: String;
  Reason: String;
begin
  Result := '';
  WasEnabled := FileExists(ExpandConstant('{app}\cpu-enabled.flag'));
  if WizardSilent then Exit;
  if not WizardIsTaskSelected('cpusensors') or SensorsReady or SkipSensors then Exit;
  Exe := ExpandConstant('{tmp}\PCOptimizerCpuSetup.exe');
  if not FileExists(Exe) then ExtractTemporaryFile('PCOptimizerCpuSetup.exe');
  if CompareText(GetSHA256OfFile(Exe), '{#GetSHA256OfFile("telemetry\bin\PCOptimizerCpuSetup.exe")}') <> 0 then begin
    Result := 'The installer is damaged. Download PC Optimizer again.';
    Exit;
  end;
  if not ShellExec('runas', Exe, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /RESTARTEXITCODE=3010',
      ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, Status) then
    Reason := 'Windows did not allow CPU monitoring to start.'
  else begin
    SensorsReady := (Status = 0) or (Status = 3010);
    RestartPending := Status = 3010;
    if SensorsReady then Exit;
    Reason := 'CPU monitoring could not be installed (setup code ' + IntToStr(Status) + ').';
  end;
  SkipSensors := MsgBox(Reason + #13#10#13#10 +
    'Continue installing PC Optimizer without CPU temperature and power?' + #13#10 +
    'You can turn them on later by running this installer again.',
    mbConfirmation, MB_YESNO) = IDYES;
  if not SkipSensors then
    Result := 'Choose Install to try again, or Back to change your options.';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Folder, Uninstaller, Registered: String;
  Status: Integer;
begin
  if CurUninstallStep <> usUninstall then Exit;
  if not FileExists(ExpandConstant('{app}\cpu-enabled.flag')) and
     not FileExists(ExpandConstant('{app}\cpu-installed.flag')) then Exit;
  Folder := ExpandConstant('{commonpf64}\PC Optimizer\CPU');
  Uninstaller := Folder + '\unins000.exe';
  if not RegQueryStringValue(HKLM64,
      'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{E3C53B9F-0217-4FF3-A6DD-8F1D043C7C2C}_is1',
      'UninstallString', Registered) then Exit;
  if (CompareText(RemoveQuotes(Registered), Uninstaller) <> 0) or
      not FileExists(Uninstaller) then Exit;
  if not ShellExec('runas', Uninstaller, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART',
      Folder, SW_HIDE, ewWaitUntilTerminated, Status) or (Status <> 0) then
    SuppressibleMsgBox('CPU monitoring could not be removed. Remove PC Optimizer CPU Sensors from Windows Settings.',
      mbInformation, MB_OK, IDOK);
end;
