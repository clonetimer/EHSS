$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Build = Join-Path $Root "build-release"
$Port = 8765

function Stop-WithError([string]$Message) {
    Write-Host "[EHSS] ERROR: $Message" -ForegroundColor Red
    exit 1
}

$CMake = Get-Command "cmake" -ErrorAction SilentlyContinue
if (-not $CMake) { Stop-WithError "CMake was not found. Install CMake and add it to PATH." }
$Python = Get-Command "py" -ErrorAction SilentlyContinue
if (-not $Python) { Stop-WithError "Python Launcher (py.exe) was not found. Install Python 3." }

Write-Host "[EHSS] Configuring Release build..." -ForegroundColor Cyan
& $CMake.Source -S $Root -B $Build -DEHSS_BUILD_TESTS=ON
if ($LASTEXITCODE -ne 0) { Stop-WithError "CMake configuration failed." }

Write-Host "[EHSS] Building EHSS native simulation..." -ForegroundColor Cyan
& $CMake.Source --build $Build --config Release --parallel
if ($LASTEXITCODE -ne 0) { Stop-WithError "EHSS build failed." }

$Cli = Join-Path $Build "Release\ehss_tl_cli.exe"
if (-not (Test-Path $Cli)) { $Cli = Join-Path $Build "ehss_tl_cli.exe" }
$DatasetCli = Join-Path $Build "Release\ehss_dataset_cli.exe"
if (-not (Test-Path $DatasetCli)) { $DatasetCli = Join-Path $Build "ehss_dataset_cli.exe" }
if (-not (Test-Path $Cli) -or -not (Test-Path $DatasetCli)) { Stop-WithError "Native EHSS CLI executables were not found after build." }

$Url = "http://127.0.0.1:$Port"
$ServerScript = Join-Path $PSScriptRoot "server.py"
$PythonExe = $Python.Source
$Arguments = "-3 `"$ServerScript`" --build-dir `"$Build`" --host 127.0.0.1 --port $Port"
$Server = Start-Process -FilePath $PythonExe -ArgumentList $Arguments -WorkingDirectory $Root -PassThru -NoNewWindow

try {
    $Ready = $false
    for ($i = 0; $i -lt 40; $i++) {
        $Server.Refresh()
        if ($Server.HasExited) { Stop-WithError "Workbench server exited during startup. Check whether port $Port is already in use." }
        try {
            $Health = Invoke-RestMethod -Uri "$Url/api/capabilities" -TimeoutSec 2
            if ($Health.ready) { $Ready = $true; break }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    if (-not $Ready) { Stop-WithError "Workbench did not become ready within 20 seconds." }
    Write-Host "[EHSS] Workbench is ready at $Url" -ForegroundColor Green
    Start-Process $Url
    Wait-Process -Id $Server.Id
} finally {
    $Server.Refresh()
    if (-not $Server.HasExited) { Stop-Process -Id $Server.Id -Force }
}
