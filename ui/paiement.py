"""
Bloc « Paiement » réutilisable : saisie du paiement d'une consultation (prestation, prix, TVA, moyen de
paiement, date). Il est affiché aux trois endroits où l'on enregistre une consultation (fiche patient, page
« Nouvelle consultation », création d'un patient) et dans la fenêtre de régularisation de l'onglet
Comptabilité ; l'encaissement est créé par database.creer_consultation / creer_patient_avec_consultation
(dans la même transaction que la consultation) ou par database.enregistrer_paiement_consultation.

Catalogue : le menu des prestations se limite à celles proposées pour le type de consultation, et le prix
et la TVA suivent la prestation choisie. Tout vient de la table `prestations` (réglable dans Paramètres) :
aucun tarif n'est écrit dans ce module.

Règle « facultatif » (formulaires de consultation) : sans moyen de paiement choisi, le bloc ne crée aucun
paiement (la consultation est enregistrée « à régulariser »). Il est PRÉREMPLI (date du jour, prestation,
prix et TVA du catalogue). Il est considéré comme renseigné dès que l'un de ses champs diffère de ce
préremplissage (en pratique : dès qu'on choisit un moyen de paiement). Un bloc inchangé ne crée aucun
encaissement et ne déclenche jamais la question « abandonner les modifications ? ». Avec
`facultatif=False` (régularisation), le paiement est toujours exigé.

La section est repliable (SectionRepliable) : replier la masque sans rien effacer.

Ce module ne contient aucune boîte de dialogue : `lire()` lève ValueError (message lisible) et c'est
l'écran appelant qui l'affiche.
"""

from datetime import date

import customtkinter as ctk

import compta
import database
from config import BORDER, CARD, MOYENS_PAIEMENT, MUTED, NEUTRAL, NEUTRAL_HOVER, TAUX_TVA, TEXT
from .components import SectionRepliable


def _texte_prix(valeur):
    """35 -> « 35 » ; 35.5 -> « 35,50 » ; None -> «  »."""
    return "" if valeur is None else compta.formater_prix(valeur).replace(" €", "")


def _proposees(categorie, exclure=(), toutes=False):
    """Prestations du catalogue proposées pour ce type de consultation, sauf celles de `exclure`.
    `toutes` (« Ajouter un paiement ») : toutes les prestations utilisables (prix et TVA définis), celles du
    type de consultation d'abord, pour vendre une autre prestation (ex. semelles après des soins)."""
    if toutes:
        utilisables = [p for p in database.lister_prestations() if p["disponible"]]
        liste = sorted(utilisables, key=lambda p: categorie not in p["categories"])     # tri stable
    else:
        liste = database.lister_prestations(categorie)
    return [p for p in liste if p["libelle"] not in exclure]


def propositions(categorie, aujourdhui=None, exclure=(), toutes=False):
    """Valeurs proposées pour une consultation de ce type (« soins » / « biomeca ») : la 1re prestation du
    catalogue pour ce type, avec son prix et sa TVA. Type et prix vides si le catalogue ne propose rien.
    `exclure` : prestations à ne pas proposer (déjà payées pour la consultation) ; `toutes` : voir _proposees."""
    proposees = _proposees(categorie, exclure, toutes)
    premiere = proposees[0] if proposees else None
    return {"date": (aujourdhui or date.today()).strftime("%d/%m/%Y"),
            "type": premiere["libelle"] if premiere else "",
            "prix": _texte_prix(premiere["prix"]) if premiere else "",
            "tva": premiere["tva"] if premiere else TAUX_TVA[0]}


def _meme_prix(a, b):
    try:
        return compta.lire_prix(a) == compta.lire_prix(b)
    except ValueError:
        return a == b


