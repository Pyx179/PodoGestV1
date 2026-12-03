# Derniers changements (mis à jour le 02/12/2026)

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
| To Do, étape 3 : tri des colonnes par clic sur l'en-tête (29/11/2026) | **Validée**. 1er et 2e tests manuels réussis ; demandes du développeur faites (colonnes triables réduites, désélection d'un patient, retour à la fiche depuis un formulaire, puis désélection limitée au patient sélectionné et au titre « Patients »). 3e test réussi (sauf la désélection par zone vide, simplifiée ensuite). Autotest OK (26 étapes, sources et exe), build du 30/11/2026 12:28. 4e test manuel réussi. **Validée, commitée et poussée.** |
| To Do, étape 4 : accueil (4 cartes) et bouton « Nouveau patient » dans la fiche (30/11/2026) | **Codée**, autotest OK (27 étapes, sources et exe), build du 30/11/2026 16:28. Test manuel (8 points) **réussi** (02/12/2026). **Validée, non commitée.** |
| To Do, étape 5 : section « Développeur » (outils protégés par mot de passe) (02/12/2026) | **Codée**, autotest OK (31 étapes, sources et exe), build du 02/12/2026 23:12, hash collé par le développeur. Test manuel à faire. **Non commitée.** Mot de passe à définir par le développeur (`tools\hash_mot_de_passe_dev.py`). |
| To Do, étape 6 | Pas commencée. |
| `CLAUDE.md` : section « Compactage » | **Ajoutée** (26/11/2026) : ce qu'un résumé de `/compact` doit garder ou jeter. |

- **Git** : branche `main`, envoyée sur GitHub (`origin` = https://github.com/Pyx179/PodoGestV1, privé ; `git push`
  suffit). Commits : `88827eb` instantané avant réorganisation, `bf35a79` réorganisation, `0e2bf9c` Python 3.12
  + autotest, `1904936` retrait des mentions `.venv-3.14`, `a4eb781` et `ad770af` documentation, `a087754` bouton
  « Documents », `701e275` tri des colonnes (étape 3), `288d186` docs. Tout cela est poussé.
  **En attente, NON commité** : étape 4 (`ui/app.py`) et étape 5 (`config.py`, nouveaux `developpeur.py`,
  `ui/developpeur.py`, `tools/hash_mot_de_passe_dev.py` ; `ui/parametres.py`, `construire_nuitka.ps1`), correctif
  des minuteries de `CTkTextbox` (`ui/components.py`), `autotest.py`, `docs/reprise/*`,
  `docs/PLAN_TODO.md`.
  Commit et push seulement quand le développeur le demande (après le test manuel).
- **Prochain geste** : le développeur définit son mot de passe (`python tools\hash_mot_de_passe_dev.py`, ligne à
  coller dans `config.py`), reconstruit, puis fait le test manuel de l'étape 5 (`03_tests_manuels.md`). Commit
  des étapes 4 et 5 si le développeur le demande.
- **Build** : à jour, 02/12/2026 23:12 (étape 5 avec le hash du développeur + correctif des minuteries), Python
  3.12.10, autotest de l'exe OK (31 étapes). Fermer PodoGest avant tout build. Le renommage de
  `dist\main.dist` échouait 2 fois sur 2 (verrou passager de l'antivirus, PodoGest fermé) : `construire_nuitka.ps1`
  réessaie maintenant jusqu'à 10 fois (1 s d'intervalle). Ce build-là a été terminé à la main (renommage, LISEZMOI,
  zip client, autotest de l'exe).

---

## Bug corrigé : erreur intermittente « SectionRepliable…<lambda>() missing 1 required positional argument: 'e' » (02/12/2026)

Signalé par le développeur : autotest de l'exe (après avoir collé le hash) en échec sur « Page d'accueil et
bouton « Nouveau patient » » ; reproduit depuis les sources 1 fois sur 2, aussi sur « Tri des colonnes ».
**Antérieur à l'étape 5** (la bibliothèque n'a pas changé) : l'étape 5 a seulement changé la disposition mémoire.

