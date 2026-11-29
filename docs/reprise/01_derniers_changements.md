# Derniers changements (mis à jour le 29/11/2026)

**À lire en premier dans une nouvelle conversation.** Ensuite : `02_prochaine_etape.md`, puis `03_tests_manuels.md`.

## État global

| Chantier | État |
|---|---|
| Optimisations de performance, phases 1 à 7 (`docs/AUDIT_PERFORMANCE.md`) | **Terminées**, testées à la main. |
| To Do, étape 1 : bug « consultation toujours ● Manquant » | **Terminée**, test manuel réussi (confirmé par le développeur). |
| To Do, étape 2 : plusieurs paiements par consultation (un par prestation) + « dernière consultation » par date | **Terminée**, test manuel (10 étapes) réussi. |
| Étape 2, complément : les attestations ne créent ni ne modifient plus aucun paiement | **Terminé**. Test à la main : étapes 1 à 6 réussies (29/11/2026). L'étape 7 échouait (voir la ligne suivante). |
| Bouton « Documents » de la fiche : fiches, attestations, rapports (29/11/2026) | **Terminé**, autotest OK (25 étapes, sources et exe), test manuel (8 étapes) réussi, commité et poussé. |
| Réorganisation des dossiers + Git + passage à Python 3.12 | **Terminée**, autotest OK (24 étapes, sources et exe), commitée. |
| To Do, étape 2b (colonne « Prestation ») | **Retirée du plan** (décision du développeur, 26/11/2026) : les paiements fonctionnent, on n'y retouche pas. |
| To Do, étapes 3 à 6 | Pas commencées. |
| `CLAUDE.md` : section « Compactage » | **Ajoutée** (26/11/2026) : ce qu'un résumé de `/compact` doit garder ou jeter. |

- **Git** : branche `main`, envoyée sur GitHub (`origin` = https://github.com/Pyx179/PodoGestV1, privé ; `git push`
  suffit). Commits : `88827eb` instantané avant réorganisation, `bf35a79` réorganisation, `0e2bf9c` Python 3.12
  + autotest, `1904936` retrait des mentions `.venv-3.14`, `a4eb781` et `ad770af` documentation.
- **Prochain geste** : To Do, étape 3 (tri des colonnes), dans une nouvelle conversation (`docs/PLAN_TODO.md`).
  Commiter seulement quand le développeur le demande.
- **Build** : refait en Python 3.12 le 26/11/2026 à 19:09 (voir `02_prochaine_etape.md`, point 1).

---

## Bouton « Documents » de la fiche (29/11/2026)

Test manuel, étape 7 : le bouton « Documents » de la fiche ne proposait que les 2 fiches patient. Une
attestation ne pouvait donc pas se générer depuis la fiche. Demande du développeur : le bouton doit proposer
la fiche patient, les attestations et les rapports quand ils existent.

