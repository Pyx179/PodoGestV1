"""Génère dev/perf/resultats/SYNTHESE.md à partir des .json bruts du banc (médianes des passes). Aucune valeur saisie.

Usage (racine du projet) : python dev/perf/synthese.py
Lit dev/perf/resultats/archive/*.json (+ *_profil.txt pour la version de Python) et resultats/reference_linux_avant.json.
Pour une nouvelle série : l'ajouter à SERIES ci-dessous, puis relancer."""
import glob
import json
import os
import re
import statistics
import sys

ICI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resultats")
RES = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ICI, "archive")     # .json et _profil.txt bruts
SORTIE = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ICI, "SYNTHESE.md")

SERIES = [  # (préfixe, en-tête court, description)
    ("avant", "Avant", "avant toute optimisation"),
    ("apres_phase1", "P1", "après phase 1"),
    ("avant_phase3", "av. P3", "avant phase 3 (= après phase 2, non mesurée seule)"),
    ("apres_phase3", "P3", "après phase 3"),
    ("apres_phase4", "P4", "après phase 4"),
    ("avant_phase5", "av. P5", "avant phase 5"),
    ("apres_phase5", "P5", "après phase 5"),
    ("avant_phase6", "av. P6", "avant phase 6"),
    ("apres_phase6", "P6", "après phase 6"),
    ("avant_phase7", "av. P7", "avant phase 7"),
    ("apres_phase7", "P7", "après phase 7 (H1 actif)"),
    ("ab_sans_h1", "A/B sans H1", "même code que P7, H1 désactivé"),
]
INDICATEURS = [
    "startup_total_ms", "widgets_apres_demarrage", "selection_patient_ms", "selection_patient1_docs_generes_ms",
    "accueil_vers_patients_avec_patient_ms", "frappe_recherche_patients_ms", "enregistrer_fiche_ms",
    "formulaire_consultation_biomeca_ms", "changer_type_consultation_ms", "ouvrir_nouvelle_consultation_ms",
    "details_consultation_biomeca_ms", "resize_formulaire_consultation_ms_par_etape", "resize_fiche_ms_par_etape",
    "scroll_formulaire_consultation_ms_par_cran", "bascule_theme_sombre_ms", "gel_sauvegarde_demarrage_ms",
]
SERIES_P5 = [
    ("avant_phase5_premiere", "av. P5 (1re ouverture)"),
    ("apres_phase5_premiere", "P5 (1re ouverture)"),
    ("apres_phase5_preconstruction", "P5 + préconstruction"),
]
INDICATEURS_P5 = [
    "startup_ms", "widgets_apres_demarrage", "ouvrir_creation_premiere_ms", "ouvrir_creation_suivantes_ms",
    "ouvrir_nouvelle_consultation_premiere_ms", "ouvrir_nouvelle_consultation_suivantes_ms",
    "onglet_comptabilite_premiere_ms", "onglet_parametres_premiere_ms",
    "preconstruction_ms_max", "preconstruction_ms_total", "widgets_apres_preconstruction",
]


def passes(prefixe):
    fichiers = sorted(f for f in glob.glob(os.path.join(RES, f"{prefixe}_*.json"))
                      if re.fullmatch(re.escape(prefixe) + r"_\d+\.json", os.path.basename(f)))
    return [lire_json(f) for f in fichiers], fichiers


def lire_json(chemin):
    with open(chemin, encoding="utf-8") as f:
        return json.load(f)


def interpreteur(prefixe):
    versions = set()
    for f in glob.glob(os.path.join(RES, f"{prefixe}_*_profil.txt")):
        if re.fullmatch(re.escape(prefixe) + r"_\d+_profil\.txt", os.path.basename(f)):
            with open(f, encoding="utf-8", errors="replace") as fp:
                versions |= set(re.findall(r"Python(3\d+)", fp.read()))
    return ", ".join(f"{v[0]}.{v[1:]}" for v in sorted(versions)) or "non déterminé"


def fmt(v):
    if v is None:
        return "—"
    if isinstance(v, float) and not v.is_integer():
        return f"{v:,.1f}".replace(",", " ")
    return f"{int(v):,}".replace(",", " ")


def mediane(donnees, cle):
    vals = [d[cle] for d in donnees if isinstance(d.get(cle), (int, float))]
    return statistics.median(vals) if vals else None


lignes = ["# Banc de performance — synthèse des résultats", "",
          "Généré automatiquement depuis les fichiers `.json` de `archive/` (aucune valeur saisie à la main).",
          "Chaque case = **médiane des passes** (normalement 3) ; « — » = indicateur absent de la série.",
          "Base synthétique : 800 patients, ~7 300 consultations, 150 Mo de pièces jointes (voir `dev/perf/README.md`).",
          "Temps en millisecondes. Comparer Windows avec Windows uniquement.", "",
          "## Séries", "", "| Colonne | Série | Fichiers | Passes | Python |", "|---|---|---|---:|---|"]
donnees = {}
for pre, court, desc in SERIES:
    d, fichiers = passes(pre)
    donnees[pre] = d
    lignes.append(f"| {court} | {desc} | `{pre}_N.json` | {len(d)} | {interpreteur(pre)} (Windows) |")
ref_chemin = os.path.join(os.path.dirname(SORTIE), "reference_linux_avant.json")
ref = lire_json(ref_chemin) if os.path.exists(ref_chemin) else {}
lignes.append("| Réf. Linux | audit initial, Linux/X11 — **non comparable à Windows** | `reference_linux_avant.json` "
              "(à côté de ce fichier) | 1 (médiane déjà calculée) | 3.12 (d'après l'audit) |")
lignes += ["", "## Indicateurs principaux", "",
           "| Indicateur | " + " | ".join(c for _, c, _ in SERIES) + " | Réf. Linux |",
           "|---|" + "---:|" * (len(SERIES) + 1)]
for cle in INDICATEURS:
    cases = [fmt(mediane(donnees[p], cle)) for p, _, _ in SERIES]
    lignes.append(f"| `{cle}` | " + " | ".join(cases) + f" | {fmt(ref.get(cle))} |")

lignes += ["", "## Phase 5 : première ouverture des écrans et préconstruction", "",
           "Mesures d'un script dédié (`mesures_premiere_ouverture.py`), indicateurs différents du banc principal.", "",
           "| Indicateur | " + " | ".join(c for _, c in SERIES_P5) + " |", "|---|" + "---:|" * len(SERIES_P5)]
d5 = {}
for pre, _ in SERIES_P5:
    d5[pre], _f = passes(pre)
for cle in INDICATEURS_P5:
    lignes.append(f"| `{cle}` | " + " | ".join(fmt(mediane(d5[p], cle)) for p, _ in SERIES_P5) + " |")
lignes.append("")
lignes.append("Passes : " + ", ".join(f"{c} = {len(d5[p])}" for p, c in SERIES_P5)
              + " ; Python : " + ", ".join(f"{c} = {interpreteur(p)}" for p, c in SERIES_P5) + ".")
lignes += ["", "## Ajouter une série",
           "", "Écrire les nouvelles mesures dans `dev/perf/resultats/archive/` (voir `dev/perf/README.md`), puis",
           "ajouter la série à `SERIES` dans `dev/perf/synthese.py` et relancer `python dev\\perf\\synthese.py`.", ""]
with open(SORTIE, "w", encoding="utf-8") as f:
    f.write("\n".join(lignes))
print("\n".join(lignes))