class BlocPaiement(SectionRepliable):
    """Section « Paiement » repliable (replier ne vide rien : la saisie est conservée)."""

    def __init__(self, parent, polices, categorie="soins", facultatif=True, repliable=True, exclure=(),
                 toutes=False):
        """`exclure` : prestations retirées du menu (« Ajouter un paiement » : celles déjà payées pour la
        consultation, au plus un paiement par type). `toutes` : menu de toutes les prestations utilisables,
        celles du type de consultation d'abord (voir _proposees)."""
        super().__init__(parent, "PAIEMENT (FACULTATIF)" if facultatif else "PAIEMENT", polices,
                         pady_titre=(10, 2), repliable=repliable)
        self._propose = {}
        self._catalogue = {}
        self.facultatif = facultatif
        self._exclus = tuple(exclure)
        self._toutes = toutes
        corps = self.corps
        corps.grid_columnconfigure((0, 1), weight=1, uniform="paiement")

        aide = ("Choisissez le moyen de paiement pour enregistrer l'encaissement avec la consultation. "
                "Laissez tel quel s'il n'est pas encaissé maintenant : vous pourrez l'ajouter plus tard "
                "dans l'onglet Comptabilité." if facultatif else
                "Renseignez le paiement de cette consultation : prestation, prix, TVA et moyen de paiement.")
        ctk.CTkLabel(corps, text=aide, font=polices["label"], text_color=MUTED, anchor="w", justify="left",
                     wraplength=640).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 6))

        def etiquette(texte, ligne, colonne):
            ctk.CTkLabel(corps, text=texte, font=polices["label"], text_color=MUTED, anchor="w").grid(
                row=ligne, column=colonne, sticky="w", padx=(14, 6) if colonne == 0 else (6, 14), pady=(4, 2))

        def liste(valeurs, ligne, colonne, commande=None):
            combo = ctk.CTkComboBox(
                corps, values=valeurs, height=34, corner_radius=8, border_color=BORDER, fg_color=CARD,
                text_color=TEXT, button_color=NEUTRAL, button_hover_color=NEUTRAL_HOVER,
                font=polices["texte"], dropdown_font=polices["texte"], state="readonly", command=commande)
            combo.grid(row=ligne, column=colonne, sticky="ew",
                       padx=(14, 6) if colonne == 0 else (6, 14), pady=(0, 6))
            return combo

        def entree(ligne, colonne):
            e = ctk.CTkEntry(corps, height=34, corner_radius=8, border_color=BORDER, fg_color=CARD,
                             text_color=TEXT, font=polices["texte"])
            e.grid(row=ligne, column=colonne, sticky="ew",
                   padx=(14, 6) if colonne == 0 else (6, 14), pady=(0, 6))
            return e

        etiquette("Date du paiement (jj/mm/aaaa)", 1, 0)
        etiquette("Prestation", 1, 1)
        self.saisie_date = entree(2, 0)
        self.combo_type = liste([""], 2, 1, self._type_change)
        etiquette("Prix (€)", 3, 0)
        etiquette("TVA", 3, 1)
        self.saisie_prix = entree(4, 0)
        self.combo_tva = liste(TAUX_TVA, 4, 1)
        etiquette("Moyen de paiement", 5, 0)
        self.combo_moyen = liste(MOYENS_PAIEMENT, 6, 0)
        self.combo_moyen.grid_configure(pady=(0, 14))

        self.reinitialiser(categorie)

    # ------------------------------------------------------------------ catalogue
    def _charger_catalogue(self, categorie):
        """Relit le catalogue en base : menu limité au type de consultation ; prix et TVA de TOUTES les
        prestations (une prestation choisie à la main reste cherchable)."""
        self._catalogue = {p["libelle"]: p for p in database.lister_prestations()}
        noms = [p["libelle"] for p in _proposees(categorie, self._exclus, self._toutes)]
        self.combo_type.configure(values=noms or [""])
        return noms

    def _prix_catalogue(self, libelle):
        p = self._catalogue.get(libelle)
        return _texte_prix(p["prix"]) if p else ""

    def _tva_catalogue(self, libelle):
        p = self._catalogue.get(libelle)
        return p["tva"] if p and p["tva"] else None

    # ------------------------------------------------------------------ valeurs
    @staticmethod
    def _remplacer(entree, texte):
        entree.delete(0, "end")
        entree.insert(0, texte)

    def _champs(self):
        return {"date": self.saisie_date.get().strip(), "type": self.combo_type.get(),
                "prix": self.saisie_prix.get().strip(), "tva": self.combo_tva.get(),
                "moyen": self.combo_moyen.get()}

    def reinitialiser(self, categorie):
        """Remet le bloc à son préremplissage (date du jour, catalogue du type de consultation, moyen vide).
        L'instantané de comparaison est pris ICI, après le préremplissage."""
        self._charger_catalogue(categorie)
        self._propose = propositions(categorie, exclure=self._exclus, toutes=self._toutes)
        self._remplacer(self.saisie_date, self._propose["date"])
        self.combo_type.set(self._propose["type"])
        self._remplacer(self.saisie_prix, self._propose["prix"])
        self.combo_tva.set(self._propose["tva"])
        self.combo_moyen.set("")
        self._type_precedent = self._propose["type"]

    def definir_categorie(self, categorie):
        """Le type de consultation a changé : le menu se limite aux prestations de ce type. Les champs encore
        égaux à l'ancienne proposition suivent la nouvelle ; ce que l'utilisateur a modifié (et le moyen de
        paiement) est conservé. Une prestation qui n'existe pas pour le nouveau type est remplacée."""
        ancien = self._propose
        actuel = self._champs()
        prix_catalogue_actuel = self._prix_catalogue(actuel["type"])
        tva_catalogue_actuelle = self._tva_catalogue(actuel["type"])
        noms = self._charger_catalogue(categorie)
        nouveau = propositions(categorie, exclure=self._exclus, toutes=self._toutes)
        type_change = actuel["type"] == ancien["type"] or actuel["type"] not in noms
        if type_change:
            self.combo_type.set(nouveau["type"])
        if not actuel["prix"] or _meme_prix(actuel["prix"], ancien["prix"]) or \
                (type_change and prix_catalogue_actuel and _meme_prix(actuel["prix"], prix_catalogue_actuel)):
            self._remplacer(self.saisie_prix, nouveau["prix"] if type_change else actuel["prix"])
        if actuel["tva"] == ancien["tva"] or (type_change and actuel["tva"] == tva_catalogue_actuelle):
            self.combo_tva.set(nouveau["tva"] if type_change else actuel["tva"])
        nouveau["date"] = ancien["date"]
        self._propose = nouveau
        self._type_precedent = self.combo_type.get()

    def choisir_type(self, type_prestation):
        """Change la prestation (et déclenche, comme un clic, le suivi du prix et de la TVA du catalogue)."""
        self.combo_type.set(type_prestation)
        self._type_change(type_prestation)

    def _type_change(self, valeur):
        """Nouvelle prestation : le prix et la TVA du catalogue la suivent, sauf s'ils ont été saisis à la main."""
        precedent = self._type_precedent
        prix_precedent = self._prix_catalogue(precedent)
        prix = self.saisie_prix.get().strip()
        if not prix or (prix_precedent and _meme_prix(prix, prix_precedent)):
            self._remplacer(self.saisie_prix, self._prix_catalogue(valeur))
        tva_precedente = self._tva_catalogue(precedent)
        if tva_precedente and self.combo_tva.get() == tva_precedente and self._tva_catalogue(valeur):
            self.combo_tva.set(self._tva_catalogue(valeur))
        self._type_precedent = valeur

    # ------------------------------------------------------------------ état et lecture
    def est_renseigne(self):
        """True si le bloc diffère de son préremplissage (moyen choisi, ou autre champ modifié)."""
        c = self._champs()
        if c["moyen"]:
            return True
        if any(c[k] != self._propose[k] for k in ("date", "type", "tva")):
            return True
        return not _meme_prix(c["prix"], self._propose["prix"])

    def sans_moyen(self):
        """True si aucun moyen de paiement n'est choisi."""
        return not self.combo_moyen.get()

    def lire(self):
        """Bloc facultatif : None s'il n'est pas renseigné OU si aucun moyen de paiement n'est choisi (la
        consultation est alors enregistrée sans paiement : jamais de paiement incomplet). Sinon (ou toujours,
        si le bloc n'est pas facultatif) le paiement validé :
        {"date_paiement" (ISO), "type_prestation", "prix" (nombre), "tva", "moyen"}.
        Lève ValueError (message destiné à l'utilisateur) si une valeur est invalide."""
        if self.facultatif and (not self.est_renseigne() or self.sans_moyen()):
            return None
        c = self._champs()
        try:
            date_iso = compta.date_fr_vers_iso(c["date"])
        except ValueError:
            raise ValueError("Date du paiement invalide : saisissez-la au format jj/mm/aaaa.") from None
        compta.valider_encaissement(date_iso, c["type"], c["prix"], c["tva"], c["moyen"], types=list(self._catalogue))
        return {"date_paiement": date_iso, "type_prestation": c["type"], "prix": compta.lire_prix(c["prix"]),
                "tva": c["tva"], "moyen": c["moyen"]}
