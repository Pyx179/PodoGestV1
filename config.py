"""
Configuration globale, constantes et structures de données pour PodoGest.
"""

import os
import sys
from typing import Optional
from dataclasses import dataclass, field

# =============================================================================
#  CABINET & CHEMINS
# =============================================================================

# Version de l'application (affichée dans les outils développeur ; garder en accord avec --product-version
# de construire_nuitka.ps1).
VERSION = "1.0.0"

# Outils développeur (Paramètres › « Outils développeur ») : HASH du mot de passe, jamais le mot de passe.
# Format « pbkdf2_sha256$<itérations>$<sel hex>$<hash hex> », produit par tools\hash_mot_de_passe_dev.py
# (coller ici la ligne qu'il affiche). Vide : outils inaccessibles.
# Protection LÉGÈRE : elle évite un accès accidentel, pas un attaquant (un exe Python se décompile).
MOT_DE_PASSE_DEV_HASH = "pbkdf2_sha256$300000$b3e3e829f9778090293877add37e5fbe$affb6a53df4f064e1d9c3068ed42581a8c60f09a74acc3761fc6905299d0647e"

CABINET_NOM = "Cabinet de podologie"
CABINET_LIGNES = [
    # "Rue de l'exemple 12 — 7100 La Louvière",
    # "Tél. 000 00 00 00 — contact@exemple.be",
]

# MODE « TOUT AU MÊME ENDROIT » : toutes les données de l'application vivent à côté de l'exécutable
#   <dossier de PodoGest.exe>\\donnees     base, pièces jointes, modèles, journal, sauvegardes, réglages
#   <dossier de PodoGest.exe>\\documents   documents générés et dossier Compta
# Déplacer le dossier de l'application déplace tout. Depuis les sources, main.py refuse de démarrer sans profil de
# données (PODOGEST_DOCUMENTS, voir dev\lancer_sources.ps1) : rien n'est jamais créé dans le dossier du projet.
#
# REPLI (emplacement Windows habituel : %LOCALAPPDATA%\\PodoGest et Documents\\PodoGest_documents) quand le dossier
# de l'application ne convient pas :
#   - on ne peut pas y écrire (ex. C:\\Program Files) ;
#   - il est dans OneDrive (la base SQLite ne doit jamais y être synchronisée).
# Le bac à sable et les tests (PODOGEST_DOCUMENTS défini) gardent leur propre redirection.


# Exécutable ou sources ? Nuitka définit `__compiled__` dans CHAQUE module compilé ; `sys.frozen` couvre les
# autres outils d'empaquetage (PyInstaller, cx_Freeze). Ni l'un ni l'autre : lancé depuis les sources (python main.py).
DEPUIS_SOURCES = globals().get("__compiled__") is None and not getattr(sys, "frozen", False)

MESSAGE_LANCEMENT_SOURCES = (
    "PodoGest est lancé depuis les sources sans profil de données.\n\n"
    "Pour ne jamais créer ni ouvrir de données dans le dossier du projet, lancez :\n"
    "    dev\\lancer_sources.ps1 -Profil test   (ou vierge, bench, sources)\n\n"
    "L'exécutable compilé et --autotest ne sont pas concernés.")


def lancement_sources_bloque(depuis_sources, environ):
    """True si le démarrage doit être refusé : sources ET aucune redirection de données (PODOGEST_DOCUMENTS,
    définie par dev\\lancer_sources.ps1, dev\\lancer_*.bat et les scripts du banc). Fonction pure (testée)."""
    return bool(depuis_sources) and not environ.get("PODOGEST_DOCUMENTS")


def controler_lancement_sources():
    """Garde-fou du lancement depuis les sources (appelé par main.py, après --autotest).
    Retourne False (après un message) s'il faut arrêter ; toujours True dans l'exécutable."""
    if not lancement_sources_bloque(DEPUIS_SOURCES, os.environ):
        return True
    print(MESSAGE_LANCEMENT_SOURCES, file=sys.stderr)
    try:
        import tkinter as tk
        from tkinter import messagebox
        racine = tk.Tk()
        racine.withdraw()
        messagebox.showwarning("PodoGest — lancement depuis les sources", MESSAGE_LANCEMENT_SOURCES)
        racine.destroy()
    except Exception:
        pass
    return False


