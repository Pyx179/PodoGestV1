"""
Outils développeur (Paramètres › « Outils développeur ») : partie métier, sans interface.

  - Mot de passe : seul un HASH PBKDF2-HMAC-SHA256 est stocké (config.MOT_DE_PASSE_DEV_HASH), produit par
    tools\\hash_mot_de_passe_dev.py. Comparaison en temps constant (hmac.compare_digest). Le mot de passe
    n'est jamais écrit nulle part (code, journal, reglages.json).
    Protection LÉGÈRE : elle empêche un accès accidentel, pas un attaquant (un exe Python se décompile ;
    le hash peut alors être lu et attaqué hors ligne, ou le contrôle contourné).
  - Diagnostic : emplacements, versions, état de la base, fin du journal, liste des fichiers, et dossier de
    diagnostic (.zip).

Données de patients : le zip de diagnostic n'en contient AUCUNE tant que la base n'y est pas ajoutée
(case décochée par défaut). Les noms des documents générés et des pièces jointes contiennent souvent le
nom du patient : dans la liste des fichiers, ces dossiers sont ANONYMISÉS (« fichier_001.docx » + taille).
Ailleurs, seuls les noms connus de l'application (modèles livrés, journaux, sauvegardes automatiques,
fichiers compta) sont écrits tels quels ; tout autre nom est anonymisé.
"""

import hashlib
import hmac
import logging
import os
import platform
import re
import sqlite3
import sys
import tempfile
import time
import zipfile
from collections import deque
from datetime import datetime

import config

LOG = logging.getLogger("podogest")

# =============================================================================
#  MOT DE PASSE
# =============================================================================

ALGORITHME = "pbkdf2_sha256"
ITERATIONS = 300_000
ITERATIONS_MIN = 200_000
ESSAIS_MAX = 3
ATTENTE_BLOCAGE_S = 30

MESSAGE_SANS_HASH = (
    "Aucun mot de passe développeur n'est configuré : les outils développeur sont inaccessibles.\n\n"
    "Pour en définir un (depuis les sources du projet) :\n"
    "  1. python tools\\hash_mot_de_passe_dev.py\n"
    "  2. coller la ligne affichée dans config.py (MOT_DE_PASSE_DEV_HASH = …) ;\n"
    "  3. reconstruire l'exécutable (construire_nuitka.ps1).")


def creer_hash(mot_de_passe, iterations=ITERATIONS, sel=None):
    """Hash au format « pbkdf2_sha256$<itérations>$<sel hex>$<hash hex> » (sel aléatoire de 16 octets)."""
    if not mot_de_passe:
        raise ValueError("Mot de passe vide.")
    if iterations < ITERATIONS_MIN:
        raise ValueError(f"Au moins {ITERATIONS_MIN} itérations.")
    sel = os.urandom(16) if sel is None else sel
    empreinte = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode("utf-8"), sel, iterations)
    return f"{ALGORITHME}${iterations}${sel.hex()}${empreinte.hex()}"


def _lire_hash(texte):
    """(itérations, sel, empreinte) ou None si le texte n'est pas un hash utilisable."""
    if not isinstance(texte, str):
        return None
    morceaux = texte.strip().split("$")
    if len(morceaux) != 4 or morceaux[0] != ALGORITHME:
        return None
    try:
        iterations = int(morceaux[1])
        sel, empreinte = bytes.fromhex(morceaux[2]), bytes.fromhex(morceaux[3])
    except ValueError:
        return None
    if iterations < ITERATIONS_MIN or len(sel) < 8 or len(empreinte) != 32:
        return None
    return iterations, sel, empreinte


def hash_configure(texte=None):
    """True si un hash utilisable est configuré (config.MOT_DE_PASSE_DEV_HASH par défaut)."""
    return _lire_hash(config.MOT_DE_PASSE_DEV_HASH if texte is None else texte) is not None


def verifier_mot_de_passe(mot_de_passe, texte_hash):
    """True si `mot_de_passe` correspond au hash (comparaison en temps constant)."""
    lu = _lire_hash(texte_hash)
    if lu is None or not isinstance(mot_de_passe, str):
        return False
    iterations, sel, attendu = lu
    calcule = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode("utf-8"), sel, iterations)
    return hmac.compare_digest(calcule, attendu)


