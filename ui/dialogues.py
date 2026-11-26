"""
Fenêtre « Générer un document » : demande les informations propres au document
(destinataire pour le rapport), puis génère le fichier Word depuis son modèle.

Attestations (soins, analyse de marche, semelles) : elles PROUVENT un paiement enregistré. Elles ne créent
ni ne modifient jamais un paiement :
  - la prestation de l'attestation doit déjà être payée pour cette consultation (paiement saisi avec la
    consultation, ou « ＋ Ajouter un paiement » dans ses détails) ; sinon la génération est refusée
    (verifier_paiement_attestation) ;
  - date, prix, TVA et moyen de paiement sont repris de ce paiement et ne sont pas modifiables ici : pour
    les corriger, onglet Comptabilité.
"""

import logging
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox

import customtkinter as ctk

import compta
import stockage
from config import (
    ACCENT, ACCENT_HOVER, BG, BORDER, CARD, CATEGORIES, DOCUMENTS, MOYENS_PAIEMENT,
    MUTED, NEUTRAL, NEUTRAL_HOVER, PRESTATION_PAR_DOCUMENT, TAUX_TVA, TEXT,
)
from database import (
    ajouter_historique, enregistrer_document_genere, lier_copie_document, lire_paiement_consultation_prestation,
)
from logs import FICHIER_JOURNAL, journaliser_exception
from word_generator import generer_document

LOG = logging.getLogger("podogest")


def verifier_paiement_attestation(cle_doc, consultation):
    """(prestation, paiement, message) pour générer `cle_doc` sur cette consultation.
    - document sans prestation (fiche, rapport) : (None, None, None) ;
    - attestation dont la prestation est payée : (prestation, paiement, None) ;
    - attestation dont la prestation n'est pas payée : (prestation, None, message de refus), sans donnée patient."""
    prestation = PRESTATION_PAR_DOCUMENT.get(cle_doc)
    if not prestation:
        return None, None, None
    paiement = lire_paiement_consultation_prestation(consultation.get("id"), prestation)
    if paiement:
        return prestation, paiement, None
    return prestation, None, (
        f"La consultation du {consultation.get('date_consultation') or '?'} n'a pas de paiement "
        f"« {prestation} » enregistré.\n\nL'attestation reprend le paiement enregistré : ajoutez-le d'abord "
        "dans les détails de la consultation (« ＋ Ajouter un paiement »), puis générez l'attestation.")