**Cause (confirmée)** : `CTkTextbox` (customtkinter) vérifie ses barres toutes les 200 ms par
`self.after(…, lambda: …)` et n'annule JAMAIS cette minuterie. `destroy()` supprime la commande Tcl, pas la
minuterie. À l'échéance, Tcl appelle le nom disparu (d'où les messages « invalid command name … » connus) ; mais
tkinter nomme une commande « <adresse mémoire><nom de la fonction> » : si une nouvelle `<lambda>` (ici le clic sur
l'en-tête d'une `SectionRepliable`) a repris la même adresse, c'est ELLE qui est appelée, sans argument. Dans
l'application, la même collision pouvait appeler n'importe quelle autre fonction `<lambda>` enregistrée dans Tk.
Les zones de texte concernées : champs « texte » des fiches et formulaires (`ChampUI`), recréés à chaque
affichage.

| Fichier | Changement |
|---|---|
| `ui/components.py` | Nouveau `annuler_minuteries(widget)` : annule les `after` encore planifiés dont la commande appartient au widget (à appeler avant `destroy`). Nouvelle classe `ZoneTexte(ctk.CTkTextbox)` qui l'appelle dans `destroy()`. `ChampUI` (type « text ») l'utilise. |
| `ui/developpeur.py` | Zones de texte (base, journal) en `ZoneTexte`. |
| `autotest.py` | Étape « Zones de texte : minuteries annulées à la destruction » (`minuteries_zones_texte`) : `ZoneTexte` détruite → 0 minuterie orpheline ; témoin `CTkTextbox` nu → 1 (prouve que le test voit le défaut). |