def _dossier_application():
    """Dossier qui CONTIENT PodoGest.exe (compilé avec Nuitka), sinon dossier du projet.

    Onefile : l'exécutable est décompressé dans un dossier temporaire ; on prend l'emplacement d'origine du .exe.
    Standalone sous Windows : chemin réel du module en cours (GetModuleFileName), indépendant du dossier courant
    et de la façon dont le programme a été lancé (raccourci, PATH, ligne de commande)."""
    compile_ = globals().get("__compiled__")
    if DEPUIS_SOURCES:
        return os.path.dirname(os.path.abspath(__file__))
    if os.environ.get("NUITKA_ONEFILE_PARENT") and compile_ is not None:
        conteneur = getattr(compile_, "containing_dir", None)
        if conteneur:
            return os.path.abspath(conteneur)
    if os.name == "nt":
        try:
            import ctypes
            tampon = ctypes.create_unicode_buffer(32768)
            if ctypes.windll.kernel32.GetModuleFileNameW(None, tampon, len(tampon)):
                return os.path.dirname(os.path.abspath(tampon.value))
        except Exception:
            pass
    return os.path.dirname(os.path.abspath(sys.argv[0] if compile_ is not None else sys.executable))


def _ecriture_possible(dossier):
    """True si l'on peut réellement écrire dans `dossier` (os.access n'est pas fiable sous Windows)."""
    try:
        import tempfile
        with tempfile.TemporaryFile(dir=dossier):
            pass
        return True
    except OSError:
        return False


def _dans_onedrive(dossier):
    dossier = os.path.normcase(os.path.realpath(dossier))
    for nom in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        racine = os.environ.get(nom)
        if racine:
            racine = os.path.normcase(os.path.realpath(racine))
            if dossier == racine or dossier.startswith(racine + os.sep):
                return True
    return False


def _racine_perso():
    """Dossier racine des données (celui de l'application), ou None : redirection de test active, dossier
    non inscriptible ou dans OneDrive -> emplacement Windows habituel."""
    if os.environ.get("PODOGEST_DOCUMENTS"):
        return None
    racine = _dossier_application()
    if not _ecriture_possible(racine) or _dans_onedrive(racine):
        return None
    return racine


_RACINE_PERSO = _racine_perso()      # calculée une seule fois (test d'écriture)


def _dossier_donnees_local():
    """<dossier de l'application>\\donnees, sinon %LOCALAPPDATA%\\PodoGest (repli, bac à sable)."""
    racine = _RACINE_PERSO
    if racine:
        return os.path.join(racine, "donnees")
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "PodoGest")


APPDATA_DIR = _dossier_donnees_local()
DB_PATH = os.path.join(APPDATA_DIR, "podo_gest.db")
MODELES_DIR = os.path.join(APPDATA_DIR, "modeles")
LOGS_DIR = os.path.join(APPDATA_DIR, "logs")
REGLAGES_PATH = os.path.join(APPDATA_DIR, "reglages.json")
SAUVEGARDES_DEFAUT_DIR = os.path.join(APPDATA_DIR, "sauvegardes")
# Ressources livrées avec l'application (à côté du code : dossier de l'exécutable Nuitka, ou du dossier temporaire
# d'extraction en onefile).
RESSOURCES_DIR = os.path.dirname(os.path.abspath(__file__))
# Modèles Word livrés avec l'application (copiés dans MODELES_DIR au démarrage s'ils y manquent)
MODELES_DEFAUT_DIR = os.path.join(RESSOURCES_DIR, "modeles_defaut")


