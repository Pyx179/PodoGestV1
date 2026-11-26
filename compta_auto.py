"""
Génération du fichier compta : à la demande, ou automatiquement pour les mois écoulés.

Automatisme : une application fermée ne peut rien faire. Au premier lancement qui suit la fin d'un
mois, PodoGest génère le fichier du mois écoulé (et rattrape les mois manquants si elle n'a pas été
ouverte pendant un moment). Elle ne remplace JAMAIS un fichier existant.
"""

import logging
import os
from datetime import datetime

import compta
import database
import reglages
from logs import journaliser_exception

LOG = logging.getLogger("podogest")


def chemin_fichier(annee, mois):
    return os.path.join(reglages.dossier_compta(), compta.nom_fichier(annee, mois))


def etat_mois(annee, mois):
    """(chemin, état) du fichier du mois : « absent » | « a_jour » | « perime »."""
    chemin = chemin_fichier(annee, mois)
    empreintes = reglages.lire("compta_empreintes")
    actuelle = compta.empreinte(database.lister_paiements_mois(annee, mois))
    return chemin, compta.etat_fichier(chemin, actuelle, empreintes.get(compta.cle_mois(annee, mois)))


def generer_mois(annee, mois, ecraser=False):
    """Génère le fichier compta du mois depuis les encaissements enregistrés. Retourne son chemin.
    Lève FileExistsError si le fichier existe et que `ecraser` est faux."""
    paiements = database.lister_paiements_mois(annee, mois)
    types = [p["libelle"] for p in database.lister_prestations()]          # catalogue (ordre des menus)
    chemin = compta.generer_fichier_compta(annee, mois, paiements, reglages.dossier_compta(), ecraser, types)
    empreintes = dict(reglages.lire("compta_empreintes"))
    empreintes[compta.cle_mois(annee, mois)] = compta.empreinte(paiements)
    reglages.ecrire(compta_empreintes=empreintes)
    return chemin


def generer_mois_ecoules(maintenant=None):
    """Génère les fichiers des mois terminés qui ont des encaissements et n'ont pas encore été traités.
    Retourne {"generes": [("AAAA-MM", chemin)], "erreurs": n}. Désactivable dans Paramètres."""
    resultat = {"generes": [], "erreurs": 0}
    if not reglages.lire("compta_auto"):
        return resultat
    maintenant = maintenant or datetime.now()
    courant = compta.cle_mois(maintenant.year, maintenant.month)
    deja_traites = list(reglages.lire("compta_mois_traites"))
    traites = list(deja_traites)
    for cle in compta.mois_a_generer(database.mois_avec_paiements(), courant, traites):
        annee, mois = int(cle[:4]), int(cle[5:])
        try:
            resultat["generes"].append((cle, generer_mois(annee, mois, ecraser=False)))
        except FileExistsError:
            pass                                    # déjà généré (à la main) : on n'y touche pas
        except Exception as exc:
            journaliser_exception(f"Échec de la génération automatique du fichier compta {cle}", exc)
            resultat["erreurs"] += 1
            continue                                # pas marqué « traité » : nouvel essai au prochain lancement
        traites.append(cle)
    if traites != deja_traites:                     # rien de nouveau : reglages.json n'est pas réécrit
        reglages.ecrire(compta_mois_traites=traites)
    return resultat