class Verrou:
    """Déverrouillage des outils pour la session (jusqu'à la fermeture de l'application).
    Après ESSAIS_MAX échecs : plus aucun essai pendant ATTENTE_BLOCAGE_S secondes, puis de nouveau
    ESSAIS_MAX essais. `horloge` est remplaçable (tests)."""

    def __init__(self, essais_max=ESSAIS_MAX, attente_s=ATTENTE_BLOCAGE_S, horloge=time.monotonic):
        self.essais_max = essais_max
        self.attente_s = attente_s
        self._horloge = horloge
        self.echecs = 0
        self._bloque_jusqua = 0.0
        self.deverrouille = False

    def attente_restante(self):
        """Secondes restantes avant un nouvel essai (0 si non bloqué)."""
        return max(0.0, self._bloque_jusqua - self._horloge())

    def essayer(self, mot_de_passe, texte_hash=None):
        """« ok », « refuse », « bloque » ou « non_configure ». Rien n'est journalisé sur le mot de passe."""
        texte_hash = config.MOT_DE_PASSE_DEV_HASH if texte_hash is None else texte_hash
        if not hash_configure(texte_hash):
            return "non_configure"
        if self.deverrouille:
            return "ok"
        if self.attente_restante() > 0:
            return "bloque"
        if verifier_mot_de_passe(mot_de_passe, texte_hash):
            self.echecs = 0
            self.deverrouille = True
            LOG.info("Outils développeur : déverrouillés")
            return "ok"
        self.echecs += 1
        LOG.info("Outils développeur : mot de passe refusé (échec %s/%s)", self.echecs, self.essais_max)
        if self.echecs >= self.essais_max:
            self.echecs = 0
            self._bloque_jusqua = self._horloge() + self.attente_s
            LOG.info("Outils développeur : essais bloqués %s s", self.attente_s)
            return "bloque"
        return "refuse"


# =============================================================================
#  EMPLACEMENTS ET VERSIONS
# =============================================================================

def emplacements(dossier_sortie=None):
    """[(libellé, chemin)] de tous les emplacements utilisés (lus au moment de l'appel)."""
    import reglages
    import stockage
    sortie = dossier_sortie or reglages.dossier_sortie()
    return [
        ("Données", config.APPDATA_DIR),
        ("Base de données", config.DB_PATH),
        ("Pièces jointes", stockage.PATIENTS_DIR),
        ("Modèles Word", config.MODELES_DIR),
        ("Modèles livrés (exe)", config.MODELES_DEFAUT_DIR),
        ("Documents générés", sortie),
        ("Fichiers compta", reglages.dossier_compta()),
        ("Sauvegardes", reglages.dossier_sauvegarde()),
        ("Journaux", config.LOGS_DIR),
        ("Réglages", config.REGLAGES_PATH),
    ]


def mode_emplacement():
    """Texte : où vivent les données et pourquoi."""
    if os.environ.get("PODOGEST_DOCUMENTS"):
        return ("Repli %LOCALAPPDATA% forcé : redirection de test active (variable PODOGEST_DOCUMENTS, "
                "lanceurs dev\\ ou autotest).")
    if config._RACINE_PERSO:
        return f"À côté de l'application : {config._RACINE_PERSO}"
    racine = config._dossier_application()
    if not config._ecriture_possible(racine):
        raison = "le dossier de l'application n'est pas accessible en écriture"
    elif config._dans_onedrive(racine):
        raison = "le dossier de l'application est dans OneDrive (la base ne doit jamais y être synchronisée)"
    else:
        raison = "le dossier de l'application ne convenait pas au démarrage"
    return f"Repli %LOCALAPPDATA% : {raison} ({racine})."


def _version_module(nom_module, nom_distribution):
    try:
        module = __import__(nom_module)
        version = getattr(module, "__version__", None)
        if version:
            return str(version)
    except Exception:
        return "absent"
    try:
        from importlib import metadata
        return metadata.version(nom_distribution)
    except Exception:
        return "inconnue"


