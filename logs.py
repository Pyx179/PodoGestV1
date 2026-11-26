"""
Journalisation de PodoGest.

Le journal sert uniquement au diagnostic technique. Règles :
  - jamais de nom, de prénom, de motif ni de contenu de fiche ou de fichier ;
  - uniquement des identifiants numériques, des actions et des erreurs techniques ;
  - pour une exception : son type et les lignes de code traversées (pas son message,
    qui peut contenir un chemin ou une valeur saisie).

Fichier : %APPDATA%/PodoGest/logs/podogest.log (rotation : 3 × 512 Ko).
"""

import logging
import os
import sys
import traceback
from logging.handlers import RotatingFileHandler

from config import LOGS_DIR

NOM_LOGGER = "podogest"
FICHIER_JOURNAL = os.path.join(LOGS_DIR, "podogest.log")

# Passer à True uniquement pour un diagnostic ponctuel : le message d'une exception
# peut contenir des données personnelles (chemins, valeurs de champs).
INCLURE_MESSAGE_EXCEPTION = False


def configurer_logs():
    """Configure et retourne le logger de l'application (idempotent)."""
    logger = logging.getLogger(NOM_LOGGER)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        handler = RotatingFileHandler(
            FICHIER_JOURNAL, maxBytes=512 * 1024, backupCount=3, encoding="utf-8")
    except OSError:
        # Dossier inaccessible : on n'empêche pas l'application de démarrer.
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s  %(message)s",
                                           "%Y-%m-%d %H:%M:%S"))
    logger.addHandler(handler)
    logger.propagate = False
    return logger


def journaliser_exception(contexte, exc=None):
    """Journalise une exception sans données personnelles (voir l'en-tête du module)."""
    logger = logging.getLogger(NOM_LOGGER)
    if exc is None:
        exc = sys.exc_info()[1]
    if exc is None:
        logger.error("%s", contexte)
        return
    lignes = "".join(traceback.format_tb(exc.__traceback__))
    message = f" : {exc}" if INCLURE_MESSAGE_EXCEPTION else ""
    logger.error("%s — %s%s\n%s", contexte, type(exc).__name__, message, lignes)
