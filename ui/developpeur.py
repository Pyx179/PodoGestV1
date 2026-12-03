"""
Outils développeur : demande du mot de passe et fenêtre « Outils développeur » (ouvertes depuis le bouton
discret en bas de Paramètres). Partie métier : `developpeur.py`.

  - Pas de hash configuré : message expliquant comment en définir un ; rien ne s'ouvre.
  - 3 échecs : plus aucun essai pendant 30 s (compte à rebours dans la fenêtre du mot de passe).
  - Déverrouillage valable jusqu'à la fermeture de l'application (`app._verrou_dev`) : rouvrir la fenêtre
    ne redemande pas le mot de passe. Fermer la fenêtre ne laisse rien de visible dans Paramètres.
  - Opérations disque longues (dossier de diagnostic, integrity_check) : `App._executer_tache`
    (ui/taches.py), le thread de travail ne touche à aucun widget.
"""

import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

import developpeur
from config import (ACCENT, ACCENT_HOVER, BG, BORDER, CARD, ERROR, ERROR_HOVER, MUTED, NEUTRAL, NEUTRAL_HOVER,
                    SUCCESS, TEXT)

from . import taches
from .components import ZoneTexte

NB_LIGNES_JOURNAL = 200
TEXTE_CASE_BASE = "Inclure la base de données (contient toutes les données patients)"
AVERTISSEMENT_BASE = ("⚠ Le dossier contiendra TOUTE la base : noms, fiches, consultations et paiements de tous "
                      "les patients. Ne l'envoyez que par un moyen sûr, et supprimez-le après usage.")


def verrou(app):
    """Verrou de la session (créé à la première demande, perdu à la fermeture de l'application)."""
    if getattr(app, "_verrou_dev", None) is None:
        app._verrou_dev = developpeur.Verrou()
    return app._verrou_dev


def ouvrir_outils_developpeur(app):
    """Bouton « Outils développeur » de Paramètres. Retourne la fenêtre ouverte (outils ou mot de passe),
    ou None si aucun mot de passe n'est configuré."""
    if not developpeur.hash_configure():
        messagebox.showinfo("Outils développeur", developpeur.MESSAGE_SANS_HASH)
        return None
    if verrou(app).deverrouille:
        return afficher_fenetre_outils(app)
    return DialogueMotDePasse(app, verrou(app), lambda: afficher_fenetre_outils(app))


def afficher_fenetre_outils(app):
    """Ouvre (ou ramène devant) l'unique fenêtre « Outils développeur ». Uniquement si déverrouillé."""
    if not verrou(app).deverrouille:
        raise PermissionError("Outils développeur verrouillés.")
    fenetre = getattr(app, "_fenetre_dev", None)
    try:
        if fenetre is not None and fenetre.winfo_exists():
            fenetre.deiconify()
            fenetre.lift()
            fenetre.focus_force()
            return fenetre
    except tk.TclError:
        pass
    app._fenetre_dev = FenetreDeveloppeur(app)
    return app._fenetre_dev


def ouvrir_emplacement(chemin):
    """Fichier : l'Explorateur s'ouvre sur son dossier, fichier sélectionné. Dossier : il s'ouvre.
    Rien n'est créé. Retourne False si l'emplacement n'existe pas."""
    if not chemin or not os.path.exists(chemin):
        return False
    try:
        if sys.platform.startswith("win"):
            if os.path.isfile(chemin):
                subprocess.Popen(["explorer", f"/select,{os.path.normpath(chemin)}"])
            else:
                os.startfile(chemin)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", chemin if os.path.isdir(chemin) else os.path.dirname(chemin)])
    except Exception:
        return False
    return True


