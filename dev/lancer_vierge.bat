@echo off
setlocal
rem Lance l'exe comme un PREMIER LANCEMENT chez un client : aucune donnee, aucun reglage.
rem Le dossier D:\PodoGest_donnees\vierge (et lui seul) est EFFACE a chaque lancement.
rem Vos vraies donnees ne sont jamais touchees.

set "RACINE=D:\PodoGest_donnees\vierge"

rem Garde-fou : on n'efface QUE ce chemin exact. Toute autre valeur arrete le script.
if /i not "%RACINE%"=="D:\PodoGest_donnees\vierge" (
    echo ARRET : chemin d'effacement inattendu : "%RACINE%"
    pause
    exit /b 1
)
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
