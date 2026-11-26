@echo off
setlocal
rem Lance l'exe compile avec des donnees de TEST (D:\PodoGest_donnees\test, hors du projet).
rem Vos vraies donnees ne sont jamais touchees. Pour repartir de zero : supprimer D:\PodoGest_donnees\test.

set "RACINE=D:\PodoGest_donnees\test"
set "LOCALAPPDATA=%RACINE%\local"
set "APPDATA=%RACINE%\roaming"
set "PODOGEST_DOCUMENTS=%RACINE%\documents"
set "OneDrive="
set "OneDriveConsumer="
set "OneDriveCommercial="

if not exist "%LOCALAPPDATA%" mkdir "%LOCALAPPDATA%"
if not exist "%APPDATA%" mkdir "%APPDATA%"
if not exist "%PODOGEST_DOCUMENTS%" mkdir "%PODOGEST_DOCUMENTS%"

set "EXE=%~dp0..\dist\PodoGest\PodoGest.exe"
if not exist "%EXE%" (
    echo PodoGest.exe introuvable : lancez d'abord construire_nuitka.ps1
    pause
    exit /b 1
)
echo === DONNEES DE TEST : %RACINE% ===
start "" "%EXE%" %*
endlocal
