"""
Composants graphiques réutilisables (Champs de formulaire) pour PodoGest.
"""

import os
import unicodedata
import tkinter as tk

import customtkinter as ctk
from config import (
    ACCENT, ACCENT_HOVER, BG, BORDER, CARD, MUTED, NEUTRAL, NEUTRAL_HOVER, TEXT, Champ,
)

try:                                        # suivi du thème clair/sombre de CustomTkinter
    from customtkinter import AppearanceModeTracker as _SuiviTheme
except Exception:                           # API absente : couleur du mode courant, sans suivi
    _SuiviTheme = None
try:                                        # mise à l'échelle (DPI Windows) des marges, comme les widgets CTk
    from customtkinter import ScalingTracker as _SuiviEchelle
except Exception:
    _SuiviEchelle = None


def _mode_sombre():
    try:
        return ctk.get_appearance_mode().lower() == "dark"
    except Exception:
        return False


def _teinte(couleur, sombre):
    """Couleur du mode courant : `couleur` est un tuple (clair, sombre) de config, ou une couleur simple."""
    if isinstance(couleur, (tuple, list)):
        return couleur[1 if sombre else 0]
    return couleur


def _echelle_de(widget):
    """Facteur d'échelle (DPI Windows × réglage CTk) de la fenêtre de `widget`, comme pour un widget CTk."""
    if _SuiviEchelle is not None:
        try:
            return float(_SuiviEchelle.get_widget_scaling(widget))
        except Exception:
            pass
    return 1.0


def _police_a_l_echelle(police, echelle):
    """Police Tk équivalente à `police` (CTkFont) à l'échelle donnée, comme la calcule un widget CTk."""
    try:
        return police.create_scaled_tuple(echelle)
    except AttributeError:
        return police


SUR_ACCENT = ("white", "#17191f")   # texte posé sur la couleur d'accent (sélection) : contraste clair/sombre


# H1 : mises à jour regroupées de la barre de défilement des zones défilantes. Essai A/B : la variable
# d'environnement PODOGEST_SANS_H1=1 (dev\lancer_test_sans_h1.bat) rétablit le comportement d'origine ; le banc
# de mesure le fait avec PG_SANS_H1.
REGROUPER_MAJ_BARRES = not os.environ.get("PODOGEST_SANS_H1")


def regrouper_maj_barre(zone):
    """H1 — Barre de défilement d'une CTkScrollableFrame mise à jour au repos (`after_idle`), une fois pour
    plusieurs crans de molette, au lieu d'être redessinée à chaque changement de la vue.

    Sans cela, `CTkScrollbar._draw()` (bibliothèque) appelle `update_idletasks()` à chaque mise à jour : Tk
    exécute alors de façon synchrone tout l'affichage en attente de la zone, à chaque cran. Ici, la bibliothèque
    n'est pas modifiée : seule l'instance de la barre de cette zone est concernée.
    - les valeurs les plus récentes sont appliquées (jamais une position périmée) ;
    - le rafraîchissement forcé du canevas de cette barre est retiré (Tk le redessine au repos, comme tout widget) ;
    - le rappel en attente est annulé si la barre est détruite (pas de « invalid command name »).
    Sans effet si la zone n'a pas la structure attendue ou si c'est déjà fait (appel répétable)."""
    if not REGROUPER_MAJ_BARRES:
        return False
    barre = getattr(zone, "_scrollbar", None)
    canevas = getattr(zone, "_parent_canvas", None)
    if barre is None or canevas is None or getattr(barre, "_podogest_maj_regroupee", False):
        return False
    try:
        option = "xscrollcommand" if getattr(zone, "_orientation", "vertical") == "horizontal" else "yscrollcommand"
        appliquer_direct = barre.set               # méthode d'origine (CTkScrollbar.set → _draw)
        etat = {"valeurs": None, "id": None}

        def appliquer():
            etat["id"] = None
            valeurs, etat["valeurs"] = etat["valeurs"], None
            if valeurs is not None:
                try:
                    appliquer_direct(*valeurs)
                except tk.TclError:                # barre détruite entre-temps
                    pass

        def set_regroupe(debut, fin):
            etat["valeurs"] = (debut, fin)
            if etat["id"] is None:
                etat["id"] = barre.after_idle(appliquer)

        def annuler(event):
            if str(event.widget) == str(barre) and etat["id"] is not None:
                try:
                    barre.after_cancel(etat["id"])
                except Exception:
                    pass
                etat["id"] = None

        barre._canvas.update_idletasks = lambda: None   # instance seulement : l'affichage se fait au repos
        tk.Misc.bind(barre, "<Destroy>", annuler, "+")  # tk.Misc : CTkScrollbar.bind viserait son canevas
        canevas.configure(**{option: set_regroupe})
        barre.set = set_regroupe
        barre._podogest_maj_regroupee = True
        return True
    except Exception:                               # structure CTk inattendue : comportement d'origine
        return False


