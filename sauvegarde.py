"""
Sauvegarde et restauration complètes de PodoGest.

Une sauvegarde est un .zip contenant :
  - podo_gest.db   : la base de données (patients, consultations, historique…)
  - patients/...   : tous les fichiers joints aux fiches
  - modeles/...    : vos modèles Word

La restauration accepte aussi un ancien .db seul (sans pièces jointes) et les anciens .zip
(sans modèles).

Sauvegarde AUTOMATIQUE : `sauvegarder_auto()` écrit un zip horodaté dans le dossier choisi,
le VÉRIFIE (archive lisible + base intègre), et seulement ensuite supprime les plus anciennes
au-delà du nombre à conserver (rotation). Si la vérification échoue, rien n'est supprimé.
"""

import logging
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime

from config import APPDATA_DIR, DB_PATH, MODELES_DIR
from stockage import PATIENTS_DIR

LOG = logging.getLogger("podogest")

NOM_DB_DANS_ZIP = "podo_gest.db"
PREFIXE_AUTO = "PodoGest_auto_"
FORMAT_HORODATAGE = "%Y-%m-%d_%H-%M-%S"
RE_AUTO = re.compile(r"^" + PREFIXE_AUTO + r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\.zip$")


def _ajouter_dossier(z, dossier, nom_dans_zip):
    nb = 0
    if os.path.isdir(dossier):
        for racine, _, fichiers in os.walk(dossier):
            for nom in fichiers:
                complet = os.path.join(racine, nom)
                z.write(complet, os.path.join(nom_dans_zip, os.path.relpath(complet, dossier)))
                nb += 1
    return nb


def sauvegarder_zip(chemin_zip):
    """Crée la sauvegarde complète (écriture atomique : le fichier final n'apparaît que complet).
    Retourne le nombre de fichiers joints sauvegardés."""
    os.makedirs(APPDATA_DIR, exist_ok=True)
    dossier_cible = os.path.dirname(os.path.abspath(chemin_zip))
    os.makedirs(dossier_cible, exist_ok=True)
    partiel = chemin_zip + ".part"
    nb = 0
    try:
        with tempfile.TemporaryDirectory() as tmp:
            copie_db = os.path.join(tmp, NOM_DB_DANS_ZIP)
            source = sqlite3.connect(DB_PATH)
            dest = sqlite3.connect(copie_db)
            with dest:
                source.backup(dest)
            dest.close()
            source.close()
            with zipfile.ZipFile(partiel, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(copie_db, NOM_DB_DANS_ZIP)
                nb = _ajouter_dossier(z, PATIENTS_DIR, "patients")
                _ajouter_dossier(z, MODELES_DIR, "modeles")
        os.replace(partiel, chemin_zip)
    except Exception:
        if os.path.exists(partiel):
            os.remove(partiel)
        raise
    return nb


def verifier_sauvegarde(chemin_zip):
    """Vérifie qu'une sauvegarde est lisible et contient une base intègre.
    Lève ValueError sinon."""
    with zipfile.ZipFile(chemin_zip) as z:
        if z.testzip() is not None:
            raise ValueError("Archive endommagée.")
        if NOM_DB_DANS_ZIP not in z.namelist():
            raise ValueError("L'archive ne contient pas de base de données.")
        with tempfile.TemporaryDirectory() as tmp:
            z.extract(NOM_DB_DANS_ZIP, tmp)
            chemin_db = os.path.join(tmp, NOM_DB_DANS_ZIP)
            conn = sqlite3.connect(f"file:{chemin_db}?mode=ro", uri=True)
            try:
                if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("La base contenue dans l'archive est corrompue.")
            finally:
                conn.close()


def _est_dans(dossier, parent):
    dossier, parent = os.path.realpath(dossier), os.path.realpath(parent)
    return dossier == parent or dossier.startswith(parent + os.sep)


def lister_sauvegardes_auto(dossier):
    """Sauvegardes automatiques du dossier, de la plus ancienne à la plus récente."""
    if not os.path.isdir(dossier):
        return []
    return sorted(n for n in os.listdir(dossier) if RE_AUTO.match(n))


def sauvegarder_auto(dossier, nb_a_garder, maintenant=None):
    """Sauvegarde automatique avec rotation. Retourne {"chemin", "supprimees"}.

    Lève ValueError / OSError en cas de problème : dans ce cas aucune ancienne sauvegarde n'est supprimée."""
    if nb_a_garder < 1:
        raise ValueError("Le nombre de sauvegardes à conserver doit être d'au moins 1.")
    for protege in (PATIENTS_DIR, MODELES_DIR):
        if _est_dans(dossier, protege):
            raise ValueError("Le dossier de sauvegarde ne peut pas se trouver dans les données de PodoGest.")
    os.makedirs(dossier, exist_ok=True)
    horodatage = (maintenant or datetime.now()).strftime(FORMAT_HORODATAGE)
    chemin = os.path.join(dossier, f"{PREFIXE_AUTO}{horodatage}.zip")
    if os.path.exists(chemin):
        raise ValueError("Une sauvegarde existe déjà pour cette seconde.")

    sauvegarder_zip(chemin)
    try:
        verifier_sauvegarde(chemin)
    except Exception:
        os.remove(chemin)               # une sauvegarde non vérifiée n'est pas une sauvegarde
        raise

    # Rotation : seulement après vérification réussie, et jamais la sauvegarde qu'on vient de faire.
    existantes = lister_sauvegardes_auto(dossier)
    supprimees = 0
    for nom in existantes[:max(0, len(existantes) - nb_a_garder)]:
        if nom == os.path.basename(chemin):
            continue
        try:
            os.remove(os.path.join(dossier, nom))
            supprimees += 1
        except OSError:
            LOG.warning("Ancienne sauvegarde non supprimée (fichier utilisé ?)")
    LOG.info("Sauvegarde automatique créée (anciennes supprimées : %s)", supprimees)
    return {"chemin": chemin, "supprimees": supprimees}


# =============================================================================
#  RESTAURATION
# =============================================================================

def _verifier_base(chemin_db):
    test = sqlite3.connect(f"file:{os.path.abspath(chemin_db)}?mode=ro", uri=True)
    try:
        tables = {r[0] for r in test.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        colonnes = {r[1] for r in test.execute("PRAGMA table_info(patients)")} if "patients" in tables else set()
    finally:
        test.close()
    if "patients" not in tables or not {"id", "nom", "prenom"}.issubset(colonnes):
        raise ValueError("Ce fichier ne semble pas être une sauvegarde PodoGest valide.")


def _extraire_sur(z, destination):
    """Extrait un zip en refusant les chemins qui sortiraient du dossier de destination."""
    racine = os.path.realpath(destination)
    for membre in z.namelist():
        cible = os.path.realpath(os.path.join(destination, membre))
        if cible != racine and not cible.startswith(racine + os.sep):
            raise ValueError("Archive invalide (chemin suspect).")
    z.extractall(destination)


def _remplacer_dossier(courant, source):
    """Remplace `courant` par `source` ; l'ancien est conservé à côté (« .avant_restauration »)."""
    ancien = courant + ".avant_restauration"
    if os.path.isdir(courant):
        shutil.rmtree(ancien, ignore_errors=True)
        os.replace(courant, ancien)
    if source is not None and os.path.isdir(source):
        shutil.move(source, courant)
    else:
        os.makedirs(courant, exist_ok=True)


def restaurer(chemin):
    """Remplace la base (et les fichiers joints / modèles si c'est un .zip) par la sauvegarde.
    L'état précédent est conservé à côté (« .avant_restauration »). Retourne un message."""
    from database import init_db

    if os.path.abspath(chemin) == os.path.abspath(DB_PATH):
        raise ValueError("Choisissez un fichier de sauvegarde différent de la base active.")

    with tempfile.TemporaryDirectory() as tmp:
        est_zip = zipfile.is_zipfile(chemin)
        if est_zip:
            with zipfile.ZipFile(chemin) as z:
                _extraire_sur(z, tmp)
            db_source = os.path.join(tmp, NOM_DB_DANS_ZIP)
            if not os.path.exists(db_source):
                raise ValueError("Cette archive ne contient pas de base PodoGest.")
            patients_source = os.path.join(tmp, "patients")
            modeles_source = os.path.join(tmp, "modeles")
        else:
            db_source, patients_source, modeles_source = chemin, None, None
        _verifier_base(db_source)

        os.makedirs(APPDATA_DIR, exist_ok=True)
        if os.path.exists(DB_PATH):
            shutil.copy2(DB_PATH, DB_PATH + ".avant_restauration.bak")
        source = sqlite3.connect(f"file:{os.path.abspath(db_source)}?mode=ro", uri=True)
        dest = sqlite3.connect(DB_PATH)
        source.backup(dest)
        dest.close()
        source.close()

        message = "La base de données a été restaurée."
        if est_zip:
            _remplacer_dossier(PATIENTS_DIR, patients_source)
            message += "\nLes fichiers joints ont été restaurés."
            if os.path.isdir(modeles_source):
                _remplacer_dossier(MODELES_DIR, modeles_source)
                message += "\nLes modèles Word ont été restaurés."
        else:
            message += ("\nCe fichier ne contient que la base : les fichiers joints actuels "
                        "n'ont pas été modifiés.")
    init_db()
    return message
