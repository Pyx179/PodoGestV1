"""Banc de mesure de PodoGest (interface réelle, base synthétique). Aucune donnée réelle.

Usage : python mesures.py <projet> <donnees_modele> <sortie.json>
Les données modèles sont copiées dans un dossier temporaire : chaque passe part du même état.
"""
import json
import os
import shutil
import statistics
import sys
import tempfile
import time
import tracemalloc

projet, modele, sortie = sys.argv[1], sys.argv[2], sys.argv[3]
travail = tempfile.mkdtemp(prefix="pg_bench_")
shutil.copytree(modele, os.path.join(travail, "d"))
dossier = os.path.join(travail, "d")
os.environ["PODOGEST_DOCUMENTS"] = os.path.join(dossier, "documents")
sys.path.insert(0, projet)
os.chdir(projet)

R = {}
pc = time.perf_counter

t0 = pc()
import config  # noqa: E402
config.utiliser_dossier_donnees(dossier)
import tkinter  # noqa: E402
from tkinter import messagebox  # noqa: E402
for nom in ("showinfo", "showwarning", "showerror"):
    setattr(messagebox, nom, lambda *a, **k: "ok")
for nom in ("askyesno", "askokcancel"):
    setattr(messagebox, nom, lambda *a, **k: True)
if os.environ.get("PG_EXP_SCROLLBAR"):
    from customtkinter import CTkScrollbar
    _orig_draw = CTkScrollbar._draw

    def _draw_sans_flush(self, no_color_updates=False):
        self._canvas.update_idletasks = lambda: None
        _orig_draw(self, no_color_updates)
    CTkScrollbar._draw = _draw_sans_flush
t1 = pc()
import database  # noqa: E402
import stockage  # noqa: E402
stockage.ouvrir_fichier = lambda chemin: None
stockage.imprimer_fichier = lambda chemin: None
t2 = pc()
from ui.app import App  # noqa: E402
import ui.app as ui_app  # noqa: E402
t3 = pc()
R["import_database_ms"] = (t2 - t1) * 1000
R["import_ui_app_ms"] = (t3 - t2) * 1000
R["import_total_ms"] = (t3 - t0) * 1000
if os.environ.get("PG_SANS_H1"):            # essai A/B de la phase 7 : barres de défilement d'origine
    import ui.components  # noqa: E402
    ui.components.REGROUPER_MAJ_BARRES = False

# Les tâches différées du démarrage sont mesurées à part (elles fausseraient les autres mesures).
orig_sauv, orig_compta = App._sauvegarde_au_demarrage, App._compta_au_demarrage
App._sauvegarde_au_demarrage = lambda self: None
App._compta_au_demarrage = lambda self: None

compteur = {"fiche": 0}
orig_charger = App.charger_patient_fiche


def charger_compte(self):
    compteur["fiche"] += 1
    return orig_charger(self)


App.charger_patient_fiche = charger_compte

t4 = pc()
app = App()
t5 = pc()
app.update()
t6 = pc()
R["startup_constructeur_ms"] = (t5 - t4) * 1000
R["startup_premier_affichage_ms"] = (t6 - t5) * 1000
R["startup_total_ms"] = (t6 - t0) * 1000


def nb_widgets(w=None):
    w = w or app
    n = 0
    pile = [w]
    while pile:
        x = pile.pop()
        enfants = x.winfo_children()
        n += len(enfants)
        pile.extend(enfants)
    return n


R["widgets_apres_demarrage"] = nb_widgets()


def chrono(fn, rep=5, prep=None):
    """Médiane (ms) de fn() + app.update() (temps jusqu'à ce que l'écran soit à jour)."""
    durees = []
    for _ in range(rep):
        if prep:
            prep()
            app.update()
        a = pc()
        fn()
        app.update()
        durees.append((pc() - a) * 1000)
    return round(statistics.median(durees), 1)


