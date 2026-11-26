@echo off
setlocal
rem Lance l'exe comme un PREMIER LANCEMENT chez un client : aucune donnee, aucun reglage.
rem Le dossier donnees_vierge (racine du projet) est EFFACE a chaque lancement.
rem Vos vraies donnees ne sont jamais touchees.

set "RACINE=%~dp0..\donnees_vierge"
if exist "%RACINE%" rmdir /s /q "%RACINE%"

set "LOCALAPPDATA=%RACINE%\local"
set "APPDATA=%RACINE%\roaming"
set "PODOGEST_DOCUMENTS=%RACINE%\documents"
set "OneDrive="
set "OneDriveConsumer="
set "OneDriveCommercial="
mkdir "%LOCALAPPDATA%" "%APPDATA%" "%PODOGEST_DOCUMENTS%"

set "EXE=%~dp0..\dist\PodoGest\PodoGest.exe"
if not exist "%EXE%" (
    echo PodoGest.exe introuvable : lancez d'abord construire_nuitka.ps1
    pause
    exit /b 1
)
echo === PREMIER LANCEMENT (donnees vierges) : %RACINE% ===
start "" "%EXE%" %*
endlocal
