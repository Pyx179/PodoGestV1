# Compile PodoGest avec Nuitka (Windows, Python 3.12, venv active).
#   .\construire_nuitka.ps1                 -> dist\PodoGest\PodoGest.exe (dossier, recommande)
#   .\construire_nuitka.ps1 -UnSeulFichier  -> dist\PodoGest.exe seul (demarrage plus lent)
#   .\construire_nuitka.ps1 -Console        -> garde une console (diagnostic)
# Premiere fois : Nuitka propose de telecharger un compilateur (MinGW64) si Visual Studio Build Tools est absent.
param([switch]$UnSeulFichier, [switch]$Console)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path "ressources\logo.ico")) { throw "ressources\logo.ico absent." }
if (-not (Test-Path "modeles_defaut") -or -not (Get-ChildItem "modeles_defaut" -Filter *.docx -ErrorAction SilentlyContinue)) {
    throw "Dossier modeles_defaut\ absent ou vide : copiez-y les 6 modeles .docx livres avec l'application."
}

Write-Host "1/3  Dependances..." -ForegroundColor Cyan
python -m pip install -r requirements.txt -r requirements-build.txt --quiet

Write-Host "2/3  Compilation Nuitka (plusieurs minutes)..." -ForegroundColor Cyan
Remove-Item dist -Recurse -Force -ErrorAction SilentlyContinue
$args_ = @(
    "--standalone",
    "--assume-yes-for-downloads",
    "--enable-plugin=tk-inter",
    "--include-package=ui",
    "--include-module=autotest",
    "--include-package-data=customtkinter",
    "--include-package-data=docx",
    "--include-data-dir=modeles_defaut=modeles_defaut",
    "--include-data-dir=ressources=ressources",
    "--windows-icon-from-ico=ressources\logo.ico",
    "--nofollow-import-to=pytest,tests,tools",
    "--output-dir=dist",
    "--output-filename=PodoGest.exe",
    "--company-name=PodoGest",
    "--product-name=PodoGest",
    "--file-version=1.0.0.0",
    "--product-version=1.0.0.0",
    "--remove-output"
)
if ($UnSeulFichier) { $args_ += "--onefile" }
if (-not $Console) { $args_ += "--windows-console-mode=disable" }
python -m nuitka @args_ main.py
if ($LASTEXITCODE -ne 0) { throw "Nuitka a echoue." }

if ($UnSeulFichier) {
    $exe = "dist\PodoGest.exe"; $dossier = "dist"
    New-Item -ItemType Directory -Force "dist\PodoGest_client" | Out-Null
    Move-Item $exe "dist\PodoGest_client\PodoGest.exe" -Force
    $exe = "dist\PodoGest_client\PodoGest.exe"; $dossier = "dist\PodoGest_client"
} else {
    # Verrou passager (antivirus qui analyse le nouvel exe) : quelques essais avant d'abandonner.
    for ($essai = 1; ; $essai++) {
        try { Rename-Item "dist\main.dist" "PodoGest" -ErrorAction Stop; break }
        catch { if ($essai -ge 10) { throw }; Write-Host "  dist\main.dist verrouille, nouvel essai ($essai/10)..."; Start-Sleep -Seconds 1 }
    }
    $exe = "dist\PodoGest\PodoGest.exe"; $dossier = "dist\PodoGest"
}
Copy-Item LISEZMOI_CLIENT.txt $dossier -Force

# Paquet client : cree AVANT tout lancement de l'exe, donc sans donnees ni documents.
$zip = "dist\PodoGest_client.zip"
Remove-Item $zip -ErrorAction SilentlyContinue
Compress-Archive -Path $dossier -DestinationPath $zip -Force
Write-Host "Paquet client : $((Resolve-Path $zip).Path)" -ForegroundColor Green

Write-Host "3/3  Verification (dossier temporaire, rien n'est ecrit a cote de l'exe)..." -ForegroundColor Cyan
& $exe --autotest
if ($LASTEXITCODE -ne 0) { Write-Warning "Verification echouee : voir %TEMP%\PodoGest_autotest.txt" } else { Write-Host "Verification reussie." -ForegroundColor Green }

Write-Host "Termine : $((Resolve-Path $exe).Path)" -ForegroundColor Green
