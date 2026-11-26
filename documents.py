"""
Valeurs injectées dans les modèles Word de PodoGest.

`construire_valeurs(patient, consultation, extras)` renvoie un dictionnaire PLAT
{clé normalisée: texte} à partir d'une fiche patient et d'une consultation. Les
placeholders des modèles ({{nom}}, {{PALPATION_TALON_G}}…) y sont cherchés par
leur clé NORMALISÉE : sans tenir compte de la casse ni des accents. Ainsi
{{PALPATION_MÉDIO-PIED_G}} et {{palpation_médio-pied_g}} désignent la même valeur.

Ce module ne dépend pas de Word : il se teste seul.
"""

import unicodedata
from datetime import date, datetime

from config import CATEGORIES_LONG, CHAMPS_PATIENT, SECTIONS


def normaliser(cle):
    """Clé de comparaison : sans accents, sans casse, sans espaces autour."""
    decompose = unicodedata.normalize("NFD", str(cle))
    sans_accents = "".join(c for c in decompose if unicodedata.category(c) != "Mn")
    return sans_accents.strip().casefold()


def calculer_age(date_naissance):
    try:
        n = datetime.strptime((date_naissance or "").strip(), "%d/%m/%Y").date()
    except ValueError:
        return ""
    t = date.today()
    return str(t.year - n.year - ((t.month, t.day) < (n.month, n.day)))


# -----------------------------------------------------------------------------
#  Tableaux de la consultation biomécanique -> clés à plat
#    palpation        : palpation_<ligne>_g / _d  et  remarques_<ligne>
#    autres tableaux  : <ligne>_g / _d
#  Les colonnes sont lues dans l'ordre déclaré dans config.py :
#  1re colonne de valeurs = gauche, 2e = droite, 3e (palpation) = remarques.
# -----------------------------------------------------------------------------

PREFIXE_TABLEAU = {"palpation": "palpation_"}

SLUGS_LIGNES = {
    "palpation": {
        "Talon": "talon",
        "Médio-pied": "médio-pied",
        "Métatarses": "métatarses",
        "Orteils": "orteils",
        "Cheville": "cheville",
        "Tibia / genou": "tibia_genou",
    },
    "prises_mesures": {
        "Articulation sous-astragalienne — Supination": "asa_sup",
        "Articulation sous-astragalienne — Pronation": "asa_pron",
        "Articulation médio-tarsienne": "amt",
        "Articulation talo-crurale — Dorsiflexion de cheville": "atc_dorsi",
        "Rotations des hanches — Interne": "rot_hanche_int",
        "Rotations des hanches — Externe": "rot_hanche_ext",
        "Inégalité de membre inférieur": "imi",
        "Mobilité du 1er rayon — Dorsiflexion": "rayon1_dorsi",
        "Mobilité du 1er rayon — Plantiflexion": "rayon1_planti",
    },
    "examen_morphostatique": {
        "RCSP": "rcsp",
        "NCSP": "ncsp",
        "Hauteur naviculaire": "hauteur_naviculaire",
        "Bassin": "bassin",
        "Épaules": "epaules",
        "Distance doigts-sol": "distance_doigts_sol",
        "Test du skieur": "test_skieur",
    },
    "souplesse_musculaire": {
        "Ischio-jambiers": "souplesse_ischio",
        "Quadriceps": "souplesse_quadriceps",
    },
}

# Alias : {clé du modèle: clé source}. Permet de garder les noms déjà utilisés dans vos modèles.
ALIAS = {
    "circonstance_apparition": "circonstance",
    "circonstances_apparition": "circonstance",
    "echelle_type_douleur": "douleur",
    "medecin_traitant": "medecin",
    "pathologie_traitement": "pathologie",
    "motif_visite": "motif",
    "interpretation": "interpretation_clinique",
    "elements_orthese_plantaire": "traitement",
    "date_examen": "date_consultation",
}

# Le rapport écrit « ROT_HANCH_… » (sans E) là où la fiche écrit « rot_hanche_… ».
for _cote in ("g", "d"):
    for _mouv in ("int", "ext"):
        ALIAS[f"rot_hanch_{_mouv}_{_cote}"] = f"rot_hanche_{_mouv}_{_cote}"