# --- Liste des patients
app.geometry("1100x700")
app.update()
R["ouvrir_workspace_patients_ms"] = chrono(lambda: app.ouvrir_workspace("Patients"),
                                           prep=app.afficher_accueil)

with database.closing(database.db()) as c:
    gros = c.execute("SELECT patient_id, COUNT(*) n FROM consultations GROUP BY patient_id "
                     "ORDER BY n DESC LIMIT 1").fetchone()
PID_GROS, NB_CONS_GROS = gros[0], gros[1]
R["patient_test_consultations"] = NB_CONS_GROS
autre = 2 if PID_GROS != 2 else 3


def selectionner(pid):
    app.liste.selection_set(str(pid))


def bascule_patient():
    selectionner(PID_GROS)


compteur["fiche"] = 0
R["selection_patient_ms"] = chrono(bascule_patient, prep=lambda: selectionner(autre))
compteur["fiche"] = 0
selectionner(autre); app.update()
compteur["fiche"] = 0
selectionner(PID_GROS); app.update()
R["selection_patient_constructions_fiche"] = compteur["fiche"]
R["widgets_fiche_patient"] = nb_widgets(app.zone_contenu_fiche)
R["selection_patient1_docs_generes_ms"] = chrono(lambda: selectionner(1), prep=lambda: selectionner(autre))

compteur["fiche"] = 0
selectionner(PID_GROS); app.update()
R["accueil_vers_patients_avec_patient_ms"] = chrono(lambda: app.ouvrir_workspace("Patients"),
                                                    prep=app.afficher_accueil)
app.afficher_accueil(); app.update(); compteur["fiche"] = 0
app.ouvrir_workspace("Patients"); app.update()
R["accueil_vers_patients_constructions_fiche"] = compteur["fiche"]

# Profil de la sélection d'un patient
import cProfile  # noqa: E402
import pstats  # noqa: E402
import io  # noqa: E402
selectionner(autre); app.update()
prof = cProfile.Profile()
prof.enable()
selectionner(PID_GROS); app.update()
prof.disable()
s = io.StringIO()
pstats.Stats(prof, stream=s).sort_stats("cumulative").print_stats(25)
R["_profil_selection"] = s.getvalue()

# --- Recherche : une frappe = rafraichir_liste() (binding <KeyRelease>), patient affiché
selectionner(PID_GROS); app.update()


NOM_GROS = database.lire_patient(PID_GROS)["nom"]


def frappe():
    app.saisie_recherche.insert("end", NOM_GROS[1])
    app.rafraichir_liste()


def vider_recherche():
    app.saisie_recherche.delete(0, "end")
    app.saisie_recherche.insert(0, NOM_GROS[0])
    app.rafraichir_liste()
    selectionner(PID_GROS)


compteur["fiche"] = 0
R["frappe_recherche_patients_ms"] = chrono(frappe, prep=vider_recherche)
app.saisie_recherche.delete(0, "end")
app.rafraichir_liste()
selectionner(PID_GROS); app.update()
compteur["fiche"] = 0
app.saisie_recherche.insert("end", NOM_GROS[0]); app.rafraichir_liste(); app.update()
R["frappe_recherche_constructions_fiche"] = compteur["fiche"]
app.saisie_recherche.delete(0, "end"); app.rafraichir_liste(); selectionner(PID_GROS); app.update()

# --- Mode édition / nouvelle consultation (fiche)
R["mode_edition_ms"] = chrono(app.activer_mode_edition, prep=lambda: app.charger_patient_fiche())
app.charger_patient_fiche(); app.update()


def ouvrir_cons_biomeca():
    app.ouvrir_formulaire_consultation()
    app._changer_type_consultation_fiche("Biomécanique")


def zone_formulaire_fiche():
    """Zone du formulaire de consultation de la fiche : zone dédiée depuis la phase 3, sinon la zone de lecture."""
    return getattr(app, "zone_consultation_fiche", None) or app.zone_contenu_fiche