**Règle** : ne plus créer de `ctk.CTkTextbox` directement, utiliser `ZoneTexte`.
Vérifié (script ponctuel non versionné qui liste les minuteries orphelines pendant tout l'autotest) : plus
aucune minuterie `<lambda>` orpheline pendant la vie de l'application. Restent, sans risque : des méthodes nommées
(`focus_set`, `_windows_set_titlebar_icon`, `_prendre_focus` : une collision n'appellerait que la même méthode) et
celles laissées par la destruction d'une `App` de test entière (interpréteur Tcl distinct). Autotest OK 3 fois
de suite (31 étapes, sources).

---

## To Do, étape 5 — Outils développeur (02/12/2026)

Bouton discret « Outils développeur » en bas de Paramètres → mot de passe → **fenêtre séparée** « Outils
développeur » (choix du développeur : fermer la fenêtre ne laisse rien de visible dans Paramètres).

**Mot de passe (protection LÉGÈRE : empêche l'accès accidentel, pas un attaquant ; un exe Python se décompile,
le hash peut alors être attaqué hors ligne ou le contrôle contourné).**
- `config.MOT_DE_PASSE_DEV_HASH` : seul le hash, format `pbkdf2_sha256$<itérations>$<sel hex>$<hash hex>`
  (PBKDF2-HMAC-SHA256, sel aléatoire 16 octets, 300 000 itérations, minimum accepté 200 000,
  `hmac.compare_digest`). **Vide à la livraison** : outils inaccessibles, message qui explique la marche à suivre.
- `tools\hash_mot_de_passe_dev.py` : getpass deux fois (≥ 8 caractères), affiche la ligne à coller.
  `tools` est exclu de l'exe (`--nofollow-import-to=pytest,tests,tools`, vérifié).
- 3 échecs → aucun essai pendant 30 s (même le bon mot de passe ; compte à rebours), puis 3 nouveaux essais.
  Déverrouillage valable jusqu'à la fermeture de l'app (`app._verrou_dev`). Journal : uniquement « refusé
  (échec n/3) », « bloqués », « déverrouillés », jamais le mot de passe. La saisie est vidée après chaque essai.

**Contenu de la fenêtre** : emplacements (10 chemins, bouton « Ouvrir » : dossier ouvert, ou Explorateur avec le
fichier sélectionné ; rien n'est créé) + mode d'emplacement et raison ; versions (PodoGest `config.VERSION`
= « 1.0.0 », nouvelle constante à garder en accord avec `--product-version` du build ; Python, Tk patchlevel,
CustomTkinter, python-docx, openpyxl, Pillow, exe/sources, système) ; base (taille, lignes et colonnes par
table, user_version ; « Vérifier l'intégrité » en tâche de fond) ; journal (200 dernières lignes, lecture seule,
« Ouvrir le journal ») ; dossier de diagnostic ; « Zone dangereuse » : « Effacer la base… » désactivé (étape 6).

**Dossier de diagnostic** (`.zip` horodaté, « Enregistrer sous », tâche de fond, écriture `.part` puis
`os.replace`) : `diagnostic.txt` (architecture, emplacements, versions, comptages, colonnes, integrity_check),
`liste_fichiers.txt`, `journal/podogest.log*`, `reglages.json`, et `podo_gest.db` (API backup SQLite) SEULEMENT
si la case « Inclure la base de données (contient toutes les données patients) » est cochée (décochée par défaut ;
avertissement rouge + confirmation).

**Anonymisation (décision du développeur, 02/12/2026 : « Anonymised, fichier_001.docx with size is fine »)** :
les documents générés et les pièces jointes portent souvent le nom du patient. Dans la liste : documents générés
et pièces jointes → `fichier_NNN.ext` + taille (sous-dossiers `dossier_NN` ; seul le numéro `patients\<id>` est
gardé). Ailleurs, seuls les noms connus sont écrits tels quels (modèles livrés + `par_defaut`, `podogest.log*`,
`PodoGest_auto_…zip` / `PodoGest_sauvegarde_…zip`, `Compta_AAAA-MM.xlsx`, fichiers connus du premier niveau de
`donnees`) ; tout autre nom est anonymisé.

| Fichier | Changement |
|---|---|
| `config.py` | `VERSION`, `MOT_DE_PASSE_DEV_HASH = ""` (commentaire : format, outil, protection légère). |
| `developpeur.py` (nouveau, métier) | `creer_hash`, `verifier_mot_de_passe`, `hash_configure`, `Verrou` (horloge injectable), `emplacements`, `mode_emplacement`, `versions`, `infos_base` (connexion lecture seule, aucune valeur de ligne lue), `verifier_integrite`, `fin_journal`, `liste_fichiers` (anonymisée), `rapport_texte`, `creer_zip_diagnostic`, `nom_zip_diagnostic`. |
| `ui/developpeur.py` (nouveau) | `ouvrir_outils_developpeur(app)`, `afficher_fenetre_outils`, `DialogueMotDePasse` (modale, saisie masquée), `FenetreDeveloppeur` (une seule instance, `app._fenetre_dev`), `ouvrir_emplacement`. Importé seulement au clic. Emplacement de l'étape 6 : `FenetreDeveloppeur._construire_effacement`. |
| `ui/parametres.py` | `_construire_developpeur` : bouton transparent gris, en bas à droite, après « Apparence ». |
| `tools/hash_mot_de_passe_dev.py` (nouveau) | Outil de création du hash (hors exe). |
| `construire_nuitka.ps1` | Renommage de `dist\main.dist` réessayé jusqu'à 10 fois (verrou passager de l'antivirus). |
| `autotest.py` | 3 étapes : « Outils développeur : mot de passe et verrou » (format, sel, itérations, bon/mauvais, hash illisible, 3 échecs → 30 s, journal sans mot de passe), « … : dossier de diagnostic » (comptages, versions, intégrité ; zip sans base par défaut, AUCUN nom de patient dans les noms ni les contenus, base sur demande, atomique), « … : accès et fenêtre » (sans hash, blocage, fenêtre, réouverture, intégrité et zip dans un thread de travail). |

---

## To Do, étape 4 — Page d'accueil et bouton « Nouveau patient » (30/11/2026)

**Accueil** : exactement 4 cartes, dans l'ordre : Patients (bleue), Nouveau patient, Consultations (onglet
Consultations), Nouvelle consultation (`ouvrir_nouvelle_consultation`, même écran qu'avant). La carte
« Modèles (.docx) » est retirée. Le bouton « ⚙ Paramètres » et la case « Mode sombre » de la barre du haut sont
gardés (choix validé par le développeur). Description de « Consultations » : « Liste et historique de toutes les
consultations ».

**Modèles, avant / après** : l'accueil n'avait qu'une fonction « modèles » (ouvrir le dossier). Elle existait
déjà dans Paramètres › Documents Word, avec « Vérifier les modèles » et « Réinstaller les modèles par défaut ».
Rien n'a été déplacé ni perdu.

**Bouton « Nouveau patient » (décision du développeur, au lieu de la barre de la liste prévue au plan)** : en bas
de la fiche, visible dans toutes les fiches en lecture (et sans patient sélectionné), masqué dans les formulaires
(modification, consultation) et dans les fichiers, comme les autres boutons de lecture. **Ordre imposé par le
développeur : Documents, Modifier la fiche, Nouvelle consultation, Nouveau patient.** Il appelle
`ouvrir_creation_patient()` (confirmation si une saisie est en cours). Couleur neutre (comme Documents).

| Fichier | Changement |
|---|---|
| `ui/app.py` | `_creer_cadre_accueil` : carte `nouvelle_consultation` à la place de `modeles` ; import `MODELES_DIR` retiré (inutilisé). `_construire_patients` : nouveau `btn_nouveau_patient`, tuple `_boutons_lecture` (ordre ci-dessus). Nouveau `_afficher_boutons_lecture(visibles)` : retire puis repose les 4 boutons dans l'ordre ; remplace les `pack`/`pack_forget` de `charger_patient_fiche`, `ouvrir_formulaire_consultation`, `activer_mode_edition` et `ouvrir_fichiers`. |
| `autotest.py` | Nouvelle étape « Page d'accueil et bouton « Nouveau patient » de la fiche » (`accueil_et_nouveau_patient`) : 4 cartes dans l'ordre, chacune vers sa vue / son onglet ; 3 boutons « modèles » présents dans Paramètres ; ordre de la barre sans patient, en lecture, après modification / consultation / fichiers (masquée pendant) ; « Nouveau patient » avec saisie en cours : « Non » garde la saisie, « Oui » ouvre la création ; sans saisie : création directe. |

Raccourcis clavier (Ctrl+S, Échap de la liste, touches de la fenêtre des fichiers) : non touchés.

---

## To Do, étape 3 — Tri des colonnes par clic sur l'en-tête (29/11/2026)

Certaines colonnes des tableaux (`ttk.Treeview`) se trient par clic sur l'en-tête. 1er clic : dates
décroissantes, texte A→Z ; 2e clic : inverse ; ▲/▼ dans l'en-tête trié. Valeur vide ou invalide toujours en
dernier. Le tri est gardé après rafraîchissement, recherche, filtre ou changement de mois, jusqu'à la fermeture
de l'application (pas enregistré). Sans clic, chaque liste garde son ordre d'avant.

**Colonnes triables (décision du développeur après le 1er test manuel, 29/11/2026 : « il y a certaines listes
qui n'ont pas forcément besoin d'être triées »)** :

| Tableau | Triables | NON triables |
|---|---|---|
| Patients | Nom, Catégorie | — |
| Consultations | Date, Patient, Type | Paiement, Motif |
| Historique | Date et heure, Patient | Action, Changements effectués |
| Comptabilité, paiements du mois | Date, Patient, Type | Prix, TVA, Moyen de paiement |
| Comptabilité, sans paiement | Consultation du, Patient, Type | Motif |
| Fichiers du patient | **aucune** (tri retiré) | toutes |

**Désélection d'un patient (demandes du développeur, après les 1er et 2e tests)** : pour qu'un tri puisse
rester sur un patient ou non. Déclencheurs (simplifiés après le 3e test, décision du développeur : « pour
dé sélectionner il faut réappuyer sur le patient dans la liste, ou uniquement dans la partie vide au dessus de la
barre de recherche ») : recliquer sur le patient sélectionné, cliquer dans la bande du titre « Patients »
(au-dessus de la recherche), ou Échap (gardé). Plus de désélection par un clic sous les noms, dans les marges ou
autour de « Supprimer ». La fiche à droite n'est pas concernée.
- Fiche en lecture : plus aucun patient sélectionné, fiche vidée (« Sélectionnez un patient dans la liste »).
- Formulaire ouvert (« Modifier la fiche » ou consultation) : confirmation si une saisie est en cours (« Non » :
  saisie intacte), puis **retour à SA fiche en lecture**, le patient restant sélectionné (décision du développeur :
  « on revient à sa fiche plutôt que "Sélectionnez un patient" »).
Un tri avec un patient sélectionné garde sa ligne visible ; sans sélection, la liste remonte en haut.

| Fichier | Changement |
|---|---|
| `ui/components.py` | Nouvel outil : `activer_tri(arbre, types, tri_initial=None)` (types `"date"`, `"dateheure"`, `"texte"` ; seules ces colonnes reçoivent une commande d'en-tête), `reappliquer_tri(arbre)` (ne fait rien sans tri choisi), `trier(arbre)`, `tri_courant(arbre)`. Clés : `_cle_date` (`JJ/MM/AAAA` [`HH:MM`]), `_cle_texte` (sans accents via `unicodedata`, `casefold`). État dans `arbre._podo_tri`. **Fluidité** : valeurs d'une colonne lues en UN appel Tcl (`apply`, `_TCL_LIRE_COLONNE`), nouvel ordre posé en UN appel (`set_children`), clé calculée une fois par valeur distincte ; les lignes ne sont ni recréées ni modifiées (sélection, tags, valeurs intacts). Tri stable. |
| `ui/app.py` | Tri branché sur Patients, Consultations, Historique (colonnes ci-dessus). `reappliquer_tri` à la fin de `rafraichir_liste` (avant la resélection et le `see`), `rafraichir_consultations`, `rafraichir_historique`. Désélection : `_clic_liste_patients` (lié à `<Button-1>` de la liste ; ne réagit qu'à un clic sur une cellule de la ligne sélectionnée ; en-têtes, autres lignes et zone vide : comportement normal) ; `_clic_haut_colonne_patients` (`<Button-1>`, `add="+"`, sur le cadre `gauche` et le titre) : désélection seulement si le clic est au-dessus du champ de recherche (`winfo_rooty`) ; `deselectionner_patient` (aussi lié à `<Escape>`) : `_confirmer_abandon`, puis formulaire ouvert → `charger_patient_fiche()` du même patient ; sinon sélection retirée, `charger_patient_fiche()` sans sélection (formulaire fermé, boutons de lecture remis), puis `_vider_fiche`. `_vider_fiche()` : nouveau, extrait de `rafraichir_liste` (même code qu'avant). |
| `ui/comptabilite.py` | Tri sur les deux listes (colonnes ci-dessus). `reappliquer_tri` dans `rafraichir` et `_rafraichir_manquants`. |
| `ui/fichiers.py` | **Inchangé** (le tri y a été ajouté puis retiré). |
| `autotest.py` | Nouvelle étape « Tri des colonnes par clic sur l'en-tête » (`tri_colonnes`) : outil seul (date déc./crois. avec vide et invalide en dernier, texte accentué, flèches, en-tête non triable intact, sélection et tag conservés, tri gardé après remplissage), Consultations (après rafraîchissement et recherche, tag « manquant »), Patients, Comptabilité (dates), colonnes triables exactes de chaque tableau (aucune dans les fichiers), désélection (clic sur le patient sélectionné, tri sans resélection, clic sur un autre patient non bloqué, formulaire de consultation → retour à la fiche, modification en cours : « Non » garde la saisie et « Oui » revient à la fiche, clic dans la marge, sous le bouton ou sous les lignes sans effet, clic sur la bande du titre, Échap). |

**Mesure** (Python 3.12.10, copie de la base du banc, 7 343 consultations, médiane de 9, affichage compris),
faite avant la réduction des colonnes : clic de tri dans Consultations **≈ 33 ms** (date 34,9 ; patient 35,0) ;
objectif < 100 ms tenu. Patients (800) : 7,7 ms. Rafraîchir Consultations : 177 ms sans tri, 217 ms avec un tri
actif. Avant la mémorisation des clés : 44 à 48 ms par clic. Script de mesure ponctuel (non versionné) : il
copiait uniquement `podo_gest.db` du modèle `D:\PodoGest_donnees\bench` dans `%TEMP%`, sans toucher au modèle.

**Choix validés par le développeur (29/11/2026)** : Historique trié sur les 100 lignes affichées (limite de
`lister_historique` inchangée) ; pas de tri initial imposé.

Écarté : trier les données en Python avant l'insertion, parce que le gain (≈ 12 ms : lecture Tcl + `set_children`)
ne vaut pas de restructurer les fonctions de remplissage. Écarté (décision du développeur) : tri des prix, TVA,
moyens, motifs, paiements, actions, changements et de tout le tableau des fichiers ; types `nombre` / `taille` et
tri par groupes supprimés de l'outil en conséquence.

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
