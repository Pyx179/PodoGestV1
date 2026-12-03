# Prochaine étape

## Reprise (après `/clear`)

1. Lire `01_derniers_changements.md` (section « To Do, étape 5 »), puis ce fichier.
2. **v1.0.0 remise à un ami pour essai** (03/12/2026, tag `v1.0.0`, tout commité et poussé). Ses retours
   passent avant l'étape 6 s'il signale un bug.
3. **Prochaine session : test manuel `03_tests_manuels.md` (étape 5, points 2 à 10)** avec `dev\lancer_test.bat`
   (exe actuel = v1.0.0, rien à reconstruire). Réussi → marquer l'étape 5 « validée » dans `docs/PLAN_TODO.md`,
   `01_derniers_changements.md` et ce fichier (commit seulement si le développeur le demande). Échec → corriger,
   autotest, build, mettre à jour ce dossier.
4. Avant de livrer une nouvelle version : incrémenter `VERSION` (`config.py`) et `--file-version` /
   `--product-version` (`construire_nuitka.ps1`), build, tag Git.
5. Ensuite : étape 6 (« Effacer la base »), dans une NOUVELLE conversation, prompt de `docs/PLAN_TODO.md` tel quel.
   Emplacement prévu : `FenetreDeveloppeur._construire_effacement` (`ui/developpeur.py`), bouton désactivé.

## 0. To Do, étape 5 (outils développeur) : codée (02/12/2026), à tester

- Codée selon les choix du développeur (fenêtre séparée ; liste des fichiers anonymisée). Autotest OK (31 étapes,
  sources et exe). Hash collé par le développeur ; correctif des minuteries de CTkTextbox (voir `01_…`) ; build du
  02/12/2026 23:12, autotest de l'exe OK (31 étapes).
- **Prochain geste** : test manuel `03_tests_manuels.md` (points 2 à 10 ; le point 1 demande un exe SANS hash).

## 0 bis. To Do, étape 4 (accueil, bouton « Nouveau patient ») : validée (02/12/2026)

- Codée selon les choix du développeur (voir `01_derniers_changements.md`). Autotest OK (27 étapes, sources).
- Build à jour (30/11/2026 16:28, Python 3.12.10) ; autotest de l'exe OK (27 étapes). Fermer PodoGest avant tout build.
- **Prochain geste** : test manuel `03_tests_manuels.md` (étape 4). Si réussi : commit et push si le développeur
  le demande. Ensuite : étape 5, dans une nouvelle conversation.

## 0 ter. To Do, étape 3 (tri des colonnes) : validée (30/11/2026)

- Codée. Tests manuels 1 à 3 réussis. Dernière demande du développeur : désélection seulement en recliquant
  sur le patient sélectionné ou dans la bande du titre « Patients » (au-dessus de la recherche) ; Échap gardé.
  Autotest OK (26 étapes, sources). Détails : `01_derniers_changements.md`.
- Build à jour : `dist\PodoGest\PodoGest.exe` et `dist\PodoGest_client.zip` (30/11/2026, 12:28, Python 3.12.10).
  L'autotest de l'exe passe (26 étapes, « tout est en ordre »). Le renommage `dist\main.dist` avait échoué parce
  que PodoGest était ouvert : **fermer l'app avant tout build**.
- 4e test à la main (`03_tests_manuels.md`, 5 étapes) : réussi.
- Commitée et poussée (30/11/2026).
- Ensuite : étape 4 (page d'accueil) — faite depuis, voir le point 0. (`03_tests_manuels.md` contient désormais le test de l'étape 4.)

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
- 4 — Page d'accueil (4 cartes) et bouton « Nouveau patient » dans la fiche : **validée** (test manuel réussi, 02/12/2026), commitée (v1.0.0) ;
- 5 — Section « Développeur » dans Paramètres (mot de passe) : **codée**, commitée (v1.0.0), test manuel à faire ;
- 6 — « Effacer la base » (dans la section Développeur).

Prochaine : **6** (après validation de la 5). Ordre : **5 avant 6**.

## Rappels

- Après chaque étape :
  - autotest : `python main.py --autotest --console` ;
  - build : `.\construire_nuitka.ps1` (cliquer OK sur la fenêtre de fin de l'autotest) ;
  - mise à jour de ce dossier (`docs\reprise\`).
- Ne jamais tester sur de vraies données :
  - exe : `dev\lancer_test.bat` (`D:\PodoGest_donnees\test\`) ;
  - sources : `dev\lancer_sources.ps1 -Profil test` (même dossier ; `python main.py` seul est refusé).
