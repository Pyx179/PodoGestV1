# Prochaine étape

## 1. Valider l'étape 2 (à faire en premier)

- Build à jour : `dist\PodoGest\PodoGest.exe` et `dist\PodoGest_client.zip` (26/11/2026, 19:09, **Python 3.12.10**),
  avec le complément « attestations en lecture seule » et la réorganisation des dossiers. L'autotest de l'exe
  passe (24 étapes, « tout est en ordre »).
- Faire le test à la main de `03_tests_manuels.md` (7 étapes) avec `dev\lancer_test.bat`.
- **Si un point échoue :** le décrire dans une nouvelle conversation, en joignant le dossier `docs\reprise\`.
- **Si tout est bon :** passer au point 2.

## 2. Suite de la To Do (`docs/PLAN_TODO.md`)

L'étape 2b (colonne « Prestation ») est **retirée** : les paiements fonctionnent, on n'y retouche pas.

Étapes restantes, une par **nouvelle conversation** (copier tel quel le prompt de l'étape) :
- 3 — Tri des colonnes par clic sur l'en-tête ;
- 4 — Page d'accueil (4 boutons) et bouton « Nouveau patient » dans la liste ;
- 5 — Section « Développeur » dans Paramètres (mot de passe) ;
- 6 — « Effacer la base » (dans la section Développeur).

Ordre : 3 et 4 quand on veut ; **5 avant 6**.

## Rappels

- Après chaque étape :
  - autotest : `python main.py --autotest --console` ;
  - build : `.\construire_nuitka.ps1` (cliquer OK sur la fenêtre de fin de l'autotest) ;
  - mise à jour de ce dossier (`docs\reprise\`).
- Ne jamais tester sur de vraies données :
  - exe : `dev\lancer_test.bat` (`D:\PodoGest_donnees\test\`) ;
  - sources : `dev\lancer_sources.ps1 -Profil test` (même dossier ; `python main.py` seul est refusé).
