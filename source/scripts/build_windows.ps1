param(
    [string]$Python = "python",
    [string]$Version = "1.0.1",
    [switch]$PackageOnly
)
$ErrorActionPreference = "Stop"
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$buildPython = Join-Path $projectRoot ".venv-build\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $buildPython)) {
    & $Python -m venv (Join-Path $projectRoot ".venv-build")
    if ($LASTEXITCODE -ne 0) { throw "创建 Python 构建环境失败。" }
}
& $buildPython -m pip install --disable-pip-version-check -r (Join-Path $projectRoot "requirements-build.txt")
if ($LASTEXITCODE -ne 0) { throw "安装构建依赖失败。" }
$buildArgs = @((Join-Path $PSScriptRoot "build_windows.py"), "--version", $Version)
if ($PackageOnly) { $buildArgs += "--package-only" }
& $buildPython @buildArgs
if ($LASTEXITCODE -ne 0) { throw "Windows 构建或验证失败。" }
