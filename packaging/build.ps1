param(
    [string]$Python = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root

if (-not $Python) {
    $Candidates = @(
        (Join-Path $Root ".venv\Scripts\python.exe"),
        (Join-Path (Split-Path -Parent $Root) ".venv\Scripts\python.exe")
    )
    foreach ($Candidate in $Candidates) {
        if (Test-Path -LiteralPath $Candidate) {
            $Python = $Candidate
            break
        }
    }
    if (-not $Python) {
        $Command = Get-Command python -ErrorAction SilentlyContinue
        if ($Command) { $Python = $Command.Source }
    }
}
if (-not $Python -or -not (Test-Path -LiteralPath $Python)) {
    throw "Python not found. Create .venv and install requirements-dev.txt, or pass -Python <path>."
}

Write-Host "Building with $Python"
& $Python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed; build aborted." }

& $Python -m PyInstaller --noconfirm --clean `
    --distpath (Join-Path $Root "release") `
    --workpath (Join-Path $Root "build\pyinstaller") `
    (Join-Path $Root "packaging\IONEXViewer.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

$Exe = Join-Path $Root "release\IONEXViewer.exe"
if (-not (Test-Path -LiteralPath $Exe)) { throw "Expected executable was not created." }
$Item = Get-Item -LiteralPath $Exe
Write-Host ("Built {0} ({1:N1} MB)" -f $Item.FullName, ($Item.Length / 1MB))
