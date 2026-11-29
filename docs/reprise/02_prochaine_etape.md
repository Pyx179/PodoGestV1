# Prochaine étape

## 1. Bouton « Documents » de la fiche : validé (29/11/2026)

Test manuel (8 étapes) réussi, commité et poussé. Passer au point 2. Historique :

- Le test « attestations en lecture seule » est réussi pour les étapes 1 à 6 (29/11/2026). L'étape 7 a conduit
  à la correction du bouton « Documents » (voir `01_derniers_changements.md`).
- Build à jour : `dist\PodoGest\PodoGest.exe` et `dist\PodoGest_client.zip` (29/11/2026, 13:13, **Python 3.12.10**).
  L'autotest de l'exe passe (25 étapes, « tout est en ordre »). Le premier essai avait échoué sur
  `Rename-Item dist\main.dist` (« Access denied », verrou passager, sans doute l'antivirus) : il suffit de
  relancer le build.
- Test à la main de `03_tests_manuels.md` (8 étapes) : réussi.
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
