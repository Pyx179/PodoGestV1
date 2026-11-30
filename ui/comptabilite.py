"""
Onglet « Comptabilité » : encaissements du mois, totaux, génération / ouverture / impression du
fichier compta, et consultations sans paiement (en rouge) à régulariser. Un paiement manquant se renseigne
ici (fenêtre « Renseigner le paiement ») ou à la création d'une attestation ; les paiements sans consultation
(orthoplastie, orthonyxie…) s'ajoutent avec « Ajouter un encaissement ».
"""

import logging
import os
from datetime import date
from tkinter import messagebox, ttk

import customtkinter as ctk

import compta
import compta_auto
import database
import reglages
import stockage
from config import (
    ACCENT, ACCENT_HOVER, BG, BORDER, CARD, CATEGORIES, ERROR, ERROR_HOVER, MOYENS_PAIEMENT, MUTED, NEUTRAL,
    NEUTRAL_HOVER, SUCCESS, TAUX_TVA, TEXT,
)
from logs import FICHIER_JOURNAL, journaliser_exception
from .components import activer_tri, reappliquer_tri
from .paiement import BlocPaiement

LOG = logging.getLogger("podogest")


class PanneauCompta(ctk.CTkFrame):

    def __init__(self, master, app):
        super().__init__(master, fg_color=BG)
        self.app = app
        self.polices = app.polices
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        aujourdhui = date.today()
        # --- ligne 0 : titre et choix du mois
        haut = ctk.CTkFrame(self, fg_color=BG)
        haut.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        ctk.CTkLabel(haut, text="Comptabilité", font=self.polices["titre"], text_color=TEXT).pack(side="left")
        self.combo_annee = self._combo(haut, [str(a) for a in range(aujourdhui.year - 5, aujourdhui.year + 2)], 90)
        self.combo_annee.pack(side="right")
        self.combo_mois = self._combo(haut, [m.capitalize() for m in compta.MOIS_FR], 150)
        self.combo_mois.pack(side="right", padx=(0, 8))
        self.combo_mois.set(compta.MOIS_FR[aujourdhui.month - 1].capitalize())
        self.combo_annee.set(str(aujourdhui.year))

        # --- ligne 1 : état du fichier
        self.texte_fichier = ctk.CTkLabel(self, text="", font=self.polices["texte"], text_color=MUTED, anchor="w",
                                          justify="left", wraplength=900)
        self.texte_fichier.grid(row=1, column=0, sticky="w", padx=12, pady=(0, 4))

        # --- ligne 2 : actions sur le fichier
        actions = ctk.CTkFrame(self, fg_color=BG)
        actions.grid(row=2, column=0, sticky="w", padx=8, pady=(0, 6))
        self._bouton(actions, "Générer le fichier", self.generer, ACCENT, ACCENT_HOVER, "white"
                     ).pack(side="left", padx=(4, 8))
        self._bouton(actions, "Ouvrir", self.ouvrir).pack(side="left", padx=(0, 8))
        self._bouton(actions, "🖨  Imprimer", self.imprimer).pack(side="left", padx=(0, 8))
        self._bouton(actions, "Dossier Compta", lambda: app_ouvrir_dossier(reglages.dossier_compta())
                     ).pack(side="left")


        # --- ligne 3 : historique des paiements du mois (tableau)
        cadre = ctk.CTkFrame(self, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=10)
        cadre.grid(row=3, column=0, sticky="nsew", padx=8, pady=(0, 6))
        cadre.grid_rowconfigure(0, weight=1)
        cadre.grid_columnconfigure(0, weight=1)
        colonnes = ("date", "patient", "type", "prix", "tva", "moyen")
        self.liste = ttk.Treeview(cadre, style="Podo.Treeview", columns=colonnes, show="headings",
                                  selectmode="browse")
        for col, titre, largeur, etire in (("date", "Date", 100, False), ("patient", "Patient", 200, True),
                                           ("type", "Type", 160, False), ("prix", "Prix", 90, False),
                                           ("tva", "TVA", 80, False), ("moyen", "Moyen de paiement", 170, False)):
            self.liste.heading(col, text=titre, anchor="w")
            self.liste.column(col, width=largeur, anchor="w", stretch=etire)
        defil = ctk.CTkScrollbar(cadre, command=self.liste.yview)
        self.liste.configure(yscrollcommand=defil.set)
        self.liste.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)
        defil.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=8)
        self.liste.bind("<Double-1>", lambda e: self.modifier())
        activer_tri(self.liste, {"date": "date", "patient": "texte", "type": "texte"})

        # --- ligne 4 : actions sur les encaissements
        bas = ctk.CTkFrame(self, fg_color=BG)
        bas.grid(row=4, column=0, sticky="ew", padx=8, pady=(0, 8))
        bas.grid_columnconfigure(3, weight=1)
        self._bouton(bas, "➕  Ajouter un encaissement", self.ajouter, SUCCESS, "#247a47", "white"
                     ).grid(row=0, column=0, padx=(4, 8))
        self._bouton(bas, "Modifier", self.modifier).grid(row=0, column=1, padx=(0, 8))
        self._bouton(bas, "Supprimer", self.supprimer, ERROR, ERROR_HOVER, "white").grid(row=0, column=2)
        # Totaux sur leur propre ligne : ils ne doivent jamais être rognés, quelle que soit la largeur de la fenêtre.
        self.texte_totaux = ctk.CTkLabel(self, text="", font=self.polices["gras"], text_color=TEXT, anchor="w",
                                         justify="left", wraplength=1000)
        self.texte_totaux.grid(row=5, column=0, sticky="w", padx=12, pady=(0, 2))
        self.texte_alerte = ctk.CTkLabel(self, text="", font=self.polices["label"], text_color=ERROR, anchor="w")
        self.texte_alerte.grid(row=6, column=0, sticky="w", padx=12, pady=(0, 6))

        # --- ligne 7 (EN BAS) : consultations sans paiement du mois affiché (rouge), à régulariser
        self.cadre_manquants = ctk.CTkFrame(self, fg_color=CARD, border_width=1, border_color=BORDER,
                                            corner_radius=10)
        self.cadre_manquants.grid(row=7, column=0, sticky="ew", padx=8, pady=(0, 8))
        self.cadre_manquants.grid_columnconfigure(0, weight=1)
        self.titre_manquants = ctk.CTkLabel(self.cadre_manquants, text="", font=self.polices["gras"],
                                            text_color=ERROR, anchor="w")
        self.titre_manquants.grid(row=0, column=0, columnspan=3, sticky="w", padx=12, pady=(8, 2))
        self.texte_autres_mois = ctk.CTkLabel(self.cadre_manquants, text="", font=self.polices["label"],
                                              text_color=ERROR, anchor="w", justify="left", wraplength=900)
        self.texte_autres_mois.grid(row=1, column=0, columnspan=3, sticky="w", padx=12, pady=(0, 4))
        self.liste_manquants = ttk.Treeview(self.cadre_manquants, style="Podo.Treeview",
                                            columns=("date", "patient", "type", "motif"), show="headings",
                                            selectmode="browse", height=3)
        for col, titre, largeur, etire in (("date", "Consultation du", 110, False), ("patient", "Patient", 220, False),
                                           ("type", "Type", 120, False), ("motif", "Motif", 300, True)):
            self.liste_manquants.heading(col, text=titre, anchor="w")
            self.liste_manquants.column(col, width=largeur, anchor="w", stretch=etire)
        self.liste_manquants.tag_configure("manquant", foreground="#d64545")
        self.liste_manquants.grid(row=2, column=0, sticky="ew", padx=(12, 0), pady=(0, 8))
        defil_m = ctk.CTkScrollbar(self.cadre_manquants, command=self.liste_manquants.yview)
        self.liste_manquants.configure(yscrollcommand=defil_m.set)
        defil_m.grid(row=2, column=1, sticky="ns", padx=(0, 4), pady=(0, 8))
        self.boutons_manquants = ctk.CTkFrame(self.cadre_manquants, fg_color=CARD)
        self.boutons_manquants.grid(row=2, column=2, sticky="n", padx=(4, 12), pady=(0, 8))
        self._bouton(self.boutons_manquants, "Voir la consultation", self.voir_consultation_manquante
                     ).pack(pady=(0, 6))
        self._bouton(self.boutons_manquants, "Renseigner le paiement", self.regulariser, ACCENT, ACCENT_HOVER,
                     "white").pack()
        self.liste_manquants.bind("<Double-1>", lambda e: self.voir_consultation_manquante())
        activer_tri(self.liste_manquants, {"date": "date", "patient": "texte", "type": "texte"})
        self._ids_manquants = {}

        self.combo_mois.configure(command=lambda v: self.rafraichir())
        self.combo_annee.configure(command=lambda v: self.rafraichir())
        self._ids = {}
        self.rafraichir()

    # ------------------------------------------------------------------ briques
    def _combo(self, parent, valeurs, largeur):
        return ctk.CTkComboBox(parent, values=valeurs, width=largeur, height=34, corner_radius=8,
                               border_color=BORDER, fg_color=CARD, text_color=TEXT, button_color=NEUTRAL,
                               button_hover_color=NEUTRAL_HOVER, font=self.polices["texte"],
                               dropdown_font=self.polices["texte"], state="readonly")

    def _bouton(self, parent, texte, commande, couleur=NEUTRAL, survol=NEUTRAL_HOVER, texte_couleur=TEXT):
        return ctk.CTkButton(parent, text=texte, command=commande, fg_color=couleur, hover_color=survol,
                             text_color=texte_couleur, font=self.polices["gras"], height=34, corner_radius=8)

    def mois_annee(self):
        mois = [m.capitalize() for m in compta.MOIS_FR].index(self.combo_mois.get()) + 1
        return int(self.combo_annee.get()), mois

    def choisir_mois(self, annee, mois):
        self.combo_annee.set(str(annee))
        self.combo_mois.set(compta.MOIS_FR[mois - 1].capitalize())
        self.rafraichir()

    # ------------------------------------------------------------------ affichage
    def rafraichir(self):
        annee, mois = self.mois_annee()
        paiements = database.lister_paiements_mois(annee, mois)
        self.liste.delete(*self.liste.get_children())
        self._ids = {}
        for p in paiements:
            iid = str(p["id"])
            self.liste.insert("", "end", iid=iid, values=(
                compta.iso_vers_fr(p["date_paiement"]), p["patient_nom"], p["type_prestation"],
                compta.formater_prix(p["prix"]), p["tva"], p["moyen"]))
            self._ids[iid] = p["id"]
        reappliquer_tri(self.liste)

        r = compta.resume(paiements)
        euros = compta.formater_prix
        self.texte_totaux.configure(text=(
            f"Virement {euros(r['par_moyen']['Virement'])}   •   Espèces {euros(r['par_moyen']['Espèces'])}   •   "
            f"Bancontact {euros(r['par_moyen']['Bancontact'])}   •   TOTAL {euros(r['total'])}"))
        self.texte_alerte.configure(
            text=(f"{euros(r['sans_moyen'])} sans moyen de paiement valide : corrigez les lignes concernées."
                  if r["sans_moyen"] else ""))

        self._rafraichir_manquants()

        chemin, etat = compta_auto.etat_mois(annee, mois)
        nom = os.path.basename(chemin)
        if etat == "absent":
            texte, couleur = f"{nom} — pas encore généré.", MUTED
        elif etat == "perime":
            texte, couleur = (f"{nom} — des encaissements ont changé depuis la génération : "
                              "régénérez le fichier."), ERROR
        else:
            texte, couleur = f"{nom} — à jour.", SUCCESS
        self.texte_fichier.configure(text=texte, text_color=couleur)

    @staticmethod
    def _nom_mois(cle):
        """(année, mois) -> « octobre 2026 » ; None (date illisible) -> « date illisible »."""
        return "date illisible" if cle is None else f"{compta.MOIS_FR[cle[1] - 1]} {cle[0]}"

    def _rafraichir_manquants(self):
        """Consultations sans paiement DU MOIS AFFICHÉ (regroupement par mois de consultation), relues en base
        (jamais d'après une variable de l'écran). Les autres mois ne sont jamais masqués : un résumé les nomme."""
        annee, mois = self.mois_annee()
        manquantes, par_mois = database.consultations_sans_paiement_du_mois(annee, mois)   # une seule lecture
        ailleurs = {k: n for k, n in par_mois.items() if k != (annee, mois)}
        self.liste_manquants.delete(*self.liste_manquants.get_children())
        self._ids_manquants = {}
        for c in manquantes:
            iid = str(c["id"])
            patient = f"{(c.get('nom_patient') or '').upper()} {c.get('prenom_patient') or ''}".strip()
            self.liste_manquants.insert("", "end", iid=iid, tags=("manquant",), values=(
                c.get("date_consultation") or "", patient, CATEGORIES.get(c.get("categorie") or "", ""),
                c.get("motif") or "Non spécifié"))
            self._ids_manquants[iid] = c
        reappliquer_tri(self.liste_manquants)
        nom_du_mois = self._nom_mois((annee, mois))
        if manquantes:
            self.titre_manquants.configure(
                text=f"● {len(manquantes)} consultation(s) sans paiement enregistré — {nom_du_mois}",
                text_color=ERROR)
            self.liste_manquants.grid()
            self.boutons_manquants.grid()
        else:
            ok = ("✔ Toutes les consultations ont un paiement enregistré." if not ailleurs
                  else f"✔ Toutes les consultations de {nom_du_mois} ont un paiement enregistré.")
            self.titre_manquants.configure(text=ok, text_color=SUCCESS)
            self.liste_manquants.grid_remove()
            self.boutons_manquants.grid_remove()
        if ailleurs:
            # du plus récent au plus ancien ; « date illisible » en dernier
            ordre = sorted((k for k in ailleurs if k is not None), reverse=True) + ([None] if None in ailleurs else [])
            detail = ", ".join(f"{self._nom_mois(k)} ({ailleurs[k]})" for k in ordre)
            self.texte_autres_mois.configure(text=f"Paiements manquants dans d'autres mois : {detail}.")
            self.texte_autres_mois.grid()
        else:
            self.texte_autres_mois.configure(text="")
            self.texte_autres_mois.grid_remove()

    def _consultation_manquante_selectionnee(self):
        sel = self.liste_manquants.selection()
        if not sel:
            messagebox.showwarning("Attention", "Sélectionnez une consultation dans la liste rouge.")
            return None
        return self._ids_manquants.get(sel[0])

    def voir_consultation_manquante(self):
        """Ouvre le détail de la consultation sélectionnée (lecture seule)."""
        manquante = self._consultation_manquante_selectionnee()
        if manquante is None:
            return
        consultation = database.lire_consultation(manquante["id"])
        if consultation:
            self.app.ouvrir_details_consultation(consultation)

    def regulariser(self):
        """Ouvre la saisie du paiement manquant de la consultation sélectionnée."""
        manquante = self._consultation_manquante_selectionnee()
        if manquante is not None:
            DialogueRegularisation(self.app, self, manquante)

    def actualiser_apres_paiement(self, patient_id=None, mois_annee=None):
        """Un paiement vient d'être créé, modifié ou supprimé depuis cet onglet : tout ce qui affiche un statut
        de paiement est relu en base (cet onglet au mois `mois_annee`, liste des consultations, fiche du patient
        si elle est affichée en lecture, historique…). Voir App._paiements_modifies : une saisie non
        enregistrée n'est jamais détruite."""
        mois = f"{mois_annee[0]:04d}-{mois_annee[1]:02d}" if mois_annee else None
        self.app._paiements_modifies(patient_id, mois=mois)

    # ------------------------------------------------------------------ fichier compta
    def generer(self):
        """Génère le fichier du mois choisi (demande confirmation avant de remplacer un fichier existant)."""
        annee, mois = self.mois_annee()
        chemin = compta_auto.chemin_fichier(annee, mois)
        ecraser = False
        if os.path.exists(chemin):
            if not messagebox.askyesno(
                    "Remplacer le fichier ?",
                    f"« {os.path.basename(chemin)} » existe déjà.\n\nLe remplacer par une nouvelle version, "
                    "générée depuis les encaissements actuels ?\n(Vos retouches éventuelles dans Excel seront perdues.)"):
                return None
            ecraser = True
        try:
            chemin = compta_auto.generer_mois(annee, mois, ecraser=ecraser)
        except Exception as exc:
            journaliser_exception("Échec de la génération du fichier compta", exc)
            messagebox.showerror(
                "Erreur",
                "Le fichier n'a pas pu être généré. Il est peut-être ouvert dans Excel : fermez-le et "
                f"réessayez.\n\nLe détail technique est enregistré dans :\n{FICHIER_JOURNAL}")
            return None
        self.rafraichir()
        return chemin

    def _fichier_du_mois(self):
        annee, mois = self.mois_annee()
        chemin, etat = compta_auto.etat_mois(annee, mois)
        if etat == "absent":
            if not messagebox.askyesno("Fichier absent",
                                       "Le fichier de ce mois n'a pas encore été généré. Le générer maintenant ?"):
                return None
            return self.generer()
        return chemin

    def ouvrir(self):
        chemin = self._fichier_du_mois()
        if chemin:
            try:
                stockage.ouvrir_fichier(chemin)
            except Exception as exc:
                journaliser_exception("Échec de l'ouverture du fichier compta", exc)
                messagebox.showerror("Erreur", "Le fichier n'a pas pu être ouvert.")

    def imprimer(self):
        """Ouvre le fichier pour que vous lanciez l'impression (Ctrl+P) : aperçu, choix de l'imprimante."""
        self.ouvrir()

    # ------------------------------------------------------------------ encaissements
    def _selection(self):
        sel = self.liste.selection()
        return int(sel[0]) if sel else None

    def ajouter(self):
        DialogueEncaissement(self.app, self, None, self.mois_annee())

    def modifier(self):
        pid = self._selection()
        if pid is None:
            messagebox.showwarning("Attention", "Sélectionnez un encaissement dans la liste.")
            return
        paiement = database.lire_paiement(pid)
        if paiement:
            DialogueEncaissement(self.app, self, paiement, self.mois_annee())

    def supprimer(self):
        pid = self._selection()
        if pid is None:
            messagebox.showwarning("Attention", "Sélectionnez un encaissement dans la liste.")
            return
        p = database.lire_paiement(pid)
        if not p:
            return
        if messagebox.askyesno("Supprimer l'encaissement",
                               f"Supprimer l'encaissement de {p['patient_nom']} "
                               f"({compta.formater_prix(p['prix'])}, {compta.iso_vers_fr(p['date_paiement'])}) ?"):
            try:
                database.supprimer_paiement(pid)
            except Exception as exc:
                journaliser_exception("Échec de la suppression d'un encaissement", exc)
                messagebox.showerror("Erreur", "L'encaissement n'a pas pu être supprimé.")
                return
            self.actualiser_apres_paiement(p.get("patient_id"))