# Première ouverture à part (depuis la phase 3, elle inclut la construction unique du formulaire).
R["formulaire_consultation_biomeca_premiere_ms"] = chrono(ouvrir_cons_biomeca, rep=1,
                                                         prep=lambda: app.charger_patient_fiche())
R["formulaire_consultation_biomeca_ms"] = chrono(ouvrir_cons_biomeca, prep=lambda: app.charger_patient_fiche())
R["widgets_formulaire_consultation_biomeca"] = nb_widgets(zone_formulaire_fiche())
R["changer_type_consultation_ms"] = chrono(
    lambda: (app._changer_type_consultation_fiche("Soins"), app._changer_type_consultation_fiche("Biomécanique")),
    rep=3)

# Scroll dans le formulaire de consultation biomécanique (fiche)


class Ev:
    delta = -120


def scroll(zone, n=30, sens=-120):
    Ev.delta = sens
    durees = []
    for _ in range(n):
        a = pc()
        app._faire_defiler_formulaire(Ev, zone)
        app.update()
        durees.append((pc() - a) * 1000)
    return durees


zone = zone_formulaire_fiche()
zone._parent_canvas.yview_moveto(0); app.update()
d = scroll(zone, 30)
R["scroll_formulaire_consultation_ms_par_cran"] = round(statistics.median(d), 2)
R["scroll_formulaire_consultation_ms_max"] = round(max(d), 2)


def redimensionner(etapes=20):
    durees = []
    for k in range(etapes):
        larg = 1100 + k * 30
        haut = 700 + k * 15
        a = pc()
        app.geometry(f"{larg}x{haut}")
        app.update()
        durees.append((pc() - a) * 1000)
    app.geometry("1100x700"); app.update()
    return durees


d = redimensionner()
R["resize_formulaire_consultation_ms_par_etape"] = round(statistics.median(d), 1)
a = pc(); app.geometry("1920x1040"); app.update(); R["maximiser_formulaire_consultation_ms"] = round((pc() - a) * 1000, 1)
a = pc(); app.geometry("1100x700"); app.update(); R["restaurer_formulaire_consultation_ms"] = round((pc() - a) * 1000, 1)

# Accordéon : section « Bilan biomécanique » du formulaire de consultation
from ui.components import sections_repliables  # noqa: E402
secs = sections_repliables(zone_formulaire_fiche())
bio = next(s for s in secs if "BIOM" in s.titre.cget("text"))
R["accordeon_biomeca_replier_ms"] = chrono(lambda: bio.definir(False), prep=lambda: bio.definir(True))
R["accordeon_biomeca_deplier_ms"] = chrono(lambda: bio.definir(True), prep=lambda: bio.definir(False))
app._base_consultation = app._valeurs(app.saisies_consultation)
app.bloc_paiement_fiche.reinitialiser(app.cat_consultation_fiche)

# Retour à la fiche (lecture) : scroll et resize sur la fiche d'un gros patient
app.charger_patient_fiche(); app.update()
zone = app.zone_contenu_fiche
zone._parent_canvas.yview_moveto(0); app.update()
d = scroll(zone, 30)
R["scroll_fiche_ms_par_cran"] = round(statistics.median(d), 2)
d = redimensionner()
R["resize_fiche_ms_par_etape"] = round(statistics.median(d), 1)
R["tout_replier_fiche_ms"] = chrono(lambda: app.zone_contenu_fiche.winfo_children()[0].regler(False),
                                    prep=lambda: app.zone_contenu_fiche.winfo_children()[0].regler(True))

# --- Enregistrement d'une fiche modifiée
def sauver_fiche():
    app.activer_mode_edition()
    app.saisies_edition["telephone"].set("0470 " + str(time.time_ns())[-6:])
    app.update()
    a = pc()
    app.enregistrer_modification_fiche()
    app.update()
    return (pc() - a) * 1000


