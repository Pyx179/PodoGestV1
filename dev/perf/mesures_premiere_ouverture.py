"""Première ouverture des écrans construits à la demande (phase 5), mesurée séparément de mesures.py.

Usage : python mesures_premiere_ouverture.py <projet> <donnees_modele> <sortie.json> [--preconstruction]

Sans option : AUCUNE préconstruction (les tâches de démarrage sont neutralisées, comme dans mesures.py) :
chaque écran est ouvert une 1re fois (construction comprise), puis 5 fois de plus (médiane).
Avec --preconstruction : chaque morceau de la préconstruction est exécuté et chronométré (gel maximal
de l'interface pendant les temps morts), puis les ouvertures sont mesurées (écrans déjà construits).
Sur le code d'avant la phase 5, les écrans sont construits au démarrage : la « 1re ouverture » n'inclut
alors que la construction des champs de « Nouvelle consultation » (phase 3).
Base synthétique copiée dans un dossier temporaire : jamais de données réelles.
"""
import json
import os
import shutil
import statistics
import sys
import tempfile
import time

projet, modele, sortie = sys.argv[1], sys.argv[2], sys.argv[3]
avec_preconstruction = "--preconstruction" in sys.argv[4:]
travail = tempfile.mkdtemp(prefix="pg_bench_")
shutil.copytree(modele, os.path.join(travail, "d"))
dossier = os.path.join(travail, "d")
os.environ["PODOGEST_DOCUMENTS"] = os.path.join(dossier, "documents")
sys.path.insert(0, projet)
os.chdir(projet)

pc = time.perf_counter
R = {}

import config  # noqa: E402
config.utiliser_dossier_donnees(dossier)
from tkinter import messagebox  # noqa: E402
for nom in ("showinfo", "showwarning", "showerror"):
    setattr(messagebox, nom, lambda *a, **k: "ok")
for nom in ("askyesno", "askokcancel"):
    setattr(messagebox, nom, lambda *a, **k: True)
from ui.app import App  # noqa: E402

App._sauvegarde_au_demarrage = lambda self: None
App._compta_au_demarrage = lambda self: None

a = pc()
app = App()
app.update()
R["startup_ms"] = round((pc() - a) * 1000, 1)
app.geometry("1100x700")
app.update()


def nb_widgets(w):
    n, pile = 0, [w]
    while pile:
        enfants = pile.pop().winfo_children()
        n += len(enfants)
        pile.extend(enfants)
    return n


R["widgets_apres_demarrage"] = nb_widgets(app)

if avec_preconstruction:
    etapes = getattr(app, "_etapes_preconstruction", None)
    if etapes is None:
        R["preconstruction"] = "absente (code d'avant la phase 5)"
    else:
        durees = {}
        for etape in etapes():
            a = pc()
            etape()
            app.update()
            durees[etape.__name__] = round((pc() - a) * 1000, 1)
        R["preconstruction_ms_par_morceau"] = durees
        R["preconstruction_ms_max"] = max(durees.values())
        R["preconstruction_ms_total"] = round(sum(durees.values()), 1)
        R["widgets_apres_preconstruction"] = nb_widgets(app)


def chrono(fn, prep, rep):
    durees = []
    for _ in range(rep):
        prep()
        app.update()
        a = pc()
        fn()
        app.update()
        durees.append((pc() - a) * 1000)
    return round(statistics.median(durees), 1)


def vers_patients():
    app.ouvrir_workspace("Patients")


def onglet(nom):
    return lambda: (app.onglets.set(nom), app._changement_onglet())


def onglet_patients():
    app.onglets.set("Patients")


ecrans = [
    ("ouvrir_creation", app.ouvrir_creation_patient, vers_patients),
    ("ouvrir_nouvelle_consultation", app.ouvrir_nouvelle_consultation, vers_patients),
    ("onglet_comptabilite", onglet("Comptabilité"), onglet_patients),
    ("onglet_parametres", onglet("Paramètres"), onglet_patients),
]
vers_patients()
app.update()
for nom, fn, prep in ecrans:
    R[f"{nom}_premiere_ms"] = chrono(fn, prep, 1)
    R[f"{nom}_suivantes_ms"] = chrono(fn, prep, 5)
    vers_patients()
    app.update()

app.destroy()
shutil.rmtree(travail, ignore_errors=True)
with open(sortie, "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
for k, v in R.items():
    print(f"{k:45s} {v}")