def utiliser_dossier_donnees(dossier):
    """Redéfinit le dossier de données (et tous les chemins qui en dépendent).
    À appeler AVANT d'importer database, stockage, sauvegarde, logs… qui lisent ces chemins à l'import."""
    global APPDATA_DIR, DB_PATH, MODELES_DIR, LOGS_DIR, REGLAGES_PATH, SAUVEGARDES_DEFAUT_DIR
    APPDATA_DIR = dossier
    DB_PATH = os.path.join(dossier, "podo_gest.db")
    MODELES_DIR = os.path.join(dossier, "modeles")
    LOGS_DIR = os.path.join(dossier, "logs")
    REGLAGES_PATH = os.path.join(dossier, "reglages.json")
    SAUVEGARDES_DEFAUT_DIR = os.path.join(dossier, "sauvegardes")


def dossier_documents_utilisateur():
    """Le VRAI dossier « Documents » de l'utilisateur. Sous Windows avec OneDrive (« Dossiers
    protégés »), il se trouve dans OneDrive ; ~/Documents peut alors être un dossier local non
    synchronisé. On lit donc l'emplacement déclaré dans le registre Windows."""
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as cle:
                valeur, _ = winreg.QueryValueEx(cle, "Personal")
            chemin = os.path.expandvars(valeur)
            if os.path.isdir(chemin):
                return chemin
        except OSError:
            pass
    return os.path.join(os.path.expanduser("~"), "Documents")


def dossiers_onedrive():
    """Dossiers OneDrive de cet ordinateur (variables d'environnement définies par Windows)."""
    trouves = []
    for nom in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        chemin = os.environ.get(nom)
        if chemin and os.path.isdir(chemin) and chemin not in trouves:
            trouves.append(chemin)
    return trouves


def dossier_sortie_defaut():
    # PODOGEST_DOCUMENTS : redirige les documents vers un dossier de test (voir lancer_test.bat).
    redirige = os.environ.get("PODOGEST_DOCUMENTS")
    if redirige:
        return redirige
    if _RACINE_PERSO:
        return os.path.join(_RACINE_PERSO, "documents")
    return os.path.join(dossier_documents_utilisateur(), "PodoGest_documents")


# Sauvegarde automatique : à la fermeture si la dernière a plus de N heures, au démarrage si plus de 24 h.
INTERVALLE_SAUVEGARDE_HEURES = 6
SAUVEGARDE_RETARD_ALERTE_JOURS = 7
NB_SAUVEGARDES_DEFAUT = 14

# Après la suppression d'un patient, son historique (noms, états antérieurs
# restaurables) est conservé ce nombre de jours, puis purgé automatiquement.
JOURS_HISTORIQUE_PATIENT_SUPPRIME = 7

# =============================================================================
#  THÈME & COULEURS (Tuples: (Clair, Sombre))
# =============================================================================

FONT_FAMILY = "Segoe UI"

BG = ("#f5f6fa", "#17191f")
CARD = ("#ffffff", "#22252d")
ACCENT = ("#4f6df5", "#7c91ff")
ACCENT_HOVER = ("#3d55d8", "#6579e8")
ACCENT_SOFT = ("#eef1fe", "#2b3045")
SELECTED = ("#cfd8ff", "#394568")
SELECTED_HOVER = ("#bcc8fb", "#46547c")
TEXT = ("#1f2430", "#edf0f7")
MUTED = ("#6b7280", "#a4aaba")
BORDER = ("#e4e6ef", "#3a3f4b")
SUCCESS = ("#2e9e5b", "#2e9e5b")
ERROR = ("#d64545", "#d64545")
ERROR_HOVER = ("#b83838", "#b83838")
NEUTRAL = ("#eceef6", "#303541")
NEUTRAL_HOVER = ("#dde0ee", "#3b414f")

# =============================================================================
#  CATÉGORIES & MODÈLES
# =============================================================================

CATEGORIES = {
    "soins": "Soins",
    "biomeca": "Biomécanique",
}

CATEGORIES_LONG = {
    "soins": "Soins de pédicurie",
    "biomeca": "Bilan biomécanique",
}