def versions(version_tk=""):
    """[(libellé, version)]. `version_tk` : niveau exact de Tk (lu sur le fil Tk par l'appelant)."""
    import tkinter
    compile_ = not config.DEPUIS_SOURCES
    return [
        ("PodoGest", config.VERSION),
        ("Exécution", "exécutable compilé" if compile_ else "sources (python)"),
        ("Python", f"{platform.python_version()} ({platform.architecture()[0]})"),
        ("Tk", version_tk or str(tkinter.TkVersion)),
        ("CustomTkinter", _version_module("customtkinter", "customtkinter")),
        ("python-docx", _version_module("docx", "python-docx")),
        ("openpyxl", _version_module("openpyxl", "openpyxl")),
        ("Pillow", _version_module("PIL", "Pillow")),
        ("Système", platform.platform()),
    ]


# =============================================================================
#  BASE DE DONNÉES
# =============================================================================

def _connexion_lecture():
    return sqlite3.connect(f"file:{config.DB_PATH}?mode=ro", uri=True, timeout=10)


def infos_base():
    """{'taille': octets (base + journal WAL), 'tables': [(nom, nb lignes, [colonnes])]}.
    Aucune valeur de ligne n'est lue."""
    taille = 0
    for suffixe in ("", "-wal", "-journal"):
        try:
            taille += os.path.getsize(config.DB_PATH + suffixe)
        except OSError:
            pass
    if not os.path.exists(config.DB_PATH):
        return {"taille": 0, "tables": [], "absente": True}
    conn = _connexion_lecture()
    try:
        noms = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        tables = []
        for nom in noms:
            echappe = nom.replace('"', '""')
            nb = conn.execute(f'SELECT COUNT(*) FROM "{echappe}"').fetchone()[0]
            colonnes = [r[1] for r in conn.execute(f'PRAGMA table_info("{echappe}")')]
            tables.append((nom, nb, colonnes))
        version = conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()
    return {"taille": taille, "tables": tables, "user_version": version, "absente": False}


def verifier_integrite():
    """Résultat de PRAGMA integrity_check : « ok » ou les problèmes signalés (structure, pas de données)."""
    if not os.path.exists(config.DB_PATH):
        return "base absente"
    conn = _connexion_lecture()
    try:
        lignes = [r[0] for r in conn.execute("PRAGMA integrity_check")]
    finally:
        conn.close()
    return "ok" if lignes == ["ok"] else "\n".join(lignes)


# =============================================================================
#  JOURNAL
# =============================================================================

def chemin_journal():
    return os.path.join(config.LOGS_DIR, "podogest.log")


def fin_journal(nb_lignes=200):
    """Les `nb_lignes` dernières lignes du journal (texte), ou un message s'il n'existe pas."""
    try:
        with open(chemin_journal(), encoding="utf-8", errors="replace") as f:
            return "".join(deque(f, maxlen=nb_lignes))
    except FileNotFoundError:
        return "(journal vide : aucun fichier pour l'instant)"
    except OSError as exc:
        return f"(journal illisible : {type(exc).__name__})"


# =============================================================================
#  LISTE DES FICHIERS (anonymisée)
# =============================================================================

LIMITE_LISTE_PAR_DOSSIER = 5000
_RE_EXTENSION = re.compile(r"^\.[a-z0-9]{1,8}$")
_RE_SAUVEGARDE = re.compile(
    r"^PodoGest_(auto|sauvegarde)_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}(-\d{2})?\.zip(\.part)?$")
_RE_COMPTA = re.compile(r"^Compta_\d{4}-\d{2}\.xlsx$")
_RE_JOURNAL = re.compile(r"^podogest\.log(\.\d+)?$")
_NOMS_DONNEES = {"podo_gest.db", "podo_gest.db-wal", "podo_gest.db-shm", "podo_gest.db-journal",
                 "reglages.json", "reglages.json.tmp"}
_DOSSIERS_DONNEES = {"patients", "modeles", "logs", "sauvegardes"}


def _taille_lisible(octets):
    for unite in ("o", "Ko", "Mo", "Go"):
        if octets < 1024 or unite == "Go":
            return f"{octets:.0f} {unite}" if unite == "o" else f"{octets:.1f} {unite}".replace(".", ",")
        octets /= 1024
    return f"{octets} o"


def _noms_modeles():
    return {info["fichier"] for info in config.DOCUMENTS.values()}


