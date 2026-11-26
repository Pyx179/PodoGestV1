# Prochaine étape

## 1. Valider l'étape 2 (à faire en premier)

- Build à jour : `dist\PodoGest\PodoGest.exe` et `dist\PodoGest_client.zip` (26/11/2026, 19:09, **Python 3.12.10**),
  avec le complément « attestations en lecture seule » et la réorganisation des dossiers. L'autotest de l'exe
  passe (24 étapes, « tout est en ordre »).
- Faire le test à la main de `03_tests_manuels.md` (7 étapes) avec `dev\lancer_test.bat`.
- **Si un point échoue :** le décrire dans une nouvelle conversation, en joignant le dossier `docs\reprise\`.
- **Si tout est bon :** passer au point 2.

## 2. To Do, étape 2b : colonne « Prestation » (origine de chaque paiement)

Dans une **nouvelle conversation**, copier tel quel le prompt de l'« Étape 2b » de `docs/PLAN_TODO.md`.

Ce que le prompt demande de vérifier d'abord : l'étape 2 est faite. Index
`ux_paiements_consultation_prestation`, `lister_paiements_consultation`, `nb_paiements`.

Points déjà repérés pour l'étape 2b :
- Les attestations ne créent plus de paiement : la règle d'origine de l'étape 2b (« paiement créé par une
  attestation ») ne s'applique plus. Adapter le prompt : seules les origines « Ajouter un paiement »,
  formulaire de consultation, régularisation et paiement libre de la Comptabilité restent.
- `ui/app.py` `_remplir_paiement_details` : c'est là qu'il faudra ajouter le texte « Prestation » de chaque paiement.
- La règle d'origine (« consultation » / « complement ») se décide au moment de l'insertion, dans
  `_inserer_paiement` / `enregistrer_paiement_consultation` (`database.py`). « Ajouter un paiement »
  et la régularisation (`DialogueRegularisation`) passent tous deux par `enregistrer_paiement_consultation`.
- La « Consultation concernée » du dialogue d'ajout de la Comptabilité (`DialogueEncaissement._patient_change`)
  ne liste que les consultations sans paiement. À revoir avec la règle « relier ».
- `compta.empreinte` : y ajouter le champ « prestation » (prévu par le prompt).

## 3. Ordre de la suite (voir `docs/PLAN_TODO.md`)

- 2 → 2b obligatoire. Les étapes 3 (tri des colonnes) et 4 (page d'accueil) peuvent se faire à tout moment
  après la 2b.
- 5 (section Développeur) puis 6 (« Effacer la base »).
- Une étape = une conversation.

## Rappels

- Après chaque étape :
  - autotest : `python main.py --autotest --console` ;
  - build : `.\construire_nuitka.ps1` (cliquer OK sur la fenêtre de fin de l'autotest) ;
  - mise à jour de ce dossier (`docs\reprise\`).
- Ne jamais tester sur de vraies données :
  - exe : `dev\lancer_test.bat` (`D:\PodoGest_donnees\test\`) ;
  - sources : `dev\lancer_sources.ps1 -Profil test` (même dossier ; `python main.py` seul est refusé).