| Fichier | Changement |
|---|---|
| `ui/app.py` | `_entrees_menu_fiches()` renvoie maintenant des groupes `[(titre, [(clé, libellé, actif)])]` : « Fiches patient » (comme avant), puis « Attestations » et « Rapports », seulement pour les types de consultation du patient. Chaque entrée porte sur la **dernière consultation (par date) de ce type**, dont la date est affichée (« … — consultation du JJ/MM/AAAA »). Une attestation sans paiement de sa prestation affiche « (paiement non enregistré) ». Elle reste cliquable, et le clic affiche le refus habituel (`_dialogue_document`, même message que dans les détails ; aucun paiement n'est créé). Le calcul se fait au clic, pas à chaque affichage de la fiche (performance). `_menu_fiches` affiche un titre grisé par groupe, avec des séparateurs entre les groupes. `generer_fiche(cle)` reste le seul point d'entrée : il servait déjà pour toute clé de `DOCUMENTS` ; seule sa docstring change. Le bouton est actif dans les mêmes conditions qu'avant (au moins une consultation). |
| `autotest.py` | Nouvelle étape « Bouton « Documents » de la fiche : fiches, attestations, rapports » (`menu_documents_fiche`). Elle vérifie les groupes et les dates (dernière consultation biomécanique et non la plus ancienne), le refus d'une attestation soins non payée sans paiement créé, l'ouverture de l'attestation marche, du rapport et de la fiche sur la bonne consultation, et le bouton désactivé pour un patient sans consultation. `_menu_fiches` n'est pas appelé, car `tk_popup` bloque sous Windows. |

**Validé par le développeur (29/11/2026)** : l'attestation porte sur la DERNIÈRE consultation du type, même
si une consultation plus ancienne est payée. Pour une attestation d'une consultation plus ancienne, passer
par les détails de cette consultation.

---

## Documentation (26/11/2026, après la réorganisation)

- `docs/PLAN_TODO.md` : les étapes 1, 2 et 2b (paiements) sont retirées, ainsi que les décisions sur les
  paiements en tête du fichier. Il reste les étapes 3, 4, 5 et 6 (numéros conservés).
- `CLAUDE.md` : nouvelle section « Compactage » (à garder : tâche en cours, décisions du développeur, fichiers
  modifiés, état des tests, mesures, problèmes ouverts, pistes écartées ; à jeter : sorties de commandes,
  contenus de fichiers, explorations ; jamais de données patients ni de mots de passe). Une session ouverte
  avant cet ajout ne la connaît pas : `/compact suis la section « Compactage » de CLAUDE.md`.

---

## Réorganisation des dossiers et Python 3.12 (26/11/2026)

Aucun changement de logique métier ni d'interface. L'exe et le zip client contiennent les mêmes fichiers
qu'avant, au runtime Python près (voir plus bas).

| Sujet | Changement |
|---|---|
| Données de dev | Toutes hors du projet, dans `D:\PodoGest_donnees\` : `test\`, `vierge\` (profils des lanceurs), `bench\` (modèle de la base synthétique du banc), `sources\` (anciennes données `<projet>\donnees` + `documents`), `anciens\` (ex-`%LOCALAPPDATA%` / `%APPDATA%\PodoGest`, sur C:). `D:\OneDrive\Documents\PodoGest_documents` n'a pas bougé (choix du développeur). |
| Lanceurs | `dev\lancer_test.bat`, `lancer_vierge.bat` et `lancer_test_sans_h1.bat` pointent vers `D:\PodoGest_donnees\…`. Nouveau : `dev\lancer_sources.ps1 -Profil test\|vierge\|bench\|sources` (sources avec le python de `.venv`, variables d'environnement restaurées à la fin). |
| Garde-fou | `config.DEPUIS_SOURCES`, `config.controler_lancement_sources()` (appelée dans `main.py` après `--autotest`) : depuis les sources sans `PODOGEST_DOCUMENTS`, l'application refuse de démarrer (message, code 2). L'exe et `--autotest` ne sont pas concernés. Étape autotest « Détection sources / exécutable et garde-fou ». |
| Docs | `docs\AUDIT_PERFORMANCE.md`, `docs\PLAN_TODO.md`, `docs\reprise\` (ex-`REPRISE\`) ; `dev\design\sources_logo\`. Section « Organisation des dossiers » dans `CLAUDE.md`. |
| Banc | `dev\perf\resultats\SYNTHESE.md` (médianes de toutes les séries), généré par `dev\perf\synthese.py`. Fichiers bruts dans `resultats\archive\` (ignoré par Git). |
| Python | `.venv` recréé en **Python 3.12.10** (mêmes versions de paquets). L'ancien venv 3.14 est supprimé. Dans l'exe, `python312.dll` remplace `python314.dll` ; `_zstd.pyd` (3.14 seulement) a disparu. Les mesures du banc jusqu'à la phase 7 sont en 3.14 : comparer les nouvelles mesures avec d'autres mesures 3.12. |
| Autotest | Supprime son dossier `%TEMP%\podogest_autotest_*` si tout est OK, le garde en cas d'échec et purge au lancement suivant les restes de plus d'une heure (uniquement ces dossiers, directement dans `%TEMP%`). Depuis les sources sans profil, « Emplacement réel » affiche « aucun (…) ». |

---

## Étape 2, complément — Attestations en lecture seule (décision du développeur, 26/11/2026)

Problème signalé : on pouvait changer les valeurs de paiement dans une attestation. Le document changeait,
mais pas le paiement, et la fenêtre de détails semblait « ne pas se mettre à jour ». Nouvelle règle :
- Le paiement d'une consultation se saisit **uniquement par la consultation** : avec la consultation
  (formulaire), ou « ＋ Ajouter un paiement » dans les détails, pour une prestation pas encore payée.
  L'onglet Comptabilité garde la correction, la suppression et la régularisation (choix du développeur).
- **Une attestation ne crée ni ne modifie jamais de paiement.** Si sa prestation n'est pas payée pour la
  consultation, elle est **refusée**, avec un message qui renvoie vers « ＋ Ajouter un paiement ». Sinon, date,
  prix, TVA et moyen viennent du paiement et sont **grisés**.

| Fichier | Changement |
|---|---|
| `ui/dialogues.py` | Nouvelle fonction `verifier_paiement_attestation(cle_doc, consultation)` → (prestation, paiement, message de refus). `DialogueDocument` lève ValueError avant d'ouvrir la fenêtre si le paiement manque (sécurité). Les champs sont désactivés quand un paiement existe. `generer` prend les valeurs dans `self.paiement` et n'appelle plus `enregistrer_paiement_consultation` ni `_paiements_modifies`. `cree_paiement`, le catalogue et les notes « paiement supplémentaire » sont supprimés. |
| `ui/app.py` | `_dialogue_document` affiche le refus (`messagebox.showwarning`) et n'ouvre rien. Cela couvre les détails, le bouton « Documents » de la fiche et l'onglet Comptabilité. |
| `database.py` | Docstring de `enregistrer_paiement_consultation` (plus d'attestation). |
| `autotest.py` | Étape 1 renommée « Paiement ajouté visible partout » : attestation refusée sans paiement, paiement ajouté par les détails, attestation en lecture seule qui ne change aucun paiement. L'étape « Plusieurs paiements … interface » est réécrite de la même façon. |
| `CLAUDE.md` | Règle « Attestations never create or modify a payment ». |

---

## To Do, étape 2 — Plusieurs paiements par consultation, au plus un par type de prestation

Règle : une consultation peut avoir plusieurs paiements, au plus UN par type de prestation (pas
d'acompte ni de solde). « Paiement manquant » = AUCUN paiement.

| Fichier | Changement |
|---|---|
| `database.py` | **Migration** (`init_db_paiements`) : `DROP INDEX IF EXISTS ux_paiements_consultation`, puis index unique `ux_paiements_consultation_prestation (consultation_id, type_prestation) WHERE consultation_id IS NOT NULL`. Si d'anciens doublons empêchent de créer l'index : message dans le journal, et le contrôle applicatif reste actif. Un ancien exe qui ouvre une base migrée démarre quand même (avertissement dans le journal). **`_inserer_paiement`** refuse seulement un 2e paiement du MÊME type (`_paiement_du_type_existe`, message `_message_doublon` : « Cette consultation a déjà un paiement « semelles ». »). **`modifier_paiement`** refuse un changement de type qui créerait un doublon (contrôle dans la transaction + `IntegrityError`). **Nouvelles fonctions** : `lister_paiements_consultation`, `lire_paiement_consultation_prestation`. `lire_paiement_consultation` est conservée et renvoie le PREMIER paiement. **`lister_consultations_patient` / `lister_toutes_consultations`** : nouvelle colonne `nb_paiements` (sous-requête COUNT dans la même requête, `_SQL_NB_PAIEMENTS`). `a_paiement` vaut `nb_paiements > 0`. |
| `ui/dialogues.py` | Attestation : le paiement du MÊME type, s'il existe, sert à préremplir (aucune création). Sinon, un paiement est créé, même si la consultation en a déjà un d'un autre type. `_note_paiement(prestation, deja, autres)` a de nouveaux textes (« paiement supplémentaire « semelles » »). |
| `ui/paiement.py` | `BlocPaiement(..., exclure=())` et `propositions(..., exclure=())` : les prestations déjà payées sont retirées du menu. Les appels existants ne changent pas. |
| `ui/comptabilite.py` | `DialogueRegularisation(app, panneau, consultation, prestations_exclues=())` : avec des prestations exclues, elle devient « Ajouter un paiement ». `panneau=None` est accepté (fenêtre de détails) : `_actualiser` appelle alors `app._paiements_modifies`. |
| `ui/app.py` | Détails d'une consultation : `_remplir_paiement_details` liste TOUS les paiements, puis le marqueur « ● Paiement manquant » s'il n'y en a aucun, et le bouton « ＋ Ajouter un paiement » s'il reste une prestation utilisable (prix et TVA définis) non payée. Le menu propose TOUTES les prestations utilisables, pas seulement celles du type de consultation (ex. semelles vendues après des soins), celles du type d'abord (`BlocPaiement(toutes=True)`, `DialogueRegularisation(toutes_prestations=True)`). Ce bouton appelle `_ajouter_paiement_consultation(cid)`, qui ouvre `DialogueRegularisation` et retourne la fenêtre. Onglet Consultations : `_statut_paiement(nb)` → « Enregistré » / « N paiements » / « ● Manquant ». |
| `tools/relier_paiements.py` | Pas de changement de logique (il reste prudent : il ne relie qu'aux consultations SANS paiement, et plusieurs orphelins visant la même consultation sont listés comme conflits). La docstring et le message de conflit sont mis à jour. |
| `autotest.py` | Nouvelles étapes. « Plusieurs paiements par consultation (un par prestation) » : migration d'une base au schéma ancien (fichier séparé, `database.DB_PATH` changé puis remis), idempotence, base ancienne avec doublons qui démarre quand même ; analyse de marche + semelles ; doublons refusés (création, `creer_paiement`, changement de type) ; `nb_paiements` ; statut manquant ; fichier compta à 2 lignes ; empreinte modifiée. « … attestation, détails, liste » (interface) : bouton Ajouter qui ne propose que « semelles », attestation semelles → « 2 paiements », 2e attestation préremplie sans doublon. |

**Vérifié, sans changement :** `compta.generer_fichier_compta` écrit une ligne par paiement. `compta.empreinte`
contient l'id de chaque paiement : un 2e paiement dans le mois rend le fichier « périmé ».

**« Dernière consultation » = la plus récente par DATE (demande du développeur) :** `database._cle_recente`
(date « jj/mm/aaaa », puis id pour un même jour ; date illisible en dernier). Elle est utilisée par
`derniere_consultation` (bouton « Documents » de la fiche) et par `lister_consultations_patient`, dont l'ordre
est maintenant par date : carte « Dernière consultation », historique de la fiche, type par défaut d'une
nouvelle consultation. La liste de l'onglet Consultations reste triée par id (le tri par colonne est prévu à
l'étape 3). Étape autotest : « Dernière consultation = la plus récente par date ».

**Choix validés avec le développeur :**
- « Ajouter un paiement » dans les détails : oui, pour toute autre prestation (ex. semelles).
- La liste « Consultation concernée » du dialogue d'ajout de la Comptabilité propose toujours seulement les
  consultations SANS paiement (pour un 2e paiement : « ＋ Ajouter un paiement » dans les détails). L'étape 2b
  étant retirée, ce point n'est plus prévu.

**Remplacé depuis par le « complément » ci-dessus :** les lignes `ui/dialogues.py` du tableau (attestation qui
crée un paiement) et « 2e attestation préremplie sans doublon » de l'autotest décrivent l'état AVANT le
complément. Aujourd'hui, une attestation ne crée ni ne modifie jamais de paiement.

---

## Étape 1 (rappel)

`App._paiements_modifies(patient_id=None, mois=None)` (`ui/app.py`) relit tout ce qui affiche un statut de
paiement : liste des Consultations, fiche en lecture, Comptabilité, Historique et fenêtres de détails ouvertes
(`self._details_ouverts`). Elle est appelée à chaque création, modification ou suppression de paiement.

## Phase 7 des optimisations (H1) : rappel

`ui/components.regrouper_maj_barre` : la barre de défilement est mise à jour au repos. Interrupteur :
`REGROUPER_MAJ_BARRES` ou `PODOGEST_SANS_H1=1`. H1 est conservé définitivement (verdict du développeur).

## Points à connaître

- Les messages « invalid command name … » / `("after" script)` sur la sortie d'erreur de l'autotest viennent de
  rappels en attente sur des fenêtres de test détruites. Ils sont sans incidence.
- Autotest avec sa sortie redirigée : `PYTHONIOENCODING=utf-8`.
- Le build lance l'autotest de l'exe à la fin. Une fenêtre « tout est en ordre » attend un clic sur OK : le script
  ne se termine qu'après.
- La `.venv` est en Python 3.12.10 (version cible). Si PyCharm garde l'ancien interpréteur, choisir de nouveau
  `.venv\Scripts\python.exe`.
- Lancer depuis les sources : `.\dev\lancer_sources.ps1 -Profil test`. `python main.py` seul est refusé.