def annuler_minuteries(widget):
    """Annule les minuteries Tk (`after`) encore planifiées dont la commande appartient à `widget`.

    `destroy()` supprime les commandes Tcl d'un widget mais PAS ses minuteries : à l'échéance, Tcl appelle un nom
    de commande disparu (« invalid command name … »). Si ce nom a entre-temps été repris par une nouvelle commande
    (tkinter nomme une commande d'après l'adresse mémoire de l'objet Python, réutilisée, et le nom de la
    fonction, ex. « <lambda> »), c'est cette autre fonction qui est appelée, sans argument : en autotest,
    « SectionRepliable…<lambda>() missing 1 required positional argument: 'e' ». À appeler AVANT destroy()."""
    commandes = set(getattr(widget, "_tclCommands", None) or ())
    if not commandes:
        return 0
    annulees = 0
    try:
        for ident in widget.tk.splitlist(widget.tk.call("after", "info")):
            try:
                script = widget.tk.splitlist(widget.tk.call("after", "info", ident))[0]
            except tk.TclError:                      # minuterie terminée entre-temps
                continue
            if script in commandes:
                widget.tk.call("after", "cancel", ident)
                annulees += 1
    except tk.TclError:
        pass
    return annulees


class ZoneTexte(ctk.CTkTextbox):
    """CTkTextbox dont les minuteries sont annulées à la destruction. La bibliothèque vérifie ses barres de
    défilement toutes les 200 ms (`after(…, lambda: …)`) sans jamais annuler cette boucle : voir
    `annuler_minuteries`. À utiliser à la place de ctk.CTkTextbox."""

    def destroy(self):
        annuler_minuteries(self)
        super().destroy()