# Documents Word générés par l'application.
#   origine   : "fiche"        -> depuis la fiche patient (avec la dernière consultation du type)
#               "consultation" -> depuis une consultation précise
#   categorie : type de consultation concerné ("soins" / "biomeca")
#   saisies   : informations demandées à l'utilisateur au moment de générer
DOCUMENTS = {
    "fiche_soins": {
        "fichier": "MODELE_PATIENT_SOINS.docx",
        "libelle": "Fiche patient — Soins",
        "bouton": "Fiche soins",
        "origine": "fiche", "categorie": "soins",
        "nom_fichier": "Fiche_Soins", "saisies": [],
    },
    "fiche_biomeca": {
        "fichier": "MODELE_PATIENT_BIOMECA.docx",
        "libelle": "Fiche patient — Biomécanique",
        "bouton": "Fiche biomécanique",
        "origine": "fiche", "categorie": "biomeca",
        "nom_fichier": "Fiche_Biomecanique", "saisies": [],
    },
    "attestation_soins": {
        "fichier": "MODELE_ATTESTATION_PEDICURIE.docx",
        "libelle": "Attestation de paiement — Soins de pédicurie",
        "bouton": "Attestation soins",
        "origine": "consultation", "categorie": "soins",
        "nom_fichier": "Attestation_Soins", "saisies": ["date", "paiement", "prix", "tva"],
    },
    "attestation_marche": {
        "fichier": "MODELE_ATTESTATION_ANALYSE_MARCHE.docx",
        "libelle": "Attestation de paiement — Analyse de marche",
        "bouton": "Attestation analyse de marche",
        "origine": "consultation", "categorie": "biomeca",
        "nom_fichier": "Attestation_Analyse_Marche", "saisies": ["date", "paiement", "prix", "tva"],
    },
    "attestation_semelles": {
        "fichier": "MODELE_ATTESTATION_SEMELLES.docx",
        "libelle": "Attestation de paiement — Semelles",
        "bouton": "Attestation semelles",
        "origine": "consultation", "categorie": "biomeca",
        "nom_fichier": "Attestation_Semelles", "saisies": ["date", "paiement", "prix", "tva"],
    },
    "rapport_biomeca": {
        "fichier": "MODELE_RAPPORT_PODOLOGIE_V2.docx",
        "libelle": "Rapport — Compte rendu clinique",
        "bouton": "Rapport",
        "origine": "consultation", "categorie": "biomeca",
        "nom_fichier": "Rapport", "saisies": ["destinataire"],
    },
}


def documents_fiche():
    """Clés des documents générés depuis la fiche patient."""
    return [cle for cle, d in DOCUMENTS.items() if d["origine"] == "fiche"]


def documents_consultation(categorie):
    """Clés des documents générés depuis une consultation du type donné."""
    return [cle for cle, d in DOCUMENTS.items()
            if d["origine"] == "consultation" and d["categorie"] == categorie]


# --- Comptabilité --------------------------------------------------------------------------
# Listes identiques aux listes déroulantes de votre fichier « PAYEMENT_PATIENT.xlsx ».
TYPES_PRESTATION = ["soins pédicurie", "semelles", "analyse de marche", "orthoplastie", "orthonyxie"]
TAUX_TVA = ["exempté", "6%", "21%"]
MOYENS_PAIEMENT = ["Espèces", "Virement", "Bancontact"]
# Le modèle d'attestation coche « Carte bancaire » là où la compta écrit « Bancontact ».
MOYEN_VERS_MODELE = {"Bancontact": "Carte bancaire"}

# Prestation associée à chaque attestation (sert à retrouver le paiement de la consultation à reprendre)
PRESTATION_PAR_DOCUMENT = {
    "attestation_soins": "soins pédicurie",
    "attestation_marche": "analyse de marche",
    "attestation_semelles": "semelles",
}