class _Anonymiseur:
    def __init__(self):
        self.fichiers = 0
        self.dossiers = 0

    def fichier(self, nom):
        self.fichiers += 1
        extension = os.path.splitext(nom)[1].lower()
        return f"fichier_{self.fichiers:03d}" + (extension if _RE_EXTENSION.match(extension) else "")

    def dossier(self):
        self.dossiers += 1
        return f"dossier_{self.dossiers:02d}"


def _lister(titre, racine, nom_fichier_sur, nom_dossier_sur, recursif=True, exclure=()):
    """Lignes de texte pour un dossier. `nom_fichier_sur(parties, nom)` / `nom_dossier_sur(parties, nom)` :
    True si le nom peut être écrit tel quel (sinon il est anonymisé). `parties` : dossiers parents
    (noms D'ORIGINE, relatifs à la racine)."""
    lignes = [f"== {titre} — {racine} =="]
    if not racine or not os.path.isdir(racine):
        return lignes + ["  (absent)", ""]
    anonyme = _Anonymiseur()
    exclure = {os.path.normcase(os.path.realpath(e)) for e in exclure if e}
    noms_affiches = {(): ""}            # parties d'origine -> préfixe affiché
    total, nb, tronque = 0, 0, False
    for chemin, dossiers, fichiers in os.walk(racine):
        relatif = os.path.relpath(chemin, racine)
        parties = () if relatif == "." else tuple(relatif.split(os.sep))
        prefixe = noms_affiches.get(parties, "?")
        gardes = []
        for d in sorted(dossiers):
            if os.path.normcase(os.path.realpath(os.path.join(chemin, d))) in exclure:
                continue
            gardes.append(d)
            affiche = d if nom_dossier_sur(parties, d) else anonyme.dossier()
            noms_affiches[parties + (d,)] = prefixe + affiche + "\\"
            if not recursif:
                lignes.append(f"  {prefixe}{affiche}\\")
        dossiers[:] = gardes if recursif else []
        for nom in sorted(fichiers):
            try:
                taille = os.path.getsize(os.path.join(chemin, nom))
            except OSError:
                taille = 0
            total += taille
            nb += 1
            if nb > LIMITE_LISTE_PAR_DOSSIER:
                tronque = True
                continue
            affiche = nom if nom_fichier_sur(parties, nom) else anonyme.fichier(nom)
            lignes.append(f"  {prefixe}{affiche}    {taille} o")
    if tronque:
        lignes.append(f"  … liste tronquée à {LIMITE_LISTE_PAR_DOSSIER} fichiers")
    lignes.append(f"  Total : {nb} fichier(s), {_taille_lisible(total)}")
    lignes.append("")
    return lignes


def liste_fichiers(dossier_sortie=None):
    """Texte : les fichiers de chaque dossier (noms et tailles, jamais le contenu), noms des patients exclus."""
    import reglages
    import stockage
    sortie = dossier_sortie or reglages.dossier_sortie()
    compta_dir = reglages.dossier_compta()
    modeles = _noms_modeles()
    jamais = lambda parties, nom: False                     # noqa: E731
    lignes = ["Liste des fichiers (noms et tailles, sans contenu). Noms anonymisés (fichier_NNN) quand ils",
              "peuvent contenir un nom de patient.", ""]
    lignes += _lister("Données (premier niveau)", config.APPDATA_DIR,
                      lambda p, n: n in _NOMS_DONNEES, lambda p, n: n in _DOSSIERS_DONNEES, recursif=False)
    lignes += _lister("Modèles Word", config.MODELES_DIR,
                      lambda p, n: n in modeles, lambda p, n: not p and n == "par_defaut")
    lignes += _lister("Journaux", config.LOGS_DIR, lambda p, n: bool(_RE_JOURNAL.match(n)), jamais)
    lignes += _lister("Sauvegardes", reglages.dossier_sauvegarde(),
                      lambda p, n: bool(_RE_SAUVEGARDE.match(n)), jamais, recursif=False)
    lignes += _lister("Pièces jointes (anonymisées)", stockage.PATIENTS_DIR,
                      jamais, lambda p, n: not p and n.isdigit())
    lignes += _lister("Documents générés (anonymisés)", sortie, jamais, jamais, exclure=[compta_dir])
    lignes += _lister("Fichiers compta", compta_dir, lambda p, n: bool(_RE_COMPTA.match(n)), jamais)
    return "\n".join(lignes)