class _SuiviLeger:
    """Base des widgets Tk NATIFS légers (tk.Frame, tk.Entry, tk.Label) qui remplacent des widgets CTk là où ils
    sont nombreux. Un widget CTk est un Canvas redessiné (coins arrondis) à chaque changement de taille ; un
    widget natif ne coûte presque rien. Pour garder le même rendu, cette base reproduit ce que fait CTk :

      - suivi de la bascule de thème clair/sombre (`_appliquer_theme(sombre)`, à définir) ;
      - mise à l'échelle (affichage à 125 % / 150 % sous Windows) des marges `padx`/`pady`/`ipadx`/`ipady`
        de `pack`/`grid`/`place`, et des tailles propres au widget (`_appliquer_echelle()`, facultatif) ;
      - désinscription des deux suivis à la destruction (pas d'accumulation).

    La classe fille règle `self._echelle` (voir `_echelle_de(parent)`) AVANT de créer le widget Tk, puis
    appelle `self._demarrer_suivi()` juste après."""

    _echelle = 1.0
    _dernier_placement = None           # (méthode, options) pour réappliquer après un changement d'échelle
    _suit_theme = _suit_echelle = False

    def _demarrer_suivi(self):
        if _SuiviTheme is not None:
            try:
                _SuiviTheme.add(self._maj_theme, self)
                self._suit_theme = True
            except Exception:
                pass
        if _SuiviEchelle is not None:
            try:
                _SuiviEchelle.add_widget(self._maj_echelle, self)
                self._suit_echelle = True
            except Exception:
                pass

    def _maj_theme(self, mode):
        self._appliquer_theme(str(mode).lower() == "dark")

    def _appliquer_theme(self, sombre):
        raise NotImplementedError

    def _appliquer_echelle(self):
        """Tailles propres au widget (police, bordure, retour à la ligne) : rien par défaut."""

    def _maj_echelle(self, echelle_widget, _echelle_fenetre=None):
        self._echelle = float(echelle_widget)
        self._appliquer_echelle()
        if self._dernier_placement is not None:
            methode, options = self._dernier_placement
            methode(self, **self._a_l_echelle(options))

    # ---- mise à l'échelle des marges, comme CTkBaseClass
    def _a_l_echelle(self, options):
        options = dict(options)
        for cle in ("padx", "pady", "ipadx", "ipady", "x", "y"):
            val = options.get(cle)
            if isinstance(val, (int, float)):
                options[cle] = val * self._echelle
            elif isinstance(val, tuple):
                options[cle] = tuple(v * self._echelle for v in val)
        return options

    def pack(self, **options):
        self._dernier_placement = (tk.Pack.pack_configure, options)
        return tk.Pack.pack_configure(self, **self._a_l_echelle(options))

    def grid(self, **options):
        self._dernier_placement = (tk.Grid.grid_configure, options)
        return tk.Grid.grid_configure(self, **self._a_l_echelle(options))

    def place(self, **options):
        self._dernier_placement = (tk.Place.place_configure, options)
        return tk.Place.place_configure(self, **self._a_l_echelle(options))

    def pack_forget(self):
        self._dernier_placement = None
        return tk.Pack.pack_forget(self)

    def grid_forget(self):
        self._dernier_placement = None
        return tk.Grid.grid_forget(self)

    def place_forget(self):
        self._dernier_placement = None
        return tk.Place.place_forget(self)

    def destroy(self):
        if self._suit_theme:
            try:
                _SuiviTheme.remove(self._maj_theme)
            except Exception:
                pass
            self._suit_theme = False
        if self._suit_echelle:
            try:
                _SuiviEchelle.remove_widget(self._maj_echelle, self)
            except Exception:
                pass
            self._suit_echelle = False
        super().destroy()


class CadreLeger(_SuiviLeger, tk.Frame):
    """Cadre PUREMENT STRUCTUREL (sans bordure ni coins visibles, de la couleur de son parent), bien plus
    léger qu'un CTkFrame (≈ 0,2 ms au lieu de 2,5 ms) : pour les éléments répétés de la fiche en lecture.

    - `couleur` est un tuple (clair, sombre) de config (BG, CARD…) ; le fond suit la bascule de thème.
    - `cget("bg")` renvoie ce TUPLE : les widgets CTk créés dedans lisent le fond de leur parent par
      `cget("bg")` et suivent alors le thème eux-mêmes (avec une simple couleur, ils resteraient figés).
    - Les marges (`padx`/`pady`) de `pack`/`grid` sont mises à l'échelle comme celles des widgets CTk
      (affichage à 125 % / 150 % sous Windows) : le rendu reste identique à celui d'un CTkFrame."""

    def __init__(self, parent, couleur=BG, **kw):
        self._couleur = couleur
        self._echelle = _echelle_de(parent)
        tk.Frame.__init__(self, parent, bg=_teinte(couleur, _mode_sombre()), highlightthickness=0, bd=0, **kw)
        self._demarrer_suivi()

    def _couleur_mode(self, sombre):
        return _teinte(self._couleur, sombre)

    def _appliquer_theme(self, sombre):
        # tk.Frame.configure (méthode de classe) : contourne les surcharges que CTk installe sur l'instance,
        # qui imposeraient une couleur fixe (non suivie) aux enfants CTk.
        tk.Frame.configure(self, bg=self._couleur_mode(sombre))

    def cget(self, option):
        if option in ("bg", "background"):
            return self._couleur
        return super().cget(option)