def _centrer(fenetre, app, largeur, hauteur):
    try:
        x = app.winfo_rootx() + max(0, (app.winfo_width() - largeur) // 2)
        y = app.winfo_rooty() + max(0, (app.winfo_height() - hauteur) // 4)
        fenetre.geometry(f"{largeur}x{hauteur}+{x}+{y}")
    except tk.TclError:
        fenetre.geometry(f"{largeur}x{hauteur}")


# =============================================================================
#  MOT DE PASSE
# =============================================================================

class DialogueMotDePasse(ctk.CTkToplevel):
    """Fenêtre modale de saisie du mot de passe (caractères masqués)."""

    def __init__(self, app, verrou_session, si_ok):
        super().__init__(app)
        self.app = app
        self.verrou = verrou_session
        self.si_ok = si_ok
        self._rebours = None
        self.title("Outils développeur")
        self.resizable(False, False)
        self.configure(fg_color=BG)
        self.transient(app)
        _centrer(self, app, 380, 190)
        polices = app.polices
        ctk.CTkLabel(self, text="Mot de passe développeur", font=polices["gras"], text_color=TEXT
                     ).pack(pady=(18, 8))
        self.saisie = ctk.CTkEntry(self, show="•", width=260, height=34, corner_radius=8, border_color=BORDER,
                                   fg_color=CARD, text_color=TEXT, font=polices["texte"])
        self.saisie.pack()
        self.message = ctk.CTkLabel(self, text="", font=polices["label"], text_color=ERROR, wraplength=340)
        self.message.pack(pady=(6, 4))
        boutons = ctk.CTkFrame(self, fg_color=BG)
        boutons.pack(pady=(2, 12))
        self.bouton_valider = ctk.CTkButton(boutons, text="Valider", command=self.valider, fg_color=ACCENT,
                                            hover_color=ACCENT_HOVER, font=polices["gras"], width=110)
        self.bouton_valider.pack(side="left", padx=6)
        ctk.CTkButton(boutons, text="Annuler", command=self.fermer, fg_color=NEUTRAL, hover_color=NEUTRAL_HOVER,
                      text_color=TEXT, font=polices["gras"], width=110).pack(side="left", padx=6)
        self.saisie.bind("<Return>", lambda e: self.valider())
        self.bind("<Escape>", lambda e: self.fermer())
        self.protocol("WM_DELETE_WINDOW", self.fermer)
        if self.verrou.attente_restante() > 0:
            self._bloquer()
        self.after(50, self.saisie.focus_set)
        taches._bloquer(self)

    def valider(self):
        mot_de_passe = self.saisie.get()
        self.saisie.delete(0, "end")                     # rien ne reste dans le widget
        resultat = self.verrou.essayer(mot_de_passe)
        del mot_de_passe
        if resultat == "ok":
            self.fermer()
            self.si_ok()
        elif resultat == "bloque":
            self._bloquer()
        elif resultat == "non_configure":
            self.fermer()
            messagebox.showinfo("Outils développeur", developpeur.MESSAGE_SANS_HASH)
        else:
            reste = self.verrou.essais_max - self.verrou.echecs
            self.message.configure(text=f"Mot de passe incorrect ({reste} essai(s) avant une attente de "
                                        f"{self.verrou.attente_s} s).")
        return resultat

    def _bloquer(self):
        self.saisie.configure(state="disabled")
        self.bouton_valider.configure(state="disabled")
        self._compter()

    def _compter(self):
        reste = self.verrou.attente_restante()
        try:
            if reste > 0:
                self.message.configure(text=f"Trop d'essais : nouvel essai possible dans {int(reste) + 1} s.")
                self._rebours = self.after(250, self._compter)
                return
            self._rebours = None
            self.saisie.configure(state="normal")
            self.bouton_valider.configure(state="normal")
            self.message.configure(text="")
            self.saisie.focus_set()
        except tk.TclError:
            pass

    def fermer(self):
        if self._rebours is not None:
            try:
                self.after_cancel(self._rebours)
            except tk.TclError:
                pass
            self._rebours = None
        try:
            self.grab_release()
            self.destroy()
        except tk.TclError:
            pass


# =============================================================================
#  FENÊTRE DES OUTILS
# =============================================================================

class FenetreDeveloppeur(ctk.CTkToplevel):

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.polices = app.polices
        self.police_mono = ctk.CTkFont(family="Consolas", size=11)
        self.title("PodoGest — Outils développeur")
        self.configure(fg_color=BG)
        self.transient(app)
        _centrer(self, app, 860, 640)
        self.minsize(640, 420)
        self.cadre = ctk.CTkScrollableFrame(self, fg_color=CARD, border_width=1, border_color=BORDER,
                                            corner_radius=12)
        self.cadre.pack(fill="both", expand=True, padx=12, pady=12)
        self.cadre.grid_columnconfigure(0, weight=1)
        self._ligne = 0
        self.var_inclure_base = ctk.BooleanVar(value=False)

        self._place(ctk.CTkLabel(self.cadre, text="Outils développeur", font=self.polices["titre"],
                                 text_color=TEXT, anchor="w"), avant=12, sticky="w")
        self._texte("Protection légère : le mot de passe évite un accès accidentel, pas un attaquant. "
                    "Déverrouillé jusqu'à la fermeture de PodoGest.")
        self._construire_emplacements()
        self._construire_versions()
        self._construire_base()
        self._construire_journal()
        self._construire_diagnostic()
        self._construire_effacement()
        self.protocol("WM_DELETE_WINDOW", self.fermer)
        self.bind("<Escape>", lambda e: self.fermer())

    # ------------------------------------------------------------------ briques
    def _place(self, widget, avant=0, apres=4, sticky="ew"):
        widget.grid(row=self._ligne, column=0, sticky=sticky, padx=16, pady=(avant, apres))
        self._ligne += 1
        return widget

    def _titre(self, texte):
        self._place(ctk.CTkLabel(self.cadre, text=texte.upper(), font=self.polices["section"], text_color=ACCENT,
                                 anchor="w"), avant=18, apres=2, sticky="w")
        self._place(ctk.CTkFrame(self.cadre, height=1, fg_color=BORDER), apres=6)

    def _texte(self, texte, couleur=MUTED, police="label"):
        return self._place(ctk.CTkLabel(self.cadre, text=texte, font=self.polices[police], text_color=couleur,
                                        anchor="w", justify="left", wraplength=780), sticky="w")

    def _bouton(self, parent, texte, commande, couleur=NEUTRAL, survol=NEUTRAL_HOVER, texte_couleur=TEXT, **kw):
        return ctk.CTkButton(parent, text=texte, command=commande, fg_color=couleur, hover_color=survol,
                             text_color=texte_couleur, font=self.polices["gras"], corner_radius=8,
                             **{"height": 32, **kw})

    def _rangee(self, boutons):
        cadre = ctk.CTkFrame(self.cadre, fg_color=CARD)
        for texte, commande, kw in boutons:
            self._bouton(cadre, texte, commande, **kw).pack(side="left", padx=(0, 8))
        self._place(cadre, sticky="w")
        return cadre

    def _zone_texte(self, hauteur):
        zone = ZoneTexte(self.cadre, height=hauteur, font=self.police_mono, fg_color=BG, text_color=TEXT,
                              border_width=1, border_color=BORDER, wrap="none")
        self._place(zone)
        return zone

    @staticmethod
    def _ecrire(zone, texte, fin=False):
        zone.configure(state="normal")
        zone.delete("1.0", "end")
        zone.insert("1.0", texte)
        if fin:
            zone.see("end")
        zone.configure(state="disabled")

    # ------------------------------------------------------------------ emplacements
    def _construire_emplacements(self):
        self._titre("Emplacements")
        self._texte(developpeur.mode_emplacement(), TEXT, "texte")
        grille = ctk.CTkFrame(self.cadre, fg_color=CARD)
        grille.grid_columnconfigure(1, weight=1)
        self.chemins = {}
        for ligne, (libelle, chemin) in enumerate(developpeur.emplacements(self.app.dossier_sortie)):
            ctk.CTkLabel(grille, text=libelle, font=self.polices["label"], text_color=MUTED, anchor="w"
                         ).grid(row=ligne, column=0, sticky="w", padx=(0, 10), pady=2)
            variable = ctk.StringVar(value=chemin)
            ctk.CTkEntry(grille, textvariable=variable, state="readonly", height=28, corner_radius=6,
                         border_color=BORDER, fg_color=BG, text_color=TEXT, font=self.polices["label"]
                         ).grid(row=ligne, column=1, sticky="ew", padx=(0, 8), pady=2)
            self._bouton(grille, "Ouvrir", lambda c=chemin: self._ouvrir(c), width=80, height=28
                         ).grid(row=ligne, column=2, pady=2)
            self.chemins[libelle] = chemin
        self._place(grille)

    def _ouvrir(self, chemin):
        if not ouvrir_emplacement(chemin):
            messagebox.showinfo("Outils développeur", f"Cet emplacement n'existe pas (encore) :\n{chemin}",
                                parent=self)

    # ------------------------------------------------------------------ versions
    def version_tk(self):
        try:
            return str(self.app.tk.call("info", "patchlevel"))
        except tk.TclError:
            return ""

    def _construire_versions(self):
        self._titre("Versions")
        grille = ctk.CTkFrame(self.cadre, fg_color=CARD)
        self.versions = developpeur.versions(self.version_tk())
        for ligne, (libelle, valeur) in enumerate(self.versions):
            ctk.CTkLabel(grille, text=libelle, font=self.polices["label"], text_color=MUTED, anchor="w"
                         ).grid(row=ligne, column=0, sticky="w", padx=(0, 16))
            ctk.CTkLabel(grille, text=valeur, font=self.polices["texte"], text_color=TEXT, anchor="w"
                         ).grid(row=ligne, column=1, sticky="w")
        self._place(grille, sticky="w")

    # ------------------------------------------------------------------ base
    def _construire_base(self):
        self._titre("Base de données")
        self.texte_base = self._zone_texte(170)
        self.texte_integrite = self._texte("Intégrité : non vérifiée dans cette session.", MUTED, "texte")
        self._rangee([("Actualiser", self.rafraichir_base, {}),
                      ("Vérifier l'intégrité (PRAGMA integrity_check)", self.verifier_integrite, {})])
        self.rafraichir_base()

    def rafraichir_base(self):
        try:
            infos = developpeur.infos_base()
        except Exception as exc:
            self._ecrire(self.texte_base, f"Base illisible : {type(exc).__name__}")
            return
        if infos["absente"]:
            self._ecrire(self.texte_base, "Base absente.")
            return
        lignes = [f"Taille : {developpeur._taille_lisible(infos['taille'])}    user_version : "
                  f"{infos['user_version']}    tables : {len(infos['tables'])}", ""]
        for nom, nb, colonnes in infos["tables"]:
            lignes.append(f"{nom:<22} {nb:>8} ligne(s)    {', '.join(colonnes)}")
        self._ecrire(self.texte_base, "\n".join(lignes))

    def verifier_integrite(self):
        def fini(ok, valeur):
            try:
                if ok:
                    couleur = SUCCESS if valeur == "ok" else ERROR
                    self.texte_integrite.configure(text=f"Intégrité : {valeur}", text_color=couleur)
                else:
                    self.texte_integrite.configure(text=f"Intégrité : échec ({type(valeur).__name__})",
                                                   text_color=ERROR)
            except tk.TclError:                       # fenêtre fermée entre-temps
                pass
        return self.app._executer_tache("Vérification de la base…", developpeur.verifier_integrite, fini)

    # ------------------------------------------------------------------ journal
    def _construire_journal(self):
        self._titre(f"Journal ({NB_LIGNES_JOURNAL} dernières lignes, lecture seule)")
        self.texte_journal = self._zone_texte(220)
        self._rangee([("Actualiser", self.rafraichir_journal, {}),
                      ("Ouvrir le journal", lambda: self._ouvrir(developpeur.chemin_journal()), {})])
        self.rafraichir_journal()

    def rafraichir_journal(self):
        self._ecrire(self.texte_journal, developpeur.fin_journal(NB_LIGNES_JOURNAL), fin=True)

    # ------------------------------------------------------------------ diagnostic
    def _construire_diagnostic(self):
        self._titre("Dossier de diagnostic")
        self._texte("Un .zip horodaté : journal, reglages.json, diagnostic.txt (architecture, emplacements, "
                    "versions, comptages, intégrité) et liste_fichiers.txt (noms et tailles, sans contenu ; noms "
                    "des documents et pièces jointes anonymisés). Aucune donnée patient sans la base.")
        self.case_base = ctk.CTkCheckBox(self.cadre, text=TEXTE_CASE_BASE, variable=self.var_inclure_base,
                                         command=self._case_base_changee, font=self.polices["texte"],
                                         text_color=TEXT, fg_color=ERROR, hover_color=ERROR_HOVER,
                                         border_color=BORDER)
        self._place(self.case_base, avant=4, sticky="w")
        self.texte_avertissement_base = self._texte("", ERROR, "gras")
        self._rangee([("Créer un dossier de diagnostic…", self.creer_diagnostic,
                       dict(couleur=ACCENT, survol=ACCENT_HOVER, texte_couleur="white"))])

    def _case_base_changee(self):
        self.texte_avertissement_base.configure(
            text=AVERTISSEMENT_BASE if self.var_inclure_base.get() else "")

    def creer_diagnostic(self, chemin=None):
        """Demande où enregistrer (sauf `chemin` fourni), confirme si la base est incluse, puis crée le zip en
        arrière-plan. Retourne True si l'opération est lancée."""
        inclure = bool(self.var_inclure_base.get())
        if chemin is None:
            chemin = filedialog.asksaveasfilename(
                parent=self, title="Enregistrer le dossier de diagnostic", defaultextension=".zip",
                initialfile=developpeur.nom_zip_diagnostic(),
                filetypes=[("Archive zip", "*.zip"), ("Tous les fichiers", "*.*")])
            if not chemin:
                return False
            if inclure and not messagebox.askyesno(
                    "Inclure la base de données ?",
                    AVERTISSEMENT_BASE + "\n\nCréer le dossier de diagnostic AVEC la base ?",
                    icon="warning", parent=self):
                return False
        version_tk = self.version_tk()
        sortie = self.app.dossier_sortie

        def travail():                                   # thread de travail : aucun widget
            return developpeur.creer_zip_diagnostic(chemin, inclure, sortie, version_tk)

        def fini(ok, valeur):
            self.dernier_resultat = (ok, valeur)
            if ok:
                messagebox.showinfo("Dossier de diagnostic",
                                    f"Dossier de diagnostic créé ({len(valeur)} élément(s), base "
                                    f"{'INCLUSE' if inclure else 'non incluse'}) :\n{chemin}")
            else:
                messagebox.showerror("Dossier de diagnostic",
                                     f"Le dossier de diagnostic n'a pas pu être créé ({type(valeur).__name__}).")
        return self.app._executer_tache("Création du dossier de diagnostic…", travail, fini)

    # ------------------------------------------------------------------ effacement (étape 6)
    def _construire_effacement(self):
        self._titre("Zone dangereuse")
        self.bouton_effacer = self._rangee([("Effacer la base…", lambda: None,
                                             dict(couleur=ERROR, survol=ERROR_HOVER, texte_couleur="white",
                                                  state="disabled"))])
        self._texte("Pas encore disponible (prévu à l'étape 6 : archive complète, base vide, tarifs conservés).")
        self._place(ctk.CTkFrame(self.cadre, height=8, fg_color=CARD), apres=12)

    def fermer(self):
        try:
            self.destroy()
        except tk.TclError:
            pass
        if getattr(self.app, "_fenetre_dev", None) is self:
            self.app._fenetre_dev = None
