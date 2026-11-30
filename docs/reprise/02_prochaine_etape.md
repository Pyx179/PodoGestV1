# Prochaine étape

## 0. To Do, étape 3 (tri des colonnes) : validée (30/11/2026)

- Codée. Tests manuels 1 à 3 réussis. Dernière demande du développeur : désélection seulement en recliquant
  sur le patient sélectionné ou dans la bande du titre « Patients » (au-dessus de la recherche) ; Échap gardé.
  Autotest OK (26 étapes, sources). Détails : `01_derniers_changements.md`.
- Build à jour : `dist\PodoGest\PodoGest.exe` et `dist\PodoGest_client.zip` (30/11/2026, 12:28, Python 3.12.10).
  L'autotest de l'exe passe (26 étapes, « tout est en ordre »). Le renommage `dist\main.dist` avait échoué parce
  que PodoGest était ouvert : **fermer l'app avant tout build**.
- 4e test à la main (`03_tests_manuels.md`, 5 étapes) : réussi.
- Commitée et poussée (30/11/2026).
- Ensuite : étape 4 (page d'accueil), dans une nouvelle conversation.

## 1. Bouton « Documents » de la fiche : validé (29/11/2026)

Test manuel (8 étapes) réussi, commité et poussé. Historique :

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
- 3 — Tri des colonnes par clic sur l'en-tête : **validée** (point 0) ;
- 4 — Page d'accueil (4 boutons) et bouton « Nouveau patient » dans la liste ;
- 5 — Section « Développeur » dans Paramètres (mot de passe) ;
- 6 — « Effacer la base » (dans la section Développeur).

Prochaine : **4**. Ordre : **5 avant 6**.

## Rappels

- Après chaque étape :
  - autotest : `python main.py --autotest --console` ;
  - build : `.\construire_nuitka.ps1` (cliquer OK sur la fenêtre de fin de l'autotest) ;
  - mise à jour de ce dossier (`docs\reprise\`).
- Ne jamais tester sur de vraies données :
  - exe : `dev\lancer_test.bat` (`D:\PodoGest_donnees\test\`) ;
  - sources : `dev\lancer_sources.ps1 -Profil test` (même dossier ; `python main.py` seul est refusé).
