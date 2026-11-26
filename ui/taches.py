"""
Opérations longues (sauvegarde, restauration, copie de fichiers joints) hors du fil de l'interface.

Garanties :
  - l'opération s'exécute dans UN thread de travail et ne touche JAMAIS à un widget Tk ;
  - son résultat revient par une `queue.Queue`, lue toutes les 100 ms sur le fil Tk (`after`) ;
  - pendant ce temps, une fenêtre d'attente MODALE (`grab_set`) empêche toute modification des
    données (pas de pièce jointe à moitié copiée dans une sauvegarde, pas de saisie pendant une
    restauration), mais l'interface reste vivante : barre animée, fenêtre déplaçable, pas de
    « Ne répond pas » sous Windows ;
  - une seule opération à la fois.
"""

import queue
import threading
import time
import tkinter as tk

import customtkinter as ctk

from config import BG, TEXT

INTERVALLE_MS = 100
DUREE_MIN_FENETRE_MS = 1500     # une opération très rapide garde sa fenêtre d'attente au moins ce temps-là
                                # (sinon un simple clignotement : l'utilisateur ne voit pas que le travail a eu lieu)


def tache_en_cours(app):
    """True si une opération de fond est en cours."""
    return getattr(app, "_tache_de_fond", None) is not None


def lancer(app, texte, fonction, quand_fini):
    """Exécute `fonction()` dans un thread de travail, avec une fenêtre d'attente modale.

    `quand_fini(ok, valeur)` est ensuite appelée SUR LE FIL TK : ok=True et valeur = retour de
    `fonction`, ou ok=False et valeur = l'exception levée. Retourne False (sans rien lancer) si une
    autre opération est déjà en cours."""
    if tache_en_cours(app):
        return False
    fenetre = _fenetre_attente(app, texte)
    resultats = queue.Queue(maxsize=1)

    def travail():
        try:
            resultats.put((True, fonction()))
        except BaseException as exc:      # toujours un résultat : sinon l'interface resterait bloquée
            resultats.put((False, exc))

    fil = threading.Thread(target=travail, name="PodoGest-tache", daemon=False)
    app._tache_de_fond = fil
    debut = time.monotonic()

    def surveiller():
        try:
            ok, valeur = resultats.get_nowait()
        except queue.Empty:
            app.after(INTERVALLE_MS, surveiller)
            return
        reste_ms = DUREE_MIN_FENETRE_MS - int((time.monotonic() - debut) * 1000)
        if reste_ms > 0:
            # Travail fini, mais fenêtre affichée depuis trop peu de temps : on la garde (toujours modale,
            # tâche toujours « en cours ») jusqu'à la durée minimale, puis on termine normalement.
            app.after(reste_ms, lambda: terminer(ok, valeur))
            return
        terminer(ok, valeur)

    def terminer(ok, valeur):
        app._tache_de_fond = None
        try:
            fenetre.grab_release()
            fenetre.destroy()
        except tk.TclError:
            pass
        quand_fini(ok, valeur)

    fil.start()
    app.after(INTERVALLE_MS, surveiller)
    return True


def lancer_en_fond(app, fonction, quand_fini, intervalle_ms=50):
    """Variante SANS fenêtre ni blocage, réservée aux LECTURES courtes et sans effet (ex. état des
    documents générés dans le dossier de sortie : listdir/stat, lents sur un dossier OneDrive).

    Mêmes garanties de fil : `fonction()` tourne dans un thread de travail qui ne touche à aucun widget ;
    `quand_fini(ok, valeur)` est appelée SUR LE FIL TK. C'est à `quand_fini` de vérifier que son résultat
    est toujours d'actualité (l'écran a pu changer entre-temps). N'empêche pas une autre opération.
    Thread « daemon » : une lecture bloquée (disque réseau, OneDrive) ne retarde jamais la fermeture."""
    resultats = queue.Queue(maxsize=1)

    def travail():
        try:
            resultats.put((True, fonction()))
        except BaseException as exc:
            resultats.put((False, exc))

    def surveiller():
        try:
            ok, valeur = resultats.get_nowait()
        except queue.Empty:
            try:
                app.after(intervalle_ms, surveiller)
            except tk.TclError:                # fenêtre fermée : résultat abandonné
                pass
            return
        quand_fini(ok, valeur)

    threading.Thread(target=travail, name="PodoGest-lecture", daemon=True).start()
    app.after(intervalle_ms, surveiller)


def _fenetre_attente(app, texte):
    """Petite fenêtre modale « en cours… » (non fermable : elle disparaît à la fin de l'opération)."""
    fenetre = ctk.CTkToplevel(app)
    fenetre.title("PodoGest")
    fenetre.resizable(False, False)
    fenetre.configure(fg_color=BG)
    fenetre.transient(app)
    fenetre.protocol("WM_DELETE_WINDOW", lambda: None)
    largeur, hauteur = 340, 110
    try:
        x = app.winfo_rootx() + max(0, (app.winfo_width() - largeur) // 2)
        y = app.winfo_rooty() + max(0, (app.winfo_height() - hauteur) // 3)
        fenetre.geometry(f"{largeur}x{hauteur}+{x}+{y}")
    except tk.TclError:
        fenetre.geometry(f"{largeur}x{hauteur}")
    ctk.CTkLabel(fenetre, text=texte, font=app.polices["gras"], text_color=TEXT).pack(pady=(20, 10))
    barre = ctk.CTkProgressBar(fenetre, mode="indeterminate", width=260)
    barre.pack()
    barre.start()
    _bloquer(fenetre)
    return fenetre


def _bloquer(fenetre, essais=20):
    """grab_set dès que la fenêtre est affichable (Tk refuse le grab d'une fenêtre pas encore visible)."""
    try:
        fenetre.grab_set()
    except tk.TclError:
        if essais > 0:
            try:
                fenetre.after(50, lambda: _bloquer(fenetre, essais - 1))
            except tk.TclError:
                pass
