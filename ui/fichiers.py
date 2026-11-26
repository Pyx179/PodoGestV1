"""
Panneau « Dossiers & fichiers » de la fiche patient.

Chaque patient a sa propre arborescence (dossiers imbriqués). Les fichiers ajoutés sont
COPIÉS dans le stockage de PodoGest : l'original n'est jamais modifié ni déplacé.

La racine contient deux dossiers gérés par PodoGest (ni renommés ni supprimés) :
  - « Documents générés » : tous les documents Word générés pour le patient, avec leur état dans le
    dossier de sortie (calculé hors du fil de l'interface) et « Importer la version annotée » ;
    les versions annotées importées y arrivent aussi ;
  - « Autres » : tout le reste. Les ajouts faits depuis la racine y vont.
"""

import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import customtkinter as ctk

from config import (
    CARD, TEXT, MUTED, BORDER, ERROR, ERROR_HOVER, SUCCESS, ACCENT, ACCENT_HOVER,
    NEUTRAL, NEUTRAL_HOVER,
)
from database import (
    lister_dossiers, lister_fichiers, lire_dossier, lire_fichier, creer_dossier,
    renommer_dossier, renommer_fichier, lire_patient, ajouter_historique,
    lister_documents_generes, lire_document_genere, supprimer_document_genere,
)
from logs import journaliser_exception
import stockage
from . import taches

LARGEUR_NOM = 160            # largeur de base de la colonne « Nom » (elle s'étire)
MSG_DOSSIER_RESERVE ="Ce dossier est géré par PodoGest : il ne peut être ni renommé ni supprimé."


def _couleur_mode(couleur):
    """Couleur (clair, sombre) -> couleur du mode courant (le Treeview n'accepte qu'une couleur)."""
    if isinstance(couleur, (tuple, list)):
        return couleur[1] if ctk.get_appearance_mode() == "Dark" else couleur[0]
    return couleur


def taille_lisible(octets):
    octets = float(octets or 0)
    for unite in ("o", "Ko", "Mo", "Go"):
        if octets < 1024 or unite == "Go":
            return f"{int(octets)} o" if unite == "o" else f"{octets:.1f} {unite}".replace(".", ",")
        octets /= 1024


def _demander_nom(titre, texte):
    valeur = ctk.CTkInputDialog(title=titre, text=texte).get_input()
    return valeur.strip() if valeur else None


