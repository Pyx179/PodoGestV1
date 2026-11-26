"""Vérifie l'accumulation des gestionnaires globaux de molette (bind_all) des CTkScrollableFrame."""
import os
import shutil
import sys
import tempfile
import time

projet, modele = sys.argv[1], sys.argv[2]
travail = tempfile.mkdtemp()
shutil.copy2(os.path.join(modele, "podo_gest.db"), travail)
os.environ["PODOGEST_DOCUMENTS"] = os.path.join(travail, "docs")
sys.path.insert(0, projet)
os.chdir(projet)
import config  # noqa: E402
config.utiliser_dossier_donnees(travail)
import database  # noqa: E402
from ui.app import App  # noqa: E402

App._sauvegarde_au_demarrage = lambda self: None
App._compta_au_demarrage = lambda self: None
app = App()
app.update()
seq = "<MouseWheel>" if sys.platform.startswith("win") else "<Button-4>"


def nb():
    return len([l for l in app.bind_all(seq).splitlines() if l.strip()])


print("gestionnaires globaux au démarrage :", nb())
app.ouvrir_workspace("Patients")
app.update()
cons = database.lire_consultation(1)
erreurs = []
app.report_callback_exception = lambda *a: erreurs.append(a[0].__name__)
for _ in range(20):
    avant = set(app.winfo_children())
    app.ouvrir_details_consultation(cons)
    app.update()
    for w in set(app.winfo_children()) - avant:
        w.destroy()
    app.update()
print("après 20 ouvertures/fermetures du détail d'une consultation :", nb())
# Molette au-dessus de la liste des patients (widget hors zone à défilement centralisé)
x, y = app.liste.winfo_rootx() + 20, app.liste.winfo_rooty() + 40
a = time.perf_counter()
for _ in range(20):
    if sys.platform.startswith("win"):
        app.liste.event_generate("<MouseWheel>", delta=120, x=20, y=40, rootx=x, rooty=y)
    else:
        app.liste.event_generate("<Button-4>", x=20, y=40, rootx=x, rooty=y)
    app.update()
print(f"molette sur la liste : {(time.perf_counter() - a) * 1000 / 20:.2f} ms/cran ; exceptions : {len(erreurs)} {set(erreurs)}")
app.destroy()