class CelluleLegere(_SuiviLeger, tk.Entry):
    """Cellule de saisie des tableaux biomécaniques : tk.Entry natif au lieu d'un CTkEntry (≈ 1 ms au lieu
    de 5 ms à la création, et RIEN à redessiner au redimensionnement ni au défilement). Coins carrés, bordure
    fine (couleur d'accent quand la cellule a le focus), couleurs du thème clair/sombre.

    Même interface de saisie qu'un CTkEntry pour ChampUI : `get()`, `insert(index, texte)`, `delete(a, b)`.
    La bordure « plate » (`bd`) sert de marge intérieure : le texte ne touche pas le trait."""

    MARGE = 6                       # marge intérieure, en pixels à 100 % (hauteur totale ≈ celle du CTkEntry)

    def __init__(self, parent, police, fond=CARD, texte=TEXT, bordure=BORDER, focus=ACCENT):
        self._police = police
        self._couleurs = (fond, texte, bordure, focus)
        self._echelle = _echelle_de(parent)
        tk.Entry.__init__(self, parent, relief="flat", **self._options_echelle(),
                          **self._options_theme(_mode_sombre()))
        self._demarrer_suivi()

    def _options_theme(self, sombre):
        fond, texte, bordure, focus = (_teinte(c, sombre) for c in self._couleurs)
        return dict(bg=fond, fg=texte, insertbackground=texte, highlightbackground=bordure,
                    highlightcolor=focus, selectbackground=focus, selectforeground=_teinte(SUR_ACCENT, sombre),
                    disabledbackground=fond, readonlybackground=fond)

    def _options_echelle(self):
        return dict(font=_police_a_l_echelle(self._police, self._echelle),
                    bd=round(self.MARGE * self._echelle), highlightthickness=max(1, round(self._echelle)))

    def _appliquer_theme(self, sombre):
        tk.Entry.configure(self, **self._options_theme(sombre))

    def _appliquer_echelle(self):
        tk.Entry.configure(self, **self._options_echelle())


class LibelleLeger(_SuiviLeger, tk.Label):
    """Libellé natif (tk.Label) pour les en-têtes et cellules en lecture des tableaux : même texte, police et
    couleurs qu'un CTkLabel, sans Canvas à redessiner. `fond` doit être la couleur du conteneur (tuple du
    thème) ; `wraplength` est donné en pixels à 100 % et mis à l'échelle comme dans CTk."""

    MARGE_VERTICALE = 4             # pixels à 100 % au-dessus et au-dessous du texte

    def __init__(self, parent, texte, police, couleur=TEXT, fond=CARD, wraplength=0, justify="left",
                 anchor="center"):
        self._police = police
        self._couleurs = (fond, couleur)
        self._wraplength = wraplength
        self._echelle = _echelle_de(parent)
        tk.Label.__init__(self, parent, text=texte, justify=justify, anchor=anchor, bd=0, highlightthickness=0,
                          padx=0, **self._options_echelle(), **self._options_theme(_mode_sombre()))
        self._demarrer_suivi()

    def _options_theme(self, sombre):
        fond, couleur = (_teinte(c, sombre) for c in self._couleurs)
        return dict(bg=fond, fg=couleur)

    def _options_echelle(self):
        return dict(font=_police_a_l_echelle(self._police, self._echelle),
                    wraplength=round(self._wraplength * self._echelle),
                    pady=round(self.MARGE_VERTICALE * self._echelle))

    def _appliquer_theme(self, sombre):
        tk.Label.configure(self, **self._options_theme(sombre))

    def _appliquer_echelle(self):
        tk.Label.configure(self, **self._options_echelle())


