"""
Onglet « Paramètres » : sauvegardes, documents Word, comptabilité, prestations et tarifs, apparence.
Les réglages sont enregistrés par `reglages.py` (aucune donnée de patient).
"""

import os
from datetime import datetime
from tkinter import filedialog, messagebox

import customtkinter as ctk

import compta
import config
import database
import reglages
import sauvegarde
import word_generator
from config import (
    ACCENT, ACCENT_HOVER, BG, BORDER, CARD, CATEGORIES, DOCUMENTS, ERROR, MODELES_DIR,
    MUTED, NEUTRAL, NEUTRAL_HOVER, SUCCESS, TAUX_TVA, TEXT,
)

from .components import regrouper_maj_barre

CHOIX_NB_SAUVEGARDES = ["5", "7", "14", "30", "60"]


def avertissements_dossier_sauvegarde(dossier):
    """Mises en garde sur un dossier de sauvegarde (liste de textes, vide si rien à signaler)."""
    mises_en_garde = []
    try:
        meme_disque = (os.path.splitdrive(os.path.abspath(dossier))[0].lower()
                       == os.path.splitdrive(os.path.abspath(config.APPDATA_DIR))[0].lower())
    except (TypeError, ValueError):
        meme_disque = False
    if meme_disque:
        mises_en_garde.append(
            "Ce dossier est sur le même disque que vos données : il protège d'une fausse manipulation, "
            "pas d'une panne du disque. Préférez un disque externe.")
    if _dans_onedrive(dossier):
        mises_en_garde.append(
            "Ce dossier est synchronisé avec OneDrive : les sauvegardes contiennent toutes vos données "
            "médicales.")
    return mises_en_garde


def _dans_onedrive(dossier):
    dossier = os.path.realpath(dossier)
    for racine in config.dossiers_onedrive():
        racine = os.path.realpath(racine)
        if dossier == racine or dossier.startswith(racine + os.sep):
            return True
    return False


