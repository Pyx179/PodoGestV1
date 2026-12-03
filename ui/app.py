"""
Interface graphique principale de PodoGest - Vitesse de scroll unifiée et fluide.
"""

import json
import logging
import os
import re
import time
import tkinter as tk
from datetime import date, datetime
from tkinter import ttk, filedialog, messagebox

import customtkinter as ctk

import compta
import compta_auto
import config
import reglages
from config import (
    BG, CARD, ACCENT, ACCENT_HOVER, SELECTED, SELECTED_HOVER,
    TEXT, MUTED, BORDER, ERROR, ERROR_HOVER, SUCCESS,
    NEUTRAL, NEUTRAL_HOVER, FONT_FAMILY, CATEGORIES,
    DOCUMENTS, LIBELLE_PAR_CLE, documents_fiche, documents_consultation,
    SECTIONS, CHAMPS_PATIENT, champs_consultation,
    JOURS_HISTORIQUE_PATIENT_SUPPRIME,
)
from database import (
    lister_patients, lire_patient, lister_historique, ajouter_historique,
    lister_documents_generes, lire_document_genere, lire_fichier,
    lire_historique, lire_consultation, lister_consultations_patient,
    lister_toutes_consultations, compter_pour_patient, donnees_vides,
    creer_patient_avec_consultation, creer_consultation, modifier_patient,
    restaurer_patient, derniere_consultation, lister_paiements_consultation, lister_prestations,
)
from logs import journaliser_exception, FICHIER_JOURNAL
from word_generator import ouvrir_dossier
import stockage
import sauvegarde
from .components import (
    BarreSections, CadreLeger, CarteAccueil, ChampUI, LibelleLeger, SectionRepliable, activer_tri,
    reappliquer_tri, regrouper_maj_barre,
)
from .dialogues import DialogueDocument, verifier_paiement_attestation
from .comptabilite import PanneauCompta
from .paiement import BlocPaiement
from .parametres import PanneauParametres, description_derniere_sauvegarde
from .fichiers import PanneauFichiers
from . import taches

LOG = logging.getLogger("podogest")