R["enregistrer_fiche_ms"] = round(statistics.median([sauver_fiche() for _ in range(3)]), 1)
compteur["fiche"] = 0
sauver_fiche()
R["enregistrer_fiche_constructions_fiche"] = compteur["fiche"]

# Profil d'une étape de redimensionnement (formulaire de création, catégorie biomécanique)
app.ouvrir_creation_patient(); app.choix_cat_creation.set("Biomécanique"); app._changer_cat_creation("Biomécanique")
app.update()
prof = cProfile.Profile()
prof.enable()
app.geometry("1400x850"); app.update()
prof.disable()
app.geometry("1100x700"); app.update()
s2 = io.StringIO()
pstats.Stats(prof, stream=s2).sort_stats("cumulative").print_stats(18)
R["_profil_resize"] = s2.getvalue()
app.ouvrir_workspace("Patients"); app.update()
app.charger_patient_fiche(); app.update()

# --- Écran de création (construit au démarrage)
R["ouvrir_creation_ms"] = chrono(app.ouvrir_creation_patient, prep=lambda: app.ouvrir_workspace("Patients"))
R["widgets_ecran_creation"] = nb_widgets(app.cadre_creation)
R["creation_changer_categorie_ms"] = chrono(
    lambda: (app.choix_cat_creation.set("Biomécanique"), app._changer_cat_creation("Biomécanique")),
    prep=lambda: (app.choix_cat_creation.set("Soins"), app._changer_cat_creation("Soins")))
zone_c = app.zone_form_creation
zone_c._parent_canvas.yview_moveto(0); app.update()
d = scroll(zone_c, 40)
R["scroll_creation_ms_par_cran"] = round(statistics.median(d), 2)
R["scroll_creation_ms_max"] = round(max(d), 2)
d = redimensionner()
R["resize_creation_ms_par_etape"] = round(statistics.median(d), 1)
a = pc(); app.geometry("1920x1040"); app.update(); R["maximiser_creation_ms"] = round((pc() - a) * 1000, 1)
a = pc(); app.geometry("1100x700"); app.update(); R["restaurer_creation_ms"] = round((pc() - a) * 1000, 1)
secs = [s["cadre"] for s in app.sections_creation_ui]
R["creation_tout_replier_ms"] = chrono(lambda: app.barre_sections_creation.regler(False),
                                       prep=lambda: app.barre_sections_creation.regler(True))
R["creation_tout_deplier_ms"] = chrono(lambda: app.barre_sections_creation.regler(True),
                                       prep=lambda: app.barre_sections_creation.regler(False))

# --- Nouvelle consultation (écran indépendant)
R["ouvrir_nouvelle_consultation_premiere_ms"] = chrono(app.ouvrir_nouvelle_consultation, rep=1,
                                                      prep=lambda: app.ouvrir_workspace("Patients"))
R["ouvrir_nouvelle_consultation_ms"] = chrono(app.ouvrir_nouvelle_consultation,
                                              prep=lambda: app.ouvrir_workspace("Patients"))

# --- Onglets
app.ouvrir_workspace("Patients"); app.update()
R["onglet_consultations_ms"] = chrono(lambda: (app.onglets.set("Consultations"), app._changement_onglet()),
                                      prep=lambda: app.onglets.set("Patients"))
R["frappe_recherche_consultations_ms"] = chrono(
    lambda: (app.recherche_consultations.insert("end", "u"), app.rafraichir_consultations()),
    prep=lambda: (app.recherche_consultations.delete(0, "end"), app.recherche_consultations.insert(0, "D"),
                  app.rafraichir_consultations()))
app.recherche_consultations.delete(0, "end")
R["onglet_comptabilite_ms"] = chrono(lambda: (app.onglets.set("Comptabilité"), app._changement_onglet()),
                                     prep=lambda: app.onglets.set("Patients"))
