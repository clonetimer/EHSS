$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Build = Join-Path $Root "build-release"
$Port = 8765
if (-not (Get-Command "cmake" -ErrorAction SilentlyContinue)) { throw "未找到 CMake，请先安装并配置 PATH。" }
if (-not (Get-Command "py" -ErrorAction SilentlyContinue)) { throw "未找到 Python Launcher，请先安装 Python 3。" }
Write-Host "[EHSS] 配置 Release 构建..." -ForegroundColor Cyan
cmake -S $Root -B $Build -DEHSS_BUILD_TESTS=ON
if ($LASTEXITCODE -ne 0) { throw "CMake 配置失败" }
Write-Host "[EHSS] 构建原生仿真内核..." -ForegroundColor Cyan
cmake --build $Build --config Release --parallel
if ($LASTEXITCODE -ne 0) { throw "EHSS 构建失败" }
$Cli = Join-Path $Build "Release\ehss_tl_cli.exe"
if (-not (Test-Path $Cli)) { $Cli = Join-Path $Build "ehss_tl_cli.exe" }
$DatasetCli = Join-Path $Build "Release\ehss_dataset_cli.exe"
if (-not (Test-Path $DatasetCli)) { $DatasetCli = Join-Path $Build "ehss_dataset_cli.exe" }
if (-not (Test-Path $Cli) -or -not (Test-Path $DatasetCli)) { throw "未找到 EHSS 仿真 CLI，请检查构建输出。" }
$Url = "http://127.0.0.1:$Port"
Write-Host "[EHSS] 工作台地址：$Url" -ForegroundColor Green
Start-Process $Url
py (Join-Path $PSScriptRoot "server.py") --build-dir $Build --host 127.0.0.1 --port $Port