# =============================================================================
#  DOSSIER DE DIAGNOSTIC
# =============================================================================

def rapport_texte(dossier_sortie=None, version_tk="", integrite=None):
    """Texte du diagnostic : architecture, emplacements, versions, base (comptages, colonnes)."""
    lignes = [f"PodoGest — diagnostic du {datetime.now():%d/%m/%Y %H:%M:%S}", ""]
    lignes += ["ARCHITECTURE",
               f"  Exécutable / interpréteur : {sys.executable}",
               f"  Ressources livrées : {config.RESSOURCES_DIR}",
               f"  Emplacement des données : {mode_emplacement()}", ""]
    lignes.append("EMPLACEMENTS")
    for libelle, chemin in emplacements(dossier_sortie):
        existe = "" if os.path.exists(chemin) else "   (absent)"
        lignes.append(f"  {libelle:<22} {chemin}{existe}")
    lignes += ["", "VERSIONS"]
    lignes += [f"  {libelle:<22} {valeur}" for libelle, valeur in versions(version_tk)]
    lignes += ["", "BASE DE DONNÉES"]
    try:
        infos = infos_base()
        if infos["absente"]:
            lignes.append("  base absente")
        else:
            lignes.append(f"  Taille : {_taille_lisible(infos['taille'])} — user_version : {infos['user_version']}")
            for nom, nb, colonnes in infos["tables"]:
                lignes.append(f"  {nom} : {nb} ligne(s)")
                lignes.append(f"      colonnes : {', '.join(colonnes)}")
    except Exception as exc:
        lignes.append(f"  illisible : {type(exc).__name__}")
    if integrite is not None:
        lignes.append(f"  PRAGMA integrity_check : {integrite}")
    lignes.append("")
    return "\n".join(lignes)


def nom_zip_diagnostic(maintenant=None):
    return f"PodoGest_diagnostic_{(maintenant or datetime.now()):%Y-%m-%d_%H-%M-%S}.zip"


def creer_zip_diagnostic(chemin_zip, inclure_base=False, dossier_sortie=None, version_tk=""):
    """Crée le dossier de diagnostic (écriture atomique : .part puis os.replace). À appeler HORS du fil Tk.
    Contenu : diagnostic.txt, liste_fichiers.txt, journal\\podogest.log*, reglages.json, et podo_gest.db
    (copie par l'API backup de SQLite) SEULEMENT si `inclure_base`. Retourne la liste des noms du zip."""
    try:
        integrite = verifier_integrite()
    except Exception as exc:
        integrite = f"échec ({type(exc).__name__})"
    rapport = rapport_texte(dossier_sortie, version_tk, integrite)
    liste = liste_fichiers(dossier_sortie)
    dossier_cible = os.path.dirname(os.path.abspath(chemin_zip))
    os.makedirs(dossier_cible, exist_ok=True)
    partiel = chemin_zip + ".part"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(partiel, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("diagnostic.txt", rapport)
                z.writestr("liste_fichiers.txt", liste)
                if os.path.isdir(config.LOGS_DIR):
                    for nom in sorted(os.listdir(config.LOGS_DIR)):
                        if _RE_JOURNAL.match(nom):
                            z.write(os.path.join(config.LOGS_DIR, nom), f"journal/{nom}")
                if os.path.isfile(config.REGLAGES_PATH):
                    z.write(config.REGLAGES_PATH, "reglages.json")
                if inclure_base and os.path.exists(config.DB_PATH):
                    copie = os.path.join(tmp, "podo_gest.db")
                    source = sqlite3.connect(config.DB_PATH)
                    destination = sqlite3.connect(copie)
                    try:
                        with destination:
                            source.backup(destination)
                    finally:
                        destination.close()
                        source.close()
                    z.write(copie, "podo_gest.db")
                noms = z.namelist()
        os.replace(partiel, chemin_zip)
    except Exception:
        if os.path.exists(partiel):
            os.remove(partiel)
        raise
    LOG.info("Dossier de diagnostic créé (%s élément(s), base incluse : %s)", len(noms), bool(inclure_base))
    return noms