class App(ctk.CTk):
    SEUIL_DEUX_COLONNES = 600

    def __init__(self):
        super().__init__()
        self.title("PodoGest — Patients & Consultations")
        self.configure(fg_color=BG)
        self.geometry("1100x700")
        self.minsize(900, 580)
        self._poser_icone_fenetre()

        self.polices = {
            "texte": ctk.CTkFont(family=FONT_FAMILY, size=13),
            "label": ctk.CTkFont(family=FONT_FAMILY, size=12),
            "gras": ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
            "section": ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            "titre": ctk.CTkFont(family=FONT_FAMILY, size=22, weight="bold"),
            "sous_titre": ctk.CTkFont(family=FONT_FAMILY, size=13),
            "carte_titre": ctk.CTkFont(family=FONT_FAMILY, size=22, weight="bold"),
            "carte_desc": ctk.CTkFont(family=FONT_FAMILY, size=14),
        }

        self.patient_courant = None
        self.categorie_courante = "soins"
        self.dossier_sortie = reglages.dossier_sortie()
        self.saisies_edition = {}
        self.saisies_consultation = {}
        self._mode_edition = False
        self._mode_consultation = False
        self._mode_fichiers = False
        # Patient dont la fiche est affichée EN LECTURE (None dès que la zone est remplacée : édition,
        # consultation, fichiers, vidage). Évite de reconstruire une fiche déjà à l'écran.
        self._fiche_affichee = None
        self._temporisations = {}          # recherches : nom -> identifiant `after` en attente
        self._textes_recherches = {}       # recherches : nom -> dernier texte traité
        self._tache_de_fond = None         # opération longue en cours (voir ui/taches.py)
        self._fermeture_demandee = False   # fermeture demandée pendant une opération longue
        self.panneau_fichiers = None
        # Fenêtres « Détails de la consultation » ouvertes : fenêtre -> (id de la consultation, corps de sa
        # rubrique « Paiement »), relue par _paiements_modifies.
        self._details_ouverts = {}
        # Écrans construits à leur première utilisation, ou pendant un temps mort après le démarrage
        # (voir « Écrans construits à la demande ») : None tant qu'ils ne sont pas construits.
        self.panneau_parametres = None
        self.panneau_compta = None
        self.cadre_creation = None
        self.cadre_nouvelle_consultation = None
        self._preconstruction = None       # écrans restant à préconstruire (None : pas encore lancée)
        self._derniere_activite = 0.0      # time.monotonic() de la dernière touche ou du dernier clic
        # Formulaire « Nouvelle consultation » de la fiche : construit à la première ouverture, puis réutilisé
        # (zone sœur de la zone de lecture, jamais détruite par charger_patient_fiche).
        self.zone_consultation_fiche = None
        self.sections_consultation_fiche = []
        self.bloc_paiement_fiche = None
        # Liste des patients de l'écran « Nouvelle consultation » : rechargée seulement si elle a changé.
        self._version_patients = 0                 # +1 à chaque création / modification / suppression / restauration
        self._version_liste_consultation = None    # version chargée dans la liste déroulante
        self._vue = "accueil"               # accueil | workspace | creation | nouvelle_consultation
        # Instantanés des formulaires à l'ouverture : servent à détecter une saisie non enregistrée.
        self._base_creation = {}
        self._base_edition = {}
        self._base_consultation = {}
        self._base_nouvelle_consultation = {}
        self._id_liste = []
        self._mode_sombre = reglages.lire("mode_sombre")
        ctk.set_appearance_mode("Dark" if self._mode_sombre else "Light")

        # Conteneur principal
        self.conteneur = ctk.CTkFrame(self, fg_color=BG)
        self.conteneur.pack(fill="both", expand=True)

        self.bind("<Control-s>", self._raccourci_enregistrer)
        # Activité de l'utilisateur : la préconstruction des écrans ne démarre jamais pendant une frappe.
        # (Séquences distinctes de celles que CustomTkinter attache globalement : voir _SEQUENCES_BIND_ALL_CTK.)
        self.bind_all("<KeyPress>", self._noter_activite, add="+")
        self.bind_all("<ButtonPress>", self._noter_activite, add="+")

        # Accueil et espace de travail construits tout de suite ; les autres écrans à la demande
        self._creer_cadre_accueil()
        self._creer_cadre_workspace()

        # Afficher l'accueil au lancement
        if self._mode_sombre:
            self._rafraichir_style_liste()

        self.protocol("WM_DELETE_WINDOW", self._fermer)

        # Afficher l'accueil au lancement
        self.afficher_accueil()
        self.after(1500, self._sauvegarde_au_demarrage)
        self.after(3000, self._compta_au_demarrage)

    # ------------------------------------------------------------------ 1. Écran d'accueil
    def report_callback_exception(self, exc, val, tb):
        """Appelé par Tk pour toute exception non interceptée dans un callback (clic, touche…).
        Journalise (sans donnée personnelle) et prévient l'utilisateur au lieu d'échouer en silence."""
        journaliser_exception("Exception non interceptée dans l'interface", val)
        if getattr(self, "_erreur_en_cours", False):
            return
        self._erreur_en_cours = True
        try:
            messagebox.showerror(
                "PodoGest",
                "Une erreur inattendue est survenue : l'opération a peut-être échoué.\n"
                "Vérifiez les données affichées.\n\n"
                f"Le détail technique est enregistré dans :\n{FICHIER_JOURNAL}")
        finally:
            self._erreur_en_cours = False

    def _poser_icone_fenetre(self):
        """Icône de la fenêtre et de la barre des tâches (ressources\\logo.ico)."""
        icone = os.path.join(config.RESSOURCES_DIR, "ressources", "logo.ico")
        if os.path.exists(icone):
            # CustomTkinter pose sa propre icône juste après la création : on passe après lui.
            self.after(250, lambda: self._appliquer_icone(icone))

    def _appliquer_icone(self, icone):
        try:
            self.iconbitmap(icone)
        except Exception:
            pass

    def _logo(self, hauteur):
        """Logo horizontal (clair / sombre selon le thème), ou None si l'image est absente."""
        try:
            from PIL import Image
            dossier = os.path.join(config.RESSOURCES_DIR, "ressources")
            clair = Image.open(os.path.join(dossier, "logo_clair.png"))
            sombre = Image.open(os.path.join(dossier, "logo_sombre.png"))
            taille = (round(hauteur * clair.width / clair.height), hauteur)
            return ctk.CTkImage(light_image=clair, dark_image=sombre, size=taille)
        except Exception:
            return None

    def _creer_cadre_accueil(self):
        self.cadre_accueil = ctk.CTkFrame(self.conteneur, fg_color=BG)

        top_bar = ctk.CTkFrame(self.cadre_accueil, fg_color=BG)
        top_bar.pack(fill="x", padx=30, pady=20)

        self.image_logo_accueil = self._logo(52)
        if self.image_logo_accueil:
            ctk.CTkLabel(top_bar, image=self.image_logo_accueil, text="").pack(side="left")
        else:
            ctk.CTkLabel(top_bar, text="PodoGest", font=self.polices["titre"], text_color=TEXT).pack(side="left")
        ctk.CTkLabel(top_bar, text="   Gestion de Cabinet de Podologie", font=self.polices["sous_titre"], text_color=MUTED).pack(side="left", pady=(4, 0))

        self.var_mode_sombre_accueil = ctk.BooleanVar(value=self._mode_sombre)
        bascule_mode = ctk.CTkCheckBox(
            top_bar, text="Mode sombre", variable=self.var_mode_sombre_accueil,
            command=lambda: self._basculer_mode_sombre(self.var_mode_sombre_accueil), font=self.polices["texte"],
            text_color=TEXT, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            border_color=BORDER, checkbox_width=20, checkbox_height=20)
        bascule_mode.pack(side="right")
        ctk.CTkButton(
            top_bar, text="⚙  Paramètres", width=120, height=32, command=lambda: self.ouvrir_workspace("Paramètres"),
            fg_color=NEUTRAL, hover_color=NEUTRAL_HOVER, text_color=TEXT, font=self.polices["gras"],
            corner_radius=8).pack(side="right", padx=(0, 16))

        centre = ctk.CTkFrame(self.cadre_accueil, fg_color=BG)
        centre.pack(expand=True, padx=40, pady=20)

        ctk.CTkLabel(centre, text="Menu Principal", font=self.polices["titre"], text_color=TEXT).pack(pady=(0, 20))

        grille = ctk.CTkFrame(centre, fg_color=BG)
        grille.pack()
        grille.grid_columnconfigure((0, 1), weight=1, uniform="col")
        grille.grid_rowconfigure((0, 1), weight=1, uniform="row")

        definitions = [
            ("patients", "📋  Patients", "Consulter et gérer les dossiers patients",
             lambda: self.ouvrir_workspace("Patients"), 0, 0, True),
            ("nouveau_patient", "➕  Nouveau patient", "Créer une nouvelle fiche patient",
             lambda: self.ouvrir_creation_patient(), 0, 1, False),
            ("consultations", "🩺  Consultations", "Liste et historique de toutes les consultations",
             lambda: self.ouvrir_workspace("Consultations"), 1, 0, False),
            ("nouvelle_consultation", "📝  Nouvelle consultation", "Saisir une consultation pour un patient",
             lambda: self.ouvrir_nouvelle_consultation(), 1, 1, False),
        ]
        # Les modèles Word ne sont plus sur l'accueil : Paramètres › Documents Word (ouvrir, vérifier, réinstaller).
        self.cartes_accueil = {}
        for cle, titre, description, commande, ligne, colonne, accent in definitions:
            carte = CarteAccueil(grille, titre, description, commande, self.polices, accent=accent)
            carte.grid(row=ligne, column=colonne, padx=14, pady=14, sticky="nsew")
            self.cartes_accueil[cle] = carte

    # ------------------------------------------------------------------ 2. Vue Création de Patient (Isolée)
    def _creer_cadre_creation(self):
        self.cadre_creation = ctk.CTkFrame(self.conteneur, fg_color=BG)

        top_bar = ctk.CTkFrame(self.cadre_creation, fg_color=BG)
        top_bar.pack(fill="x", padx=30, pady=20)

        btn_accueil = ctk.CTkButton(
            top_bar, text="⌂ Accueil", width=90, height=32, command=self.afficher_accueil,
            fg_color=NEUTRAL, hover_color=NEUTRAL_HOVER, text_color=TEXT, font=self.polices["gras"], corner_radius=8
        )
        btn_accueil.pack(side="left", padx=(0, 16))
        ctk.CTkLabel(top_bar, text="Création d'un nouveau patient", font=self.polices["titre"], text_color=TEXT).pack(side="left")

        corps = ctk.CTkFrame(self.cadre_creation, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=12)
        corps.pack(fill="both", expand=True, padx=30, pady=(0, 20))
        corps.grid_columnconfigure(0, weight=1)
        corps.grid_rowconfigure(1, weight=1)

        haut_form = ctk.CTkFrame(corps, fg_color=CARD)
        haut_form.grid(row=0, column=0, sticky="ew", padx=20, pady=15)
        self.choix_cat_creation = ctk.CTkSegmentedButton(
            haut_form, values=list(CATEGORIES.values()), command=self._changer_cat_creation,
            selected_color=SELECTED, selected_hover_color=SELECTED_HOVER, unselected_color=NEUTRAL,
            unselected_hover_color=NEUTRAL_HOVER, fg_color=NEUTRAL, text_color=TEXT,
            font=self.polices["gras"], height=34
        )
        self.choix_cat_creation.pack(side="right")
        self.choix_cat_creation.set(CATEGORIES["soins"])
        self.barre_sections_creation = BarreSections(haut_form, self.polices, None)   # conteneur : voir plus bas
        self.barre_sections_creation.pack(side="right", padx=(0, 16))
        ctk.CTkLabel(haut_form, text="Fiche patient et première consultation", font=self.polices["gras"], text_color=TEXT).pack(side="left", pady=5)

        self.zone_form_creation = ctk.CTkScrollableFrame(corps, fg_color=CARD)
        self.zone_form_creation.grid(row=1, column=0, sticky="nsew", padx=10)
        self.zone_form_creation.grid_columnconfigure(0, weight=1)

        self.saisies_creation = {}
        self.sections_creation_ui = []
        self.cat_creation_courante = "soins"

        from config import SECTIONS
        for i, sec in enumerate(SECTIONS):
            cadre = SectionRepliable(self.zone_form_creation, sec.titre.upper(), self.polices, fg_color=CARD,
                                     bordure=False, padx_titre=0, pady_titre=(0, 2), separateur=True)
            cadre.grid(row=i, column=0, sticky="ew", padx=8, pady=(6, 10))
            cadre.corps.grid_columnconfigure((0, 1), weight=1, uniform=f"sc{i}")
            items = []
            for c in sec.champs:
                ui = ChampUI(cadre.corps, c, self.polices)
                self.saisies_creation[c.cle] = ui
                items.append(ui)
            self.sections_creation_ui.append({"cadre": cadre, "items": items, "categorie": sec.categorie})

        # Paiement de la première consultation (facultatif) : un seul composant, partagé avec les autres écrans
        self.bloc_paiement_creation = BlocPaiement(self.zone_form_creation, self.polices, "soins")
        self.bloc_paiement_creation.grid(row=len(SECTIONS), column=0, sticky="ew", padx=8, pady=(6, 10))

        self._replacer_champs_creation(2)
        self._afficher_sections_creation()
        self.barre_sections_creation.definir_conteneur(self.zone_form_creation)
        self._installer_defilement_centralise(self.zone_form_creation)

        bas_form = ctk.CTkFrame(corps, fg_color=CARD)
        bas_form.grid(row=2, column=0, sticky="ew", padx=20, pady=15)
        self._bouton(bas_form, "💾  Enregistrer le patient", self.enregistrer_creation, SUCCESS, "#247a47").pack(side="left")
        self.statut_creation = ctk.CTkLabel(bas_form, text="", font=self.polices["texte"], text_color=MUTED)
        self.statut_creation.pack(side="left", padx=15)

    def _replacer_champs_creation(self, colonnes):
        for sec in self.sections_creation_ui:
            self._placer_champs(sec["items"], ligne=0, colonnes=colonnes)

    def _changer_cat_creation(self, libelle):
        for cle, lib in CATEGORIES.items():
            if lib == libelle:
                self.cat_creation_courante = cle
        self._afficher_sections_creation()
        self.bloc_paiement_creation.definir_categorie(self.cat_creation_courante)

    def _afficher_sections_creation(self):
        for sec in self.sections_creation_ui:
            if sec["categorie"] in (None, self.cat_creation_courante):
                sec["cadre"].grid()
            else:
                sec["cadre"].grid_remove()

    def ouvrir_creation_patient(self):
        if not self._confirmer_abandon():
            return
        self._assurer_creation()
        self.patient_courant = None
        for ui in self.saisies_creation.values():
            ui.clear()
        self.cat_creation_courante = "soins"
        self.choix_cat_creation.set(CATEGORIES["soins"])
        self._afficher_sections_creation()
        self.bloc_paiement_creation.reinitialiser("soins")
        self.statut_creation.configure(text="Renseignez la fiche puis enregistrez.", text_color=MUTED)
        self._base_creation = self._valeurs(self.saisies_creation)

        self._masquer_vues(sauf=self.cadre_creation)
        self.cadre_creation.pack(fill="both", expand=True)
        self._vue = "creation"

    def enregistrer_creation(self):
        if not self.saisies_creation["nom"].get():
            self.statut_creation.configure(text="Le nom est obligatoire.", text_color=ERROR)
            return False

        categorie = self.cat_creation_courante
        valeurs = {c.cle: self.saisies_creation[c.cle].get() for c in CHAMPS_PATIENT}
        valeurs["categorie"] = categorie

        # Première consultation : uniquement les sections du type choisi. Celles de l'autre type
        # sont masquées et ignorées, même si elles contiennent une saisie.
        donnees = {c.cle: self.saisies_creation[c.cle].get() for c in champs_consultation(categorie)}
        consultation = None
        if not donnees_vides(donnees):
            consultation = {
                "date": date.today().strftime("%d/%m/%Y"),
                "motif": (donnees.get("motif") or "").strip() or "Première consultation",
                "categorie": categorie,
                "donnees": donnees,
            }

        ok, paiement = self._lire_paiement(self.bloc_paiement_creation, self.statut_creation)
        if not ok:
            return False
        if paiement and consultation is None:
            # Un encaissement se rattache à une consultation : on ne crée pas de paiement « orphelin ».
            texte = ("Un paiement se rattache à une consultation : renseignez au moins un champ de la "
                     "consultation, ou laissez le bloc Paiement tel quel (vous pourrez l'ajouter plus tard "
                     "dans l'onglet Comptabilité).")
            self.statut_creation.configure(text="Paiement sans consultation : rien n'a été créé.",
                                           text_color=ERROR)
            messagebox.showwarning("Paiement sans consultation", texte)
            return False
        if paiement:
            consultation["paiement"] = paiement

        try:
            pid = creer_patient_avec_consultation(valeurs, consultation)
        except Exception as exc:
            journaliser_exception("Échec de la création du patient", exc)
            self.statut_creation.configure(
                text="Échec de l'enregistrement : rien n'a été créé.", text_color=ERROR)
            messagebox.showerror(
                "Erreur",
                "Le patient n'a pas pu être enregistré. Rien n'a été créé.\n\n"
                f"Le détail technique est enregistré dans :\n{FICHIER_JOURNAL}")
            return False

        self._patients_modifies()
        nom = f"{valeurs.get('nom', '')} {valeurs.get('prenom', '')}".strip()
        self._base_creation = self._valeurs(self.saisies_creation)       # enregistré : plus rien à perdre
        self.bloc_paiement_creation.reinitialiser(categorie)             # idem pour le paiement (sinon question parasite)
        messagebox.showinfo("Succès", f"Le patient {nom} a été créé avec succès !"
                                      + self._phrase_encaissement(paiement, consultation is not None))
        self._apres_encaissement(paiement)
        self.ouvrir_workspace("Patients")
        self.rafraichir_liste(pid)
        return True

    # ------------------------------------------------------------------ 3. Workspace Principal (Patients / Consultations / Historique)
    def _creer_cadre_workspace(self):
        self.cadre_workspace = ctk.CTkFrame(self.conteneur, fg_color=BG)

        entete = ctk.CTkFrame(self.cadre_workspace, fg_color=BG)
        entete.pack(fill="x", padx=24, pady=(14, 4))

        btn_accueil = ctk.CTkButton(
            entete, text="⌂ Accueil", width=90, height=32, command=self.afficher_accueil,
            fg_color=NEUTRAL, hover_color=NEUTRAL_HOVER, text_color=TEXT, font=self.polices["gras"], corner_radius=8
        )
        btn_accueil.pack(side="left", padx=(0, 16))

        self.image_logo_entete = self._logo(34)
        if self.image_logo_entete:
            ctk.CTkLabel(entete, image=self.image_logo_entete, text="").pack(side="left")
        else:
            ctk.CTkLabel(entete, text="PodoGest", font=self.polices["titre"], text_color=TEXT).pack(side="left")
        ctk.CTkLabel(entete, text="   Vos patients et leurs consultations", font=self.polices["sous_titre"],
                     text_color=MUTED).pack(side="left", pady=(6, 0))

        self.var_mode_sombre_workspace = ctk.BooleanVar(value=self._mode_sombre)
        self.bascule_mode_sombre = ctk.CTkCheckBox(
            entete, text="Mode sombre", variable=self.var_mode_sombre_workspace,
            command=lambda: self._basculer_mode_sombre(self.var_mode_sombre_workspace), font=self.polices["texte"],
            text_color=TEXT, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            border_color=BORDER, checkbox_width=20, checkbox_height=20)
        self.bascule_mode_sombre.pack(side="right", padx=(12, 0))

        self.onglets = ctk.CTkTabview(
            self.cadre_workspace, fg_color=BG, segmented_button_selected_color=SELECTED,
            segmented_button_selected_hover_color=SELECTED_HOVER,
            segmented_button_unselected_color=CARD, segmented_button_unselected_hover_color=NEUTRAL,
            segmented_button_fg_color=CARD, text_color=TEXT, command=self._changement_onglet)
        self.onglets.pack(fill="both", expand=True, padx=18, pady=(0, 14))
        self.onglets.add("Patients")
        self.onglets.add("Consultations")
        self.onglets.add("Comptabilité")
        self.onglets.add("Historique")
        self.onglets.add("Paramètres")
        self.onglets._segmented_button.configure(font=self.polices["gras"])

        self._style_liste()
        self._construire_patients(self.onglets.tab("Patients"))
        self._construire_historique(self.onglets.tab("Historique"))
        self._construire_consultations(self.onglets.tab("Consultations"))
        # Onglets Comptabilité et Paramètres : panneaux construits à la demande (_assurer_panneau_*)

    @staticmethod
    def _valeurs(saisies):
        return {cle: ui.get() for cle, ui in saisies.items()}

    def _formulaire_actif(self):
        """(saisies, instantané d'ouverture) du formulaire actuellement affiché, sinon None."""
        if self._vue == "creation":
            return self.saisies_creation, self._base_creation
        if self._vue == "nouvelle_consultation":
            return self.saisies_nouvelle_consultation, self._base_nouvelle_consultation
        if self._vue == "workspace":
            if self._mode_edition:
                return self.saisies_edition, self._base_edition
            if self._mode_consultation:
                return self.saisies_consultation, self._base_consultation
        return None

    def _bloc_paiement_actif(self):
        """Bloc « Paiement » du formulaire actuellement affiché, sinon None."""
        bloc = None
        if self._vue == "creation":
            bloc = self.bloc_paiement_creation
        elif self._vue == "nouvelle_consultation":
            bloc = self.bloc_paiement_nouvelle
        elif self._vue == "workspace" and self._mode_consultation:
            bloc = self.bloc_paiement_fiche
        try:
            return bloc if bloc is not None and bloc.winfo_exists() else None
        except tk.TclError:
            return None

    def _lire_paiement(self, bloc, statut=None):
        """(ok, paiement) : le paiement validé, ou None s'il n'y en a pas (bloc inchangé, ou aucun moyen de
        paiement choisi : la consultation sera enregistrée sans paiement). ok=False si l'enregistrement
        ne doit pas avoir lieu : valeur invalide (message déjà affiché) ou abandon à la question « sans
        paiement ? » posée quand le bloc a été modifié sans moyen de paiement."""
        if bloc.est_renseigne() and bloc.sans_moyen():
            if not messagebox.askyesno(
                    "Paiement non enregistré",
                    "Aucun moyen de paiement n'est choisi : le paiement ne sera pas enregistré.\n\n"
                    "Enregistrer la consultation sans paiement ? (Vous pourrez le renseigner plus tard "
                    "depuis l'onglet Comptabilité.)", icon="warning"):
                if statut is not None:
                    statut.configure(text="Choisissez un moyen de paiement, ou laissez le bloc tel quel.",
                                     text_color=ERROR)
                return False, None
        try:
            return True, bloc.lire()
        except ValueError as exc:
            if statut is not None:
                statut.configure(text=str(exc), text_color=ERROR)
            messagebox.showwarning("Paiement incomplet", str(exc))
            return False, None

    @staticmethod
    def _phrase_encaissement(paiement, consultation_creee=True):
        """Fin du message de succès : l'encaissement enregistré, ou le rappel qu'il reste à régulariser."""
        if paiement:
            return (f"\n\nEncaissement enregistré : {compta.formater_prix(paiement['prix'])} "
                    f"({paiement['type_prestation']}, {paiement['moyen']}).")
        if consultation_creee:
            return "\n\nAucun paiement enregistré : vous pourrez le régulariser dans l'onglet Comptabilité."
        return ""

    def _apres_encaissement(self, paiement):
        """Un encaissement vient d'être créé avec une consultation (création de patient, nouvelle consultation,
        consultation de la fiche) : tout ce qui affiche un statut de paiement est relu. La fiche n'est pas
        relue ici : l'appelant la recharge lui-même juste après."""
        if paiement:
            self._paiements_modifies()

    def _paiements_modifies(self, patient_id=None, mois=None):
        """Un paiement vient d'être créé, modifié ou supprimé, quelle que soit la source (attestation, bloc
        Paiement, onglet Comptabilité) : tout ce qui affiche un statut de paiement est relu EN BASE.

        - liste de l'onglet Consultations (si elle est construite), sélection conservée ;
        - fiche de `patient_id`, seulement si elle est affichée EN LECTURE : un formulaire (édition,
          consultation) n'est jamais touché, donc aucune saisie en cours n'est perdue ; il sera à jour
          à son prochain affichage ;
        - onglet Comptabilité (s'il est construit), au mois `mois` (« AAAA-MM ») s'il est donné ;
        - onglet Historique (s'il est construit) ;
        - rubrique « Paiement » des fenêtres « Détails de la consultation » encore ouvertes.
        Une erreur de relecture est journalisée sans interrompre les autres (rien n'est écrit en base)."""
        def relire(nom, action):
            try:
                action()
            except Exception as exc:
                journaliser_exception(f"Échec de la relecture après un paiement ({nom})", exc)

        if hasattr(self, "liste_consultations"):
            def consultations():
                selection = self.liste_consultations.selection()
                self.rafraichir_consultations()
                gardees = [i for i in selection if self.liste_consultations.exists(i)]
                if gardees:
                    self.liste_consultations.selection_set(gardees)
                    self.liste_consultations.see(gardees[0])
            relire("onglet Consultations", consultations)
        if patient_id is not None and self._fiche_affichee == patient_id:
            relire("fiche", self.charger_patient_fiche)
        if self.panneau_compta is not None:
            if mois:
                annee, numero = (int(x) for x in str(mois)[:7].split("-"))
                relire("onglet Comptabilité", lambda: self.panneau_compta.choisir_mois(annee, numero))
            else:
                relire("onglet Comptabilité", self.panneau_compta.rafraichir)
        relire("onglet Historique", self.rafraichir_historique)
        for dialog, (cons_id, corps) in list(self._details_ouverts.items()):
            relire("détails de la consultation", lambda c=cons_id, k=corps: self._remplir_paiement_details(k, c))

    def _patients_modifies(self):
        """Un patient a été créé, modifié (nom, prénom, catégorie…), supprimé ou restauré : la liste
        déroulante de « Nouvelle consultation » devra être rechargée à sa prochaine ouverture."""
        self._version_patients += 1

    def _saisie_en_cours(self):
        """True si le formulaire affiché contient des informations non enregistrées.
        Seules les valeurs NON VIDES comptent : changer de type de consultation ne déclenche rien.
        Le bloc « Paiement » est préremplie : il ne compte que s'il diffère de son préremplissage."""
        bloc = self._bloc_paiement_actif()
        if bloc is not None and bloc.est_renseigne():
            return True
        actif = self._formulaire_actif()
        if actif is None:
            return False
        saisies, base = actif

        def non_vides(d):
            return {cle: val for cle, val in d.items() if not donnees_vides(val)}
        return non_vides(self._valeurs(saisies)) != non_vides(base)

    def _confirmer_abandon(self):
        """True si on peut quitter l'écran en cours : rien à perdre, ou l'utilisateur confirme."""
        if not self._saisie_en_cours():
            return True
        if not messagebox.askyesno(
                "Modifications non enregistrées",
                "Des informations saisies n'ont pas été enregistrées.\n\nLes abandonner ?",
                icon="warning"):
            return False
        self._mode_edition = False
        self._mode_consultation = False
        return True

    def _clic_liste_patients(self, event):
        """Clic dans la liste des patients : sur le patient déjà sélectionné, il désélectionne (voir
        deselectionner_patient). Tout le reste (en-têtes, autres lignes, zone vide) garde son comportement."""
        if self.liste.identify_region(event.x, event.y) != "cell":
            return None
        ligne = self.liste.identify_row(event.y)
        if not ligne or ligne not in self.liste.selection():
            return None                                  # autre patient : sélection normale
        self.liste.focus_set()                           # Échap fonctionne ensuite
        self.deselectionner_patient()
        return "break"

    def _clic_haut_colonne_patients(self, event):
        """Clic dans la colonne de la liste : désélection seulement dans la bande au-dessus du champ de
        recherche (titre « Patients » et ses marges)."""
        y = event.widget.winfo_rooty() + event.y
        if y < self.saisie_recherche.winfo_rooty():
            self.deselectionner_patient()

    def deselectionner_patient(self):
        """Clic sur le patient sélectionné, dans la bande au-dessus de la recherche (titre « Patients »), ou Échap.
        - fiche en lecture : plus aucun patient sélectionné, fiche vidée ;
        - formulaire ouvert (modification de la fiche, consultation) : retour à SA fiche en lecture, le patient
          restant sélectionné (choix du développeur). Dans les deux cas, confirmation si une saisie est en cours."""
        if not self.liste.selection() and self.patient_courant is None:
            return
        en_formulaire = self._mode_edition or self._mode_consultation
        if not self._confirmer_abandon():
            return
        cible = str(self.patient_courant) if self.patient_courant else None
        if en_formulaire and cible and self.liste.exists(cible):
            if self.liste.selection() != (cible,):
                self.liste.selection_set(cible)
            self.charger_patient_fiche()    # formulaire abandonné : retour à la fiche en lecture
            return
        self.liste.selection_remove(*self.liste.selection())
        self.charger_patient_fiche()        # sans sélection : formulaire fermé, boutons de lecture remis
        self._vider_fiche()

    def _vider_fiche(self):
        """Panneau de droite sans patient : « Sélectionnez un patient dans la liste »."""
        self._fermer_panneau_fichiers()
        self._fiche_affichee = None
        self.patient_courant = None
        self.btn_fichiers.grid_remove()
        self._maj_boutons_fiches([])
        self.titre_fiche.configure(text="Sélectionnez un patient dans la liste")
        for widget in self.zone_contenu_fiche.winfo_children():
            widget.destroy()

    def _selection_changee(self):
        """Clic dans la liste des patients (ou re-sélection après un rafraîchissement)."""
        sel = self.liste.selection()
        if not sel:
            return                                   # liste en cours de reconstruction
        nouveau = int(sel[0])
        if nouveau == self._fiche_affichee:
            return                                   # fiche déjà affichée en lecture : rien à reconstruire
        en_formulaire = self._mode_edition or self._mode_consultation
        if en_formulaire and nouveau == self.patient_courant:
            return                                   # même patient : on garde le formulaire
        if en_formulaire and not self._confirmer_abandon():
            if self.patient_courant and str(self.patient_courant) in self.liste.get_children():
                self.liste.selection_set(str(self.patient_courant))   # on reste sur le patient en cours
            return
        self.charger_patient_fiche()

    def _fermer(self):
        """Fermeture de la fenêtre : confirmation si saisie en cours, puis sauvegarde automatique.
        Pendant une opération longue (sauvegarde, restauration, copie), la fermeture est différée :
        elle reprend à la fin de l'opération (voir _executer_tache)."""
        if taches.tache_en_cours(self):
            self._fermeture_demandee = True
            return
        if not self._confirmer_abandon():
            return
        if self._sauvegarde_necessaire(config.INTERVALLE_SAUVEGARDE_HEURES):
            self._lancer_sauvegarde_auto(self._fermer_apres_sauvegarde)
            return
        self.destroy()

    def _fermer_apres_sauvegarde(self, reussie):
        self._fermeture_demandee = False       # un 2e clic sur « fermer » pendant la sauvegarde ne compte pas
        if not reussie and not messagebox.askyesno(
                "Sauvegarde impossible",
                "La sauvegarde automatique a échoué (détails dans le journal d'erreurs).\n\n"
                "Fermer PodoGest quand même ?", icon="warning"):
            return
        self.destroy()

    def _executer_tache(self, texte, fonction, quand_fini):
        """Lance une opération longue en arrière-plan (ui/taches.py). `quand_fini(ok, valeur)` est
        appelée sur le fil de l'interface ; ensuite, une fermeture demandée entre-temps est reprise."""
        def fini(ok, valeur):
            try:
                quand_fini(ok, valeur)
            finally:
                if self._fermeture_demandee:
                    self._fermeture_demandee = False
                    try:
                        self.after_idle(self._fermer)
                    except tk.TclError:          # fenêtre déjà fermée
                        pass
        return taches.lancer(self, texte, fonction, fini)

    def afficher_accueil(self):
        if not self._confirmer_abandon():
            return
        self._masquer_vues(sauf=self.cadre_accueil)
        self.cadre_accueil.pack(fill="both", expand=True)
        self._vue = "accueil"

    def ouvrir_workspace(self, nom_onglet="Patients"):
        if not self._confirmer_abandon():
            return
        self._masquer_vues(sauf=self.cadre_workspace)
        self.cadre_workspace.pack(fill="both", expand=True)
        self._vue = "workspace"

        self.onglets.set(nom_onglet)
        self.rafraichir_liste()
        self.rafraichir_historique()
        if nom_onglet == "Consultations":
            self.rafraichir_consultations()
        else:
            self._afficher_panneau_onglet(nom_onglet)

    def _basculer_mode_sombre(self, var_source=None):
        """Applique le mode choisi par la case que l'utilisateur vient de cliquer."""
        var_source = var_source or self.var_mode_sombre_accueil
        self.appliquer_mode_sombre(var_source.get())

    def appliquer_mode_sombre(self, val):
        """Applique le mode clair/sombre à toute l'application et le mémorise."""
        val = bool(val)
        self.var_mode_sombre_accueil.set(val)
        self.var_mode_sombre_workspace.set(val)
        self._mode_sombre = val
        ctk.set_appearance_mode("Dark" if val else "Light")
        self._rafraichir_style_liste()
        reglages.ecrire(mode_sombre=val)
        if self.panneau_parametres is not None:
            self.panneau_parametres.choix_mode.set("Sombre" if val else "Clair")

    def definir_dossier_sortie(self, dossier):
        """Dossier où sont écrits les documents générés (mémorisé entre deux lancements)."""
        self.dossier_sortie = dossier
        reglages.ecrire(dossier_sortie=dossier)

    def _rafraichir_style_liste(self):
        style = ttk.Style(self)
        if self._mode_sombre:
            style.configure("Podo.Treeview", background="#22252d", fieldbackground="#22252d",
                            foreground="#edf0f7", rowheight=32, borderwidth=0,
                            font=(FONT_FAMILY, 10))
            style.configure("Podo.Treeview.Heading", background="#303541", foreground="#a4aaba",
                            font=(FONT_FAMILY, 9, "bold"), borderwidth=0, relief="flat", padding=(8, 6))
            style.map("Podo.Treeview", background=[("selected", "#7c91ff")], foreground=[("selected", "white")])
            style.map("Podo.Treeview.Heading", background=[("active", "#3b414f")])
        else:
            self._style_liste()

    def _style_liste(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Podo.Treeview", background="#ffffff", fieldbackground="#ffffff", foreground="#1f2430",
                        rowheight=32, borderwidth=0, font=(FONT_FAMILY, 10))
        style.configure("Podo.Treeview.Heading", background="#eceef6", foreground="#6b7280",
                        font=(FONT_FAMILY, 9, "bold"), borderwidth=0, relief="flat", padding=(8, 6))
        style.map("Podo.Treeview", background=[("selected", "#4f6df5")], foreground=[("selected", "white")])
        style.map("Podo.Treeview.Heading", background=[("active", "#dde0ee")])
        style.layout("Podo.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    def _bouton(self, parent, texte, commande, couleur=ACCENT, survol=ACCENT_HOVER, texte_couleur="white", **kw):
        return ctk.CTkButton(parent, text=texte, command=commande, fg_color=couleur, hover_color=survol,
                             text_color=texte_couleur, font=self.polices["gras"], height=36,
                             corner_radius=8, **kw)

    # ------------------------------------------------------------------ Onglet Patients : Fiche, Édition & Consultation
    @staticmethod
    def _placer_champs(items, ligne=0, colonnes=2, ecart=8, pady=(0, 8)):
        """Place des ChampUI dans une grille à 2 colonnes (les champs « large » prennent toute la largeur)."""
        col = 0
        for ui in items:
            if ui.champ.large or colonnes == 1:
                if col != 0:
                    ligne += 1
                    col = 0
                ui.cadre.grid(row=ligne, column=0, columnspan=2, sticky="ew", padx=0, pady=pady)
                ligne += 1
            else:
                ui.cadre.grid(row=ligne, column=col, columnspan=1, sticky="ew",
                              padx=(0, ecart) if col == 0 else (ecart, 0), pady=pady)
                col += 1
                if col == 2:
                    col = 0
                    ligne += 1
        return ligne

    @staticmethod
    def _nom_complet_patient(patient):
        civilite = patient.get("civilite") or ""
        nom = (patient.get("nom") or "").upper()
        prenom = patient.get("prenom") or ""
        return f"{civilite} {nom} {prenom}".strip()

    @staticmethod
    def _libelle_patient(p):
        """Libellé d'un patient dans une liste déroulante. Le n° le rend unique (homonymes)."""
        nom = f"{p.get('nom') or ''} {p.get('prenom') or ''}".strip()
        return f"{nom}  —  {CATEGORIES.get(p.get('categorie'), '')}  (n° {p['id']})"

    def _construire_patients(self, tab):
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        gauche = ctk.CTkFrame(tab, width=310, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=12)
        gauche.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        gauche.grid_propagate(False)
        gauche.grid_columnconfigure(0, weight=1)
        gauche.grid_rowconfigure(3, weight=1)

        titre_liste = ctk.CTkLabel(gauche, text="Patients", font=self.polices["gras"], text_color=TEXT,
                                   anchor="w")
        titre_liste.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))

        self.saisie_recherche = ctk.CTkEntry(
            gauche, placeholder_text="Rechercher un nom, un téléphone…", height=34, corner_radius=8,
            border_color=BORDER, fg_color=CARD, text_color=TEXT, font=self.polices["texte"])
        self.saisie_recherche.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))
        self.saisie_recherche.bind("<KeyRelease>", lambda e: self._temporiser_recherche(
            "patients", self.saisie_recherche, lambda: self.rafraichir_liste(recharger_fiche=False)))

        self.filtre = ctk.CTkSegmentedButton(
            gauche, values=["Tous"] + list(CATEGORIES.values()),
            command=lambda v: self.rafraichir_liste(recharger_fiche=False),
            selected_color=SELECTED, selected_hover_color=SELECTED_HOVER, unselected_color=NEUTRAL,
            unselected_hover_color=NEUTRAL_HOVER, fg_color=NEUTRAL, text_color=TEXT,
            font=self.polices["label"])
        self.filtre.set("Tous")
        self.filtre.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 8))

        zone_liste = ctk.CTkFrame(gauche, fg_color=CARD)
        zone_liste.grid(row=3, column=0, sticky="nsew", padx=8, pady=(0, 8))
        zone_liste.grid_columnconfigure(0, weight=1)
        zone_liste.grid_rowconfigure(0, weight=1)
        self.liste = ttk.Treeview(zone_liste, style="Podo.Treeview", columns=("nom", "cat"),
                                  show="headings", selectmode="browse")
        self.liste.heading("nom", text="Nom", anchor="w")
        self.liste.heading("cat", text="Catégorie", anchor="w")
        self.liste.column("nom", anchor="w", stretch=True, width=150)
        self.liste.column("cat", anchor="w", stretch=False, width=110)
        activer_tri(self.liste, {"nom": "texte", "cat": "texte"})
        asc = ctk.CTkScrollbar(zone_liste, command=self.liste.yview)
        self.liste.configure(yscrollcommand=asc.set)
        self.liste.grid(row=0, column=0, sticky="nsew")
        asc.grid(row=0, column=1, sticky="ns")
        self.liste.bind("<<TreeviewSelect>>", lambda e: self._selection_changee())
        # Désélection : clic sur le patient déjà sélectionné, ou Échap (et clic sur le titre, plus bas)
        self.liste.bind("<Button-1>", self._clic_liste_patients)
        self.liste.bind("<Escape>", lambda e: self.deselectionner_patient())

        barre = ctk.CTkFrame(gauche, fg_color=CARD)
        barre.grid(row=4, column=0, sticky="ew", padx=12, pady=(0, 12))
        barre.grid_columnconfigure(0, weight=1)
        self._bouton(barre, "Supprimer le patient", self.supprimer_patient, ERROR, ERROR_HOVER).grid(row=0, column=0, sticky="ew")
        # Désélection aussi par un clic dans la bande au-dessus de la recherche (titre « Patients » et ses
        # marges), et nulle part ailleurs dans la colonne (choix du développeur).
        for zone in (gauche, titre_liste):
            zone.bind("<Button-1>", self._clic_haut_colonne_patients, add="+")

        # Panneau de droite : FICHE PATIENT (Lecture, Édition & Consultation)
        self.droite = ctk.CTkFrame(tab, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=12)
        self.droite.grid(row=0, column=1, sticky="nsew")
        self.droite.grid_columnconfigure(0, weight=1)
        self.droite.grid_rowconfigure(1, weight=1)

        self.haut_fiche = ctk.CTkFrame(self.droite, fg_color=CARD)
        self.haut_fiche.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 10))
        self.haut_fiche.grid_columnconfigure(0, weight=1)

        self.titre_fiche = ctk.CTkLabel(self.haut_fiche, text="Sélectionnez un patient dans la liste", font=self.polices["titre"], text_color=TEXT, anchor="w")
        self.titre_fiche.grid(row=0, column=0, sticky="w")

        self.btn_fichiers = ctk.CTkButton(
            self.haut_fiche, text="📁  Fichiers", width=110, height=34, command=self.ouvrir_fichiers,
            fg_color=NEUTRAL, hover_color=NEUTRAL_HOVER, text_color=TEXT, font=self.polices["gras"],
            corner_radius=8)
        self.btn_fichiers.grid(row=0, column=1, sticky="e", padx=(10, 0))
        self.btn_fichiers.grid_remove()

        self.zone_contenu_fiche = ctk.CTkScrollableFrame(self.droite, fg_color=CARD)
        self.zone_contenu_fiche.grid(row=1, column=0, sticky="nsew", padx=12, pady=0)
        self.zone_contenu_fiche.grid_columnconfigure(0, weight=1)
        self._installer_defilement_centralise(self.zone_contenu_fiche)

        # Barre d'actions en bas de la fiche
        self.bas_fiche = ctk.CTkFrame(self.droite, fg_color=CARD)
        self.bas_fiche.grid(row=2, column=0, sticky="ew", padx=20, pady=16)

        # Fiches Word : un menu « Documents » (compact) ; une fiche n'est proposée que s'il existe
        # une consultation du type correspondant.
        self._types_consultation = set()
        self.btn_gen_word = self._bouton(self.bas_fiche, "📄  Documents ▾", self._menu_fiches,
                                         NEUTRAL, NEUTRAL_HOVER, TEXT)
        self.btn_edit_toggle = self._bouton(self.bas_fiche, "✏️  Modifier la fiche", self.activer_mode_edition, ACCENT, ACCENT_HOVER)
        self.btn_nouvelle_cons = self._bouton(self.bas_fiche, "➕  Nouvelle consultation", self.ouvrir_formulaire_consultation, SUCCESS, "#247a47")
        # Même écran que la carte « Nouveau patient » de l'accueil (confirmation si une saisie est en cours)
        self.btn_nouveau_patient = self._bouton(self.bas_fiche, "👤  Nouveau patient", self.ouvrir_creation_patient,
                                                NEUTRAL, NEUTRAL_HOVER, TEXT)
        # Barre de la fiche en lecture, dans cet ordre (choix du développeur)
        self._boutons_lecture = (self.btn_gen_word, self.btn_edit_toggle, self.btn_nouvelle_cons,
                                 self.btn_nouveau_patient)
        self._afficher_boutons_lecture(True)

        # Boutons visibles en mode édition ou consultation
        self.btn_annuler_edit = self._bouton(self.bas_fiche, "Annuler", self.annuler_edition, NEUTRAL, NEUTRAL_HOVER, TEXT)
        self.btn_sauver_edit = self._bouton(self.bas_fiche, "💾  Enregistrer les modifications", self.enregistrer_modification_fiche, SUCCESS, "#247a47")
        self.btn_sauver_cons = self._bouton(self.bas_fiche, "💾  Valider la consultation", self.enregistrer_consultation, SUCCESS, "#247a47")
        self.btn_retour_fiche = self._bouton(self.bas_fiche, "←  Retour à la fiche", self.fermer_fichiers, NEUTRAL, NEUTRAL_HOVER, TEXT)

    def _afficher_boutons_lecture(self, visibles):
        """Boutons de la fiche en lecture (Documents, Modifier la fiche, Nouvelle consultation, Nouveau patient) :
        affichés dans cet ordre, ou retirés (formulaire ou fichiers ouverts)."""
        for bouton in self._boutons_lecture:
            bouton.pack_forget()
        if visibles:
            dernier = self._boutons_lecture[-1]
            for bouton in self._boutons_lecture:
                bouton.pack(side="left", padx=(0, 0 if bouton is dernier else 10))

    def _carte_fiche(self, titre):
        """Crée une carte titrée et repliable dans la fiche ; retourne son corps (là où l'on met le contenu)."""
        carte = SectionRepliable(self.zone_contenu_fiche, titre.upper(), self.polices, fg_color=BG)
        carte.pack(fill="x", padx=4, pady=8)
        return carte.corps

    def _afficher_valeurs(self, cadre, champs, valeurs):
        """Affiche en lecture (libellé / valeur) les champs renseignés. Retourne leur nombre."""
        grille = CadreLeger(cadre, BG)          # cadres structurels : tk.Frame léger (même rendu)
        grille.pack(fill="x", padx=14, pady=(0, 10))
        grille.grid_columnconfigure((0, 1), weight=1, uniform="f_col")

        renseignes = [c for c in champs
                      if c.type != "tableau" and str(valeurs.get(c.cle) or "").strip()]
        if not renseignes:
            ctk.CTkLabel(grille, text="Aucune information renseignée dans cette section.",
                         font=self.polices["texte"], text_color=MUTED
                         ).grid(row=0, column=0, sticky="w", pady=4)
            return 0

        for idx, champ in enumerate(renseignes):
            r, col = divmod(idx, 2)
            item = CadreLeger(grille, BG)
            item.grid(row=r, column=col, sticky="ew", padx=6, pady=4)
            ctk.CTkLabel(item, text=champ.libelle, font=self.polices["label"],
                         text_color=MUTED, anchor="w").pack(anchor="w")
            ctk.CTkLabel(item, text=str(valeurs.get(champ.cle)), font=self.polices["texte"],
                         text_color=TEXT, anchor="w", wraplength=350, justify="left").pack(anchor="w")
        return len(renseignes)

    def charger_patient_fiche(self):
        self._fiche_affichee = None
        self._fermer_panneau_fichiers()         # masque aussi le formulaire de consultation (conservé)
        self._mode_edition = False
        self._mode_consultation = False

        self.btn_annuler_edit.pack_forget()
        self.btn_sauver_edit.pack_forget()
        self.btn_sauver_cons.pack_forget()
        self._afficher_boutons_lecture(True)

        sel = self.liste.selection()
        if not sel:
            self._maj_boutons_fiches([])
            return

        pid = int(sel[0])
        patient = lire_patient(pid)
        if not patient:
            self._maj_boutons_fiches([])
            return

        self.patient_courant = pid
        self.btn_fichiers.grid()

        for widget in self.zone_contenu_fiche.winfo_children():
            widget.destroy()

        cat_nom = CATEGORIES.get(patient.get("categorie") or "soins", "")
        self.titre_fiche.configure(text=f"{self._nom_complet_patient(patient)}  —  [{cat_nom}]")

        consultations = lister_consultations_patient(pid)
        # Les consultations sont triées de la plus récente à la plus ancienne.
        derniere = consultations[0] if consultations else None
        self._maj_boutons_fiches(consultations)

        # La fiche ne contient que les données du patient (saisies une fois, à la création).
        # Le contenu des visites (motif, soins, bilan biomécanique…) est dans les consultations.
        sections_fiche = [sec for sec in SECTIONS if sec.portee == "patient"]
        section_identite = next((s for s in sections_fiche if s.titre.casefold() == "identité"), None)

        BarreSections(self.zone_contenu_fiche, self.polices, self.zone_contenu_fiche).pack(
            anchor="e", padx=8, pady=(0, 0))

        # 1. Identité
        if section_identite is not None:
            cadre = self._carte_fiche(section_identite.titre)
            self._afficher_valeurs(cadre, section_identite.champs, patient)

        # 2. Dernière consultation
        if derniere:
            cadre = self._carte_fiche("Dernière consultation")
            cat_brute = derniere.get("categorie") or ""
            cat_derniere_nom = CATEGORIES.get(cat_brute, cat_brute)
            motif_derniere = derniere.get("motif") or "Non spécifié"
            ctk.CTkLabel(cadre, text=f"Date : {derniere.get('date_consultation') or 'Date inconnue'}",
                         font=self.polices["gras"], text_color=TEXT).pack(anchor="w", padx=14, pady=(6, 2))
            ctk.CTkLabel(cadre, text=f"Type : {cat_derniere_nom}", font=self.polices["texte"],
                         text_color=TEXT).pack(anchor="w", padx=14, pady=2)
            ctk.CTkLabel(cadre, text=f"Motif : {motif_derniere}", font=self.polices["texte"],
                         text_color=TEXT, wraplength=700, justify="left").pack(anchor="w", padx=14, pady=(2, 10))
            if not derniere["a_paiement"]:
                self._marqueur_paiement_manquant(cadre, side="top", anchor="w", padx=14, pady=(0, 10))
            self._rendre_cliquable(cadre, lambda c=derniere: self.ouvrir_details_consultation(c))

        # 3. Clinique, Bilan médical…
        for sec in sections_fiche:
            if sec is section_identite:
                continue
            cadre = self._carte_fiche(sec.titre)
            self._afficher_valeurs(cadre, sec.champs, patient)

        # 3 bis. Données de visite enregistrées sur la fiche par d'anciennes versions
        # (conservées en base ; sans cette carte elles ne seraient plus visibles).
        champs_anciens = [c for sec in SECTIONS if sec.portee == "consultation" for c in sec.champs]
        if any(c.type != "tableau" and str(patient.get(c.cle) or "").strip() for c in champs_anciens):
            cadre = self._carte_fiche("Données antérieures de la fiche")
            self._afficher_valeurs(cadre, champs_anciens, patient)

        # 4. Documents et fichiers joints : résumé ; le détail (dossiers « Documents générés » et « Autres »)
        #    est dans la fenêtre des fichiers, ouverte par le bouton ou par un clic sur la carte.
        nb_docs = len(lister_documents_generes(pid))
        nb_dossiers, nb_fichiers = stockage.resume_autres(pid)
        cadre_f = self._carte_fiche("Documents et fichiers joints")
        ligne_f = CadreLeger(cadre_f, BG)
        ligne_f.pack(fill="x", padx=14, pady=(0, 10))
        if not (nb_dossiers or nb_fichiers):
            autres = "aucun"
        elif not nb_dossiers:
            autres = f"{nb_fichiers} fichier(s)"
        else:
            autres = f"{nb_fichiers} fichier(s) dans {nb_dossiers} dossier(s)"
        resume = f"{stockage.DOSSIER_DOCS_GENERES} : {nb_docs}     ·     {stockage.DOSSIER_AUTRES} : {autres}"
        etiquette_f = ctk.CTkLabel(ligne_f, text=resume, font=self.polices["texte"],
                                   text_color=TEXT if (nb_docs or nb_fichiers) else MUTED)
        etiquette_f.pack(side="left")
        self._bouton(ligne_f, "📁  Ouvrir", self.ouvrir_fichiers, NEUTRAL, NEUTRAL_HOVER, TEXT,
                     width=110).pack(side="right")
        self._rendre_cliquable(cadre_f, self.ouvrir_fichiers)       # clic sur la carte = ouvrir
        self._rendre_cliquable(etiquette_f, self.ouvrir_fichiers)

        # 5. Historique des consultations
        if consultations:
            cadre_cons = self._carte_fiche("Historique des consultations (cliquez pour consulter)")
            for cons in consultations:
                b_item = ctk.CTkFrame(cadre_cons, fg_color=CARD, corner_radius=6,
                                      border_width=1, border_color=BORDER)
                b_item.pack(fill="x", padx=12, pady=6)
                cat_brute = cons.get("categorie") or ""
                cat_nom_c = CATEGORIES.get(cat_brute, cat_brute)
                if not cons["a_paiement"]:
                    self._marqueur_paiement_manquant(b_item, side="right", padx=10)
                ctk.CTkLabel(
                    b_item,
                    text=(f"Consultation du {cons.get('date_consultation')} "
                          f"[{cat_nom_c}] — Motif : {cons.get('motif') or 'Non spécifié'}"),
                    font=self.polices["gras"], text_color=TEXT, cursor="hand2",
                    wraplength=700, justify="left",
                ).pack(anchor="w", padx=10, pady=10)
                self._rendre_cliquable(b_item, lambda c=cons: self.ouvrir_details_consultation(c))

        self._installer_defilement_centralise(self.zone_contenu_fiche)
        self._fiche_affichee = pid

    def _marqueur_paiement_manquant(self, parent, **placement):
        """Marqueur rouge d'une consultation sans paiement. Le statut vient de la base (`a_paiement`,
        calculé à chaque chargement de la fiche) : il disparaît dès que le paiement est enregistré."""
        ctk.CTkLabel(parent, text="● Paiement manquant", font=self.polices["gras"],
                     text_color=ERROR).pack(**placement)

    def _rendre_cliquable(self, widget, commande):
        """Rend un widget et ses enfants interactifs au clic."""
        widget.configure(cursor="hand2")
        widget.bind("<Button-1>", lambda e: commande())
        for enfant in widget.winfo_children():
            enfant.configure(cursor="hand2")
            enfant.bind("<Button-1>", lambda e: commande())

    def ouvrir_details_consultation(self, cons):
        """Ouvre une fenêtre modale affichant les détails d'une consultation."""

        dialog = ctk.CTkToplevel(self)
        dialog.title(
            f"Détails de la consultation du "
            f"{cons.get('date_consultation', '')}"
        )
        dialog.geometry("850x700")
        dialog.minsize(650, 500)
        dialog.configure(fg_color=BG)
        dialog.grab_set()

        cadre = self._zone_defilante_temporaire(
            dialog,
            dialog,
            fg_color=CARD,
            corner_radius=10,
            border_width=1,
            border_color=BORDER,
        )
        cadre.pack(fill="both", expand=True, padx=20, pady=20)
        cadre.grid_columnconfigure(0, weight=1)

        cat_c = cons.get("categorie") or "soins"
        cat_nom_c = CATEGORIES.get(cat_c, "")

        ctk.CTkLabel(
            cadre,
            text=(
                f"Consultation du {cons.get('date_consultation', '')} "
                f"[{cat_nom_c}]"
            ),
            font=self.polices["titre"],
            text_color=TEXT,
        ).pack(anchor="w", padx=15, pady=(15, 10))

        BarreSections(cadre, self.polices, cadre).pack(anchor="e", padx=15, pady=(0, 0))
        corps_paiement = self._section_paiement_details(cadre, cons)
        # Rubrique « Paiement » relue si un paiement change pendant que la fenêtre est ouverte (attestation…)
        self._details_ouverts[dialog] = (cons.get("id"), corps_paiement)

        def oublier(event, d=dialog):
            if event.widget is d:
                self._details_ouverts.pop(d, None)
        dialog.bind("<Destroy>", oublier, add=True)

        donnees = cons.get("donnees", {}) or {}

        # Champs reconnus comme tableaux biomécaniques.
        cles_tableaux = {
            "palpation",
            "prises_mesures",
            "examen_morphostatique",
            "souplesse_musculaire",
        }

        for cle, val in donnees.items():
            # Ignore les champs vides (et l'identité copiée par d'anciennes versions).
            if val is None or val == "" or cle in ("civilite", "nom", "prenom"):
                continue

            libelle = LIBELLE_PAR_CLE.get(cle, cle)

            bloc_rubrique = SectionRepliable(cadre, libelle, self.polices, fg_color=CARD, bordure=False,
                                             police="label", padx_titre=10, pady_titre=(8, 6))
            bloc_rubrique.pack(fill="x", padx=15, pady=7)
            section = bloc_rubrique.corps

            # Affichage structuré des tableaux biomécaniques.
            if cle in cles_tableaux and isinstance(val, dict):
                from config import SECTIONS

                champ_config = next(
                    (
                        champ
                        for sec in SECTIONS
                        for champ in sec.champs
                        if champ.cle == cle
                    ),
                    None,
                )

                if champ_config:
                    colonnes = champ_config.colonnes
                    lignes = champ_config.lignes

                    # Tableau en widgets NATIFS (cadre, en-têtes et cellules) : jusqu'à ≈ 120 libellés
                    # qui ne se redessinent plus au redimensionnement (audit, point M1).
                    conteneur_table = CadreLeger(section, CARD)
                    conteneur_table.pack(
                        fill="x",
                        expand=True,
                        padx=8,
                        pady=(0, 10),
                    )

                    # En-têtes.
                    for j, titre_colonne in enumerate(colonnes):
                        conteneur_table.grid_columnconfigure(
                            j,
                            weight=3 if j == 0 else 2,
                            uniform=f"details_{cle}",
                        )

                        LibelleLeger(
                            conteneur_table,
                            titre_colonne,
                            self.polices["label"],
                            couleur=ACCENT,
                            fond=CARD,
                            wraplength=180,
                            justify="left",
                            anchor="w",
                        ).grid(
                            row=0,
                            column=j,
                            sticky="nsew",
                            padx=5,
                            pady=6,
                        )

                    # Lignes de données.
                    for i, nom_ligne in enumerate(lignes, start=1):
                        LibelleLeger(
                            conteneur_table,
                            nom_ligne,
                            self.polices["texte"],
                            couleur=TEXT,
                            fond=CARD,
                            wraplength=220,
                            justify="left",
                            anchor="w",
                        ).grid(
                            row=i,
                            column=0,
                            sticky="nsew",
                            padx=5,
                            pady=5,
                        )

                        valeurs_ligne = val.get(nom_ligne, {})
                        if not isinstance(valeurs_ligne, dict):
                            valeurs_ligne = {}

                        for j, nom_colonne in enumerate(
                                colonnes[1:], start=1
                        ):
                            texte = valeurs_ligne.get(nom_colonne, "")
                            texte = str(texte or "").strip()

                            LibelleLeger(
                                conteneur_table,
                                texte if texte else "—",
                                self.polices["texte"],
                                couleur=TEXT if texte else MUTED,
                                fond=CARD,
                                wraplength=180,
                                justify="left",
                                anchor="w",
                            ).grid(
                                row=i,
                                column=j,
                                sticky="nsew",
                                padx=5,
                                pady=5,
                            )

                else:
                    ctk.CTkLabel(
                        section,
                        text=str(val),
                        font=self.polices["texte"],
                        text_color=TEXT,
                        wraplength=700,
                        justify="left",
                    ).pack(anchor="w", padx=10, pady=(0, 10))

            # Affichage classique pour les autres champs.
            elif not isinstance(val, dict):
                texte = str(val).strip()

                if texte:
                    ctk.CTkLabel(
                        section,
                        text=texte,
                        font=self.polices["texte"],
                        text_color=TEXT,
                        wraplength=740,
                        justify="left",
                        anchor="w",
                    ).pack(anchor="w", padx=10, pady=(0, 10))

            # Les dictionnaires non reconnus ne sont pas affichés
            # sous forme de texte brut.

        # Documents Word de cette consultation (attestations, rapport selon son type)
        docs = documents_consultation(cat_c)
        if docs:
            barre_docs = ctk.CTkFrame(dialog, fg_color=BG)
            barre_docs.pack(pady=(0, 8))
            for cle in docs:
                self._bouton(
                    barre_docs, "📄  " + DOCUMENTS[cle]["bouton"],
                    lambda c=cle: self._dialogue_document(c, cons),
                    NEUTRAL, NEUTRAL_HOVER, TEXT,
                ).pack(side="left", padx=4)

        btn_fermer = ctk.CTkButton(
            dialog,
            text="Fermer",
            command=dialog.destroy,
            fg_color=NEUTRAL,
            hover_color=NEUTRAL_HOVER,
            text_color=TEXT,
            font=self.polices["gras"],
            height=36,
            corner_radius=8,
        )
        btn_fermer.pack(pady=(0, 20))

    def _section_paiement_details(self, cadre, cons):
        """Rubrique « Paiement » du récapitulatif d'une consultation, d'après la base. Retourne son corps
        (relu par _remplir_paiement_details)."""
        bloc_paiement = SectionRepliable(cadre, "Paiement", self.polices, fg_color=CARD, bordure=False,
                                         police="label", padx_titre=10, pady_titre=(8, 6))
        bloc_paiement.pack(fill="x", padx=15, pady=7)
        self._remplir_paiement_details(bloc_paiement.corps, cons.get("id"))
        return bloc_paiement.corps

    def _remplir_paiement_details(self, section, consultation_id):
        """(Re)remplit le corps de la rubrique « Paiement » d'après la base : TOUS les paiements de la
        consultation (au plus un par type de prestation), ou le marqueur « Paiement manquant », puis le
        bouton « Ajouter un paiement » s'il reste une prestation proposée pour ce type de consultation et
        pas encore payée (toutes les prestations utilisables du catalogue, pas seulement celles du type de
        consultation : ex. semelles vendues après des soins)."""
        if not section.winfo_exists():
            return
        for enfant in section.winfo_children():
            enfant.destroy()
        paiements = lister_paiements_consultation(consultation_id)
        for paiement in paiements:
            texte = (f"{paiement['type_prestation']} — {compta.formater_prix(paiement['prix'])} — "
                     f"TVA {paiement['tva']} — {paiement['moyen']} — {compta.iso_vers_fr(paiement['date_paiement'])}")
            ctk.CTkLabel(section, text=texte, font=self.polices["texte"], text_color=TEXT, anchor="w",
                         justify="left", wraplength=740).pack(anchor="w", padx=10, pady=(0, 4))
        if not paiements:
            ctk.CTkLabel(section, text="● Paiement manquant",
                         font=self.polices["gras"], text_color=ERROR, anchor="w", justify="left",
                         wraplength=740).pack(anchor="w", padx=10, pady=(0, 4))
        cons = lire_consultation(consultation_id)
        if cons is None:
            return
        payees = {p["type_prestation"] for p in paiements}
        if any(p["disponible"] and p["libelle"] not in payees for p in lister_prestations()):
            self._bouton(section, "＋  Ajouter un paiement",
                         lambda: self._ajouter_paiement_consultation(consultation_id),
                         NEUTRAL, NEUTRAL_HOVER, TEXT).pack(anchor="w", padx=10, pady=(6, 10))
        else:
            ctk.CTkFrame(section, fg_color=CARD, height=6).pack()   # marge basse sans bouton

    def _ajouter_paiement_consultation(self, consultation_id):
        """« Ajouter un paiement » (détails d'une consultation) : saisie d'un paiement pour une prestation pas
        encore payée (DialogueRegularisation, même validation que la régularisation). Le menu propose toutes
        les prestations utilisables, celles du type de consultation d'abord ; celles déjà payées sont relues
        en base à l'ouverture et retirées."""
        from .comptabilite import DialogueRegularisation
        cons = lire_consultation(consultation_id)
        patient = lire_patient(cons["patient_id"]) if cons else None
        if cons is None or patient is None:
            return
        cons = {**cons, "nom_patient": patient.get("nom") or "", "prenom_patient": patient.get("prenom") or ""}
        payees = tuple(p["type_prestation"] for p in lister_paiements_consultation(consultation_id))
        return DialogueRegularisation(self, None, cons, prestations_exclues=payees, toutes_prestations=True)

    # Formulaires de consultation (fiche et écran indépendant) : les sections de TOUS les types sont
    # construites une seule fois, puis affichées ou masquées selon le type (comme l'écran de création).
    # Règle : un champ masqué est toujours vide. Changer de type perd donc la saisie propre à l'ancien
    # type (comportement historique) et conserve les champs communs (section « Consultation »).
    def _construire_sections_consultation(self, parent):
        """Construit dans `parent` toutes les sections de consultation (communes, Soins, Biomécanique).
        Retourne [{"cadre", "categorie", "saisies": {cle: ChampUI}}], dans l'ordre de SECTIONS.
        (Clinique et Bilan médical n'en font pas partie : ils sont saisis une seule fois, à la création
        du patient.)"""
        sections = []
        for i, sec in enumerate(s for s in SECTIONS if s.portee == "consultation"):
            cadre = SectionRepliable(parent, sec.titre.upper(), self.polices, fg_color=BG)
            grille = ctk.CTkFrame(cadre.corps, fg_color=BG)
            grille.pack(fill="x", padx=14, pady=(0, 10))
            grille.grid_columnconfigure((0, 1), weight=1, uniform=f"cons_{i}")

            saisies = {}
            for champ in sec.champs:
                saisies[champ.cle] = ChampUI(grille, champ, self.polices)
            self._placer_champs(list(saisies.values()), ligne=0, ecart=6, pady=4)
            sections.append({"cadre": cadre, "categorie": sec.categorie, "saisies": saisies})
        return sections

    @staticmethod
    def _afficher_sections_consultation(sections, categorie, vider_tout=False):
        """Affiche les sections du type `categorie` (dépliées, comme des sections neuves) et masque les
        autres en VIDANT leurs champs. `vider_tout` : vide aussi les champs affichés (formulaire vierge).
        Retourne {cle: ChampUI} limité aux champs affichés, dans l'ordre de sections_consultation()."""
        saisies, precedente = {}, None
        for sec in sections:
            visible = sec["categorie"] in (None, categorie)
            if not visible or vider_tout:
                for ui in sec["saisies"].values():
                    ui.clear()
            if not visible:
                sec["cadre"].pack_forget()
                continue
            sec["cadre"].definir(True)
            if precedente is None:
                sec["cadre"].pack(fill="x", padx=0, pady=8)
            else:
                sec["cadre"].pack(fill="x", padx=0, pady=8, after=precedente)
            precedente = sec["cadre"]
            saisies.update(sec["saisies"])
        return saisies

    def _construire_formulaire_consultation_fiche(self):
        """Première ouverture : construit le formulaire de la fiche dans une zone SŒUR de la zone de
        lecture (même place dans `self.droite`). charger_patient_fiche() ne fait que la masquer."""
        zone = ctk.CTkScrollableFrame(self.droite, fg_color=CARD)
        zone.grid_columnconfigure(0, weight=1)

        cadre_form = ctk.CTkFrame(zone, fg_color=CARD)
        cadre_form.pack(fill="x", padx=4, pady=6)

        ctk.CTkLabel(cadre_form, text="NOUVELLE CONSULTATION", font=self.polices["titre"],
                     text_color=ACCENT).pack(anchor="w", pady=(0, 4))
        self.libelle_patient_consultation_fiche = ctk.CTkLabel(
            cadre_form, text="", font=self.polices["gras"], text_color=TEXT)
        self.libelle_patient_consultation_fiche.pack(anchor="w", pady=(0, 8))

        ligne_type = ctk.CTkFrame(cadre_form, fg_color=CARD)
        ligne_type.pack(anchor="w", pady=(0, 8))
        ctk.CTkLabel(ligne_type, text="Type de consultation :", font=self.polices["gras"],
                     text_color=TEXT).pack(side="left", padx=(0, 10))
        self.choix_type_consultation_fiche = ctk.CTkSegmentedButton(
            ligne_type, values=list(CATEGORIES.values()),
            command=self._changer_type_consultation_fiche,
            selected_color=SELECTED, selected_hover_color=SELECTED_HOVER,
            unselected_color=NEUTRAL, unselected_hover_color=NEUTRAL_HOVER,
            fg_color=NEUTRAL, text_color=TEXT, font=self.polices["gras"], height=34
        )
        self.choix_type_consultation_fiche.pack(side="left")
        BarreSections(ligne_type, self.polices, zone).pack(side="left", padx=(24, 0))

        self.zone_champs_consultation = ctk.CTkFrame(cadre_form, fg_color=CARD)
        self.zone_champs_consultation.pack(fill="x")
        self.sections_consultation_fiche = self._construire_sections_consultation(self.zone_champs_consultation)

        self.bloc_paiement_fiche = BlocPaiement(cadre_form, self.polices, "soins")
        self.bloc_paiement_fiche.pack(fill="x", pady=(8, 4))
        self._installer_defilement_centralise(zone)       # une fois : les widgets ne sont plus recréés
        self.zone_consultation_fiche = zone

    def ouvrir_formulaire_consultation(self):
        if not self.patient_courant:
            return

        patient = lire_patient(self.patient_courant)
        if not patient:
            return

        if self.zone_consultation_fiche is None:
            self._construire_formulaire_consultation_fiche()

        self._mode_consultation = True
        self._fiche_affichee = None
        self.btn_fichiers.grid_remove()

        self._afficher_boutons_lecture(False)
        self.btn_sauver_cons.pack(side="left", padx=(0, 10))
        self.btn_annuler_edit.pack(side="left")

        # Type par défaut : celui de la dernière consultation, sinon la catégorie du patient
        consultations = lister_consultations_patient(self.patient_courant)
        precedente = consultations[0].get("categorie") if consultations else None
        cat = precedente or patient.get("categorie") or "soins"
        self.cat_consultation_fiche = cat if cat in CATEGORIES else "soins"

        # Formulaire vierge : champs vidés (pas recréés), sections dépliées, paiement prérempli.
        self.libelle_patient_consultation_fiche.configure(text=f"Patient : {self._nom_complet_patient(patient)}")
        self.choix_type_consultation_fiche.set(CATEGORIES[self.cat_consultation_fiche])
        self.saisies_consultation = self._afficher_sections_consultation(
            self.sections_consultation_fiche, self.cat_consultation_fiche, vider_tout=True)
        self.bloc_paiement_fiche.definir(True)
        self.bloc_paiement_fiche.reinitialiser(self.cat_consultation_fiche)

        # Le formulaire prend la place de la zone de lecture (qui n'est pas détruite ici).
        self.zone_contenu_fiche.grid_remove()
        self.zone_consultation_fiche.grid(row=1, column=0, sticky="nsew", padx=12, pady=0)
        self.zone_consultation_fiche._parent_canvas.yview_moveto(0)
        self._base_consultation = self._valeurs(self.saisies_consultation)

    def _changer_type_consultation_fiche(self, libelle):
        """Change le type de consultation : les champs communs sont gardés, ceux de l'ancien type vidés."""
        for cle, lib in CATEGORIES.items():
            if lib == libelle:
                self.cat_consultation_fiche = cle
                break
        self.saisies_consultation = self._afficher_sections_consultation(
            self.sections_consultation_fiche, self.cat_consultation_fiche)
        if self.bloc_paiement_fiche is not None:
            self.bloc_paiement_fiche.definir_categorie(self.cat_consultation_fiche)

    def enregistrer_consultation(self):
        if not self.patient_courant:
            return

        categorie = getattr(self, "cat_consultation_fiche", "soins")
        donnees = {cle: ui.get() for cle, ui in self.saisies_consultation.items()}
        if donnees_vides(donnees):
            messagebox.showwarning("Consultation vide",
                                   "Renseignez au moins un champ avant de valider la consultation.")
            return

        ok, paiement = self._lire_paiement(self.bloc_paiement_fiche)
        if not ok:
            return

        motif = (donnees.get("motif") or "").strip() or "Consultation"
        try:
            creer_consultation(self.patient_courant, date.today().strftime("%d/%m/%Y"),
                               motif, categorie, donnees, paiement=paiement)
        except Exception as exc:
            journaliser_exception("Échec de l'enregistrement d'une consultation", exc)
            messagebox.showerror(
                "Erreur",
                "La consultation n'a pas pu être enregistrée. Rien n'a été modifié.\n\n"
                f"Le détail technique est enregistré dans :\n{FICHIER_JOURNAL}")
            return

        messagebox.showinfo("Succès", "La consultation a été enregistrée avec succès !"
                            + self._phrase_encaissement(paiement))
        self._apres_encaissement(paiement)
        self.charger_patient_fiche()

    def activer_mode_edition(self):
        if not self.patient_courant:
            return

        patient = lire_patient(self.patient_courant)
        if not patient:
            return

        self._fermer_panneau_fichiers()          # la zone de lecture reçoit le formulaire d'édition
        self._mode_edition = True
        self._fiche_affichee = None
        self.btn_fichiers.grid_remove()
        self.saisies_edition = {}

        self._afficher_boutons_lecture(False)
        self.btn_sauver_edit.pack(side="left", padx=(0, 10))
        self.btn_annuler_edit.pack(side="left")

        for widget in self.zone_contenu_fiche.winfo_children():
            widget.destroy()

        # Seules les données de la fiche sont modifiables ici ; le contenu des visites
        # (motif, soins, bilan biomécanique) se saisit dans « Nouvelle consultation ».
        for i, sec in enumerate(s for s in SECTIONS if s.portee == "patient"):
            cadre_sec = ctk.CTkFrame(self.zone_contenu_fiche, fg_color=CARD)
            cadre_sec.pack(fill="x", padx=4, pady=6)
            cadre_sec.grid_columnconfigure((0, 1), weight=1, uniform=f"ed{i}")

            ctk.CTkLabel(cadre_sec, text=sec.titre.upper(), font=self.polices["section"],
                         text_color=ACCENT, anchor="w").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 2))
            ctk.CTkFrame(cadre_sec, height=1, fg_color=BORDER).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 8))

            items = []
            for c in sec.champs:
                ui = ChampUI(cadre_sec, c, self.polices)
                ui.set(patient.get(c.cle) or "")
                self.saisies_edition[c.cle] = ui
                items.append(ui)
            self._placer_champs(items, ligne=2)

        self._base_edition = self._valeurs(self.saisies_edition)
        self._installer_defilement_centralise(self.zone_contenu_fiche)

    def annuler_edition(self):
        if not self._confirmer_abandon():
            return
        self.charger_patient_fiche()

    def _raccourci_enregistrer(self, event=None):
        """Ctrl+S : enregistre selon l'écran réellement affiché (un écran pas encore construit n'est pas affiché)."""
        if self.cadre_creation is not None and self.cadre_creation.winfo_ismapped():
            self.enregistrer_creation()
        elif self._mode_edition:
            self.enregistrer_modification_fiche()
        elif self.cadre_nouvelle_consultation is not None and self.cadre_nouvelle_consultation.winfo_ismapped():
            self.enregistrer_nouvelle_consultation()
        elif self._mode_consultation:
            self.enregistrer_consultation()

    # ------------------------------------------------------------------ Dossiers & fichiers joints
    def ouvrir_fichiers(self):
        """Affiche le gestionnaire de dossiers et fichiers du patient sélectionné."""
        if not self.patient_courant:
            messagebox.showwarning("Attention", "Veuillez sélectionner un patient dans la liste.")
            return
        patient = lire_patient(self.patient_courant)
        if not patient:
            return

        self._fermer_panneau_fichiers()
        self._mode_fichiers = True
        self._fiche_affichee = None
        self._afficher_boutons_lecture(False)
        self.btn_retour_fiche.pack(side="left")
        self.btn_fichiers.grid_remove()

        self.titre_fiche.configure(text=f"{self._nom_complet_patient(patient)}  —  Fichiers")
        self.zone_contenu_fiche.grid_remove()
        self.panneau_fichiers = PanneauFichiers(self.droite, self, self.patient_courant)
        self.panneau_fichiers.grid(row=1, column=0, sticky="nsew", padx=12)

    def fermer_fichiers(self):
        self.charger_patient_fiche()

    def _fermer_panneau_fichiers(self):
        """Retire le panneau des fichiers (s'il est affiché), masque le formulaire de consultation (sans le
        détruire : il est réutilisé) et ré-affiche le contenu de la fiche."""
        if self.panneau_fichiers is not None:
            self.panneau_fichiers.destroy()
            self.panneau_fichiers = None
        self._mode_fichiers = False
        self.btn_retour_fiche.pack_forget()
        if self.zone_consultation_fiche is not None:
            self.zone_consultation_fiche.grid_remove()
        self.zone_contenu_fiche.grid()

    def enregistrer_modification_fiche(self):
        if not self.patient_courant or not self._mode_edition:
            return

        ancien = lire_patient(self.patient_courant)
        if not ancien:
            messagebox.showerror("Erreur", "Ce patient n'existe plus.")
            return

        valeurs = {cle: ui.get() for cle, ui in self.saisies_edition.items()}
        if not valeurs.get("nom"):
            messagebox.showerror("Erreur", "Le nom du patient est obligatoire.")
            return

        changements = []
        for cle, apres in valeurs.items():
            avant = str(ancien.get(cle) or "").strip()
            apres = str(apres or "").strip()
            if avant != apres:
                libelle = LIBELLE_PAR_CLE.get(cle, cle)
                changements.append(f"{libelle} : « {avant or 'vide'} » → « {apres or 'vide'} »")
        details = "\n".join(changements) if changements else "Modification des informations du patient."

        try:
            # Mise à jour partielle : seules les colonnes de la fiche présentes dans le formulaire.
            modifier_patient(self.patient_courant, valeurs, details, ancien)
        except Exception as exc:
            journaliser_exception("Échec de la modification de la fiche", exc)
            messagebox.showerror(
                "Erreur",
                "La fiche n'a pas pu être enregistrée. Rien n'a été modifié.\n\n"
                f"Le détail technique est enregistré dans :\n{FICHIER_JOURNAL}")
            return

        self._patients_modifies()
        self._base_edition = self._valeurs(self.saisies_edition)
        self.rafraichir_liste(self.patient_courant)
        messagebox.showinfo("Succès", "Fiche patient mise à jour avec succès !")

    def rafraichir_liste(self, selection_id=None, recharger_fiche=True):
        """Recharge la liste des patients et resélectionne `selection_id` (ou le patient courant).

        recharger_fiche=False (recherche, filtre) : la fiche déjà affichée en lecture n'est pas
        reconstruite si son patient reste dans la liste, car son contenu n'a pas changé."""
        texte = self.saisie_recherche.get().strip()
        self._textes_recherches["patients"] = texte
        patients = lister_patients(texte, self._filtre_categorie())
        self.liste.delete(*self.liste.get_children())
        self._id_liste = []
        for p in patients:
            self.liste.insert("", "end", iid=str(p["id"]),
                              values=(f"{p['nom']} {p['prenom']}".strip(),
                                      CATEGORIES.get(p["categorie"], "")))
            self._id_liste.append(p["id"])
        reappliquer_tri(self.liste)            # tri choisi par clic sur un en-tête, conservé

        # Formulaire de fiche / de consultation avec des informations non enregistrées : on met la liste
        # à jour (recherche, filtre) SANS détruire le formulaire.
        en_saisie = ((self._mode_edition or self._mode_consultation)
                     and selection_id in (None, self.patient_courant)
                     and self._saisie_en_cours())

        cible = selection_id or self.patient_courant
        present = bool(cible) and str(cible) in self.liste.get_children()
        if present:
            self.liste.selection_set(str(cible))
            self.liste.see(str(cible))
        if en_saisie:
            return
        if present:
            if not recharger_fiche and int(cible) == self._fiche_affichee:
                return                                # fiche affichée inchangée
            self.charger_patient_fiche()
        else:
            self._vider_fiche()

    def supprimer_patient(self):
        if not self.patient_courant:
            messagebox.showwarning("Attention", "Veuillez sélectionner un patient à supprimer.")
            return

        pid = self.patient_courant
        patient = lire_patient(pid)
        if not patient:
            return
        nom = f"{patient.get('nom') or ''} {patient.get('prenom') or ''}".strip()

        nb_cons, _, nb_fichiers = compter_pour_patient(pid)
        detail = ""
        if nb_cons or nb_fichiers:
            detail = (f"\n\nSeront aussi supprimés définitivement : {nb_cons} consultation(s) "
                      f"et {nb_fichiers} fichier(s) joint(s).")
        detail += (f"\n\nSon historique restera consultable {JOURS_HISTORIQUE_PATIENT_SUPPRIME} jours "
                   "(restauration possible), puis sera purgé automatiquement.")
        detail += "\n\nSes encaissements restent conservés dans la comptabilité (pièces comptables)."

        if not messagebox.askyesno("Supprimer", f"Supprimer définitivement la fiche de {nom} ?{detail}"):
            return

        details_histo = (f"Fiche patient supprimée ({nb_cons} consultation(s), "
                         f"{nb_fichiers} fichier(s) joint(s)).")
        try:
            echecs = stockage.supprimer_patient_complet(pid, nom, details_histo)
        except Exception as exc:
            journaliser_exception("Échec de la suppression d'un patient", exc)
            messagebox.showerror(
                "Erreur",
                "Le patient n'a pas pu être supprimé. Rien n'a été modifié.\n\n"
                f"Le détail technique est enregistré dans :\n{FICHIER_JOURNAL}")
            return

        self._patients_modifies()
        self.patient_courant = None
        self.rafraichir_liste()
        if echecs:
            messagebox.showwarning(
                "Suppression incomplète",
                "La fiche a été supprimée, mais certains fichiers n'ont pas pu être effacés du disque "
                "(ouverts dans un autre programme ?).\n\n"
                f"Fermez-les puis supprimez ce dossier :\n{stockage.dossier_patient(pid)}")

    # ------------------------------------------------------------------
    # Formulaire indépendant de nouvelle consultation
    # ------------------------------------------------------------------
    def _creer_cadre_nouvelle_consultation(self):
        self.cadre_nouvelle_consultation = ctk.CTkFrame(
            self.conteneur, fg_color=BG
        )

        entete = ctk.CTkFrame(
            self.cadre_nouvelle_consultation, fg_color=BG
        )
        entete.pack(fill="x", padx=30, pady=20)

        self._bouton(
            entete, "⌂ Accueil", self.afficher_accueil,
            NEUTRAL, NEUTRAL_HOVER, TEXT, width=90
        ).pack(side="left", padx=(0, 16))

        ctk.CTkLabel(
            entete,
            text="Nouvelle consultation",
            font=self.polices["titre"],
            text_color=TEXT
        ).pack(side="left")

        corps = ctk.CTkFrame(
            self.cadre_nouvelle_consultation,
            fg_color=CARD,
            border_width=1,
            border_color=BORDER,
            corner_radius=12
        )
        corps.pack(fill="both", expand=True, padx=30, pady=(0, 20))
        corps.grid_columnconfigure(0, weight=1)
        corps.grid_rowconfigure(1, weight=1)

        # Première ligne : patient et type de consultation
        haut = ctk.CTkFrame(corps, fg_color=CARD)
        haut.grid(row=0, column=0, sticky="ew", padx=20, pady=15)
        haut.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            haut, text="Patient", font=self.polices["gras"],
            text_color=TEXT
        ).grid(row=0, column=0, sticky="w", padx=(0, 10))

        self.combo_patient_consultation = ctk.CTkComboBox(
            haut,
            values=[""],
            state="readonly",
            height=36,
            border_color=BORDER,
            fg_color=CARD,
            text_color=TEXT,
            button_color=NEUTRAL,
            button_hover_color=NEUTRAL_HOVER,
            font=self.polices["texte"],
            dropdown_font=self.polices["texte"],
            command=self._patient_consultation_change
        )
        self.combo_patient_consultation.grid(
            row=0, column=1, sticky="ew", padx=(0, 20)
        )

        self.choix_type_consultation = ctk.CTkSegmentedButton(
            haut,
            values=list(CATEGORIES.values()),
            command=self._changer_type_consultation,
            selected_color=SELECTED,
            selected_hover_color=SELECTED_HOVER,
            unselected_color=NEUTRAL,
            unselected_hover_color=NEUTRAL_HOVER,
            fg_color=NEUTRAL,
            text_color=TEXT,
            font=self.polices["gras"],
            height=34
        )
        self.choix_type_consultation.grid(row=0, column=2, sticky="e")
        self.barre_sections_consultation = BarreSections(haut, self.polices, None)
        self.barre_sections_consultation.grid(row=0, column=3, sticky="e", padx=(16, 0))

        # Zone scrollable contenant les champs
        self.zone_form_consultation = ctk.CTkScrollableFrame(
            corps, fg_color=CARD
        )
        self.zone_form_consultation.grid(
            row=1, column=0, sticky="nsew", padx=10
        )
        self.zone_form_consultation.grid_columnconfigure(0, weight=1)

        self.barre_sections_consultation.definir_conteneur(self.zone_form_consultation)
        self.saisies_nouvelle_consultation = {}
        self.sections_nouvelle_consultation = []
        self.map_patients_consultation = {}
        self.cat_consultation_courante = "soins"

        # Champs de la consultation (construits à la première ouverture, puis affichés / masqués selon le
        # type) puis bloc « Paiement » (permanent : sa saisie survit à un changement de type de consultation).
        self.cadre_champs_nouvelle_consultation = ctk.CTkFrame(self.zone_form_consultation, fg_color=CARD)
        self.cadre_champs_nouvelle_consultation.pack(fill="x")
        self.bloc_paiement_nouvelle = BlocPaiement(self.zone_form_consultation, self.polices, "soins")
        self.bloc_paiement_nouvelle.pack(fill="x", pady=(8, 4))

        # Pied de formulaire
        bas = ctk.CTkFrame(corps, fg_color=CARD)
        bas.grid(row=2, column=0, sticky="ew", padx=20, pady=15)

        self._bouton(
            bas, "💾 Enregistrer la consultation",
            self.enregistrer_nouvelle_consultation,
            SUCCESS, "#247a47"
        ).pack(side="left")

        self._bouton(
            bas, "Annuler",
            lambda: self.ouvrir_workspace("Consultations"),
            NEUTRAL, NEUTRAL_HOVER, TEXT
        ).pack(side="left", padx=10)

        self._installer_defilement_centralise(
            self.zone_form_consultation
        )

    def ouvrir_nouvelle_consultation(self):
        """Affiche le formulaire de consultation indépendant (toujours vierge)."""
        if not self._confirmer_abandon():
            return
        self._assurer_nouvelle_consultation()
        self._masquer_vues(sauf=self.cadre_nouvelle_consultation)
        self.cadre_nouvelle_consultation.pack(fill="both", expand=True)
        self._vue = "nouvelle_consultation"

        # Recharge les patients disponibles, seulement si la liste a changé depuis le dernier chargement
        # (sinon le menu déroulant, une entrée par patient, serait recréé à chaque ouverture).
        if self._version_liste_consultation != self._version_patients:
            version = self._version_patients
            correspondance = {}
            for patient in lister_patients():
                correspondance[self._libelle_patient(patient)] = patient["id"]
            self.map_patients_consultation = correspondance
            self.combo_patient_consultation.configure(values=list(correspondance) or [""])
            self._version_liste_consultation = version
        libelles = list(self.map_patients_consultation)

        # Préselectionne le patient courant s'il existe.
        lib_courant = next(
            (lib for lib, pid in self.map_patients_consultation.items() if pid == self.patient_courant),
            None)
        self.combo_patient_consultation.set(lib_courant or (libelles[0] if libelles else ""))

        self._initialiser_formulaire_consultation()
        self.zone_form_consultation._parent_canvas.yview_moveto(0)    # formulaire vierge : on part du haut

    def _initialiser_formulaire_consultation(self):
        """Formulaire vierge, avec le type de consultation par défaut du patient choisi."""
        pid = self.map_patients_consultation.get(self.combo_patient_consultation.get())
        patient = lire_patient(pid) if pid else None
        cat = (patient or {}).get("categorie") or "soins"
        self.cat_consultation_courante = cat if cat in CATEGORIES else "soins"
        self.choix_type_consultation.set(CATEGORIES[self.cat_consultation_courante])
        self._afficher_champs_nouvelle_consultation(conserver=False)

    def _patient_consultation_change(self, libelle):
        """Changement de patient : on repart d'un formulaire vierge (aucune donnée ne passe d'un
        patient à l'autre)."""
        self._initialiser_formulaire_consultation()

    def _changer_type_consultation(self, libelle):
        for cle, valeur in CATEGORIES.items():
            if valeur == libelle:
                self.cat_consultation_courante = cle
                break
        self._afficher_champs_nouvelle_consultation(conserver=True)

    def _afficher_champs_nouvelle_consultation(self, conserver=True):
        """Affiche les champs du type courant. `conserver` : garde les saisies communes (changement de
        type) ; sinon formulaire vierge. Les champs de l'autre type sont toujours vidés."""
        self._assurer_champs_nouvelle_consultation()     # première ouverture : construction unique
        self.saisies_nouvelle_consultation = self._afficher_sections_consultation(
            self.sections_nouvelle_consultation, self.cat_consultation_courante, vider_tout=not conserver)
        if conserver:
            self.bloc_paiement_nouvelle.definir_categorie(self.cat_consultation_courante)
        else:
            self.bloc_paiement_nouvelle.reinitialiser(self.cat_consultation_courante)
            self._base_nouvelle_consultation = self._valeurs(self.saisies_nouvelle_consultation)

    def enregistrer_nouvelle_consultation(self):
        """Enregistre une consultation sans modifier la fiche patient."""
        libelle = self.combo_patient_consultation.get()
        pid = self.map_patients_consultation.get(libelle)

        if not pid:
            messagebox.showwarning("Patient manquant", "Veuillez sélectionner un patient.")
            return

        donnees = {cle: ui.get() for cle, ui in self.saisies_nouvelle_consultation.items()}
        if donnees_vides(donnees):
            messagebox.showwarning("Consultation vide",
                                   "Renseignez au moins un champ avant d'enregistrer la consultation.")
            return

        ok, paiement = self._lire_paiement(self.bloc_paiement_nouvelle)
        if not ok:
            return

        motif = (donnees.get("motif") or "").strip() or "Consultation"
        date_cons = date.today().strftime("%d/%m/%Y")

        try:
            creer_consultation(pid, date_cons, motif, self.cat_consultation_courante, donnees,
                               paiement=paiement)
        except Exception as exc:
            journaliser_exception("Échec de l'enregistrement d'une consultation", exc)
            messagebox.showerror(
                "Erreur",
                "La consultation n'a pas pu être enregistrée. Rien n'a été modifié.\n\n"
                f"Le détail technique est enregistré dans :\n{FICHIER_JOURNAL}")
            return

        messagebox.showinfo("Succès", "La consultation a été enregistrée avec succès."
                            + self._phrase_encaissement(paiement))

        self.patient_courant = pid
        self._afficher_champs_nouvelle_consultation(conserver=False)  # formulaire et paiement vidés
        self._apres_encaissement(paiement)
        self.rafraichir_consultations()
        self.ouvrir_workspace("Consultations")

    # ------------------------------------------------------------------ Onglet Consultation
    def _construire_consultations(self, tab):
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        haut = ctk.CTkFrame(tab, fg_color=BG)
        haut.grid(row=0, column=0, sticky="ew", padx=8, pady=8)
        haut.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            haut,
            text="Historique des consultations",
            font=self.polices["titre"],
            text_color=TEXT
        ).grid(row=0, column=0, sticky="w")

        self.recherche_consultations = ctk.CTkEntry(
            haut,
            placeholder_text="Rechercher un patient, un motif ou une date…",
            height=34,
            border_color=BORDER,
            fg_color=CARD,
            text_color=TEXT,
            font=self.polices["texte"]
        )
        self.recherche_consultations.grid(
            row=1, column=0, sticky="ew", pady=(10, 0)
        )
        self.recherche_consultations.bind(
            "<KeyRelease>",
            lambda event: self._temporiser_recherche(
                "consultations", self.recherche_consultations, self.rafraichir_consultations)
        )

        actions = ctk.CTkFrame(haut, fg_color=BG)
        actions.grid(row=0, column=1, rowspan=2, padx=(12, 0))

        self._bouton(
            actions,
            "➕ Nouvelle consultation",
            self.ouvrir_nouvelle_consultation,
            SUCCESS,
            "#247a47"
        ).pack(side="left", padx=(0, 8))

        self._bouton(
            actions,
            "Actualiser",
            self.rafraichir_consultations,
            NEUTRAL,
            NEUTRAL_HOVER,
            TEXT
        ).pack(side="left")

        cadre = ctk.CTkFrame(
            tab,
            fg_color=CARD,
            border_width=1,
            border_color=BORDER,
            corner_radius=10
        )
        cadre.grid(row=1, column=0, sticky="nsew", padx=8, pady=8)
        cadre.grid_rowconfigure(0, weight=1)
        cadre.grid_columnconfigure(0, weight=1)

        colonnes = ("date", "patient", "categorie","paiement", "motif")
        self.liste_consultations = ttk.Treeview(
            cadre,
            style="Podo.Treeview",
            columns=colonnes,
            show="headings",
            selectmode="browse"
        )

        entetes = {
            "date": "Date",
            "patient": "Patient",
            "categorie": "Type",
            "paiement": "Paiement",
            "motif": "Motif"
        }
        largeurs = {
            "date": 110,
            "patient": 220,
            "categorie": 150,
            "paiement": 120,
            "motif": 300,
        }

        self.liste_consultations.tag_configure("manquant", foreground="#d64545")

        for col in colonnes:
            self.liste_consultations.heading(
                col, text=entetes[col], anchor="w"
            )
            self.liste_consultations.column(
                col,
                width=largeurs[col],
                anchor="w",
                stretch=(col == "motif")
            )

        scroll = ctk.CTkScrollbar(
            cadre, command=self.liste_consultations.yview
        )
        self.liste_consultations.configure(yscrollcommand=scroll.set)
        self.liste_consultations.grid(
            row=0, column=0, sticky="nsew", padx=(8, 0), pady=8
        )
        scroll.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=8)

        self.liste_consultations.bind(
            "<Double-1>", self._ouvrir_consultation_selectionnee
        )
        activer_tri(self.liste_consultations, {"date": "date", "patient": "texte", "categorie": "texte"})

    def rafraichir_consultations(self):
        if not hasattr(self, "liste_consultations"):
            return

        self.liste_consultations.delete(
            *self.liste_consultations.get_children()
        )

        recherche = self.recherche_consultations.get().strip()
        self._textes_recherches["consultations"] = recherche

        for cons in lister_toutes_consultations(recherche):
            patient = (
                f"{cons.get('nom_patient', '')} "
                f"{cons.get('prenom_patient', '')}"
            ).strip()

            self.liste_consultations.insert(
                "",
                "end",
                iid=str(cons["id"]),
                values=(
                    cons.get("date_consultation", ""),
                    patient,
                    CATEGORIES.get(cons.get("categorie") or "", ""),
                    self._statut_paiement(cons["nb_paiements"]),
                    cons.get("motif") or "Non spécifié"
                ),
                tags=() if cons["a_paiement"] else ("manquant",)
            )
        reappliquer_tri(self.liste_consultations)

    @staticmethod
    def _statut_paiement(nb_paiements):
        """Colonne « Paiement » de l'onglet Consultations : « ● Manquant » seulement sans AUCUN paiement."""
        if nb_paiements <= 0:
            return "● Manquant"
        return "Enregistré" if nb_paiements == 1 else f"{nb_paiements} paiements"

    def _ouvrir_consultation_selectionnee(self, event=None):
        selection = self.liste_consultations.selection()
        if not selection:
            return
        cons = lire_consultation(int(selection[0]))
        if cons:
            self.ouvrir_details_consultation(cons)

    # ------------------------------------------------------------------ Onglet Historique
    def _construire_historique(self, tab):
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)
        haut = ctk.CTkFrame(tab, fg_color=BG)
        haut.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 12))
        haut.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(haut, text="Historique des modifications", font=self.polices["titre"],
                     text_color=TEXT).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(haut, text="Chaque enregistrement et suppression est journalisé.",
                     font=self.polices["texte"], text_color=MUTED).grid(row=1, column=0, sticky="w", pady=(3, 0))

        actions = ctk.CTkFrame(haut, fg_color=BG)
        actions.grid(row=0, column=1, rowspan=2, sticky="e")

        self._bouton(actions, "Restaurer cette version", self.restaurer_modification,
                     ACCENT, ACCENT_HOVER).pack(side="left", padx=(0, 8))
        self._bouton(actions, "Actualiser", self.rafraichir_historique,
                     NEUTRAL, NEUTRAL_HOVER, TEXT).pack(side="left", padx=(0, 8))

        cadre = ctk.CTkFrame(tab, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=10)
        cadre.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))
        cadre.grid_rowconfigure(0, weight=1)
        cadre.grid_columnconfigure(0, weight=1)
        colonnes = ("date", "patient", "action", "details")
        self.liste_historique = ttk.Treeview(cadre, style="Podo.Treeview", columns=colonnes,
                                             show="headings")
        entetes = {"date": "Date et heure", "patient": "Patient", "action": "Action",
                   "details": "Changements effectués"}
        largeurs = {"date": 145, "patient": 190, "action": 110, "details": 500}
        for col in colonnes:
            self.liste_historique.heading(col, text=entetes[col], anchor="w")
            self.liste_historique.column(col, width=largeurs[col], anchor="w", stretch=(col == "details"))
        scroll_y = ctk.CTkScrollbar(cadre, command=self.liste_historique.yview)
        scroll_x = ctk.CTkScrollbar(cadre, orientation="horizontal", command=self.liste_historique.xview)
        self.liste_historique.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        self.liste_historique.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=(8, 0))
        scroll_y.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=(8, 0))
        scroll_x.grid(row=1, column=0, sticky="ew", padx=(8, 0), pady=(0, 8))
        activer_tri(self.liste_historique, {"date": "dateheure", "patient": "texte"})

    def rafraichir_historique(self):
        if not hasattr(self, "liste_historique"):
            return
        self.liste_historique.delete(*self.liste_historique.get_children())
        for ligne in lister_historique():
            details = ligne["details"].replace("\n", " | ")
            self.liste_historique.insert("", "end", iid=str(ligne["id"]), values=(
                ligne["date_heure"], ligne["patient"], ligne["action"], details))
        reappliquer_tri(self.liste_historique)

    def restaurer_modification(self):
        sel = self.liste_historique.selection()
        if not sel:
            messagebox.showwarning("Attention", "Sélectionnez une ligne dans l'historique à restaurer.")
            return

        ligne = lire_historique(int(sel[0]))
        if not ligne or not ligne["old_data"]:
            messagebox.showinfo("Information",
                                "Impossible de restaurer cet événement (aucun état antérieur enregistré).")
            return

        try:
            old_data = json.loads(ligne["old_data"])
        except ValueError:
            messagebox.showerror("Erreur", "L'état antérieur enregistré est illisible.")
            return

        patient_id = ligne["patient_id"]
        etat_actuel = lire_patient(patient_id)
        if not etat_actuel:
            messagebox.showerror("Erreur", "Le patient associé à cet historique a été supprimé.")
            return

        nom_patient = f"{old_data.get('nom') or ''} {old_data.get('prenom') or ''}".strip()
        if not messagebox.askyesno("Confirmer la restauration",
                                   f"Voulez-vous rétablir la fiche de « {nom_patient} » à l'état où elle était à cette date ?"):
            return

        try:
            restaurer_patient(patient_id, old_data, etat_actuel)
        except Exception as exc:
            journaliser_exception("Échec de la restauration d'une fiche", exc)
            messagebox.showerror(
                "Erreur",
                "La fiche n'a pas pu être restaurée. Rien n'a été modifié.\n\n"
                f"Le détail technique est enregistré dans :\n{FICHIER_JOURNAL}")
            return

        self._patients_modifies()
        self.rafraichir_historique()
        self.rafraichir_liste(patient_id)
        messagebox.showinfo("Succès", "La fiche a été restaurée avec succès.")

    def sauvegarder_base(self):
        """Sauvegarde complète : base de données + fichiers joints, dans un seul .zip."""
        chemin = filedialog.asksaveasfilename(
            title="Sauvegarder PodoGest (base de données + fichiers joints)", defaultextension=".zip",
            initialfile=f"PodoGest_sauvegarde_{datetime.now():%Y-%m-%d_%H-%M}.zip",
            filetypes=[("Sauvegarde PodoGest", "*.zip"), ("Tous les fichiers", "*.*")])
        if not chemin:
            return

        def fini(ok, valeur):
            if ok:
                messagebox.showinfo("Sauvegarde terminée",
                                    f"Sauvegarde créée (base de données + {valeur} fichier(s) joint(s)) :\n{chemin}")
            else:
                messagebox.showerror("Erreur de sauvegarde", str(valeur))
        self._executer_tache("Sauvegarde en cours…", lambda: sauvegarde.sauvegarder_zip(chemin), fini)

    def restaurer_base(self):
        """Restaure un .zip complet (base + fichiers) ou un ancien .db (base seule)."""
        chemin = filedialog.askopenfilename(
            title="Choisir une sauvegarde PodoGest",
            filetypes=[("Sauvegardes PodoGest", "*.zip *.db *.sqlite *.sqlite3"), ("Tous les fichiers", "*.*")])
        if not chemin:
            return
        if not messagebox.askyesno(
                "Confirmer la restauration",
                "Les données actuelles (base et fichiers joints) seront remplacées par cette sauvegarde.\n\n"
                "Une copie de l'état actuel est conservée à côté (« .avant_restauration »).\n"
                "Pour conserver l'état actuel, faites d'abord une sauvegarde. Continuer ?"):
            return

        def fini(ok, valeur):
            self._patients_modifies()          # même en cas d'échec : la base a pu être remplacée en partie
            if not ok:
                messagebox.showerror("Erreur de restauration", str(valeur))
                return
            self.patient_courant = None
            self.rafraichir_liste()
            self.rafraichir_historique()
            messagebox.showinfo("Restauration terminée", valeur)
        self._executer_tache("Restauration en cours…", lambda: sauvegarde.restaurer(chemin), fini)

    def _changement_onglet(self):
        onglet = self.onglets.get()

        if onglet == "Historique":
            self.rafraichir_historique()
        elif onglet == "Consultations":
            self.rafraichir_consultations()
        else:
            self._afficher_panneau_onglet(onglet)

    # ------------------------------------------------------------------ Écrans construits à la demande
    # L'écran de création, l'écran « Nouvelle consultation » et les onglets Comptabilité et Paramètres ne
    # sont plus construits au démarrage : à leur première utilisation (une seule fois), ou avant, pendant
    # les temps morts qui suivent les tâches de démarrage (préconstruction, un écran à la fois).
    PRECONSTRUCTION_PAUSE_MS = 200          # entre deux écrans
    PRECONSTRUCTION_REESSAI_MS = 1000       # conditions non réunies : nouvel essai plus tard
    PRECONSTRUCTION_INACTIVITE_S = 2.0      # ni touche ni clic depuis ce délai

    def _masquer_vues(self, sauf=None):
        """Masque les vues principales (sauf `sauf`), en ignorant celles qui ne sont pas encore construites."""
        for cadre in (self.cadre_accueil, self.cadre_workspace, self.cadre_creation,
                      self.cadre_nouvelle_consultation):
            if cadre is not None and cadre is not sauf:
                cadre.pack_forget()

    def _abandonner_cadre(self, attribut):
        """Construction interrompue par une erreur : on détruit ce qui a été fait, pour repartir de zéro."""
        cadre = getattr(self, attribut, None)
        setattr(self, attribut, None)
        if cadre is not None:
            try:
                cadre.destroy()
            except tk.TclError:
                pass

    def _assurer_creation(self):
        """Écran de création patient. Retourne True s'il vient d'être construit."""
        if self.cadre_creation is not None:
            return False
        try:
            self._creer_cadre_creation()
        except Exception:
            self._abandonner_cadre("cadre_creation")
            raise
        return True

    def _assurer_nouvelle_consultation(self):
        """Écran « Nouvelle consultation » (sans ses champs : _assurer_champs_nouvelle_consultation).
        Retourne True s'il vient d'être construit."""
        if self.cadre_nouvelle_consultation is not None:
            return False
        try:
            self._creer_cadre_nouvelle_consultation()
        except Exception:
            self._abandonner_cadre("cadre_nouvelle_consultation")
            raise
        return True

    def _assurer_champs_nouvelle_consultation(self):
        """Champs de l'écran « Nouvelle consultation » (toutes les sections, masquées jusqu'à l'affichage).
        Retourne True s'ils viennent d'être construits."""
        self._assurer_nouvelle_consultation()
        if self.sections_nouvelle_consultation:
            return False
        try:
            self.sections_nouvelle_consultation = self._construire_sections_consultation(
                self.cadre_champs_nouvelle_consultation)
        except Exception:
            for enfant in self.cadre_champs_nouvelle_consultation.winfo_children():
                enfant.destroy()
            self.sections_nouvelle_consultation = []
            raise
        self._installer_defilement_centralise(self.zone_form_consultation)
        return True

    def _assurer_panneau(self, attribut, classe, onglet):
        if getattr(self, attribut) is not None:
            return False
        parent = self.onglets.tab(onglet)
        try:
            panneau = classe(parent, self)        # le constructeur lit déjà les données (rafraichir)
            panneau.pack(fill="both", expand=True)
        except Exception:
            for enfant in parent.winfo_children():  # l'onglet ne contient que ce panneau
                enfant.destroy()
            raise
        setattr(self, attribut, panneau)
        return True

    def _assurer_panneau_compta(self):
        """Onglet Comptabilité. Retourne True s'il vient d'être construit (et donc déjà à jour)."""
        return self._assurer_panneau("panneau_compta", PanneauCompta, "Comptabilité")

    def _assurer_panneau_parametres(self):
        """Onglet Paramètres. Retourne True s'il vient d'être construit (et donc déjà à jour)."""
        return self._assurer_panneau("panneau_parametres", PanneauParametres, "Paramètres")

    def _afficher_panneau_onglet(self, onglet):
        """Onglet Comptabilité ou Paramètres affiché : construit (et donc lu) ou rafraîchi, jamais les deux."""
        if onglet == "Comptabilité":
            if not self._assurer_panneau_compta():
                self.panneau_compta.rafraichir()
        elif onglet == "Paramètres":
            if not self._assurer_panneau_parametres():
                self.panneau_parametres.rafraichir()

    def _noter_activite(self, event=None):
        self._derniere_activite = time.monotonic()

    def _etapes_preconstruction(self):
        """Morceaux de la préconstruction, dans l'ordre (un par passage dans la boucle Tk)."""
        return [self._assurer_creation, self._assurer_nouvelle_consultation,
                self._assurer_champs_nouvelle_consultation, self._assurer_panneau_compta,
                self._assurer_panneau_parametres]

    def _lancer_preconstruction(self):
        """Appelée une fois les tâches de démarrage terminées (sauvegarde, comptabilité)."""
        if self._preconstruction is not None:
            return
        self._preconstruction = self._etapes_preconstruction()
        self._planifier_preconstruction(self.PRECONSTRUCTION_PAUSE_MS)

    def _planifier_preconstruction(self, delai):
        try:
            self.after(delai, self._preconstruire_suivant)
        except tk.TclError:                       # fenêtre fermée
            pass

    def _preconstruction_possible(self):
        """Jamais pendant une opération longue, une fenêtre modale, une saisie non enregistrée ou une frappe."""
        if taches.tache_en_cours(self):
            return False
        try:
            if self.grab_current() is not None:
                return False
        except Exception:                         # grab tenu par une fenêtre inconnue de tkinter : on attend
            return False
        if time.monotonic() - self._derniere_activite < self.PRECONSTRUCTION_INACTIVITE_S:
            return False
        return not self._saisie_en_cours()

    def _preconstruire_suivant(self):
        """Construit le prochain écran manquant (un seul), puis se replanifie. Un écran déjà ouvert par
        l'utilisateur entre-temps est simplement sauté (les _assurer_* sont idempotents)."""
        try:
            if not self.winfo_exists():
                return
            if not self._preconstruction:
                return
            if not self._preconstruction_possible():
                self._planifier_preconstruction(self.PRECONSTRUCTION_REESSAI_MS)
                return
            while self._preconstruction:
                etape = self._preconstruction.pop(0)
                try:
                    construit = etape()
                except Exception as exc:          # l'écran sera reconstruit (et l'erreur montrée) à l'ouverture
                    journaliser_exception("Échec de la préconstruction d'un écran", exc)
                    construit = True
                if construit:
                    break
            if self._preconstruction:
                self._planifier_preconstruction(self.PRECONSTRUCTION_PAUSE_MS)
        except tk.TclError:                       # fenêtre fermée entre-temps
            pass

    def _filtre_categorie(self):
        v = self.filtre.get()
        for cle, lib in CATEGORIES.items():
            if lib == v:
                return cle
        return None

    def _fin_generation(self, generes, erreurs):
        if generes:
            msg = "\n".join(os.path.basename(g) for g in generes) + f"\n\nDossier : {self.dossier_sortie}"
            if messagebox.askyesno("Terminé", msg + "\n\nOuvrir le dossier ?"):
                ouvrir_dossier(self.dossier_sortie)
        if erreurs:
            messagebox.showerror("Erreurs", "\n".join(erreurs))

    DELAI_RECHERCHE_MS = 200

    def _temporiser_recherche(self, nom, saisie, action):
        """Frappe dans un champ de recherche : `action` n'est lancée que 200 ms après la dernière touche,
        et seulement si le texte a changé (les flèches, Maj, Ctrl… ne déclenchent rien)."""
        en_attente = self._temporisations.pop(nom, None)
        if en_attente is not None:
            self.after_cancel(en_attente)
        if saisie.get().strip() == self._textes_recherches.get(nom, ""):
            return

        def executer():
            self._temporisations.pop(nom, None)
            texte = saisie.get().strip()
            if texte != self._textes_recherches.get(nom, ""):
                self._textes_recherches[nom] = texte
                action()
        self._temporisations[nom] = self.after(self.DELAI_RECHERCHE_MS, executer)

    # Séquences que CTkScrollableFrame attache globalement (bind_all) sans jamais les retirer.
    _SEQUENCES_BIND_ALL_CTK = ("<MouseWheel>", "<Button-4>", "<Button-5>",
                               "<KeyPress-Shift_L>", "<KeyPress-Shift_R>",
                               "<KeyRelease-Shift_L>", "<KeyRelease-Shift_R>")

    def _zone_defilante_temporaire(self, proprietaire, parent, **options):
        """CTkScrollableFrame dont les gestionnaires globaux (molette, Maj) sont retirés quand
        `proprietaire` (sa fenêtre) est détruit ; sinon ils s'accumulent à chaque ouverture."""
        avant = {seq: self.bind_all(seq) for seq in self._SEQUENCES_BIND_ALL_CTK}
        zone = ctk.CTkScrollableFrame(parent, **options)
        regrouper_maj_barre(zone)
        ajouts = {}
        for seq, script_avant in avant.items():
            apres = self.bind_all(seq)
            if apres != script_avant and apres.startswith(script_avant):
                ajouts[seq] = apres[len(script_avant):]

        def nettoyer(event):
            if str(event.widget) != str(proprietaire) or not ajouts:
                return
            for seq, ajout in ajouts.items():
                try:
                    actuel = self.bind_all(seq)
                    if ajout in actuel:
                        self.tk.call("bind", "all", seq, actuel.replace(ajout, "", 1))
                    # Libère aussi les commandes Tcl (elles référencent la zone détruite).
                    for nom_cmd in re.findall(r'\[(\S+) ', ajout):
                        try:
                            self.deletecommand(nom_cmd)
                        except Exception:
                            pass
                except Exception:
                    pass
            ajouts.clear()
        proprietaire.bind("<Destroy>", nettoyer, add=True)
        return zone

    def _installer_defilement_centralise(self, scrollable_frame):
        regrouper_maj_barre(scrollable_frame)          # H1 (une seule fois par zone)
        tag = "PodoGestCentralScroll_" + str(id(scrollable_frame))
        self.bind_class(tag, "<MouseWheel>", lambda e, sf=scrollable_frame: self._faire_defiler_formulaire(e, sf))
        try:
            scrollable_frame._parent_canvas.configure(yscrollincrement=15)
        except (AttributeError, TypeError):
            pass
        self._ajouter_tag_defilement(scrollable_frame, tag)

    def _ajouter_tag_defilement(self, widget, tag):
        try:
            tags = list(widget.bindtags())
            if tag not in tags:
                widget.bindtags((tag, *tags))
        except Exception:
            pass
        try:
            enfants = widget.winfo_children()
        except Exception:
            enfants = []
        for enfant in enfants:
            self._ajouter_tag_defilement(enfant, tag)

    def _faire_defiler_formulaire(self, event, scrollable_frame):
        try:
            crans = int(-event.delta / 120)
            if crans == 0:
                crans = -1 if event.delta > 0 else 1
            scrollable_frame._parent_canvas.yview_scroll(crans * 2, "units")
            return "break"
        except (AttributeError, TypeError, ValueError):
            return None

    # ------------------------------------------------------------------ Documents Word
    def _maj_boutons_fiches(self, consultations):
        """Mémorise les types de consultation du patient ; le bouton « Documents » n'est actif
        que si au moins une fiche peut être générée (il faut une consultation, comme pour les
        attestations et les rapports)."""
        self._types_consultation = {c.get("categorie") for c in consultations}
        possible = any(self._fiche_possible(cle) for cle in documents_fiche())
        self.btn_gen_word.configure(state="normal" if possible else "disabled")

    def _fiche_possible(self, cle_doc):
        return DOCUMENTS[cle_doc]["categorie"] in self._types_consultation

    def _entrees_menu_fiches(self):
        """Menu « Documents » de la fiche : [(titre du groupe, [(clé du document, libellé, actif)])].
        - « Fiches patient » : toujours listées, actives s'il existe une consultation du type ;
        - « Attestations » et « Rapports » : seulement pour les types de consultation du patient, sur la
          DERNIÈRE consultation (par date) de ce type, dont la date est rappelée. Une attestation dont la
          prestation n'est pas payée reste cliquable : `_dialogue_document` affiche alors le refus (même
          message que dans les détails de la consultation).
        Calculé au clic (quelques requêtes), pas à chaque affichage de la fiche."""
        fiches, attestations, rapports = [], [], []
        for cle in documents_fiche():
            actif = self._fiche_possible(cle)
            libelle = DOCUMENTS[cle]["libelle"] + ("" if actif else "  (aucune consultation de ce type)")
            fiches.append((cle, libelle, actif))
        for categorie in CATEGORIES:
            if categorie not in self._types_consultation or not self.patient_courant:
                continue
            consultation = derniere_consultation(self.patient_courant, categorie)
            if not consultation:
                continue
            date = consultation.get("date_consultation") or "?"
            for cle in documents_consultation(categorie):
                libelle = f"{DOCUMENTS[cle]['libelle']} — consultation du {date}"
                prestation, _, refus = verifier_paiement_attestation(cle, consultation)
                if prestation:
                    attestations.append((cle, libelle + ("  (paiement non enregistré)" if refus else ""), True))
                else:
                    rapports.append((cle, libelle, True))
        groupes = [("Fiches patient", fiches)]
        if attestations:
            groupes.append(("Attestations", attestations))
        if rapports:
            groupes.append(("Rapports", rapports))
        return groupes

    def _menu_fiches(self):
        menu = tk.Menu(self, tearoff=0)
        for i, (titre, entrees) in enumerate(self._entrees_menu_fiches()):
            if i:
                menu.add_separator()
            menu.add_command(label=titre, state="disabled")          # titre du groupe
            for cle, libelle, actif in entrees:
                menu.add_command(label="    " + libelle, command=lambda c=cle: self.generer_fiche(c),
                                 state="normal" if actif else "disabled")
        menu.update_idletasks()
        x = self.btn_gen_word.winfo_rootx()
        y = self.btn_gen_word.winfo_rooty() - menu.winfo_reqheight()   # s'ouvre vers le haut (barre en bas)
        try:
            menu.tk_popup(x, max(y, 0))
        finally:
            menu.grab_release()

    def generer_fiche(self, cle_doc):
        """Document du menu « Documents » de la fiche (fiche patient, attestation ou rapport) : données
        de la fiche + DERNIÈRE consultation (par date) du type du document. Une attestation non payée est
        refusée par `_dialogue_document`."""
        if not self.patient_courant:
            messagebox.showwarning("Attention", "Veuillez sélectionner un patient dans la liste.")
            return None
        consultation = derniere_consultation(self.patient_courant, DOCUMENTS[cle_doc]["categorie"])
        if not consultation:
            messagebox.showwarning(
                "Aucune consultation",
                f"Ce patient n'a aucune consultation « {CATEGORIES[DOCUMENTS[cle_doc]['categorie']]} » : "
                "la fiche ne peut pas être générée.")
            return None
        return self._dialogue_document(cle_doc, consultation)

    def _dialogue_document(self, cle_doc, consultation):
        """Ouvre la fenêtre de génération d'un document pour une consultation."""
        patient = lire_patient(consultation.get("patient_id"))
        if not patient:
            messagebox.showerror("Erreur", "Le patient de cette consultation n'existe plus.")
            return None
        # Une attestation reprend le paiement enregistré de sa prestation : sans ce paiement, elle est refusée
        # (il s'ajoute dans les détails de la consultation). L'attestation ne crée ni ne modifie de paiement.
        _, _, refus = verifier_paiement_attestation(cle_doc, consultation)
        if refus:
            messagebox.showwarning("Paiement non enregistré", refus)
            return None
        return DialogueDocument(self, cle_doc, patient, consultation)

    # ------------------------------------------------------------------ Documents générés / annotés
    # La liste des documents générés (état, « Importer la version annotée ») est dans le dossier
    # « Documents générés » de la fenêtre des fichiers du patient (ui/fichiers.py).

    @staticmethod
    def _texte_etat_document(doc, etat):
        """(texte, couleur) affichés pour l'état d'un document généré."""
        texte, couleur = {
            stockage.ETAT_MODIFIE: ("Modifié — prêt à importer", SUCCESS),
            stockage.ETAT_INCHANGE: ("Non modifié depuis sa génération", MUTED),
            stockage.ETAT_ABSENT: ("Introuvable dans le dossier de sortie", ERROR),
        }[etat]
        if doc.get("importe_le"):
            texte = f"Importé le {doc['importe_le'][:10]} — " + texte
        return texte, couleur

    def _ouvrir_document_genere(self, doc_id):
        doc = lire_document_genere(doc_id)
        if not doc:
            return
        chemin = stockage.chemin_document(doc)
        if not os.path.exists(chemin):
            copie = lire_fichier(doc["copie_fichier_id"]) if doc.get("copie_fichier_id") else None
            chemin_copie = stockage.chemin_fichier(copie) if copie else None
            if chemin_copie and os.path.exists(chemin_copie):
                if not messagebox.askyesno(
                        "Document introuvable",
                        "Ce document n'est plus dans le dossier de sortie (vérifiez que OneDrive a fini de se "
                        "synchroniser).\n\nOuvrir la copie conservée dans la fiche du patient ?"):
                    return
                chemin = chemin_copie
            else:
                messagebox.showwarning(
                    "Document introuvable",
                    "Ce document n'est plus dans le dossier de sortie.\n"
                    "Vérifiez que OneDrive a fini de se synchroniser, ou régénérez-le depuis la consultation.")
                return
        try:
            stockage.ouvrir_fichier(chemin)
        except Exception as exc:
            journaliser_exception("Échec de l'ouverture d'un document généré", exc)
            messagebox.showerror("Erreur", "Le document n'a pas pu être ouvert.")

    def _source_import_document(self, doc):
        """Fichier à importer pour ce document : détecté automatiquement s'il n'y a pas d'ambiguïté,
        sinon choisi par l'utilisateur dans le dossier de sortie. None si abandon."""
        etat, candidats = stockage.etats_documents_generes([doc])[doc["id"]]
        if etat == stockage.ETAT_MODIFIE and len(candidats) == 1:
            if messagebox.askyesno("Importer la version annotée",
                                   f"Importer « {os.path.basename(candidats[0])} » dans le dossier du patient ?"):
                return candidats[0]
            return None
        if etat == stockage.ETAT_INCHANGE:
            if messagebox.askyesno("Document non modifié",
                                   "Ce document n'a pas été modifié depuis sa génération.\n\n"
                                   "L'importer quand même ?"):
                return stockage.chemin_document(doc)
            return None
        # plusieurs versions possibles, ou fichier introuvable : l'utilisateur choisit
        dossier = os.path.dirname(stockage.chemin_document(doc))
        choisi = filedialog.askopenfilename(
            title="Choisir la version annotée à importer",
            initialdir=dossier if os.path.isdir(dossier) else self.dossier_sortie)
        return choisi or None

    def _importer_document_genere(self, doc_id):
        doc = lire_document_genere(doc_id)
        if not doc:
            return
        source = self._source_import_document(doc)
        if not source:
            return
        try:
            stockage.importer_document_annote(doc["patient_id"], doc, source)
        except OSError as exc:
            journaliser_exception("Échec de l'importation d'une version annotée", exc)
            messagebox.showerror(
                "Importation impossible",
                "Le fichier n'a pas pu être copié. Il est peut-être ouvert dans une autre application "
                "(fermez-le dans Word) ou pas encore téléchargé par OneDrive.")
            return
        patient = lire_patient(doc["patient_id"]) or {}
        ajouter_historique(doc["patient_id"], f"{patient.get('nom') or ''} {patient.get('prenom') or ''}".strip(),
                           "Fichiers", f"Version annotée de « {doc.get('libelle')} » importée "
                                       f"dans « {stockage.DOSSIER_DOCS_GENERES} ».")
        messagebox.showinfo("Importé", "La version annotée est maintenant dans le dossier du patient "
                                      f"(« {stockage.DOSSIER_DOCS_GENERES} »).")
        if doc["patient_id"] != self.patient_courant:
            return
        if self.panneau_fichiers is not None:
            # Import depuis la fenêtre des fichiers : on y reste (la version annotée y apparaît)
            self.panneau_fichiers.rafraichir("Version annotée importée ✔", SUCCESS)
        elif self._fiche_affichee == doc["patient_id"]:
            self.charger_patient_fiche()

    # ------------------------------------------------------------------ Sauvegarde automatique
    def _sauvegarde_necessaire(self, heures):
        """True si la sauvegarde automatique est activée et que la dernière a plus de `heures` heures."""
        valeurs = reglages.tout()
        if not valeurs["sauvegarde_auto"]:
            return False
        derniere = valeurs["derniere_sauvegarde_ok"]
        if not derniere:
            return True
        try:
            age = datetime.now() - datetime.strptime(derniere, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return True
        return age.total_seconds() >= heures * 3600

    def _lancer_sauvegarde_auto(self, quand_fini=None):
        """Sauvegarde en arrière-plan dans le dossier réglé (avec rotation), puis enregistre le résultat
        (sur le fil de l'interface) et appelle `quand_fini(reussie)`. Retourne False si une autre
        opération longue est déjà en cours (rien n'est lancé)."""
        # Réglages lus ici, sur le fil de l'interface ; le thread ne fait que la copie.
        dossier, nb = reglages.dossier_sauvegarde(), reglages.lire("nb_sauvegardes")

        def fini(ok, valeur):
            if ok:
                reglages.ecrire(derniere_sauvegarde_ok=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                derniere_sauvegarde_erreur="")
            else:
                journaliser_exception("Échec de la sauvegarde automatique", valeur)
                reglages.ecrire(derniere_sauvegarde_erreur=type(valeur).__name__)
            if self.panneau_parametres is not None:
                self.panneau_parametres.rafraichir()
            if quand_fini is not None:
                quand_fini(ok)
        return self._executer_tache("Sauvegarde en cours…",
                                    lambda: sauvegarde.sauvegarder_auto(dossier, nb), fini)

    def sauvegarde_automatique_maintenant(self):
        """Bouton « Sauvegarder maintenant » des paramètres."""
        def fini(reussie):
            if reussie:
                messagebox.showinfo("Sauvegarde terminée",
                                    f"Sauvegarde créée dans :\n{reglages.dossier_sauvegarde()}")
            else:
                messagebox.showerror("Sauvegarde impossible",
                                     "La sauvegarde a échoué. Vérifiez que le dossier existe et qu'il reste de "
                                     f"la place. Le détail technique est enregistré dans :\n{FICHIER_JOURNAL}")
        self._lancer_sauvegarde_auto(fini)

    def _sauvegarde_au_demarrage(self):
        """Au lancement : sauvegarde si la dernière a plus de 24 h ; rappel si aucune depuis longtemps."""
        if self._sauvegarde_necessaire(24):
            def fini(reussie):
                if not reussie:
                    messagebox.showwarning("Sauvegarde automatique",
                                           "La sauvegarde automatique a échoué. Voir Paramètres › Sauvegardes.")
            self._lancer_sauvegarde_auto(fini)
        elif not reglages.lire("sauvegarde_auto"):
            texte, couleur = description_derniere_sauvegarde()
            if couleur == ERROR or not reglages.lire("derniere_sauvegarde_ok"):
                messagebox.showinfo("Sauvegarde", "La sauvegarde automatique est désactivée. "
                                                  "Pensez à sauvegarder vos données (Paramètres › Sauvegardes).")

    # ------------------------------------------------------------------ Comptabilité automatique
    def _compta_au_demarrage(self):
        """Au lancement : génère le fichier compta des mois écoulés (jamais d'écrasement), puis propose
        de l'ouvrir pour l'imprimer, ou l'envoie à l'imprimante si l'option est activée."""
        if taches.tache_en_cours(self):
            self.after(500, self._compta_au_demarrage)    # après la sauvegarde du démarrage
            return
        try:
            self._compta_des_mois_ecoules()
        finally:
            # Dernière tâche du démarrage (elle attend déjà la sauvegarde) : place aux écrans restants.
            self._lancer_preconstruction()

    def _compta_des_mois_ecoules(self):
        try:
            resultat = compta_auto.generer_mois_ecoules()
        except Exception as exc:
            journaliser_exception("Échec de la comptabilité automatique", exc)
            return
        generes = resultat["generes"]
        if generes:
            noms = "\n".join(f"• {compta.MOIS_FR[int(cle[5:]) - 1]} {cle[:4]}" for cle, _ in generes)
            if reglages.lire("compta_impression_auto"):
                echecs = 0
                for _, chemin in generes:
                    try:
                        stockage.imprimer_fichier(chemin)
                    except Exception as exc:
                        journaliser_exception("Échec de l'impression automatique du fichier compta", exc)
                        echecs += 1
                messagebox.showinfo(
                    "Comptabilité",
                    f"Fichier(s) compta généré(s) :\n{noms}\n\n"
                    + ("Envoyé(s) à l'imprimante." if not echecs else "L'impression automatique a échoué : "
                                                                    "ouvrez-les depuis l'onglet Comptabilité."))
            elif messagebox.askyesno(
                    "Comptabilité",
                    f"Fichier(s) compta généré(s) :\n{noms}\n\nOuvrir le plus récent pour l'imprimer ?"):
                try:
                    stockage.ouvrir_fichier(generes[-1][1])
                except Exception as exc:
                    journaliser_exception("Échec de l'ouverture du fichier compta", exc)
        elif resultat["erreurs"]:
            messagebox.showwarning("Comptabilité",
                                   "La génération automatique du fichier compta a échoué. "
                                   "Vous pouvez le générer à la main dans l'onglet Comptabilité.")
        if self.panneau_compta is not None:
            self.panneau_compta.rafraichir()
