param([switch]$SkipSmoke, [string]$SourceRoot)

$ErrorActionPreference = 'Stop'
$Root = if ($SourceRoot) { $SourceRoot } else { Split-Path -Parent $PSScriptRoot }
$Scratch = Join-Path ([System.IO.Path]::GetTempPath()) ('CourseManager-build-' + [guid]::NewGuid().ToString('N'))
$Work = Join-Path $Scratch 'work'
$Source = Join-Path $Scratch 'source'
$Venv = Join-Path $Scratch 'venv'
$Python = Join-Path $Venv 'Scripts\python.exe'
$Output = Join-Path $Scratch 'dist'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYINSTALLER_CONFIG_DIR = Join-Path $Scratch 'cache'

function Assert-NativeSuccess($Description) {
    if ($LASTEXITCODE -ne 0) {
        throw "$Description failed with exit code $LASTEXITCODE."
    }
}

New-Item -ItemType Directory -Path $Scratch | Out-Null
try {
    New-Item -ItemType Directory -Path $Source | Out-Null
    Copy-Item -LiteralPath (Join-Path $Root 'desktop_app') -Destination $Source -Recurse
    Copy-Item -LiteralPath (Join-Path $Root 'tools\windows_entry.py') -Destination $Source
    Push-Location -LiteralPath $Scratch
    try {
        & py.exe -3.11 -m venv $Venv
        Assert-NativeSuccess 'Virtual environment creation'
        & $Python -m pip --isolated install --index-url https://pypi.org/simple --retries 1 --timeout 12 --no-cache-dir 'PySide6-Essentials==6.9.3' 'openpyxl==3.1.5' 'requests>=2.31,<3' 'certifi>=2023.0' 'pyinstaller>=6.11,<7'
        Assert-NativeSuccess 'Dependency installation'
        & $Python -m PyInstaller --clean --onefile --windowed --noupx --name CourseManager --icon (Join-Path $Source 'desktop_app\assets\app_icon.ico') --add-data "$(Join-Path $Source 'desktop_app\assets\app_icon.png');desktop_app\assets" --paths $Source --workpath $Work --specpath $Work --distpath $Output (Join-Path $Source 'windows_entry.py')
        Assert-NativeSuccess 'Windows executable build'
        $Executable = Join-Path $Output 'CourseManager.exe'
        if (-not $SkipSmoke) {
            $Process = Start-Process -FilePath $Executable -ArgumentList '--smoke-test' -PassThru
            if (-not $Process.WaitForExit(60000)) {
                Stop-Process -Id $Process.Id -Force
                throw 'Native GUI startup check timed out.'
            }
            if ($Process.ExitCode -ne 0) {
                throw "Native GUI startup check failed with exit code $($Process.ExitCode)."
            }
            Write-Output 'Native Windows GUI startup passed.'
        }
        $Destination = Join-Path $Root ('dist\windows-' + [DateTime]::Now.ToString('yyyyMMdd-HHmmss'))
        New-Item -ItemType Directory -Path $Destination | Out-Null
        Copy-Item -LiteralPath $Executable -Destination $Destination
        Write-Output (Join-Path $Destination 'CourseManager.exe')
    } finally {
        Pop-Location
    }
} finally {
    Remove-Item -LiteralPath $Scratch -Recurse -Force
}
