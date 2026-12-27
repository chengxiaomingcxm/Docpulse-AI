param([Parameter(Mandatory=$true)][string]$Samples)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = "backend\.venv\Scripts\python.exe"
if ((& $python -c "import sysconfig;print(sysconfig.get_platform())") -ne "win-amd64") {throw "Use x64 Python"}
$files = @("DEMO_01_COAU70001001.jpg","DEMO_02_DLCN70002002.jpg","DEMO_03_MAEU70003003.pdf","DEMO_04_HLCU70004004.pdf","DEMO_05_SNL70005005.pdf") | ForEach-Object { Get-Item -LiteralPath (Join-Path $Samples $_) }
$stage = "build/en-" + [guid]::NewGuid()
$out = "$stage/release/DocPulseAI"
$old = $env:VITE_WINDOWS_DEFAULT_LANG
Push-Location frontend
try {
    $env:VITE_WINDOWS_DEFAULT_LANG = "en"
    npm.cmd run build -- --outDir "../$stage/web"
    if ($LASTEXITCODE) { throw "Frontend build failed" }
} finally { Pop-Location; $env:VITE_WINDOWS_DEFAULT_LANG = $old }
& $python -m PyInstaller --noconfirm --name DocPulseAI --specpath $stage --workpath "$stage/work" --distpath "$stage/release" --add-data "web:frontend/dist" --add-data "../../backend/app/services/windows_ocr.ps1:app/services" --collect-all pypdfium2_raw --collect-all reportlab --copy-metadata google-genai --hidden-import app.services.ledger backend/launcher.py
if ($LASTEXITCODE) { throw "Packaging failed" }
Copy-Item LICENSE,packaging/windows-en/*.txt $out
New-Item -ItemType Directory "$out/Samples" | Out-Null
$files | Copy-Item -Destination "$out/Samples"
New-Item -ItemType Directory -Force dist | Out-Null
$name = "DocPulseAI-v0.1.1-Windows-x64-EN"
& $python -c "import shutil,zipfile; p=shutil.make_archive('dist/$name','zip','$stage/release','DocPulseAI'); assert zipfile.ZipFile(p).testzip() is None"
if ($LASTEXITCODE) { throw "ZIP verification failed" }
$hash = (Get-FileHash "dist/$name.zip").Hash.ToLowerInvariant()
Set-Content -Encoding ascii -Path "dist/$name.sha256" -Value "$hash  $name.zip"