def app_ouvrir_dossier(chemin):
    from word_generator import ouvrir_dossier
    ouvrir_dossier(chemin)


class DialogueEncaissement(ctk.CTkToplevel):
    """Ajout ou modification d'un encaissement. À l'ajout, on peut le rattacher à une consultation sans
    paiement du patient choisi (il la régularise) ; sans rattachement, c'est un paiement libre."""

    AUCUNE = "(aucune)"

    def __init__(self, app, panneau, paiement, mois_annee):
        super().__init__(app)
        self.app, self.panneau, self.paiement = app, panneau, paiement
        polices = app.polices
        self.title("Modifier l'encaissement" if paiement else "Ajouter un encaissement")
        self.geometry("560x640" if paiement else "560x720")
        self.resizable(False, False)
        self.configure(fg_color=BG)
        self.transient(app)

        cadre = ctk.CTkFrame(self, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=10)
        cadre.pack(fill="both", expand=True, padx=20, pady=(20, 10))
        cadre.grid_columnconfigure(0, weight=1)
        self._ligne = 0

        def etiquette(texte):
            ctk.CTkLabel(cadre, text=texte, font=polices["label"], text_color=MUTED, anchor="w"
                         ).grid(row=self._ligne, column=0, sticky="w", padx=20, pady=(12, 2))
            self._ligne += 1

        def placer(widget):
            widget.grid(row=self._ligne, column=0, sticky="ew", padx=20)
            self._ligne += 1
            return widget

        def liste(valeurs, editable=False):
            return ctk.CTkComboBox(
                cadre, values=valeurs, height=34, corner_radius=8, border_color=BORDER, fg_color=CARD,
                text_color=TEXT, button_color=NEUTRAL, button_hover_color=NEUTRAL_HOVER, font=polices["texte"],
                dropdown_font=polices["texte"], state="normal" if editable else "readonly")

        def entree(valeur=""):
            e = ctk.CTkEntry(cadre, height=34, corner_radius=8, border_color=BORDER, fg_color=CARD,
                             text_color=TEXT, font=polices["texte"])
            e.insert(0, valeur)
            return e

        annee, mois = mois_annee
        aujourdhui = date.today()
        defaut_date = aujourdhui if (aujourdhui.year, aujourdhui.month) == (annee, mois) else date(annee, mois, 1)

        etiquette("Date (jj/mm/aaaa)")
        self.saisie_date = placer(entree(compta.iso_vers_fr(paiement["date_paiement"]) if paiement
                                         else defaut_date.strftime("%d/%m/%Y")))

        self.patient_verrouille = bool(paiement and paiement.get("consultation_id") is not None)
        etiquette("Patient (verrouillé : ce paiement est lié à une consultation)" if self.patient_verrouille
                  else "Patient (choisissez dans la liste, ou saisissez un nom)")
        self.map_patients = {}
        libelles = []
        for p in database.lister_patients():
            lib = f"{(p.get('nom') or '').upper()} {p.get('prenom') or ''}".strip() + f"  (n° {p['id']})"
            libelles.append(lib)
            self.map_patients[lib] = p
        self.combo_patient = placer(liste(libelles, editable=True))
        courant = ""
        if paiement:
            courant = next((lib for lib, p in self.map_patients.items() if p["id"] == paiement["patient_id"]),
                           paiement["patient_nom"])
        self.combo_patient.set(courant)
        if self.patient_verrouille:
            self.combo_patient.configure(state="disabled")      # après set() : un champ désactivé ne se remplit plus

        self.combo_consultation = None
        self.map_consultations = {}
        if paiement is None:
            etiquette("Consultation concernée (facultatif : celles du patient sans paiement)")
            self.combo_consultation = placer(liste([self.AUCUNE]))
            self.combo_consultation.set(self.AUCUNE)
            self.combo_patient.configure(command=self._patient_change)

        etiquette("Type de prestation")
        self.combo_type = placer(liste([p["libelle"] for p in database.lister_prestations()]))
        self.combo_type.set(paiement["type_prestation"] if paiement else "")
        self.combo_type.configure(command=self._type_change)

        etiquette("Prix (€)")
        self.saisie_prix = placer(entree(
            compta.formater_prix(paiement["prix"]).replace(" €", "") if paiement else ""))

        etiquette("TVA")
        self.combo_tva = placer(liste(TAUX_TVA))
        self.combo_tva.set(paiement["tva"] if paiement else TAUX_TVA[0])

        etiquette("Moyen de paiement (obligatoire)")
        self.combo_moyen = placer(liste(MOYENS_PAIEMENT))
        self.combo_moyen.set(paiement["moyen"] if paiement else "")

        barre = ctk.CTkFrame(self, fg_color=BG)
        barre.pack(pady=(0, 16))
        ctk.CTkButton(barre, text="Enregistrer", height=36, corner_radius=8, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, text_color="white", font=polices["gras"],
                      command=self.enregistrer).pack(side="left", padx=6)
        ctk.CTkButton(barre, text="Annuler", height=36, corner_radius=8, fg_color=NEUTRAL,
                      hover_color=NEUTRAL_HOVER, text_color=TEXT, font=polices["gras"],
                      command=self.destroy).pack(side="left", padx=6)
        self.after(150, self._prendre_focus)

    def _prendre_focus(self):
        try:
            self.grab_set()
            self.focus_set()
        except Exception:
            pass

    def _patient_change(self, libelle):
        """Patient choisi dans la liste : on propose ses consultations sans paiement."""
        patient = self.map_patients.get(libelle)
        consultations = database.lister_consultations_sans_paiement(patient["id"]) if patient else []
        self.map_consultations = {}
        for c in consultations:
            lib = (f"{c.get('date_consultation') or '?'} — {CATEGORIES.get(c.get('categorie') or '', '')} — "
                   f"{c.get('motif') or 'Non spécifié'}  (n° {c['id']})")
            self.map_consultations[lib] = c
        self.combo_consultation.configure(values=[self.AUCUNE] + list(self.map_consultations))
        self.combo_consultation.set(self.AUCUNE)

    def _type_change(self, valeur):
        """Propose le prix et la TVA du catalogue pour la prestation choisie, sans écraser un prix déjà saisi."""
        prestation = database.lire_prestation(valeur)
        if not prestation:
            return
        if not self.saisie_prix.get().strip() and prestation["prix"] is not None:
            self.saisie_prix.insert(0, compta.formater_prix(prestation["prix"]).replace(" €", ""))
        if prestation["tva"]:
            self.combo_tva.set(prestation["tva"])

    def enregistrer(self):
        try:
            date_iso = compta.date_fr_vers_iso(self.saisie_date.get())
        except ValueError:
            messagebox.showwarning("Date invalide", "Saisissez la date au format jj/mm/aaaa.", parent=self)
            return
        texte_patient = self.combo_patient.get().strip()
        patient = self.map_patients.get(texte_patient)
        if patient:
            patient_id = patient["id"]
            patient_nom = f"{(patient.get('nom') or '').upper()} {patient.get('prenom') or ''}".strip()
        else:
            patient_id, patient_nom = (self.paiement["patient_id"] if self.paiement
                                       and texte_patient == self.paiement["patient_nom"] else None), texte_patient
        valeurs = dict(patient_id=patient_id, patient_nom=patient_nom, date_paiement=date_iso,
                       type_prestation=self.combo_type.get(), prix=self.saisie_prix.get(),
                       tva=self.combo_tva.get(), moyen=self.combo_moyen.get())
        patient_a_afficher = valeurs["patient_id"]
        if self.patient_verrouille:                                # le patient d'un paiement lié ne change jamais
            patient_a_afficher = self.paiement["patient_id"]
            del valeurs["patient_id"], valeurs["patient_nom"]
        consultation = self.map_consultations.get(self.combo_consultation.get()) if self.combo_consultation else None
        if consultation and (patient is None or patient["id"] != consultation["patient_id"]):
            messagebox.showwarning("Consultation", "La consultation choisie ne correspond pas au patient "
                                   "sélectionné : choisissez à nouveau le patient dans la liste.", parent=self)
            return
        try:
            if self.paiement:
                database.modifier_paiement(self.paiement["id"], **valeurs)
            elif consultation:
                database.enregistrer_paiement_consultation(
                    consultation["id"], valeurs["date_paiement"], valeurs["type_prestation"], valeurs["prix"],
                    valeurs["tva"], valeurs["moyen"])
            else:
                database.creer_paiement(valeurs["patient_id"], valeurs["patient_nom"], valeurs["date_paiement"],
                                        valeurs["type_prestation"], valeurs["prix"], valeurs["tva"],
                                        valeurs["moyen"])
        except ValueError as exc:
            messagebox.showwarning("Encaissement incomplet", str(exc), parent=self)
            return
        except Exception as exc:
            journaliser_exception("Échec de l'enregistrement d'un encaissement", exc)
            messagebox.showerror("Erreur", "L'encaissement n'a pas pu être enregistré.", parent=self)
            return
        annee, mois = int(date_iso[:4]), int(date_iso[5:7])
        self.destroy()
        # on affiche le mois de l'encaissement saisi ; listes et fiche du patient relues en base
        self.panneau.actualiser_apres_paiement(patient_a_afficher, (annee, mois))