class ChampUI:
    """Champ de formulaire avec prise en charge des tableaux."""

    def __init__(self, parent, champ: Champ, polices):
        self.champ = champ
        self.cellules = {}
        self.widget = None

        self.cadre = ctk.CTkFrame(parent, fg_color="transparent")
        self.cadre.grid_columnconfigure(0, weight=1)

        commun = dict(
            border_color=BORDER,
            fg_color=CARD,
            text_color=TEXT,
            font=polices["texte"],
        )

        if champ.type == "tableau":
            ctk.CTkLabel(
                self.cadre,
                text=champ.libelle,
                font=polices["label"],
                text_color=MUTED,
                anchor="w",
            ).grid(row=0, column=0, sticky="w", pady=(0, 6))

            table = ctk.CTkFrame(
                self.cadre,
                fg_color=CARD,
                corner_radius=8,
            )
            table.grid(row=1, column=0, sticky="ew")
            table.grid_columnconfigure(0, weight=3)

            for j in range(1, len(champ.colonnes)):
                table.grid_columnconfigure(j, weight=2, uniform=champ.cle)

            # Cellules NATIVES (CelluleLegere / LibelleLeger) : un tableau compte jusqu'à 54 saisies et
            # 37 libellés ; en CTk, chacun se redessinait à chaque redimensionnement (audit, point M1).
            for j, titre in enumerate(champ.colonnes):
                LibelleLeger(
                    table,
                    titre,
                    polices["label"],
                    couleur=ACCENT,
                    fond=CARD,
                    wraplength=200,
                    justify="left",
                ).grid(
                    row=0, column=j, sticky="nsew",
                    padx=4, pady=6,
                )

            for i, libelle_ligne in enumerate(champ.lignes, start=1):
                LibelleLeger(
                    table,
                    libelle_ligne,
                    polices["texte"],
                    couleur=TEXT,
                    fond=CARD,
                    wraplength=230,
                    justify="left",
                ).grid(
                    row=i, column=0, sticky="nsew",
                    padx=5, pady=4,
                )

                self.cellules[libelle_ligne] = {}

                for j, titre_colonne in enumerate(
                    champ.colonnes[1:], start=1
                ):
                    cellule = CelluleLegere(table, polices["texte"])
                    cellule.grid(
                        row=i, column=j, sticky="ew",
                        padx=3, pady=3,
                    )
                    self.cellules[libelle_ligne][titre_colonne] = cellule

            return

        ctk.CTkLabel(
            self.cadre,
            text=champ.libelle,
            font=polices["label"],
            text_color=MUTED,
            anchor="w",
        ).grid(row=0, column=0, sticky="w", pady=(0, 2))

        if champ.type == "text":
            self.widget = ZoneTexte(
                self.cadre,
                height=100,
                border_width=1,
                corner_radius=8,
                wrap="word",
                **commun,
            )

        elif champ.type == "combo":
            self.widget = ctk.CTkComboBox(
                self.cadre,
                values=champ.options,
                height=34,
                corner_radius=8,
                border_width=1,
                button_color=NEUTRAL,
                button_hover_color=NEUTRAL_HOVER,
                dropdown_font=polices["texte"],
                **commun,
            )
            self.widget.set("")

        else:
            placeholder = (
                "jj/mm/aaaa" if champ.type == "date" else None
            )
            self.widget = ctk.CTkEntry(
                self.cadre,
                height=34,
                corner_radius=8,
                border_width=1,
                placeholder_text=placeholder,
                **commun,
            )

        self.widget.grid(row=1, column=0, sticky="ew")

    def get(self):
        if self.champ.type == "tableau":
            return {
                ligne: {
                    colonne: cellule.get().strip()
                    for colonne, cellule in valeurs.items()
                }
                for ligne, valeurs in self.cellules.items()
            }

        if self.champ.type == "text":
            return self.widget.get("1.0", "end-1c").strip()

        return self.widget.get().strip()

    def _vider_tableau(self):
        for cellules_ligne in self.cellules.values():
            for cellule in cellules_ligne.values():
                cellule.delete(0, "end")

    def set(self, valeur):
        valeur = valeur or ""

        if self.champ.type == "tableau":
            # Toujours repartir d'un tableau vide : sinon les cellules non présentes dans
            # `valeur` (ou une valeur vide) garderaient la saisie précédente.
            self._vider_tableau()
            if not isinstance(valeur, dict):
                return

            for ligne, colonnes in valeur.items():
                if ligne not in self.cellules or not isinstance(colonnes, dict):
                    continue

                for colonne, texte in colonnes.items():
                    cellule = self.cellules[ligne].get(colonne)
                    if cellule:
                        cellule.insert(0, str(texte or ""))

        elif self.champ.type == "text":
            self.widget.delete("1.0", "end")
            self.widget.insert("1.0", str(valeur))

        elif self.champ.type == "combo":
            self.widget.set(str(valeur))

        else:
            self.widget.delete(0, "end")
            self.widget.insert(0, str(valeur))

    def clear(self):
        """Remet le champ dans l'état d'un champ neuf. Pour une saisie simple, on efface sans réinsérer
        de texte vide : CTkEntry remet alors son texte indicatif (« jj/mm/aaaa »), que `set("")` perdrait."""
        if self.champ.type in ("tableau", "text", "combo"):
            self.set("")
        else:
            self.widget.delete(0, "end")


