# Lance PodoGest DEPUIS LES SOURCES (python main.py, .venv du projet) avec un jeu de donnees choisi,
# toujours HORS du projet, dans $RacineDonnees. Equivalent "sources" de dev\lancer_test.bat.
#
#   .\dev\lancer_sources.ps1 -Profil test      donnees de test (les memes que dev\lancer_test.bat)
#   .\dev\lancer_sources.ps1 -Profil vierge    premier lancement : le dossier vierge est EFFACE d'abord (confirmation)
#   .\dev\lancer_sources.ps1 -Profil bench     COPIE neuve de la base synthetique du banc (le modele n'est jamais modifie)
#   .\dev\lancer_sources.ps1 -Profil sources   les donnees de developpement utilisees jusqu'ici depuis les sources
#   Options : -Oui (pas de confirmation pour vierge), arguments supplementaires transmis a main.py (ex. --console).
#   Si PowerShell refuse : powershell -ExecutionPolicy Bypass -File .\dev\lancer_sources.ps1 -Profil test
#
# Comme lancer_test.bat : LOCALAPPDATA, APPDATA et PODOGEST_DOCUMENTS sont rediriges, les variables OneDrive videes.
# PodoGest lit alors sa base dans <LOCALAPPDATA>\PodoGest et ecrit ses documents dans PODOGEST_DOCUMENTS.
param(
    [Parameter(Mandatory = $true)][ValidateSet("test", "vierge", "bench", "sources")][string]$Profil,
    [switch]$Oui,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$ArgumentsMain
)

# ---- Racine de TOUTES les donnees hors projet (seul endroit a modifier) ----
$RacineDonnees = "D:\PodoGest_donnees"

$ErrorActionPreference = "Stop"

# Lance avec ".\dev\lancer_sources.ps1", le script tourne dans la session PowerShell courante : on memorise les
# variables qu'il modifie pour les retablir a la fin (sinon un "python main.py" tape ensuite heriterait du profil).
$NomsVariables = "LOCALAPPDATA", "APPDATA", "PODOGEST_DOCUMENTS", "OneDrive", "OneDriveConsumer", "OneDriveCommercial"
$VariablesAvant = @{}
foreach ($n in $NomsVariables) { $VariablesAvant[$n] = [Environment]::GetEnvironmentVariable($n, "Process") }
function Restore-Variables {
    foreach ($n in $NomsVariables) { [Environment]::SetEnvironmentVariable($n, $VariablesAvant[$n], "Process") }
}

try {
$Projet = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Projet ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Python de la .venv introuvable : $Python" }

function Get-CheminComplet([string]$chemin) {
    return [IO.Path]::GetFullPath($chemin).TrimEnd('\')
}

function Clear-DossierProfil([string]$chemin, [string]$attendu) {
    # Efface $chemin UNIQUEMENT s'il vaut exactement $attendu et se trouve DANS $RacineDonnees (jamais la racine).
    $c = Get-CheminComplet $chemin
    $a = Get-CheminComplet $attendu
    $r = Get-CheminComplet $RacineDonnees
    if ($c -ne $a) { throw "ARRET : chemin d'effacement inattendu : '$c' (attendu '$a')." }
    if (-not $c.StartsWith($r + '\', [StringComparison]::OrdinalIgnoreCase) -or $c.Length -le $r.Length + 1) {
        throw "ARRET : '$c' n'est pas un sous-dossier de '$r'."
    }
    if (Test-Path -LiteralPath $c) { Remove-Item -LiteralPath $c -Recurse -Force }
}

switch ($Profil) {
    "test" {
        $racine = Join-Path $RacineDonnees "test"
    }
    "sources" {
        $racine = Join-Path $RacineDonnees "sources"
    }
    "vierge" {
        $racine = Join-Path $RacineDonnees "vierge"
        if (-not $Oui) {
            $rep = Read-Host "Effacer '$racine' puis lancer un premier demarrage ? (o/N)"
            if ($rep -notin @("o", "O", "oui", "OUI")) { Write-Host "Annule."; exit 1 }
        }
        Clear-DossierProfil $racine (Join-Path $RacineDonnees "vierge")
    }
    "bench" {
        # Le modele (base synthetique du banc, voir dev\perf\README.md) n'est jamais ouvert directement :
        # on travaille sur une copie neuve dans bench_session\, effacee a chaque lancement.
        $modele = Join-Path $RacineDonnees "bench"
        if (-not (Test-Path (Join-Path $modele "podo_gest.db"))) {
            throw "Base du banc absente ($modele) : la generer d'abord (dev\perf\README.md)."
        }
        $racine = Join-Path $RacineDonnees "bench_session"
        Clear-DossierProfil $racine (Join-Path $RacineDonnees "bench_session")
        New-Item -ItemType Directory -Force (Join-Path $racine "local") | Out-Null
        Copy-Item -LiteralPath $modele -Destination (Join-Path $racine "local\PodoGest") -Recurse
        # Les documents du banc sont dans <modele>\documents : on les garde au meme endroit dans la copie.
        $env:PODOGEST_DOCUMENTS = Join-Path $racine "local\PodoGest\documents"
    }
}

$env:LOCALAPPDATA = Join-Path $racine "local"
$env:APPDATA = Join-Path $racine "roaming"
if ($Profil -ne "bench") { $env:PODOGEST_DOCUMENTS = Join-Path $racine "documents" }
$env:OneDrive = $null
$env:OneDriveConsumer = $null
$env:OneDriveCommercial = $null
foreach ($d in $env:LOCALAPPDATA, $env:APPDATA, $env:PODOGEST_DOCUMENTS) {
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force $d | Out-Null }
}

Write-Host "=== PodoGest (sources) - profil '$Profil' : $racine ===" -ForegroundColor Cyan
Push-Location $Projet
try {
    & $Python main.py @ArgumentsMain
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
} finally {
    Restore-Variables
}
exit $code