def description_derniere_sauvegarde(valeurs=None, maintenant=None):
    """(texte, couleur) décrivant l'état de la dernière sauvegarde."""
    valeurs = valeurs or reglages.tout()
    maintenant = maintenant or datetime.now()
    derniere = valeurs["derniere_sauvegarde_ok"]
    if valeurs["derniere_sauvegarde_erreur"]:
        return (f"Dernière tentative échouée ({valeurs['derniere_sauvegarde_erreur']}). "
                "Voir le journal d'erreurs.", ERROR)
    if not derniere:
        return "Aucune sauvegarde automatique n'a encore été faite.", MUTED
    try:
        quand = datetime.strptime(derniere, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return "Date de la dernière sauvegarde illisible.", MUTED
    jours = (maintenant - quand).days
    texte = f"Dernière sauvegarde réussie : {quand:%d/%m/%Y à %H:%M}"
    if jours >= config.SAUVEGARDE_RETARD_ALERTE_JOURS:
        return texte + f" — il y a {jours} jours : pensez à sauvegarder.", ERROR
    return texte + ".", SUCCESS


class PanneauParametres(ctk.CTkScrollableFrame):

    def __init__(self, master, app):
        super().__init__(master, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=12)
        regrouper_maj_barre(self)                   # H1 : barre de défilement mise à jour au repos
        self.app = app
        self.polices = app.polices
        self.grid_columnconfigure(0, weight=1)
        self._ligne = 0

        self._titre_principal("Paramètres")
        self._construire_sauvegardes()
        self._construire_documents()
        self._construire_comptabilite()
        self._construire_catalogue()
        self._construire_apparence()
        self._construire_developpeur()
        self.rafraichir()

    # ------------------------------------------------------------------ briques
    def _place(self, widget, avant=0, apres=0, sticky="ew", padx=20):
        widget.grid(row=self._ligne, column=0, sticky=sticky, padx=padx, pady=(avant, apres))
        self._ligne += 1
        return widget

    def _titre_principal(self, texte):
        self._place(ctk.CTkLabel(self, text=texte, font=self.polices["titre"], text_color=TEXT, anchor="w"),
                    avant=16, apres=4, sticky="w")

    def _titre(self, texte):
        self._place(ctk.CTkLabel(self, text=texte.upper(), font=self.polices["section"], text_color=ACCENT,
                                 anchor="w"), avant=22, apres=2, sticky="w")
        self._place(ctk.CTkFrame(self, height=1, fg_color=BORDER), apres=8)

    def _texte(self, texte, couleur=MUTED, apres=4, police="label"):
        label = ctk.CTkLabel(self, text=texte, font=self.polices[police], text_color=couleur, anchor="w",
                             justify="left", wraplength=640)
        return self._place(label, apres=apres, sticky="w")

    def _bouton(self, parent, texte, commande, couleur=NEUTRAL, survol=NEUTRAL_HOVER, texte_couleur=TEXT, **kw):
        return ctk.CTkButton(parent, text=texte, command=commande, fg_color=couleur, hover_color=survol,
                             text_color=texte_couleur, font=self.polices["gras"], height=34, corner_radius=8, **kw)

    def _ligne_dossier(self, variable, commande_choisir):
        cadre = ctk.CTkFrame(self, fg_color=CARD)
        cadre.grid_columnconfigure(0, weight=1)
        ctk.CTkEntry(cadre, textvariable=variable, state="readonly", height=34, corner_radius=8,
                     border_color=BORDER, fg_color=BG, text_color=TEXT, font=self.polices["texte"]
                     ).grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self._bouton(cadre, "Choisir…", commande_choisir, width=100).grid(row=0, column=1)
        self._place(cadre, apres=4)
        return cadre

    def _rangee_boutons(self, boutons, apres=4):
        cadre = ctk.CTkFrame(self, fg_color=CARD)
        for texte, commande, kw in boutons:
            self._bouton(cadre, texte, commande, **kw).pack(side="left", padx=(0, 8))
        self._place(cadre, apres=apres, sticky="w")
        return cadre

    # ------------------------------------------------------------------ 1. sauvegardes
    def _construire_sauvegardes(self):
        self._titre("Sauvegardes")
        valeurs = reglages.tout()

        self.var_auto = ctk.BooleanVar(value=valeurs["sauvegarde_auto"])
        self._place(ctk.CTkSwitch(
            self, text="Sauvegarde automatique (à la fermeture, et au démarrage si la dernière a plus de 24 h)",
            variable=self.var_auto, command=self._changer_auto, font=self.polices["texte"], text_color=TEXT,
            progress_color=ACCENT), apres=8, sticky="w")

        self._texte("Dossier des sauvegardes")
        self.var_dossier_sauvegarde = ctk.StringVar(value=reglages.dossier_sauvegarde())
        self._ligne_dossier(self.var_dossier_sauvegarde, self._choisir_dossier_sauvegarde)
        self.texte_alerte_sauvegarde = self._texte("", ERROR, apres=6)

        ligne = ctk.CTkFrame(self, fg_color=CARD)
        ctk.CTkLabel(ligne, text="Sauvegardes conservées :", font=self.polices["texte"], text_color=TEXT
                     ).pack(side="left", padx=(0, 8))
        self.combo_nb = ctk.CTkComboBox(
            ligne, values=CHOIX_NB_SAUVEGARDES, width=80, height=34, corner_radius=8, border_color=BORDER,
            fg_color=CARD, text_color=TEXT, button_color=NEUTRAL, button_hover_color=NEUTRAL_HOVER,
            font=self.polices["texte"], dropdown_font=self.polices["texte"], state="readonly",
            command=self._changer_nb)
        self.combo_nb.set(str(valeurs["nb_sauvegardes"]))
        self.combo_nb.pack(side="left")
        ctk.CTkLabel(ligne, text="  (les plus anciennes sont supprimées automatiquement)",
                     font=self.polices["label"], text_color=MUTED).pack(side="left")
        self._place(ligne, apres=6, sticky="w")

        self.texte_etat_sauvegarde = self._texte("", MUTED, apres=8, police="texte")

        self._rangee_boutons([
            ("Sauvegarder maintenant", self.app.sauvegarde_automatique_maintenant,
             dict(couleur=ACCENT, survol=ACCENT_HOVER, texte_couleur="white")),
            ("Exporter vers un fichier…", self.app.sauvegarder_base, {}),
            ("Restaurer une sauvegarde…", self.app.restaurer_base,
             dict(couleur=ERROR, survol=config.ERROR_HOVER, texte_couleur="white")),
        ])

    def _changer_auto(self):
        reglages.ecrire(sauvegarde_auto=bool(self.var_auto.get()))

    def _changer_nb(self, valeur):
        reglages.ecrire(nb_sauvegardes=int(valeur))

    def _choisir_dossier_sauvegarde(self):
        dossier = filedialog.askdirectory(title="Dossier des sauvegardes",
                                          initialdir=self.var_dossier_sauvegarde.get() or None)
        if not dossier:
            return
        for protege in (sauvegarde.PATIENTS_DIR, MODELES_DIR):
            if sauvegarde._est_dans(dossier, protege):
                messagebox.showerror("Dossier refusé",
                                     "Le dossier de sauvegarde ne peut pas se trouver dans les données de PodoGest.")
                return
        reglages.ecrire(dossier_sauvegarde=dossier)
        self.var_dossier_sauvegarde.set(dossier)
        self.rafraichir()

    # ------------------------------------------------------------------ 2. documents Word
    def _construire_documents(self):
        self._titre("Documents Word")
        self._texte("Dossier de sortie des documents générés (attestations, fiches, rapport)")
        self.var_dossier_sortie = ctk.StringVar(value=self.app.dossier_sortie)
        self._ligne_dossier(self.var_dossier_sortie, self._choisir_dossier_sortie)

        boutons = []
        if config.dossiers_onedrive():
            boutons.append(("Utiliser mon OneDrive", self._utiliser_onedrive, {}))
        boutons.append(("Par défaut (Documents)", self._sortie_par_defaut, {}))
        self._rangee_boutons(boutons, apres=4)
        self._texte("Astuce : choisissez un dossier OneDrive pour annoter les documents au stylet sur votre "
                    "tablette, puis importez la version annotée dans la fiche du patient (carte « Documents "
                    "générés »). Gardez la base de données de PodoGest hors de OneDrive : seul ce dossier de "
                    "sortie doit y être.", MUTED, apres=10)

        self._rangee_boutons([
            ("Ouvrir le dossier des modèles", lambda: word_generator.ouvrir_dossier(MODELES_DIR), {}),
            ("Vérifier les modèles", self._verifier_modeles, {}),
            ("Réinstaller les modèles par défaut", self._reinstaller_modeles, {}),
        ])

    def _definir_sortie(self, dossier):
        if sauvegarde._est_dans(dossier, config.APPDATA_DIR):
            messagebox.showerror("Dossier refusé",
                                 "Choisissez un dossier en dehors des données de PodoGest.")
            return
        self.app.definir_dossier_sortie(dossier)
        self.var_dossier_sortie.set(dossier)

    def _choisir_dossier_sortie(self):
        dossier = filedialog.askdirectory(title="Dossier de sortie des documents",
                                          initialdir=self.app.dossier_sortie
                                          if os.path.isdir(self.app.dossier_sortie) else None)
        if dossier:
            self._definir_sortie(dossier)

    def _utiliser_onedrive(self):
        racines = config.dossiers_onedrive()
        if racines:
            self._definir_sortie(os.path.join(racines[0], "PodoGest_documents"))

    def _sortie_par_defaut(self):
        self._definir_sortie(config.dossier_sortie_defaut())

    def _verifier_modeles(self):
        problemes = []
        for cle, info in DOCUMENTS.items():
            try:
                inconnus = word_generator.verifier_modele(cle)
            except FileNotFoundError:
                problemes.append(f"• {info['fichier']} : modèle ABSENT")
                continue
            except Exception:
                problemes.append(f"• {info['fichier']} : modèle illisible")
                continue
            if inconnus:
                problemes.append(f"• {info['fichier']} : champs inconnus {', '.join(inconnus)}")
            if "prix" in info["saisies"]:
                try:
                    if not word_generator.modele_a_prix_variable(cle):
                        problemes.append(f"• {info['fichier']} : prix FIXE (n'affiche pas le prix enregistré) — "
                                         "utilisez la version mise à jour (« Réinstaller les modèles par défaut »)")
                except Exception:
                    pass
        if problemes:
            messagebox.showwarning("Vérification des modèles",
                                   "Des modèles sont à corriger :\n\n" + "\n".join(problemes))
        else:
            messagebox.showinfo("Vérification des modèles",
                                f"Les {len(DOCUMENTS)} modèles sont présents et tous leurs champs sont reconnus.")

    def _reinstaller_modeles(self):
        try:
            dossier = word_generator.copier_modeles_par_defaut()
        except OSError:
            messagebox.showerror("Erreur", "Les modèles par défaut n'ont pas pu être copiés.")
            return
        messagebox.showinfo(
            "Modèles par défaut",
            "Les modèles livrés avec l'application ont été copiés dans le sous-dossier « par_defaut » des "
            "modèles. Vos modèles actuels n'ont PAS été modifiés : copiez à la main celui que vous voulez "
            "rétablir.")
        word_generator.ouvrir_dossier(dossier)

    # ------------------------------------------------------------------ comptabilité
    def _construire_comptabilite(self):
        self._titre("Comptabilité")
        valeurs = reglages.tout()
        self.var_compta_auto = ctk.BooleanVar(value=valeurs["compta_auto"])
        self._place(ctk.CTkSwitch(
            self, text="Générer automatiquement le fichier compta du mois écoulé (au premier lancement du mois)",
            variable=self.var_compta_auto, command=self._changer_compta_auto, font=self.polices["texte"],
            text_color=TEXT, progress_color=ACCENT), apres=6, sticky="w")
        self.var_compta_impression = ctk.BooleanVar(value=valeurs["compta_impression_auto"])
        self._place(ctk.CTkSwitch(
            self, text="Envoyer aussi ce fichier à l'imprimante (sinon : proposition de l'ouvrir pour l'imprimer)",
            variable=self.var_compta_impression, command=self._changer_compta_impression,
            font=self.polices["texte"], text_color=TEXT, progress_color=ACCENT), apres=8, sticky="w")
        self._texte("Dossier des fichiers compta")
        self.var_dossier_compta = ctk.StringVar(value=reglages.dossier_compta())
        self._ligne_dossier(self.var_dossier_compta, self._choisir_dossier_compta)
        self._rangee_boutons([("Par défaut (sous-dossier « Compta »)", self._compta_par_defaut, {})], apres=10)

    def _changer_compta_auto(self):
        reglages.ecrire(compta_auto=bool(self.var_compta_auto.get()))

    def _changer_compta_impression(self):
        reglages.ecrire(compta_impression_auto=bool(self.var_compta_impression.get()))

    def _choisir_dossier_compta(self):
        dossier = filedialog.askdirectory(title="Dossier des fichiers compta",
                                          initialdir=self.var_dossier_compta.get() or None)
        if dossier:
            if sauvegarde._est_dans(dossier, config.APPDATA_DIR):
                messagebox.showerror("Dossier refusé", "Choisissez un dossier en dehors des données de PodoGest.")
                return
            reglages.ecrire(compta_dossier=dossier)
            self.var_dossier_compta.set(dossier)

    def _compta_par_defaut(self):
        reglages.ecrire(compta_dossier="")
        self.var_dossier_compta.set(reglages.dossier_compta())

    # ------------------------------------------------------------------ prestations et tarifs
    def _construire_catalogue(self):
        self._titre("Prestations et tarifs")
        self._texte("Prix, TVA et types de consultation où chaque prestation est proposée. Ces valeurs sont "
                    "reprises à la saisie d'une consultation et d'une attestation ; elles ne modifient JAMAIS "
                    "les paiements déjà enregistrés. Une prestation sans prix, sans TVA ou sans type de "
                    "consultation n'est proposée nulle part (c'est le cas de l'orthoplastie et de "
                    "l'orthonyxie tant que leurs tarifs ne sont pas définis).", apres=8)
        self._grille_catalogue = ctk.CTkFrame(self, fg_color=CARD)
        self._grille_catalogue.grid_columnconfigure(0, weight=1)
        self._place(self._grille_catalogue, apres=8)
        self._remplir_grille_catalogue()
        self._charger_catalogue()
        self._rangee_boutons([
            ("Enregistrer les tarifs", self._enregistrer_catalogue,
             dict(couleur=ACCENT, survol=ACCENT_HOVER, texte_couleur="white")),
            ("Annuler les modifications", self._charger_catalogue, {}),
        ], apres=10)
        self._construire_nouvelle_prestation()

    def _remplir_grille_catalogue(self):
        """(Re)construit les lignes du tableau d'après le catalogue en base. Les valeurs affichées sont ensuite
        posées par `_charger_catalogue`."""
        grille = self._grille_catalogue
        for widget in grille.winfo_children():
            widget.destroy()
        entetes = ["Prestation", "Prix (€)", "TVA"] + [f"Proposée en {lib.lower()}" for lib in CATEGORIES.values()]
        for col, titre in enumerate(entetes):
            ctk.CTkLabel(grille, text=titre, font=self.polices["label"], text_color=MUTED, anchor="w"
                         ).grid(row=0, column=col, sticky="w", padx=(0, 10), pady=(0, 4))
        self._lignes_catalogue = {}
        for ligne, prestation in enumerate(database.lister_prestations(), start=1):
            ctk.CTkLabel(grille, text=prestation["libelle"], font=self.polices["texte"], text_color=TEXT,
                         anchor="w").grid(row=ligne, column=0, sticky="w", padx=(0, 10), pady=4)
            prix = ctk.CTkEntry(grille, width=90, height=32, corner_radius=8, border_color=BORDER, fg_color=CARD,
                                text_color=TEXT, font=self.polices["texte"])
            prix.grid(row=ligne, column=1, sticky="w", padx=(0, 10), pady=4)
            tva = ctk.CTkComboBox(
                grille, values=[""] + list(TAUX_TVA), width=110, height=32, corner_radius=8, border_color=BORDER,
                fg_color=CARD, text_color=TEXT, button_color=NEUTRAL, button_hover_color=NEUTRAL_HOVER,
                font=self.polices["texte"], dropdown_font=self.polices["texte"], state="readonly")
            tva.grid(row=ligne, column=2, sticky="w", padx=(0, 10), pady=4)
            variables = {}
            for colonne, (cle, lib) in enumerate(CATEGORIES.items(), start=3):
                variables[cle] = ctk.BooleanVar(value=False)
                ctk.CTkCheckBox(grille, text="", variable=variables[cle], width=24, fg_color=ACCENT,
                                hover_color=ACCENT_HOVER, border_color=BORDER, checkbox_width=20,
                                checkbox_height=20).grid(row=ligne, column=colonne, sticky="w", padx=(0, 10), pady=4)
            self._lignes_catalogue[prestation["libelle"]] = {"prix": prix, "tva": tva, "categories": variables}

    def _construire_nouvelle_prestation(self):
        self._texte("NOUVELLE PRESTATION", ACCENT, apres=2, police="section")
        self._texte("Créez une prestation avec son prix et sa TVA : elle apparaîtra dans le menu « Prestation » "
                    "des types de consultation cochés, et son prix et sa TVA seront préremplis quand le podologue "
                    "la choisit (modifiables à l'encaissement). Une prestation créée ne peut être ni supprimée ni "
                    "renommée : décochez ses types de consultation pour ne plus la proposer.", apres=8)
        ligne = ctk.CTkFrame(self, fg_color=CARD)
        ctk.CTkLabel(ligne, text="Nom", font=self.polices["label"], text_color=MUTED, anchor="w"
                     ).grid(row=0, column=0, sticky="w", padx=(0, 10))
        ctk.CTkLabel(ligne, text="Prix (€)", font=self.polices["label"], text_color=MUTED, anchor="w"
                     ).grid(row=0, column=1, sticky="w", padx=(0, 10))
        ctk.CTkLabel(ligne, text="TVA", font=self.polices["label"], text_color=MUTED, anchor="w"
                     ).grid(row=0, column=2, sticky="w", padx=(0, 10))
        self.saisie_nouvelle_nom = ctk.CTkEntry(ligne, width=240, height=32, corner_radius=8, border_color=BORDER,
                                                fg_color=CARD, text_color=TEXT, font=self.polices["texte"],
                                                placeholder_text="ex. orthèse silicone")
        self.saisie_nouvelle_nom.grid(row=1, column=0, sticky="w", padx=(0, 10), pady=(0, 6))
        self.saisie_nouveau_prix = ctk.CTkEntry(ligne, width=90, height=32, corner_radius=8, border_color=BORDER,
                                                fg_color=CARD, text_color=TEXT, font=self.polices["texte"])
        self.saisie_nouveau_prix.grid(row=1, column=1, sticky="w", padx=(0, 10), pady=(0, 6))
        self.combo_nouvelle_tva = ctk.CTkComboBox(
            ligne, values=list(TAUX_TVA), width=110, height=32, corner_radius=8, border_color=BORDER, fg_color=CARD,
            text_color=TEXT, button_color=NEUTRAL, button_hover_color=NEUTRAL_HOVER, font=self.polices["texte"],
            dropdown_font=self.polices["texte"], state="readonly")
        self.combo_nouvelle_tva.set("")
        self.combo_nouvelle_tva.grid(row=1, column=2, sticky="w", padx=(0, 10), pady=(0, 6))
        self._place(ligne, apres=2, sticky="w")
        cases = ctk.CTkFrame(self, fg_color=CARD)
        self.var_nouvelle_categories = {}
        for colonne, (cle, lib) in enumerate(CATEGORIES.items()):
            self.var_nouvelle_categories[cle] = ctk.BooleanVar(value=False)
            ctk.CTkCheckBox(cases, text=f"Proposée en {lib.lower()}", variable=self.var_nouvelle_categories[cle],
                            font=self.polices["texte"], text_color=TEXT, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                            border_color=BORDER).grid(row=0, column=colonne, sticky="w", padx=(0, 20))
        self._place(cases, apres=8, sticky="w")
        self._rangee_boutons([("Ajouter la prestation", self._ajouter_prestation,
                               dict(couleur=ACCENT, survol=ACCENT_HOVER, texte_couleur="white"))], apres=10)

    def _saisies_catalogue(self):
        """Valeurs actuellement affichées dans le tableau (y compris non enregistrées)."""
        return {libelle: (ligne["prix"].get(), ligne["tva"].get(),
                          {cle: variable.get() for cle, variable in ligne["categories"].items()})
                for libelle, ligne in self._lignes_catalogue.items()}

    def _ajouter_prestation(self):
        categories = [cle for cle, variable in self.var_nouvelle_categories.items() if variable.get()]
        try:
            nom = database.creer_prestation(self.saisie_nouvelle_nom.get(), self.saisie_nouveau_prix.get(),
                                            self.combo_nouvelle_tva.get(), categories)
        except ValueError as exc:
            messagebox.showwarning("Nouvelle prestation", str(exc))
            return
        en_cours = self._saisies_catalogue()                      # modifications non enregistrées du tableau
        self._remplir_grille_catalogue()
        self._charger_catalogue()
        for libelle, (prix, tva, cases) in en_cours.items():
            ligne = self._lignes_catalogue.get(libelle)
            if ligne is None:
                continue
            ligne["prix"].delete(0, "end")
            ligne["prix"].insert(0, prix)
            ligne["tva"].set(tva)
            for cle, valeur in cases.items():
                ligne["categories"][cle].set(valeur)
        self.saisie_nouvelle_nom.delete(0, "end")
        self.saisie_nouveau_prix.delete(0, "end")
        self.combo_nouvelle_tva.set("")
        for variable in self.var_nouvelle_categories.values():
            variable.set(False)
        messagebox.showinfo("Nouvelle prestation", f"« {nom} » a été créée : elle est proposée avec son prix et sa "
                                                   "TVA dans les types de consultation cochés.")

    def _charger_catalogue(self):
        """Affiche les valeurs enregistrées en base (annule aussi les modifications non enregistrées)."""
        for prestation in database.lister_prestations():
            ligne = self._lignes_catalogue[prestation["libelle"]]
            ligne["prix"].delete(0, "end")
            if prestation["prix"] is not None:
                ligne["prix"].insert(0, compta.formater_prix(prestation["prix"]).replace(" €", ""))
            ligne["tva"].set(prestation["tva"] or "")
            for cle, variable in ligne["categories"].items():
                variable.set(cle in prestation["categories"])

    def _enregistrer_catalogue(self):
        modifications = [
            (libelle, ligne["prix"].get(), ligne["tva"].get(),
             [cle for cle, variable in ligne["categories"].items() if variable.get()])
            for libelle, ligne in self._lignes_catalogue.items()]
        try:
            database.modifier_prestations(modifications)          # tout ou rien
        except ValueError as exc:
            messagebox.showwarning("Prestations et tarifs", str(exc))
            return
        self._charger_catalogue()
        messagebox.showinfo("Prestations et tarifs", "Les tarifs ont été enregistrés. Les paiements déjà "
                                                     "enregistrés ne sont pas modifiés.")

    # ------------------------------------------------------------------ 3. apparence
    def _construire_apparence(self):
        self._titre("Apparence")
        self.choix_mode = ctk.CTkSegmentedButton(
            self, values=["Clair", "Sombre"], command=self._changer_mode,
            selected_color=config.SELECTED, selected_hover_color=config.SELECTED_HOVER,
            unselected_color=NEUTRAL, unselected_hover_color=NEUTRAL_HOVER, fg_color=NEUTRAL,
            text_color=TEXT, font=self.polices["gras"], height=34)
        self.choix_mode.set("Sombre" if self.app._mode_sombre else "Clair")
        self._place(self.choix_mode, apres=20, sticky="w")

    def _changer_mode(self, valeur):
        self.app.appliquer_mode_sombre(valeur == "Sombre")

    # ------------------------------------------------------------------ outils développeur (discret)
    def _construire_developpeur(self):
        self.bouton_developpeur = ctk.CTkButton(
            self, text="Outils développeur", command=self._ouvrir_developpeur, fg_color="transparent",
            hover_color=NEUTRAL, text_color=MUTED, font=self.polices["label"], height=24, width=10,
            corner_radius=6)
        self._place(self.bouton_developpeur, apres=10, sticky="e")

    def _ouvrir_developpeur(self):
        from .developpeur import ouvrir_outils_developpeur      # chargé seulement à la demande
        return ouvrir_outils_developpeur(self.app)

    # ------------------------------------------------------------------ rafraîchissement
    def rafraichir(self):
        """Met à jour les textes dépendant de l'état (dernière sauvegarde, mises en garde)."""
        texte, couleur = description_derniere_sauvegarde()
        self.texte_etat_sauvegarde.configure(text=texte, text_color=couleur)
        alertes = avertissements_dossier_sauvegarde(self.var_dossier_sauvegarde.get())
        self.texte_alerte_sauvegarde.configure(text="\n".join(alertes))
        self.choix_mode.set("Sombre" if self.app._mode_sombre else "Clair")
        self.var_dossier_sortie.set(self.app.dossier_sortie)
        self.var_dossier_compta.set(reglages.dossier_compta())