class CarteAccueil(ctk.CTkFrame):
    """Grande carte cliquable de l'écran d'accueil : titre et description CENTRÉS (horizontalement et
    verticalement), changement de couleur au survol, curseur « main »."""

    def __init__(self, parent, titre, description, commande, polices, accent=False, largeur=400, hauteur=170):
        self._commande = commande
        self._fond = ACCENT if accent else CARD
        self._survol = ACCENT_HOVER if accent else NEUTRAL_HOVER
        super().__init__(parent, width=largeur, height=hauteur, fg_color=self._fond, corner_radius=16,
                         border_width=0 if accent else 1, border_color=BORDER)
        self.grid_propagate(False)
        self.pack_propagate(False)

        interieur = ctk.CTkFrame(self, fg_color="transparent")
        interieur.place(relx=0.5, rely=0.5, anchor="center")
        # Carte bleue : texte blanc en mode clair, texte foncé en mode sombre (le bleu y est plus clair : contraste)
        sur_accent = ("white", "#17191f")
        couleur_titre = sur_accent if accent else TEXT
        couleur_desc = sur_accent if accent else MUTED
        self.titre = ctk.CTkLabel(interieur, text=titre, font=polices["carte_titre"], text_color=couleur_titre,
                                  justify="center")
        self.titre.pack()
        self.description = ctk.CTkLabel(interieur, text=description, font=polices["carte_desc"],
                                        text_color=couleur_desc, justify="center", wraplength=largeur - 70)
        self.description.pack(pady=(10, 0))

        for widget in (self, interieur, self.titre, self.description):
            widget.configure(cursor="hand2")
            widget.bind("<Enter>", self._maj_survol)
            widget.bind("<Leave>", lambda e: self.after(1, self._maj_survol))
            widget.bind("<Button-1>", lambda e: self.invoquer())

    def _maj_survol(self, event=None):
        """Colore la carte tant que le pointeur est dessus (y compris au-dessus de ses textes)."""
        try:
            x, y = self.winfo_pointerxy()
            sous_pointeur = self.winfo_containing(x, y)
            dedans = sous_pointeur is not None and str(sous_pointeur).startswith(str(self))
            self.configure(fg_color=self._survol if dedans else self._fond)
        except Exception:
            pass                                    # fenêtre en cours de fermeture

    def invoquer(self):
        self._commande()


class SectionRepliable(ctk.CTkFrame):
    """Section d'écran avec un en-tête cliquable (caret ▾ ouvert / ▸ replié) qui masque ou affiche son corps.

    Le contenu se construit dans `self.corps`. Replier MASQUE le corps (`pack_forget`), il n'est jamais
    détruit : les champs gardent leurs valeurs, et la détection de « saisie non enregistrée » n'est pas
    faussée. Toutes les sections sont dépliées à la création. Les widgets d'en-tête sont séparés
    (`caret`, `titre`) : `titre` ne contient que le titre."""

    def __init__(self, parent, titre, polices, fg_color=BG, bordure=True, police="section",
                 padx_titre=14, pady_titre=(10, 4), separateur=False, repliable=True):
        super().__init__(parent, fg_color=fg_color, corner_radius=8, border_width=1 if bordure else 0,
                         border_color=BORDER)
        self.ouverte = True
        self.repliable = repliable
        self._padx_titre = padx_titre
        self.entete = ctk.CTkFrame(self, fg_color="transparent")
        self.entete.pack(fill="x", padx=padx_titre, pady=pady_titre)
        self.caret = None
        if repliable:
            self.caret = ctk.CTkLabel(self.entete, text="▾", font=polices["gras"], text_color=ACCENT, width=18)
            self.caret.pack(side="left")
        self.titre = ctk.CTkLabel(self.entete, text=titre, font=polices[police], text_color=ACCENT, anchor="w")
        self.titre.pack(side="left", padx=(4, 0) if repliable else 0)
        self._separateur = ctk.CTkFrame(self, height=1, fg_color=BORDER) if separateur else None
        self.corps = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self._afficher_corps()
        if repliable:
            for widget in (self.entete, self.caret, self.titre):
                widget.configure(cursor="hand2")
                widget.bind("<Button-1>", lambda e: self.basculer())

    def _afficher_corps(self):
        if self._separateur is not None:
            self._separateur.pack(fill="x", padx=self._padx_titre, pady=(0, 8))
        self.corps.pack(fill="both", expand=True)

    def definir(self, ouverte):
        """Déplie (True) ou replie (False) la section. Sans effet si elle n'est pas repliable."""
        ouverte = bool(ouverte)
        if not self.repliable or ouverte == self.ouverte:
            return
        self.ouverte = ouverte
        if ouverte:
            self._afficher_corps()
        else:
            self.corps.pack_forget()
            if self._separateur is not None:
                self._separateur.pack_forget()
        self.caret.configure(text="▾" if ouverte else "▸")

    def basculer(self):
        self.definir(not self.ouverte)


