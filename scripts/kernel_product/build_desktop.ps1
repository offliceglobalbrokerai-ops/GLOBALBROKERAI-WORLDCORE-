$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
Set-Location $Root
python -m pip install -e '.[kernel-desktop-build]'
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
python -m PyInstaller --noconfirm --clean --onefile --windowed --name GLOBALBROKERAI-Kernel-Core worldcore/kernel_product/desktop.py
if ($LASTEXITCODE -ne 0) { throw "Desktop build failed." }
Write-Host "Build complete: $Root\dist\GLOBALBROKERAI-Kernel-Core.exe"