# Catalogue des prestations : VALEURS INITIALES, copiées en base (table `prestations`) à la première
# création uniquement. Ensuite, prix, TVA et types de consultation se règlent dans Paramètres et la base
# fait foi : une valeur modifiée n'est jamais réécrite par ces valeurs.
#   (libellé = type_prestation de la compta, types de consultation où elle est proposée, prix, TVA)
# Une prestation sans prix, sans TVA ou sans type de consultation n'est proposée nulle part (orthoplastie
# et orthonyxie : tarifs à définir dans Paramètres). L'ordre est celui des menus ; la 1re d'un type est
# la prestation proposée par défaut.
CATALOGUE_DEFAUT = [
    ("soins pédicurie", ("soins",), 35, "exempté"),
    ("analyse de marche", ("biomeca",), 70, "exempté"),
    ("semelles", ("biomeca",), 180, "6%"),
    ("orthoplastie", (), None, None),
    ("orthonyxie", (), None, None),
]
# Alias de compatibilité calculés depuis le catalogue initial (la source reste CATALOGUE_DEFAUT)
PRIX_DEFAUT = {libelle: prix for libelle, _, prix, _ in CATALOGUE_DEFAUT if prix is not None}
TVA_DEFAUT = {libelle: tva for libelle, _, _, tva in CATALOGUE_DEFAUT if tva is not None}
PRESTATION_PAR_CATEGORIE = {cat: next(libelle for libelle, cats, _, _ in CATALOGUE_DEFAUT if cat in cats)
                            for cat in CATEGORIES}

# Empreintes (SHA-256) des modèles déjà livrés par les versions précédentes. Un modèle installé dont
# l'empreinte est dans cette liste n'a jamais été modifié par vous : il est remplacé sans risque par la
# nouvelle version (l'ancien est conservé en « .avant_mise_a_jour »). Un modèle modifié n'est jamais touché.
MODELES_ANCIENNES_VERSIONS = {
    "MODELE_ATTESTATION_PEDICURIE.docx": {"a0cb2dd5189d87b90548381632c9c4fa859667d4bbcdd30e28d2601aae0b717c"},
    "MODELE_ATTESTATION_ANALYSE_MARCHE.docx": {"7cf7aca1ca4ec6bb92792b702b0c729dbaf0786019f7c87f8e97588f7654dc1f"},
    "MODELE_ATTESTATION_SEMELLES.docx": {"0acc63eec2ba428ab1bcd35f3258809971a78aa0d67cf92388bc662df7c5e4c0"},
    "MODELE_RAPPORT_PODOLOGIE_V2.docx": {"a7bf7b788ec4b9c9156a27cba5493d745e77c481957caf423ed9ae1d6beb067f"},
}

# =============================================================================
#  STRUCTURE DE DES FICHES
# =============================================================================


@dataclass
class Champ:
    cle: str
    libelle: str
    type: str = "entry"  # entry | text | combo | date | tableau
    options: list = field(default_factory=list)
    large: bool = False
    lignes: list = field(default_factory=list)
    colonnes: list = field(default_factory=list)



@dataclass
class Section:
    titre: str
    champs: list
    categorie: Optional[str] = None  # None = toutes catégories, sinon "soins" / "biomeca"
    # "patient"      : donnée de la fiche, saisie une seule fois à la création
    #                  (colonnes de la table patients).
    # "consultation" : donnée d'une visite (stockée dans consultations.donnees_json).
    portee: str = "patient"