class DialogueRegularisation(ctk.CTkToplevel):
    """Saisie du paiement d'une consultation. Le composant de saisie est le même que dans les formulaires de
    consultation (BlocPaiement), mais ici le paiement est exigé.

    Deux usages :
    - régularisation (onglet Comptabilité, ou détails d'une consultation sans paiement) : « Paiement manquant » ;
    - « Ajouter un paiement » (détails d'une consultation déjà payée) : `prestations_exclues` liste les
      prestations déjà payées, retirées du menu (au plus un paiement par type de prestation).
    `toutes_prestations` (détails d'une consultation) : le menu propose toutes les prestations utilisables,
    pas seulement celles du type de consultation (ex. semelles vendues après des soins).
    `panneau` : onglet Comptabilité appelant, ou None (fenêtre de détails) ; dans les deux cas tout ce qui
    affiche un statut de paiement est relu par App._paiements_modifies."""

    def __init__(self, app, panneau, consultation, prestations_exclues=(), toutes_prestations=False):
        super().__init__(app)
        self.app, self.panneau, self.consultation = app, panneau, consultation
        ajout = bool(prestations_exclues)
        polices = app.polices
        self.title("Ajouter un paiement" if ajout else "Renseigner le paiement")
        self.geometry("700x660")
        self.resizable(False, False)
        self.configure(fg_color=BG)
        self.transient(app)

        categorie = consultation.get("categorie") if consultation.get("categorie") in CATEGORIES else "soins"
        patient = f"{(consultation.get('nom_patient') or '').upper()} {consultation.get('prenom_patient') or ''}".strip()
        cadre = ctk.CTkFrame(self, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=10)
        cadre.pack(fill="both", expand=True, padx=20, pady=(20, 10))
        cadre.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(cadre, text=("Paiement supplémentaire (déjà payé : "
                                  + ", ".join(prestations_exclues) + ")") if ajout else "Paiement manquant",
                     font=polices["gras"], text_color=TEXT if ajout else ERROR, anchor="w", justify="left",
                     wraplength=620).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 2))
        ctk.CTkLabel(cadre, text=f"Patient : {patient}", font=polices["texte"], text_color=TEXT, anchor="w"
                     ).grid(row=1, column=0, sticky="w", padx=20)
        ctk.CTkLabel(cadre, text=(f"Consultation du {consultation.get('date_consultation') or '?'} "
                                  f"[{CATEGORIES.get(categorie, '')}] — Motif : "
                                  f"{consultation.get('motif') or 'Non spécifié'}"),
                     font=polices["label"], text_color=MUTED, anchor="w", justify="left", wraplength=620
                     ).grid(row=2, column=0, sticky="w", padx=20, pady=(0, 10))
        self.bloc = BlocPaiement(cadre, polices, categorie, facultatif=False, repliable=False,
                                 exclure=prestations_exclues, toutes=toutes_prestations)
        self.bloc.grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 8))
        if not self.bloc.combo_type.get():                       # rien à proposer (menu vide)
            ctk.CTkLabel(cadre, text=("Toutes les prestations proposées pour ce type de consultation sont déjà "
                                      "payées." if ajout else
                                      "Aucune prestation n'est proposée pour ce type de consultation : "
                                      "réglez le catalogue dans Paramètres."), font=polices["label"],
                         text_color=ERROR, anchor="w", justify="left", wraplength=620
                         ).grid(row=4, column=0, sticky="w", padx=20, pady=(0, 10))

        barre = ctk.CTkFrame(self, fg_color=BG)
        barre.pack(pady=(0, 16))
        ctk.CTkButton(barre, text="Enregistrer le paiement", height=36, corner_radius=8, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, text_color="white", font=polices["gras"],
                      command=self.enregistrer).pack(side="left", padx=6)
        ctk.CTkButton(barre, text="Annuler", height=36, corner_radius=8, fg_color=NEUTRAL,
                      hover_color=NEUTRAL_HOVER, text_color=TEXT, font=polices["gras"],
                      command=self.destroy).pack(side="left", padx=6)
        self.after(150, self._prendre_focus)

    def _prendre_focus(self):
        try:
            self.grab_set()
            self.focus_set()
        except Exception:
            pass

    def enregistrer(self):
        try:
            paiement = self.bloc.lire()
        except ValueError as exc:
            messagebox.showwarning("Paiement incomplet", str(exc), parent=self)
            return
        try:
            database.enregistrer_paiement_consultation(
                self.consultation["id"], paiement["date_paiement"], paiement["type_prestation"],
                paiement["prix"], paiement["tva"], paiement["moyen"])
        except ValueError as exc:
            # message écrit par l'application (valeur invalide, paiement déjà enregistré) : sans donnée de patient
            messagebox.showwarning("Paiement non enregistré", str(exc), parent=self)
            # si le paiement existe déjà, les listes (rouge de l'onglet, Consultations, fiche) se mettent à jour
            self._actualiser()
            return
        except Exception as exc:
            journaliser_exception("Échec de la régularisation d'un paiement", exc)
            messagebox.showerror("Erreur", "Le paiement n'a pas pu être enregistré.", parent=self)
            return
        date_iso = paiement["date_paiement"]
        self.destroy()
        self._actualiser((int(date_iso[:4]), int(date_iso[5:7])))

    def _actualiser(self, mois_annee=None):
        """Relit tout ce qui affiche un statut de paiement (voir App._paiements_modifies)."""
        if self.panneau is not None:
            self.panneau.actualiser_apres_paiement(self.consultation["patient_id"], mois_annee)
        else:
            self.app._paiements_modifies(
                self.consultation["patient_id"],
                mois=f"{mois_annee[0]:04d}-{mois_annee[1]:02d}" if mois_annee else None)