R["onglet_historique_ms"] = chrono(lambda: (app.onglets.set("Historique"), app._changement_onglet()),
                                   prep=lambda: app.onglets.set("Patients"))
R["onglet_parametres_ms"] = chrono(lambda: (app.onglets.set("Paramètres"), app._changement_onglet()),
                                   prep=lambda: app.onglets.set("Patients"))
app.onglets.set("Patients"); app.update()

# --- Détail d'une consultation biomécanique (fenêtre)
with database.closing(database.db()) as c:
    cid = c.execute("SELECT id FROM consultations WHERE categorie='biomeca' LIMIT 1").fetchone()[0]
cons = database.lire_consultation(cid)
fen = {}


def ouvrir_detail():
    before = set(app.winfo_children())
    app.ouvrir_details_consultation(cons)
    fen["w"] = [w for w in app.winfo_children() if w not in before]


R["details_consultation_biomeca_ms"] = chrono(ouvrir_detail, rep=3,
                                               prep=lambda: [w.destroy() for w in fen.get("w", [])])
for w in fen.get("w", []):
    w.destroy()
app.update()

# --- Thème
R["widgets_total_avant_theme"] = nb_widgets()
R["bascule_theme_sombre_ms"] = chrono(lambda: app.appliquer_mode_sombre(True), rep=3,
                                      prep=lambda: app.appliquer_mode_sombre(False))
app.appliquer_mode_sombre(False); app.update()

# --- Fuites : 30 changements de patient
selectionner(autre); app.update()
tracemalloc.start()
w0 = nb_widgets()
snap0 = tracemalloc.take_snapshot()
for k in range(15):
    selectionner(PID_GROS); app.update()
    selectionner(autre); app.update()
snap1 = tracemalloc.take_snapshot()
R["fuite_widgets_apres_30_changements"] = nb_widgets() - w0
R["fuite_memoire_python_ko_30_changements"] = round(
    sum(st.size_diff for st in snap1.compare_to(snap0, "filename")) / 1024, 1)
for k in range(15):
    selectionner(PID_GROS); app.update()
    selectionner(autre); app.update()
snap2 = tracemalloc.take_snapshot()
R["fuite_memoire_python_ko_30_changements_suivants"] = round(
    sum(st.size_diff for st in snap2.compare_to(snap1, "filename")) / 1024, 1)
R["_top_alloc"] = "\n".join(str(st) for st in snap2.compare_to(snap1, "lineno")[:8])
R["after_en_attente"] = len(app.tk.call("after", "info"))
tracemalloc.stop()

# --- Tâches différées du démarrage (exécutées sur le fil de l'interface)
import reglages  # noqa: E402
import sauvegarde  # noqa: E402
import compta_auto  # noqa: E402
reglages.ecrire(derniere_sauvegarde_ok="2000-01-01 00:00:00", sauvegarde_auto=True)
a = pc(); orig_sauv(app); app.update(); R["gel_sauvegarde_demarrage_ms"] = round((pc() - a) * 1000)
a = pc(); compta_auto.generer_mois(2026, 10, ecraser=True); R["generation_compta_mois_ms"] = round((pc() - a) * 1000)
reglages.ecrire(compta_mois_traites=[])
a = pc(); orig_compta(app); app.update(); R["gel_compta_demarrage_ms"] = round((pc() - a) * 1000)

app.destroy()
shutil.rmtree(travail, ignore_errors=True)
top_alloc = R.pop("_top_alloc")
profil = R.pop("_profil_selection") + "\n\n=== RESIZE ===\n" + R.pop("_profil_resize")
with open(sortie, "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
with open(sortie.replace(".json", "_profil.txt"), "w", encoding="utf-8") as f:
    f.write(profil + "\n\n=== ALLOCATIONS (2e lot) ===\n" + top_alloc)
for k, v in R.items():
    print(f"{k:50s} {v}")
