$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$compiler = Join-Path $env:windir 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$iscc = Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 7\ISCC.exe'
if (!(Test-Path -LiteralPath $iscc)) { $iscc = Join-Path $HOME "AppData\Local\Programs\Inno Setup 7\ISCC.exe" }
$python = Join-Path $root 'venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) { $python = (Get-Command python.exe).Source }
Push-Location $PSScriptRoot
try {
    $version = (Get-Content (Join-Path $root 'version.txt') -Raw).Trim()
    if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid version' }
    ('[assembly: System.Reflection.AssemblyVersion("' + $version + '.0")]') | Set-Content AssemblyVersion.cs -Encoding ascii
    & $python -B stage.py
    if ($LASTEXITCODE) { throw 'Sensor package verification failed' }
    & $compiler /nologo /target:winexe /platform:x64 /r:System.ServiceProcess.dll /r:System.Web.Extensions.dll /r:payload\LibreHardwareMonitorLib.dll /out:payload\CpuReader.exe /win32icon:..\assets\pc_optimizer.ico CpuReader.cs AssemblyVersion.cs
    if ($LASTEXITCODE) { throw 'CPU reader compilation failed' }
    & $compiler /nologo /target:winexe /platform:x64 /r:System.ServiceProcess.dll /out:payload\CpuSetup.exe /win32icon:..\assets\pc_optimizer.ico CpuSetup.cs AssemblyVersion.cs
    if ($LASTEXITCODE) { throw 'CPU service installer compilation failed' }
    & $iscc component.iss
    if ($LASTEXITCODE) { throw 'CPU component packaging failed' }
    Set-Location $root
    & $python -B -m unittest discover -s tests
    if ($LASTEXITCODE) { throw 'Tests failed' }
    & $python -B -m PyInstaller --clean -y 'PC Optimizer.spec'
    if ($LASTEXITCODE) { throw 'Application packaging failed' }
    & $iscc PCOptimizer.iss
    if ($LASTEXITCODE) { throw 'Setup packaging failed' }
} finally {
    Pop-Location
}