SECTIONS = [
    Section("Identité", [
        Champ("civilite", "Civilité", "combo", ["Mme", "M."]),
        Champ("nom", "Nom"),
        Champ("prenom", "Prénom"),
        Champ("date_naissance", "Date de naissance", "date"),
        Champ("telephone", "Téléphone"),
        Champ("email", "E-mail"),
        Champ("adresse", "Adresse", large=True),
        Champ("profession", "Profession"),
        Champ("medecin", "Médecin traitant"),
    ], portee="patient"),

    Section("Clinique", [
        Champ("taille", "Taille (cm)"),
        Champ("poids", "Poids (kg)"),
        Champ("pointure", "Pointure"),
        Champ("sport", "Sport"),
    ], portee="patient"),

    Section("Bilan médical", [
        Champ("antecedents", "Antécédents", "text", large=True),
        Champ("diabete", "Diabète", "combo", ["Non", "Type 1", "Type 2"]),
        Champ("allergie", "Allergie"),
        Champ("pathologie", "Pathologie actuelle / traitement", "text", large=True),
    ], portee="patient"),

    Section("Consultation", [
        Champ("motif", "Motif de la visite", "text", large=True),
        Champ("localisation", "Localisation"),
        Champ("date_apparition", "Date d'apparition", "date"),
        Champ("circonstance", "Circonstance d'apparition"),
        Champ("douleur", "Échelle et type de douleur"),
        Champ("evolution_douleur", "Augmentation / diminution de la douleur"),
    ], portee="consultation"),

    Section("Soins de pédicurie", [
        Champ("type_soins", "Type de soins", "combo",
              ["Soin d'hygiène", "Ongle incarné", "Durillons / cors", "Verrue", "Mycose", "Autre"]),
        Champ("zone_soins", "Zone concernée"),
        Champ("etat_peau_ongles", "État de la peau et des ongles", "text", large=True),
        Champ("soins_realises", "Soins réalisés", "text", large=True),
        Champ("produits", "Produits utilisés"),
        Champ("prochain_rdv", "Prochain rendez-vous", "date"),
        Champ("conseils", "Conseils donnés", "text", large=True),
        Champ("suivi_traitement", "Suivi du traitement", "text", large=True),
    ], categorie="soins", portee="consultation"),

    Section("Bilan biomécanique", [
        Champ(
            "palpation",
            "Palpation",
            "tableau",
            large=True,
            colonnes=["Palpation", "Pied gauche", "Pied droit", "Remarques"],
            lignes=[
                "Talon",
                "Médio-pied",
                "Métatarses",
                "Orteils",
                "Cheville",
                "Tibia / genou",
            ],
        ),
        Champ(
            "prises_mesures",
            "Prises de mesures",
            "tableau",
            large=True,
            colonnes=["Prises de mesures", "Pied gauche", "Pied droit"],
            lignes=[
                "Articulation sous-astragalienne — Supination",
                "Articulation sous-astragalienne — Pronation",
                "Articulation médio-tarsienne",
                "Articulation talo-crurale — Dorsiflexion de cheville",
                "Rotations des hanches — Interne",
                "Rotations des hanches — Externe",
                "Inégalité de membre inférieur",
                "Mobilité du 1er rayon — Dorsiflexion",
                "Mobilité du 1er rayon — Plantiflexion",
            ],
        ),
        Champ(
            "examen_morphostatique",
            "Examen morphostatique",
            "tableau",
            large=True,
            colonnes=["Examen morphostatique", "Gauche", "Droite"],
            lignes=[
                "RCSP",
                "NCSP",
                "Hauteur naviculaire",
                "Bassin",
                "Épaules",
                "Distance doigts-sol",
                "Test du skieur",
            ],
        ),
        Champ(
            "souplesse_musculaire",
            "Souplesse musculaire",
            "tableau",
            large=True,
            colonnes=["Souplesse musculaire", "Gauche", "Droite"],
            lignes=[
                "Ischio-jambiers",
                "Quadriceps",
            ],
        ),
        Champ(
            "interpretation_clinique",
            "Interprétation clinique",
            "text",
            large=True,
        ),
        Champ(
            "traitement",
            "Traitement",
            "text",
            large=True,
        ),
        Champ("date_controle", "Date de contrôle", "date"),
    ], categorie="biomeca", portee="consultation"),

]

TOUS_CHAMPS = [c for s in SECTIONS for c in s.champs]
LIBELLE_PAR_CLE = {c.cle: c.libelle for c in TOUS_CHAMPS}

# Champs de la fiche patient (colonnes de la table patients)
CHAMPS_PATIENT = [c for s in SECTIONS if s.portee == "patient" for c in s.champs]


def sections_consultation(categorie):
    """Sections de consultation applicables à un type de consultation (« soins » / « biomeca »)."""
    return [s for s in SECTIONS if s.portee == "consultation" and s.categorie in (None, categorie)]


def champs_consultation(categorie):
    """Champs d'une consultation du type donné."""
    return [c for s in sections_consultation(categorie) for c in s.champs]
