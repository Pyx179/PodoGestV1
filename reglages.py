"""
Réglages de l'utilisateur (fichier reglages.json dans le dossier de données).

Ne contient AUCUNE donnée de patient : seulement des préférences (mode sombre, dossiers,
sauvegarde). Un fichier absent ou illisible n'est jamais bloquant : les valeurs par défaut
sont utilisées.
"""

import json
import logging
import os

import config
from config import NB_SAUVEGARDES_DEFAUT, REGLAGES_PATH

LOG = logging.getLogger("podogest")

DEFAUTS = {
    "mode_sombre": False,
    "dossier_sortie": "",                 # vide = dossier « Documents » de l'utilisateur\PodoGest_documents
    "sauvegarde_auto": True,
    "dossier_sauvegarde": "",             # vide = <données>\sauvegardes
    "nb_sauvegardes": NB_SAUVEGARDES_DEFAUT,
    "derniere_sauvegarde_ok": "",         # "AAAA-MM-JJ HH:MM:SS"
    "derniere_sauvegarde_erreur": "",     # message technique sans donnée de patient
    "compta_auto": True,                  # génère le fichier compta du mois écoulé au premier lancement du mois
    "compta_impression_auto": False,      # imprime aussi ce fichier (désactivé par défaut)
    "compta_dossier": "",                 # vide = <dossier de sortie>\Compta
    "compta_mois_traites": [],            # mois (« AAAA-MM ») déjà traités par l'automatisme
    "compta_empreintes": {},              # « AAAA-MM » -> empreinte du mois à la dernière génération
}


def _charger():
    try:
        with open(REGLAGES_PATH, encoding="utf-8") as f:
            valeurs = json.load(f)
        return valeurs if isinstance(valeurs, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        LOG.warning("Fichier de réglages illisible : valeurs par défaut utilisées")
        return {}


def tout():
    """Tous les réglages (valeurs par défaut complétées, types vérifiés)."""
    valeurs = dict(DEFAUTS)
    for cle, val in _charger().items():
        if cle in DEFAUTS and isinstance(val, type(DEFAUTS[cle])):
            valeurs[cle] = val
    if valeurs["nb_sauvegardes"] < 1:
        valeurs["nb_sauvegardes"] = NB_SAUVEGARDES_DEFAUT
    return valeurs


def lire(cle):
    return tout()[cle]


def _utilisable(chemin):
    """Dossier réglé par l'utilisateur : utilisable s'il existe ou si son dossier parent existe (il sera créé).
    Sinon (dossier de l'application déplacé, disque absent) on revient au dossier par défaut au lieu de
    planter ou d'écrire au mauvais endroit."""
    if not chemin:
        return False
    chemin = os.path.normpath(chemin)
    return os.path.isdir(chemin) or os.path.isdir(os.path.dirname(chemin))


def dossier_sortie():
    regle = lire("dossier_sortie")
    return regle if _utilisable(regle) else config.dossier_sortie_defaut()


def dossier_compta():
    regle = lire("compta_dossier")
    return regle if _utilisable(regle) else os.path.join(dossier_sortie(), "Compta")


def dossier_sauvegarde():
    return lire("dossier_sauvegarde") or config.SAUVEGARDES_DEFAUT_DIR


def ecrire(**modifs):
    """Enregistre des réglages (écriture atomique). Retourne True si le fichier a été écrit."""
    inconnus = set(modifs) - set(DEFAUTS)
    if inconnus:
        raise KeyError(f"Réglage inconnu : {sorted(inconnus)}")
    valeurs = tout()
    valeurs.update(modifs)
    temporaire = REGLAGES_PATH + ".tmp"
    try:
        os.makedirs(os.path.dirname(REGLAGES_PATH), exist_ok=True)
        with open(temporaire, "w", encoding="utf-8") as f:
            json.dump(valeurs, f, ensure_ascii=False, indent=2)
        os.replace(temporaire, REGLAGES_PATH)
        return True
    except OSError:
        LOG.warning("Impossible d'enregistrer les réglages")
        return False
