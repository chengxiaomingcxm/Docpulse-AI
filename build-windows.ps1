$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = "backend\.venv\Scripts\python.exe"
Push-Location frontend
try {
    npm.cmd run build
    if ($LASTEXITCODE) { throw "Frontend build failed" }
} finally { Pop-Location }
& $python -m PyInstaller --noconfirm --clean --name DocPulseAI --add-data "frontend/dist:frontend/dist" --add-data "backend/app/services/windows_ocr.ps1:app/services" --collect-all pypdfium2_raw --collect-all reportlab --copy-metadata google-genai --hidden-import app.services.ledger backend/launcher.py
if ($LASTEXITCODE) { throw "Packaging failed" }
Copy-Item LICENSE,Windows使用说明.txt dist/DocPulseAI/
& $python -c "import shutil,zipfile; p=shutil.make_archive('dist/DocPulseAI-Windows','zip','dist','DocPulseAI'); assert zipfile.ZipFile(p).testzip() is None"
if ($LASTEXITCODE) { throw "ZIP verification failed" }