# Placeholders connus des modèles mais pas encore alimentés (calculs biomécaniques :
# formules à définir). Ils restent vides, sans avertissement.
CLES_RESERVEES = [
    "extrinseque_mtj_rcsp_g", "extrinseque_mtj_rcsp_d",
    "totale_mtj_ncsp_g", "totale_mtj_ncsp_d",
    "intrinseque_tot_ext_g", "intrinseque_tot_ext_d",
]


def _txt(valeur):
    if valeur is None or isinstance(valeur, (dict, list)):
        return ""
    return str(valeur).strip()


def _champs_consultation_tous_types():
    return [c for s in SECTIONS if s.portee == "consultation" for c in s.champs]


def _aplatir_tableau(champ, tableau, valeurs):
    """Ajoute à `valeurs` les clés à plat d'un champ « tableau »."""
    slugs = SLUGS_LIGNES.get(champ.cle, {})
    prefixe = PREFIXE_TABLEAU.get(champ.cle, "")
    colonnes_valeurs = champ.colonnes[1:]            # on ignore la colonne des libellés
    tableau = tableau if isinstance(tableau, dict) else {}
    for ligne in champ.lignes:
        slug = slugs.get(ligne)
        if not slug:
            continue
        cellules = tableau.get(ligne)
        cellules = cellules if isinstance(cellules, dict) else {}
        for index, colonne in enumerate(colonnes_valeurs):
            texte = _txt(cellules.get(colonne))
            if index == 0:
                valeurs[f"{prefixe}{slug}_g"] = texte
            elif index == 1:
                valeurs[f"{prefixe}{slug}_d"] = texte
            else:
                valeurs[f"remarques_{slug}"] = texte


def construire_valeurs(patient, consultation=None, extras=None):
    """Dictionnaire {clé normalisée: texte} pour un patient et une consultation.

    `consultation` : dict d'une consultation (avec "donnees" et "date_consultation") ou None.
    `extras`       : valeurs saisies au moment de générer (ex. {"date": "…", "destinataire": "…"}).
    """
    patient = patient or {}
    consultation = consultation or {}
    donnees = consultation.get("donnees") or {}
    v = {}

    # --- fiche patient
    for champ in CHAMPS_PATIENT:
        v[champ.cle] = _txt(patient.get(champ.cle))
    civilite = _txt(patient.get("civilite"))
    nom = _txt(patient.get("nom"))
    prenom = _txt(patient.get("prenom"))
    v["nom_prenom"] = f"{nom.upper()} {prenom}".strip()
    v["patient_nom_prenom"] = f"{civilite} {prenom} {nom.upper()}".strip()
    v["accord_e"] = "e" if civilite == "Mme" else ""          # patient / patiente
    v["age"] = calculer_age(patient.get("date_naissance"))

    # --- consultation
    for champ in _champs_consultation_tous_types():
        if champ.type == "tableau":
            _aplatir_tableau(champ, donnees.get(champ.cle), v)
        else:
            v[champ.cle] = _txt(donnees.get(champ.cle))
    date_consultation = _txt(consultation.get("date_consultation"))
    v["date_consultation"] = date_consultation
    v["date"] = date_consultation                              # date de prestation par défaut
    v["categorie"] = CATEGORIES_LONG.get(_txt(consultation.get("categorie")), "")

    # --- saisies du moment (destinataire du rapport, date de prestation, prix et TVA d'une attestation…)
    v["prix"] = ""
    v["tva"] = ""
    v["medecin_kine_destinataire"] = ""
    for cle, valeur in (extras or {}).items():
        if cle == "destinataire":
            cle = "medecin_kine_destinataire"
        v[cle] = _txt(valeur)

    # --- alias et clés réservées
    for alias, source in ALIAS.items():
        v.setdefault(alias, v.get(source, ""))
    # alias dépendant de saisies/valeurs calculées plus haut
    v["date_examen"] = v["date_consultation"]
    for cle in CLES_RESERVEES:
        v.setdefault(cle, "")

    return {normaliser(cle): valeur for cle, valeur in v.items()}


def cles_connues():
    """Ensemble des clés normalisées qu'un modèle a le droit d'utiliser."""
    return set(construire_valeurs({}, {"donnees": {}}, None))
