import os
import sys
import tkinter as tk
from tkinter import messagebox

import config


def _erreur_fatale(journaliser_exception, fichier_journal, contexte, exc):
    """Journalise l'erreur puis affiche un message simple (sans détail technique ni donnée de patient)."""
    journaliser_exception(contexte, exc)
    try:
        racine = tk.Tk()
        racine.withdraw()
        messagebox.showerror(
            "PodoGest",
            "PodoGest n'a pas pu démarrer.\n\n"
            f"Le détail technique est enregistré dans :\n{fichier_journal}")
        racine.destroy()
    except Exception:
        pass


def main():
    # Vérification de l'installation (exécutable compris), dans un dossier temporaire :
    #   PodoGest.exe --autotest            (affiche le résultat dans une fenêtre)
    #   PodoGest.exe --autotest --console  (affiche le résultat dans la console)
    if "--autotest" in sys.argv:
        import autotest
        return autotest.lancer(sans_fenetre="--console" in sys.argv)

    # Depuis les sources, uniquement via dev\lancer_sources.ps1 (données hors du projet). Sans effet dans l'exe.
    if not config.controler_lancement_sources():
        return 2

    from database import init_db, purger_historique_supprimes
    from logs import FICHIER_JOURNAL, configurer_logs, journaliser_exception
    from ui.app import App
    from word_generator import installer_modeles_par_defaut

    log = configurer_logs()
    log.info("Démarrage de PodoGest")
    try:
        init_db()
        purger_historique_supprimes()
        os.makedirs(config.MODELES_DIR, exist_ok=True)
        installer_modeles_par_defaut()
        app = App()
    except Exception as exc:
        _erreur_fatale(journaliser_exception, FICHIER_JOURNAL, "Échec du démarrage", exc)
        return 1

    app.mainloop()
    log.info("Arrêt de PodoGest")
    return 0


if __name__ == "__main__":
    sys.exit(main())