class PanneauFichiers(ctk.CTkFrame):

    def __init__(self, master, app, pid, on_change=None):
        super().__init__(master, fg_color=CARD, corner_radius=8)
        self.app = app
        self.polices = app.polices
        self.pid = pid
        self.on_change = on_change
        self.dossier_courant = None   # None = racine du patient
        self._jeton_etats = 0         # rafraîchissement en cours (un état d'un affichage précédent est ignoré)
        # Racine = « Documents générés » + « Autres » (les éléments encore à la racine sont rangés dans « Autres »)
        try:
            ranges = stockage.organiser_racine(pid)
            if ranges:
                self._journal(f"{ranges} élément(s) rangé(s) dans « {stockage.DOSSIER_AUTRES} ».")
        except Exception as exc:
            journaliser_exception("Échec de l'organisation des fichiers du patient", exc)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # --- Ligne 1 : dossier parent + fil d'Ariane + explorateur ---
        haut = ctk.CTkFrame(self, fg_color=CARD)
        haut.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 4))
        haut.grid_columnconfigure(1, weight=1)
        self.bouton_parent = self._btn(haut, "⬆  Parent", self.monter, NEUTRAL, NEUTRAL_HOVER, TEXT, width=100)
        self.bouton_parent.grid(row=0, column=0, padx=(0, 10))
        self.fil = ctk.CTkLabel(haut, text="", font=self.polices["gras"], text_color=TEXT, anchor="w")
        self.fil.grid(row=0, column=1, sticky="ew")
        self._btn(haut, "📂  Explorateur", self.ouvrir_emplacement, NEUTRAL, NEUTRAL_HOVER, TEXT, width=130
                  ).grid(row=0, column=2, padx=(10, 0))

        # --- Ligne 2 : ajouts ---
        ajouts = ctk.CTkFrame(self, fg_color=CARD)
        ajouts.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 6))
        self._btn(ajouts, "+ Fichiers…", self.ajouter_fichiers, width=120).pack(side="left", padx=(0, 8))
        self._btn(ajouts, "+ Dossier", self.nouveau_dossier, NEUTRAL, NEUTRAL_HOVER, TEXT, width=110
                  ).pack(side="left", padx=(0, 8))
        self._btn(ajouts, "Importer un dossier…", self.importer_dossier, NEUTRAL, NEUTRAL_HOVER, TEXT,
                  width=170).pack(side="left")

        # --- Tableau ---
        zone = ctk.CTkFrame(self, fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=8)
        zone.grid(row=2, column=0, sticky="nsew", padx=8)
        zone.grid_columnconfigure(0, weight=1)
        zone.grid_rowconfigure(0, weight=1)
        self.arbre = ttk.Treeview(zone, style="Podo.Treeview",
                                  columns=("nom", "type", "taille", "date", "etat"),
                                  show="headings", selectmode="browse")
        for col, texte, largeur, etire in (("nom", "Nom", LARGEUR_NOM, True), ("type", "Type", 60, False),
                                           ("taille", "Taille", 70, False), ("date", "Ajouté le", 120, False),
                                           ("etat", "État", 240, False)):
            self.arbre.heading(col, text=texte, anchor="w")
            self.arbre.column(col, width=largeur, anchor="w", stretch=etire)
        asc = ctk.CTkScrollbar(zone, command=self.arbre.yview)
        self.arbre.configure(yscrollcommand=asc.set)
        self.arbre.grid(row=0, column=0, sticky="nsew", padx=(4, 0), pady=4)
        asc.grid(row=0, column=1, sticky="ns", padx=(0, 4), pady=4)
        self.arbre.bind("<Double-1>", lambda e: self.ouvrir())
        self.arbre.bind("<Return>", lambda e: self.ouvrir())
        self.arbre.bind("<Delete>", lambda e: self.supprimer())
        self.arbre.bind("<Button-3>", self._menu_contextuel)
        self.arbre.bind("<Button-2>", self._menu_contextuel)

        # --- Ligne 3 : actions sur la sélection ---
        bas = ctk.CTkFrame(self, fg_color=CARD)
        bas.grid(row=3, column=0, sticky="ew", padx=8, pady=(8, 6))
        bas.grid_columnconfigure(4, weight=1)
        self._btn(bas, "Ouvrir", self.ouvrir, width=90).grid(row=0, column=0, padx=(0, 8))
        self._btn(bas, "Renommer…", self.renommer, NEUTRAL, NEUTRAL_HOVER, TEXT, width=110
                  ).grid(row=0, column=1, padx=(0, 8))
        self._btn(bas, "Supprimer", self.supprimer, ERROR, ERROR_HOVER, width=100).grid(row=0, column=2)
        # Visible seulement dans « Documents générés »
        self.bouton_importer = self._btn(bas, "Importer la version annotée", self.importer_version_annotee,
                                         width=200)
        self.bouton_importer.grid(row=0, column=3, padx=(8, 0))
        self.statut = ctk.CTkLabel(bas, text="", font=self.polices["texte"], text_color=MUTED,
                                   anchor="e", justify="right")
        self.statut.grid(row=0, column=4, sticky="ew", padx=(8, 0))

        self.rafraichir()

    def _btn(self, parent, texte, commande, couleur=ACCENT, survol=ACCENT_HOVER, texte_couleur="white", **kw):
        kw.setdefault("height", 34)
        return ctk.CTkButton(parent, text=texte, command=commande, fg_color=couleur, hover_color=survol,
                             text_color=texte_couleur, font=self.polices["gras"], corner_radius=8, **kw)

    # ------------------------------------------------------------------ affichage
    def _nom_patient(self):
        p = lire_patient(self.pid) or {}
        return f"{p.get('nom', '')} {p.get('prenom', '')}".strip()

    def rafraichir(self, message="", couleur=MUTED):
        if self.dossier_courant and not lire_dossier(self.dossier_courant):
            self.dossier_courant = None
        noms = stockage.chemin_dossier_noms(self.dossier_courant)
        self.fil.configure(text="  ›  ".join(["Dossiers"] + noms))
        self.bouton_parent.configure(state="normal" if self.dossier_courant else "disabled")

        self._jeton_etats += 1        # tout état calculé pour un affichage précédent sera ignoré
        self.arbre.delete(*self.arbre.get_children())
        # Le Treeview colore toute la ligne : couleur seulement pour les états qui demandent une action
        for cle, teinte in (("etat_ok", SUCCESS), ("etat_absent", ERROR), ("etat_neutre", TEXT)):
            self.arbre.tag_configure(cle, foreground=_couleur_mode(teinte))

        # « Documents générés » : tous les documents suivis du patient (leur copie n'est pas affichée en plus)
        docs = lister_documents_generes(self.pid) if self._dans_documents_generes() else []
        copies = {d["copie_fichier_id"] for d in docs if d.get("copie_fichier_id")}
        if docs:                      # colonne « État » et import : seulement dans « Documents générés »
            self.bouton_importer.grid()
            self.arbre.configure(displaycolumns=("nom", "type", "taille", "date", "etat"))
        else:
            self.bouton_importer.grid_remove()
            self.arbre.configure(displaycolumns=("nom", "type", "taille", "date"))
        # « Nom » s'étire pour remplir la largeur : on repart de sa largeur de base, sinon la colonne
        # « État » serait repoussée hors de la zone visible après un passage par un autre dossier.
        self.arbre.column("nom", width=LARGEUR_NOM)
        for doc in docs:
            self.arbre.insert("", "end", iid=f"g{doc['id']}", tags=("etat_neutre",), values=(
                f"📝  {doc.get('nom') or doc.get('libelle')}", "Généré", taille_lisible(doc.get("taille")),
                (doc.get("genere_le") or "")[:16], "Vérification…"))

        dossiers = lister_dossiers(self.pid, self.dossier_courant)
        fichiers = [f for f in lister_fichiers(self.pid, self.dossier_courant) if f["id"] not in copies]
        for d in dossiers:
            nb_d, nb_f = stockage.contenu_dossier(self.pid, d["id"])
            if d.get("parent_id") is None and d["nom"].lower() == stockage.DOSSIER_DOCS_GENERES.lower():
                # chaque document suivi compte une fois (sa copie éventuelle n'est pas comptée en plus)
                suivis = lister_documents_generes(self.pid)
                nb_f += len(suivis) - sum(1 for x in suivis if x.get("copie_fichier_id"))
            self.arbre.insert("", "end", iid=f"d{d['id']}", values=(
                f"📁  {d['nom']}", "Dossier", f"{nb_f} fichier{'s' if nb_f > 1 else ''}",
                (d.get("cree_le") or "")[:16], ""))
        for f in fichiers:
            ext = os.path.splitext(f["nom"])[1].lstrip(".").upper()
            self.arbre.insert("", "end", iid=f"f{f['id']}", values=(
                f"📄  {f['nom']}", ext or "Fichier", taille_lisible(f["taille"]),
                (f.get("ajoute_le") or "")[:16], ""))
        if message:
            self.statut.configure(text=message, text_color=couleur)
        elif not dossiers and not fichiers and not docs:
            self.statut.configure(text="Dossier vide.", text_color=MUTED)
        elif docs:
            texte = f"{len(docs)} document(s)" + (f" + {len(fichiers)} fichier(s)" if fichiers else "")
            self.statut.configure(text=texte, text_color=MUTED)
        else:
            self.statut.configure(text=f"{len(dossiers)} dossier(s), {len(fichiers)} fichier(s)",
                                  text_color=MUTED)
        if docs:
            self._verifier_etats(docs)
        if self.on_change:
            self.on_change()

    def _dans_documents_generes(self):
        d = lire_dossier(self.dossier_courant) if self.dossier_courant else None
        return bool(d) and d.get("parent_id") is None and \
            d["nom"].lower() == stockage.DOSSIER_DOCS_GENERES.lower()

    def _verifier_etats(self, docs):
        """État des documents dans le dossier de sortie (listdir/stat, lents sur OneDrive) : calculé dans un
        thread de lecture (aucun widget touché), appliqué sur le fil Tk SEULEMENT si ce panneau existe encore
        et affiche toujours le même dossier, pour le même rafraîchissement ; sinon le résultat est ignoré."""
        jeton, dossier = self._jeton_etats, self.dossier_courant
        docs = [dict(d) for d in docs]          # copie propre au thread

        def appliquer(ok, valeur):
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return                          # fenêtre fermée
            if jeton != self._jeton_etats or self.dossier_courant != dossier:
                return                          # autre dossier ou affichage plus récent : ignoré
            if not ok:
                journaliser_exception("Échec de la vérification des documents générés", valeur)
                valeur = {}
            for doc in docs:
                iid = f"g{doc['id']}"
                if not self.arbre.exists(iid):
                    continue
                etat = valeur.get(doc["id"])
                if etat is None:
                    texte, tag = "État indisponible", "etat_neutre"
                else:
                    texte, teinte = self.app._texte_etat_document(doc, etat[0])
                    tag = {SUCCESS: "etat_ok", ERROR: "etat_absent"}.get(teinte, "etat_neutre")
                self.arbre.set(iid, "etat", texte)
                self.arbre.item(iid, tags=(tag,))

        taches.lancer_en_fond(self.app, lambda: stockage.etats_documents_generes(docs), appliquer)

    def _selection(self):
        """('d', id) ou ('f', id) pour l'élément sélectionné, sinon None."""
        sel = self.arbre.selection()
        if not sel:
            return None
        return sel[0][0], int(sel[0][1:])

    def _journal(self, details):
        ajouter_historique(self.pid, self._nom_patient(), "Fichiers", details)

    def _lieu(self, dossier_id=None):
        d = lire_dossier(dossier_id if dossier_id is not None else self.dossier_courant)
        return f"« {d['nom']} »" if d else "la racine"

    def _cible_ajout(self):
        """Dossier où vont les ajouts : le dossier affiché, ou « Autres » depuis la racine."""
        return self.dossier_courant if self.dossier_courant else stockage.dossier_autres(self.pid)

    # ------------------------------------------------------------------ navigation
    def monter(self):
        d = lire_dossier(self.dossier_courant)
        self.dossier_courant = d["parent_id"] if d else None
        self.rafraichir()

    def ouvrir(self):
        sel = self._selection()
        if not sel:
            self.statut.configure(text="Sélectionnez un élément.", text_color=MUTED)
            return
        genre, ident = sel
        if genre == "d":
            self.dossier_courant = ident
            self.rafraichir()
            return
        if genre == "g":                  # document généré : original du dossier de sortie (annotation)
            self.app._ouvrir_document_genere(ident)
            return
        f = lire_fichier(ident)
        if not f:
            return
        chemin = stockage.chemin_fichier(f)
        if not os.path.exists(chemin):
            messagebox.showerror("Fichier introuvable",
                                 f"Le fichier « {f['nom']} » est introuvable sur le disque :\n{chemin}")
            return
        try:
            stockage.ouvrir_fichier(chemin)
        except Exception as exc:
            messagebox.showerror("Erreur", f"Impossible d'ouvrir le fichier :\n{exc}")

    def ouvrir_emplacement(self):
        from word_generator import ouvrir_dossier
        ouvrir_dossier(stockage.dossier_patient(self.pid))

    # ------------------------------------------------------------------ ajout
    def ajouter_fichiers(self):
        chemins = filedialog.askopenfilenames(
            title="Choisir les fichiers à joindre à la fiche",
            initialdir=self.app.dossier_sortie if os.path.isdir(self.app.dossier_sortie) else None)
        if not chemins:
            return
        dossier = self._cible_ajout()
        pid, lieu = self.pid, self._lieu(dossier)
        self.statut.configure(text="Copie en cours…", text_color=MUTED)

        def copier():                     # thread de travail : aucun widget ici
            ok, erreurs = 0, []
            for chemin in chemins:
                try:
                    stockage.ajouter_fichier(pid, chemin, dossier)
                    ok += 1
                except OSError as exc:
                    erreurs.append(f"{os.path.basename(chemin)} : {exc}")
            return ok, erreurs

        def fini(reussi, valeur):         # fil de l'interface
            if not reussi:                # erreur inattendue (base…) : remontée à l'interface, comme avant
                if self.winfo_exists():
                    self.rafraichir()
                raise valeur
            ok, erreurs = valeur
            if ok:
                self._journal(f"{ok} fichier(s) ajouté(s) dans {lieu}.")
            if self.winfo_exists():
                self.rafraichir(f"{ok} fichier(s) ajouté(s) dans {lieu} ✔" if ok else "", SUCCESS)
            if erreurs:
                messagebox.showerror("Certains fichiers n'ont pas pu être ajoutés", "\n".join(erreurs))
        self.app._executer_tache("Copie des fichiers en cours…", copier, fini)

    def nouveau_dossier(self):
        nom = _demander_nom("Nouveau dossier", "Nom du dossier :")
        if not nom:
            return
        cible = self._cible_ajout()
        nom = stockage.nom_libre(nom, stockage.noms_existants(self.pid, cible), True)
        creer_dossier(self.pid, nom, cible)
        self._journal(f"Dossier « {nom} » créé dans {self._lieu(cible)}.")
        self.rafraichir(f"Dossier « {nom} » créé dans {self._lieu(cible)} ✔", SUCCESS)

    def importer_dossier(self):
        source = filedialog.askdirectory(title="Choisir le dossier à importer (avec son contenu)")
        if not source:
            return
        dossier = self._cible_ajout()
        pid, lieu = self.pid, self._lieu(dossier)
        self.statut.configure(text="Import en cours…", text_color=MUTED)

        def fini(reussi, bilan):          # fil de l'interface
            if not reussi:                # erreur inattendue : remontée à l'interface, comme avant
                if self.winfo_exists():
                    self.rafraichir()
                raise bilan
            self._journal(f"Dossier « {bilan['nom']} » importé dans {lieu} "
                          f"({bilan['dossiers']} dossier(s), {bilan['fichiers']} fichier(s)).")
            if self.winfo_exists():
                self.rafraichir(f"« {bilan['nom']} » importé : {bilan['fichiers']} fichier(s) ✔", SUCCESS)
            if bilan["erreurs"]:
                messagebox.showwarning("Import partiel", "Certains éléments n'ont pas pu être copiés :\n"
                                       + "\n".join(bilan["erreurs"][:15]))
        self.app._executer_tache("Import du dossier en cours…",
                                 lambda: stockage.importer_dossier(pid, source, dossier), fini)

    # ------------------------------------------------------------------ renommer / supprimer
    def renommer(self):
        sel = self._selection()
        if not sel:
            self.statut.configure(text="Sélectionnez un élément.", text_color=MUTED)
            return
        genre, ident = sel
        if genre == "g":
            self.statut.configure(text="Le nom d'un document généré ne se modifie pas ici.", text_color=MUTED)
            return
        element = lire_dossier(ident) if genre == "d" else lire_fichier(ident)
        if not element:
            return
        if genre == "d" and stockage.est_dossier_reserve(element):
            messagebox.showinfo("Dossier protégé", MSG_DOSSIER_RESERVE)
            return
        nouveau = _demander_nom("Renommer", f"Nouveau nom pour « {element['nom']} » :")
        if not nouveau or nouveau == element["nom"]:
            return
        existants = [n for n in stockage.noms_existants(self.pid, self.dossier_courant) if n != element["nom"]]
        nouveau = stockage.nom_libre(nouveau, existants, genre == "d")
        (renommer_dossier if genre == "d" else renommer_fichier)(ident, nouveau)
        self._journal(f"« {element['nom']} » renommé en « {nouveau} ».")
        self.rafraichir("Renommé ✔", SUCCESS)

    def supprimer(self):
        sel = self._selection()
        if not sel:
            self.statut.configure(text="Sélectionnez un élément.", text_color=MUTED)
            return
        genre, ident = sel
        if genre == "g":
            self._retirer_document_genere(ident)
            return
        if genre == "d":
            d = lire_dossier(ident)
            if not d:
                return
            if stockage.est_dossier_reserve(d):
                messagebox.showinfo("Dossier protégé", MSG_DOSSIER_RESERVE)
                return
            nb_d, nb_f = stockage.contenu_dossier(self.pid, ident)
            detail = (f"\n\nIl contient {nb_f} fichier(s) et {nb_d} sous-dossier(s) qui seront "
                      f"supprimés aussi.") if (nb_d or nb_f) else ""
            if not messagebox.askyesno("Supprimer le dossier",
                                       f"Supprimer définitivement le dossier « {d['nom']} » ?{detail}"):
                return
            stockage.supprimer_dossier(self.pid, ident)
            self._journal(f"Dossier « {d['nom']} » supprimé ({nb_f} fichier(s)).")
        else:
            f = lire_fichier(ident)
            if not f:
                return
            if not messagebox.askyesno("Supprimer le fichier",
                                       f"Supprimer définitivement « {f['nom']} » de la fiche ?"):
                return
            stockage.supprimer_fichier(f)
            self._journal(f"Fichier « {f['nom']} » supprimé.")
        self.rafraichir("Supprimé ✔", SUCCESS)

    # ------------------------------------------------------------------ documents générés
    def _retirer_document_genere(self, doc_id):
        """Retire un document généré de la fiche : supprime sa copie dans la fiche et son suivi. Le fichier du
        dossier de sortie n'est JAMAIS touché ; les versions annotées importées restent (fichiers à part)."""
        doc = lire_document_genere(doc_id)
        if not doc:
            return
        if not messagebox.askyesno(
                "Retirer le document",
                f"Retirer « {doc.get('nom')} » de la fiche du patient ?\n\n"
                "Sa copie dans la fiche est supprimée. Le fichier du dossier de sortie n'est pas touché, "
                "et les versions annotées déjà importées restent dans la fiche."):
            return
        copie = lire_fichier(doc["copie_fichier_id"]) if doc.get("copie_fichier_id") else None
        if copie:
            stockage.supprimer_fichier(copie)
        supprimer_document_genere(doc_id)
        self._journal(f"Document généré « {doc.get('libelle')} » retiré de la fiche.")
        self.rafraichir("Retiré ✔", SUCCESS)

    def importer_version_annotee(self):
        sel = self._selection()
        if not sel or sel[0] != "g":
            self.statut.configure(text="Sélectionnez un document généré.", text_color=MUTED)
            return
        self.app._importer_document_genere(sel[1])     # rafraîchit ce panneau une fois importé

    # ------------------------------------------------------------------ menu clic droit
    def _menu_contextuel(self, event):
        iid = self.arbre.identify_row(event.y)
        if not iid:
            return
        self.arbre.selection_set(iid)
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Ouvrir", command=self.ouvrir)
        if iid.startswith("g"):
            menu.add_command(label="Importer la version annotée", command=self.importer_version_annotee)
            menu.add_separator()
            menu.add_command(label="Retirer de la fiche", command=self.supprimer)
        else:
            menu.add_command(label="Renommer…", command=self.renommer)
            menu.add_separator()
            menu.add_command(label="Supprimer", command=self.supprimer)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