class DialogueDocument(ctk.CTkToplevel):

    def __init__(self, app, cle_doc, patient, consultation):
        # Attestation d'une prestation non payée : refusée AVANT d'ouvrir la fenêtre (App._dialogue_document
        # affiche le message). ValueError ici par sécurité, si un autre appelant oublie la vérification.
        prestation, deja, refus = verifier_paiement_attestation(cle_doc, consultation)
        if refus:
            raise ValueError(refus)
        super().__init__(app)
        self.app = app
        self.cle_doc = cle_doc
        self.info = DOCUMENTS[cle_doc]
        self.patient = patient
        self.consultation = consultation
        polices = app.polices

        # Attestation : `deja` est le paiement de sa prestation pour cette consultation (au plus un par type).
        # Ses valeurs remplissent le document et sont affichées en lecture seule ; il n'est jamais modifié.
        self.paiement = deja
        note = self._note_paiement(prestation, deja)

        self.title(self.info["libelle"])
        self.geometry(f"580x{370 + 72 * len(self.info['saisies']) + (60 if note else 0)}")
        self.resizable(False, False)
        self.configure(fg_color=BG)
        self.transient(app)

        cadre = ctk.CTkFrame(self, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=10)
        cadre.pack(fill="both", expand=True, padx=20, pady=(20, 10))
        cadre.grid_columnconfigure(0, weight=1)
        ligne = 0

        def etiquette(texte, police="texte", couleur=TEXT, avant=0):
            nonlocal ligne
            ctk.CTkLabel(cadre, text=texte, font=polices[police], text_color=couleur, anchor="w",
                         justify="left", wraplength=520).grid(
                row=ligne, column=0, sticky="w", padx=20, pady=(avant, 2))
            ligne += 1

        def champ_texte(valeur=""):
            nonlocal ligne
            entree = ctk.CTkEntry(cadre, height=34, corner_radius=8, border_color=BORDER, fg_color=CARD,
                                  text_color=TEXT, font=polices["texte"])
            entree.insert(0, valeur)
            entree.grid(row=ligne, column=0, sticky="ew", padx=20)
            ligne += 1
            return entree

        etiquette(self.info["libelle"], "gras", TEXT, avant=16)
        etiquette(f"Patient : {app._nom_complet_patient(patient)}")
        cat = consultation.get("categorie") or ""
        etiquette(f"Consultation du {consultation.get('date_consultation') or '?'} "
                  f"[{CATEGORIES.get(cat, cat)}] — Motif : {consultation.get('motif') or 'Non spécifié'}",
                  "label", MUTED)

        if note:
            etiquette(note, "label", MUTED, avant=6)
        saisies = self.info["saisies"]
        if "date" in saisies:
            etiquette("Date de la prestation (jj/mm/aaaa)", "label", MUTED, avant=12)
            date_initiale = compta.iso_vers_fr(deja["date_paiement"]) if deja else \
                (consultation.get("date_consultation") or "")
            self.saisie_date = champ_texte(date_initiale)
        if "prix" in saisies:
            etiquette(f"Prix encaissé (€) — {prestation}", "label", MUTED, avant=12)
            self.saisie_prix = champ_texte(compta.formater_prix(deja["prix"]).replace(" €", "") if deja else "")
        if "tva" in saisies:
            etiquette("TVA", "label", MUTED, avant=12)
            self.combo_tva = ctk.CTkComboBox(
                cadre, values=TAUX_TVA, height=34, corner_radius=8, border_color=BORDER, fg_color=CARD,
                text_color=TEXT, button_color=NEUTRAL, button_hover_color=NEUTRAL_HOVER,
                font=polices["texte"], dropdown_font=polices["texte"], state="readonly")
            self.combo_tva.set(deja["tva"] if deja else TAUX_TVA[0])
            self.combo_tva.grid(row=ligne, column=0, sticky="ew", padx=20)
            ligne += 1
        if "paiement" in saisies:
            etiquette("Moyen de paiement (obligatoire : coché sur le document)", "label", MUTED, avant=12)
            self.combo_paiement = ctk.CTkComboBox(
                cadre, values=MOYENS_PAIEMENT, height=34, corner_radius=8, border_color=BORDER, fg_color=CARD,
                text_color=TEXT, button_color=NEUTRAL, button_hover_color=NEUTRAL_HOVER,
                font=polices["texte"], dropdown_font=polices["texte"], state="readonly")
            self.combo_paiement.set(deja["moyen"] if deja else "")
            self.combo_paiement.grid(row=ligne, column=0, sticky="ew", padx=20)
            ligne += 1
        if deja:
            # Valeurs du paiement enregistré : lecture seule (après set/insert : un champ désactivé ne se
            # remplit plus). Elles se corrigent dans l'onglet Comptabilité.
            for nom in ("saisie_date", "saisie_prix", "combo_tva", "combo_paiement"):
                if hasattr(self, nom):
                    getattr(self, nom).configure(state="disabled")
        if "destinataire" in saisies:
            etiquette("Destinataire du rapport (médecin ou kinésithérapeute)", "label", MUTED, avant=12)
            self.saisie_destinataire = champ_texte(patient.get("medecin") or "")

        etiquette("Dossier de sortie", "label", MUTED, avant=12)
        ligne_dossier = ctk.CTkFrame(cadre, fg_color=CARD)
        ligne_dossier.grid(row=ligne, column=0, sticky="ew", padx=20)
        ligne_dossier.grid_columnconfigure(0, weight=1)
        ligne += 1
        self.var_dossier = ctk.StringVar(value=app.dossier_sortie)
        ctk.CTkEntry(ligne_dossier, textvariable=self.var_dossier, state="readonly", height=34,
                     corner_radius=8, border_color=BORDER, fg_color=BG, text_color=TEXT,
                     font=polices["texte"]).grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ctk.CTkButton(ligne_dossier, text="Changer…", width=100, height=34, fg_color=NEUTRAL,
                      hover_color=NEUTRAL_HOVER, text_color=TEXT, font=polices["gras"],
                      command=self._changer_dossier).grid(row=0, column=1)

        # Tout document généré est aussi copié dans la fiche du patient : on y retrouve tous ses documents.
        ctk.CTkLabel(cadre, text=f"Une copie est aussi ajoutée à la fiche du patient "
                                 f"(« {stockage.DOSSIER_DOCS_GENERES} »).",
                     font=polices["label"], text_color=MUTED, anchor="w", justify="left", wraplength=520
                     ).grid(row=ligne, column=0, sticky="w", padx=20, pady=(14, 16))

        barre = ctk.CTkFrame(self, fg_color=BG)
        barre.pack(pady=(0, 16))
        ctk.CTkButton(barre, text="Générer", height=36, corner_radius=8, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, text_color="white", font=polices["gras"],
                      command=self.generer).pack(side="left", padx=6)
        ctk.CTkButton(barre, text="Annuler", height=36, corner_radius=8, fg_color=NEUTRAL,
                      hover_color=NEUTRAL_HOVER, text_color=TEXT, font=polices["gras"],
                      command=self.destroy).pack(side="left", padx=6)

        self.after(150, self._prendre_focus)

    @staticmethod
    def _note_paiement(prestation, deja):
        """Texte d'information sur le paiement repris, ou "" si le document n'en dépend pas."""
        if not (prestation and deja):
            return ""
        return (f"Valeurs du paiement « {prestation} » enregistré pour cette consultation (non modifiables "
                "ici). Pour corriger ce paiement : onglet Comptabilité.")

    def _prendre_focus(self):
        try:
            self.grab_set()
            self.focus_set()
        except tk.TclError:
            pass  # fenêtre déjà fermée

    def _changer_dossier(self):
        dossier = filedialog.askdirectory(initialdir=self.app.dossier_sortie, parent=self)
        if dossier:
            self.app.definir_dossier_sortie(dossier)
            self.var_dossier.set(dossier)

    def generer(self):
        saisies = self.info["saisies"]
        extras, paiement = {}, ""

        # Attestation : toutes ses valeurs viennent du paiement enregistré (relu à l'ouverture), jamais des
        # champs (en lecture seule). Aucun paiement n'est créé ni modifié ici.
        enregistre = self.paiement
        if "date" in saisies:
            texte = compta.iso_vers_fr(enregistre["date_paiement"]) if enregistre else self.saisie_date.get().strip()
            try:
                datetime.strptime(texte, "%d/%m/%Y")
            except ValueError:
                messagebox.showwarning("Date invalide", "Saisissez la date au format jj/mm/aaaa.", parent=self)
                return
            extras["date"] = texte
        if "paiement" in saisies:
            paiement = enregistre["moyen"] if enregistre else self.combo_paiement.get()
            if not paiement:
                messagebox.showwarning("Moyen de paiement", "Choisissez le moyen de paiement.", parent=self)
                return
        if "prix" in saisies:
            try:
                prix = compta.lire_prix(enregistre["prix"] if enregistre else self.saisie_prix.get())
            except ValueError as exc:
                messagebox.showwarning("Prix", str(exc), parent=self)
                return
            tva = enregistre["tva"] if enregistre else self.combo_tva.get()
            extras["prix"] = compta.formater_prix(prix)
            extras["tva"] = compta.tva_pour_document(tva)
        if "destinataire" in saisies:
            extras["destinataire"] = self.saisie_destinataire.get().strip()

        try:
            chemin, avertissements = generer_document(
                self.cle_doc, self.patient, self.consultation, self.app.dossier_sortie, extras, paiement)
        except (FileNotFoundError, ValueError) as exc:
            # Messages écrits par l'application (modèle absent, consultation incohérente) : sans donnée de patient.
            messagebox.showerror("Document non généré", str(exc), parent=self)
            return
        except Exception as exc:
            journaliser_exception(f"Échec de la génération du document « {self.cle_doc} »", exc)
            messagebox.showerror(
                "Erreur",
                "Le document n'a pas pu être généré.\n\n"
                f"Le détail technique est enregistré dans :\n{FICHIER_JOURNAL}", parent=self)
            return

        pid = self.patient["id"]
        erreurs = []
        nom_patient = f"{self.patient.get('nom') or ''} {self.patient.get('prenom') or ''}".strip()
        doc_id = None
        try:
            # Suivi du fichier : permettra de retrouver sa version annotée (fiche du patient)
            doc_id = enregistrer_document_genere(pid, self.consultation.get("id"), self.cle_doc,
                                                 self.info["libelle"], chemin)
        except Exception as exc:
            journaliser_exception("Échec de l'enregistrement du suivi du document", exc)
        try:
            ajouter_historique(pid, nom_patient, "Document",
                               f"{self.info['libelle']} généré (consultation n°{self.consultation.get('id')}).")
        except Exception as exc:
            journaliser_exception("Échec de l'écriture de l'historique (document)", exc)

        # Copie systématique dans la fiche du patient (dossier « Documents générés ») : jamais d'écrasement
        # (nom déjà pris -> « nom (2) »). L'original reste dans le dossier de sortie (annotation, import).
        try:
            dossier_id = stockage.dossier_documents_generes(pid)
            fid = stockage.ajouter_fichier(pid, chemin, dossier_id)
            if doc_id is not None:
                lier_copie_document(doc_id, fid)   # le document et sa copie n'apparaissent qu'une fois
            if pid == self.app.patient_courant and self.app.panneau_fichiers is not None:
                self.app.panneau_fichiers.rafraichir()
        except Exception as exc:
            journaliser_exception("Échec de la copie du document dans la fiche", exc)
            erreurs.append("Le document est généré, mais sa copie dans le dossier du patient a échoué "
                           "(voir le journal).")

        self.destroy()
        if self.app._fiche_affichee == pid:
            # Fiche de ce patient affichée en lecture : nombre de fichiers et « Documents générés » à jour.
            self.app.charger_patient_fiche()
        if avertissements:
            messagebox.showwarning("Document généré avec avertissements", "\n".join(avertissements))
        self.app._fin_generation([chemin], erreurs)