def sections_repliables(conteneur):
    """Toutes les SectionRepliable contenues (à n'importe quelle profondeur) dans `conteneur`."""
    trouvees = []

    def parcourir(widget):
        for enfant in widget.winfo_children():
            if isinstance(enfant, SectionRepliable):
                trouvees.append(enfant)
            parcourir(enfant)
    parcourir(conteneur)
    return trouvees


def regler_sections(conteneur, ouvertes):
    """Déplie ou replie toutes les sections de `conteneur` (celles qui existent au moment du clic)."""
    for section in sections_repliables(conteneur):
        section.definir(ouvertes)


class BarreSections(ctk.CTkFrame):
    """Boutons « Tout replier » / « Tout déplier » agissant sur les sections contenues dans `conteneur`
    (qui peut être donné plus tard avec `definir_conteneur`, si la barre est créée avant la zone)."""

    def __init__(self, parent, polices, conteneur=None):
        super().__init__(parent, fg_color="transparent")
        self._conteneur = conteneur
        for texte, ouvertes in (("▸ Tout replier", False), ("▾ Tout déplier", True)):
            ctk.CTkButton(self, text=texte, width=110, height=28, corner_radius=8, fg_color=NEUTRAL,
                          hover_color=NEUTRAL_HOVER, text_color=TEXT, font=polices["label"],
                          command=lambda o=ouvertes: self.regler(o)).pack(side="left", padx=(0, 6))

    def definir_conteneur(self, conteneur):
        self._conteneur = conteneur

    def regler(self, ouvertes):
        if self._conteneur is not None:
            regler_sections(self._conteneur, ouvertes)


# ---------------------------------------------------------------------------------------------------------------
# Tri des tableaux (ttk.Treeview) par clic sur l'en-tête
# ---------------------------------------------------------------------------------------------------------------
# Fluidité : les valeurs d'une colonne sont lues en UN appel Tcl (et non un appel par ligne), et le nouvel ordre
# est posé en UN appel (`set_children`) ; les lignes ne sont ni recréées ni modifiées : sélection, tags et
# valeurs restent intacts. Sans tri choisi, `reappliquer_tri` ne fait rien (aucun coût ajouté aux listes).
# Seules les colonnes données à `activer_tri` sont triables (choix du développeur : pas les prix, motifs…).

# Lecture groupée : liste plate « iid valeur iid valeur … » des éléments de 1er niveau, pour une colonne.
_TCL_LIRE_COLONNE = "{w c} {set r {}; foreach i [$w children {}] {lappend r $i [$w set $i $c]}; return $r}"

FLECHE_DECROISSANT, FLECHE_CROISSANT = " ▼", " ▲"


def _cle_texte(valeur):
    """Texte comparé sans accents ni majuscules ; vide -> None (toujours en dernier)."""
    texte = str(valeur).strip()
    if not texte:
        return None
    if not texte.isascii():
        texte = "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c))
    return texte.casefold()


