"""
Produit le hash du mot de passe des outils développeur, à coller dans config.py.

    python tools\\hash_mot_de_passe_dev.py

Le mot de passe est demandé deux fois (getpass : rien ne s'affiche à la frappe) et n'est écrit nulle part.
Seule la ligne « MOT_DE_PASSE_DEV_HASH = "pbkdf2_sha256$…" » est affichée : la coller dans config.py à la
place de la ligne existante, puis reconstruire l'exécutable.

Le dossier tools\\ n'est jamais embarqué dans l'exe (--nofollow-import-to=…,tools dans construire_nuitka.ps1).
Rappel : protection LÉGÈRE (évite un accès accidentel, pas un attaquant : un exe Python se décompile).
"""

import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from developpeur import creer_hash, verifier_mot_de_passe  # noqa: E402

LONGUEUR_MIN = 8


def main():
    mot_de_passe = getpass.getpass("Mot de passe développeur : ")
    if len(mot_de_passe) < LONGUEUR_MIN:
        print(f"Refusé : au moins {LONGUEUR_MIN} caractères.", file=sys.stderr)
        return 1
    if getpass.getpass("Confirmer le mot de passe : ") != mot_de_passe:
        print("Refusé : les deux saisies diffèrent.", file=sys.stderr)
        return 1
    texte_hash = creer_hash(mot_de_passe)
    if not verifier_mot_de_passe(mot_de_passe, texte_hash):          # contrôle de cohérence
        print("Erreur : le hash produit ne se vérifie pas.", file=sys.stderr)
        return 1
    print("\nLigne à coller dans config.py (à la place de la ligne MOT_DE_PASSE_DEV_HASH existante) :\n")
    print(f'MOT_DE_PASSE_DEV_HASH = "{texte_hash}"')
    return 0


if __name__ == "__main__":
    sys.exit(main())