def _cle_date(valeur):
    """« JJ/MM/AAAA » ou « JJ/MM/AAAA HH:MM » -> (a, m, j, h, min) ; vide ou invalide -> None."""
    texte = str(valeur).strip()
    try:
        date, _, heure = texte.partition(" ")
        j, m, a = date.split("/")
        j, m, a = int(j), int(m), int(a)
        h, mi = (int(x) for x in heure.strip().split(":")[:2]) if heure.strip() else (0, 0)
    except ValueError:
        return None
    if not (1 <= j <= 31 and 1 <= m <= 12 and a > 0 and 0 <= h <= 23 and 0 <= mi <= 59):
        return None
    return a, m, j, h, mi


_CLES_TRI = {"texte": _cle_texte, "date": _cle_date, "dateheure": _cle_date}


def activer_tri(arbre, types, tri_initial=None):
    """Rend les colonnes de `types` ({colonne: "date"|"dateheure"|"texte"}) triables par clic sur leur en-tête.
    1er clic : dates décroissantes, texte A→Z ; 2e clic : inverse ; autre colonne : nouveau tri. Valeur vide
    ou invalide toujours en dernier. ▲/▼ dans l'en-tête trié. Les autres colonnes ne réagissent pas au clic.

    `tri_initial` = (colonne, décroissant) appliqué dès le premier remplissage.
    Après chaque remplissage de la liste, appeler `reappliquer_tri(arbre)`."""
    inconnus = set(types.values()) - set(_CLES_TRI)
    if inconnus:
        raise ValueError(f"type de tri inconnu : {sorted(inconnus)}")
    arbre._podo_tri = {"types": dict(types), "col": None, "desc": False,
                       "entetes": {col: arbre.heading(col, "text") for col in types}}
    for col in types:
        arbre.heading(col, command=lambda c=col: _cliquer_entete(arbre, c))
    if tri_initial:
        etat = arbre._podo_tri
        etat["col"], etat["desc"] = tri_initial
        _maj_entetes(arbre)


def _cliquer_entete(arbre, col):
    etat = arbre._podo_tri
    if etat["col"] == col:
        etat["desc"] = not etat["desc"]
    else:
        etat["col"], etat["desc"] = col, etat["types"][col] != "texte"
    _maj_entetes(arbre)
    trier(arbre)
    selection = arbre.selection()
    if selection:
        arbre.see(selection[0])                # on reste sur la ligne sélectionnée
    else:
        arbre.yview_moveto(0)                  # rien de sélectionné : retour en haut de la liste


def _maj_entetes(arbre):
    etat = arbre._podo_tri
    for col, texte in etat["entetes"].items():
        if col == etat["col"]:
            texte += FLECHE_DECROISSANT if etat["desc"] else FLECHE_CROISSANT
        arbre.heading(col, text=texte)


def tri_courant(arbre):
    """(colonne, décroissant) du tri actif, ou None."""
    etat = getattr(arbre, "_podo_tri", None)
    if not etat or not etat["col"]:
        return None
    return etat["col"], etat["desc"]


def reappliquer_tri(arbre):
    """À appeler après avoir (re)rempli la liste : réapplique le tri courant (rien s'il n'y en a pas)."""
    if tri_courant(arbre):
        trier(arbre)


def trier(arbre):
    """Réordonne les éléments de 1er niveau selon le tri courant (tri stable : à égalité, l'ordre de
    remplissage est conservé ; valeurs vides ou invalides en dernier, dans l'ordre de remplissage)."""
    etat = getattr(arbre, "_podo_tri", None)
    if not etat or not etat["col"]:
        return
    col, desc = etat["col"], etat["desc"]
    plat = arbre.tk.splitlist(arbre.tk.call("apply", _TCL_LIRE_COLONNE, str(arbre), col))
    if len(plat) < 4:
        return                                   # 0 ou 1 ligne : rien à trier
    cle = _CLES_TRI[etat["types"][col]]
    valides, invalides = [], []
    deja_vues = {}                                # valeurs répétées (dates, noms…) : clé calculée une fois
    for i in range(0, len(plat), 2):
        iid, valeur = plat[i], plat[i + 1]
        k = deja_vues.get(valeur, deja_vues)
        if k is deja_vues:
            k = deja_vues[valeur] = cle(valeur)
        if k is None:
            invalides.append(iid)
        else:
            valides.append((k, iid))
    valides.sort(key=lambda kv: kv[0], reverse=desc)
    arbre.set_children("", *[iid for _, iid in valides], *invalides)
