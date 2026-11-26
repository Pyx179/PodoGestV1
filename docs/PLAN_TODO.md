# PodoGest — Plan de la To Do (26/11/2026)

Une étape = une conversation Claude Code. Copier le prompt de l'étape tel quel.
Ordre obligatoire : 1 → 2 → 2b (mêmes fichiers), 5 → 6 (l'effacement vit dans la section Développeur).
3 et 4 sont indépendantes et peuvent se faire à tout moment après 2b.

Décisions prises :
- Paiements : PLUSIEURS paiements par consultation, UN SEUL par type de prestation (pas d'acompte/solde).
- « Effacer la base » : efface la base et les fichiers générés (documents Word, fichiers compta) ; les
  prestations (tarifs) sont conservées ; les pièces jointes sont DÉPLACÉES dans l'archive (jamais laissées
  en place : les numéros de patients repartent à 1, risque de mélange entre patients).
- Section Développeur : protégée par mot de passe.
- Compta : chaque paiement indique son origine dans une colonne « Prestation » :
  « Consultation – analyse de marche » si c'est le paiement de la consultation, « Création semelles » si
  c'est un achat en plus de la consultation (ou sans consultation).

Pour tester à la main : `dev\lancer_test.bat` (exe) ou `dev\lancer_sources.ps1 -Profil test` (sources) ; données
de test dans `D:\PodoGest_donnees\test`. Jamais sur de vraies données.

---

## Étape 1 — Bug : consultation toujours « manquante » après un paiement créé par une attestation

**Statut : terminée le 26/11/2026 (App._paiements_modifies), test manuel réussi.
Détails : `docs/reprise/01_derniers_changements.md`.**

```
Contexte : PodoGest. Respecte CLAUDE.md (code, commentaires et textes en français, garanties de sécurité des données). Plan général : @docs/PLAN_TODO.md (étape 1).

Bug signalé : quand je régularise un paiement en générant une attestation (DialogueDocument, ui/dialogues.py), la consultation reste marquée « ● Manquant » dans la liste de l'onglet Consultations.

Analyse préalable (à confirmer, ne la prends pas pour acquise) :
- En base, enregistrer_paiement_consultation lie bien le paiement à la consultation, et le statut « manquant » est recalculé depuis la base (EXISTS sur paiements).
- Après génération, DialogueDocument relit la fiche et l'onglet Comptabilité, mais PAS la liste de l'onglet Consultations (rafraichir_consultations n'est appelé qu'au changement d'onglet). Cas aussi à vérifier : panneau_compta encore None (construction paresseuse).
- Autres pistes : attestation générée depuis une autre consultation que celle marquée ; consultation qui avait déjà un paiement d'un autre type (aucun paiement créé, par conception actuelle).

Tâche :
1. REPRODUIS le bug d'abord, dans une étape autotest ou un script en dossier temporaire (jamais donnees\). Dis-moi la cause confirmée AVANT de corriger.
2. Corrige avec une méthode centrale App._paiements_modifies(patient_id=None, mois=None). Elle relit tout ce qui affiche un statut de paiement : la liste de l'onglet Consultations (si elle est construite), la fiche affichée (sans détruire une saisie en cours, voir rafraichir_liste / _saisie_en_cours), l'onglet Comptabilité (si construit) et l'onglet Historique.
3. Appelle-la à CHAQUE création, modification ou suppression de paiement, quelle que soit la source : DialogueDocument, BlocPaiement (consultation, création de patient, nouvelle consultation), onglet Comptabilité (ajout, modification, suppression, relier). Liste-moi tous les points d'appel trouvés avant de modifier.

Validation :
- python main.py --autotest --console passe. Ajoute des etape(...) : consultation sans paiement → attestation avec paiement → plus « manquante » en base ET dans la liste de l'onglet Consultations (lis le tag de la ligne du Treeview).
- Procédure de test manuel courte (5 étapes) avec dev\lancer_test.bat.
- Pas de changement visuel. Pas de nouvelle dépendance. Explique chaque modification significative AVANT de l'appliquer. Ne commite pas.
```

---

## Étape 2 — Plusieurs paiements par consultation (un par prestation)

**Statut : code fait le 26/11/2026 (index (consultation_id, type_prestation), « Ajouter un paiement »,
colonne « N paiements », « dernière consultation » par date), autotest OK ; test manuel en attente. Détails : `docs/reprise/01_derniers_changements.md`.**

```
Contexte : PodoGest. Respecte CLAUDE.md (code, commentaires et textes en français, garanties de sécurité des données). Plan général : @docs/PLAN_TODO.md (étape 2). L'étape 1 (App._paiements_modifies) doit être faite : vérifie-le d'abord.

Besoin : une attestation de semelles peut être créée APRÈS la consultation et APRÈS l'enregistrement de son paiement. Il faut alors deux lignes de paiement (une pour la consultation, une pour les semelles), donc deux lignes dans le fichier compta, chacune dans le mois de sa propre date de paiement.

Règle décidée : une consultation peut avoir PLUSIEURS paiements, mais AU PLUS UN par type de prestation (pas d'acompte/solde). « Paiement manquant » = la consultation n'a AUCUN paiement.

Tâche :
1. Base (database.py) :
   - Migration dans init_db_paiements : remplace l'index unique ux_paiements_consultation(consultation_id) par un index unique sur (consultation_id, type_prestation) WHERE consultation_id IS NOT NULL. Migration idempotente, sans perte (les bases actuelles ont au plus 1 paiement par consultation). Si l'index ne peut pas être créé (doublons anciens), même comportement qu'aujourd'hui : journal + contrôle applicatif actif.
   - _inserer_paiement : refuse uniquement un 2e paiement du MÊME type pour la même consultation (message clair, sans donnée patient).
   - modifier_paiement : refuse un changement de type qui créerait un doublon sur la consultation.
   - Ajoute lister_paiements_consultation(consultation_id) et lire_paiement_consultation_prestation(consultation_id, type_prestation). Garde lire_paiement_consultation (compatibilité) et documente son nouveau sens (le premier paiement).
   - lister_consultations_patient / lister_toutes_consultations : garde a_paiement et ajoute nb_paiements (une seule requête, pas de N+1).
2. Attestation (ui/dialogues.py) : un paiement existant du MÊME type → préremplissage, aucune création (comme aujourd'hui pour « deja »). Aucun paiement de ce type → création, même si la consultation a déjà un paiement d'un autre type. Mets à jour les textes de _note_paiement.
3. Détail d'une consultation (ouvrir_details_consultation, ui/app.py) : liste de TOUS ses paiements (type, prix, moyen, date) et bouton « Ajouter un paiement ». Celui-ci ouvre un petit dialogue qui réutilise la validation existante (BlocPaiement ou _preparer_paiement), propose uniquement les prestations pas encore payées pour cette consultation, puis appelle App._paiements_modifies.
4. Onglet Consultations : colonne Paiement = « Enregistré » (1), « N paiements » (N>1) ou « ● Manquant » (0).
5. Fichier compta : vérifie qu'il fait bien une ligne par paiement (compta.generer_fichier_compta) et que l'empreinte de « fichier périmé » change quand un 2e paiement est ajouté au mois.
6. tools/relier_paiements.py et autotest.py : relis leurs hypothèses « un seul paiement par consultation » et adapte-les. Dis-moi ce que tu changes.

Validation :
- autotest : migration sur une base au schéma ANCIEN (crée-la avec l'ancien index) ; consultation + paiement « analyse de marche » puis attestation semelles → 2 paiements ; 2e attestation semelles → toujours 2 (pas de doublon) ; création directe d'un doublon de type → ValueError ; fichier compta du mois avec 2 lignes ; statut manquant à 0 paiement seulement.
- Procédure de test manuel (6-8 étapes) avec dev\lancer_test.bat.
- Pas de nouvelle dépendance. Signatures publiques conservées. Explique chaque modification significative AVANT de l'appliquer. Ne commite pas.
```

---

## Étape 2b — Colonne « Prestation » : origine de chaque paiement

```
Contexte : PodoGest. Respecte CLAUDE.md (code, commentaires et textes en français, garanties de sécurité des données). Plan général : @docs/PLAN_TODO.md (étape 2b). L'étape 2 (plusieurs paiements par consultation) doit être faite : vérifie-le d'abord.

Besoin : dans la comptabilité, voir pour chaque paiement de quoi il est issu.
- Paiement de la consultation elle-même → « Consultation – <type de prestation> » (ex. « Consultation – analyse de marche », « Consultation – soins pédicurie »).
- Achat en plus de la consultation (ex. semelles faites après) ou paiement sans consultation → le libellé de vente de la prestation (ex. « Création semelles »).

Tâche :
1. Base (database.py) :
   - Nouvelle colonne paiements.origine : 'consultation' | 'complement' | 'libre'. Migration idempotente des données existantes : consultation_id renseigné → 'consultation' (aujourd'hui, une consultation a au plus un paiement, c'est donc le sien) ; sinon → 'libre'.
   - Nouvelle colonne paiements.prestation (texte affiché). Elle est figée à l'enregistrement, comme patient_nom : un fichier compta régénéré plus tard garde le même texte, même si le catalogue change. Recalculée par modifier_paiement si le type change. Migration : calculée pour les paiements existants.
   - Nouvelle colonne prestations.libelle_vente (texte, facultatif). Migration : « Création semelles » pour « semelles » ; vide pour les autres. Vide = on affiche le nom de la prestation avec une majuscule.
   - Règle d'origine, appliquée à la création (dans database.py, pas dans l'UI) :
     • paiement saisi avec la consultation (BlocPaiement de la fiche, de « Nouvelle consultation », de la création de patient) → 'consultation' ;
     • paiement créé par une attestation ou par « Ajouter un paiement » sur une consultation qui n'a ENCORE AUCUN paiement → 'consultation' (régularisation) ;
     • même chose sur une consultation qui a DÉJÀ au moins un paiement → 'complement' ;
     • paiement créé dans l'onglet Comptabilité sans consultation → 'libre'. S'il est relié plus tard à une consultation (fonction « relier »), applique la même règle que ci-dessus.
   - Une seule fonction calcule le texte (ex. texte_prestation(origine, type_prestation, conn)). Elle est utilisée partout.
2. Fichier compta (compta.py) :
   - Ajoute la colonne « Prestation » en G, juste après « moyens de payement ». Les colonnes A à F restent IDENTIQUES (mise en page du fichier de la cliente, formules NB… sur la colonne C inchangées). Le bloc de totaux se décale d'une colonne vers la droite (H/I → I/J) : mets à jour toutes les références (formules, mise en forme conditionnelle « Contrôle », note, largeurs).
   - Empreinte des mois (compta.empreinte / etat_fichier) : ajoute le champ « prestation ». Décision : les fichiers déjà générés apparaissent alors « à régénérer » et on les régénère (les paiements sont en base, les fichiers Excel en sont dérivés).
   - Sécurité de la régénération : avant de remplacer un fichier compta existant, renomme l'ancien en « <nom> (avant régénération AAAA-MM-JJ).xlsx » dans le même dossier (jamais écrasé : suffixe (2), (3)… si le nom existe). Les retouches faites à la main dans Excel restent ainsi récupérables. Applique-le à TOUTE régénération (bouton « Générer » de l'onglet Comptabilité compris), et adapte le message de confirmation : « L'ancienne version sera conservée sous le nom … ».
   - Ajoute dans l'onglet Comptabilité un bouton « Régénérer les mois à mettre à jour ». Il liste les mois dont le fichier est périmé, demande UNE confirmation (avec la liste), puis régénère chacun avec la règle ci-dessus. Long : passe par le mécanisme de tâches en arrière-plan (fenêtre d'attente modale, aucun widget touché depuis le thread). La compta automatique, elle, ne remplace toujours jamais un fichier existant.
3. Onglet Comptabilité (ui/comptabilite.py) : colonne « Prestation » dans la liste des paiements du mois, entre « Patient » et « Type ». Le formulaire d'ajout/modification d'un paiement n'a pas de champ origine (elle est calculée).
4. Détail d'une consultation : la liste de ses paiements (étape 2) affiche aussi ce texte.
5. Paramètres, catalogue des prestations : champ « Libellé hors consultation » (libelle_vente) éditable, avec l'aide « Texte affiché en comptabilité quand cette prestation est vendue en plus d'une consultation (ex. Création semelles). Vide = nom de la prestation. »

Cas limite accepté : une attestation de semelles générée sur une consultation qui n'a aucun paiement crée le paiement de la consultation (« Consultation – semelles »), pas un « Création semelles ».

Validation :
- autotest : migration d'une base existante (origine et prestation remplies) ; consultation payée « analyse de marche » + attestation semelles → « Consultation – analyse de marche » + « Création semelles » ; paiement libre dans la Comptabilité → libellé de vente ; libelle_vente modifié ensuite → anciens paiements inchangés ; fichier compta : colonne G remplie, totaux corrects en I/J, contrôle = 0 ; régénération d'un mois existant → ancien fichier conservé sous le nouveau nom, jamais écrasé ; « Régénérer les mois à mettre à jour » ne touche que les mois périmés.
- Ouvre le fichier compta généré et vérifie à l'œil les formules (ou relis-les avec openpyxl).
- Procédure de test manuel (5-6 étapes) avec dev\lancer_test.bat.
- Pas de nouvelle dépendance. Explique chaque modification significative AVANT de l'appliquer. Ne commite pas.
```

---

## Étape 3 — Tri des colonnes par clic sur l'en-tête

```
Contexte : PodoGest. Respecte CLAUDE.md. Plan général : @docs/PLAN_TODO.md (étape 3).

Besoin : trier une liste en cliquant sur l'en-tête d'une colonne. Exemple : 1er clic sur « Date » → plus récente d'abord ; 2e clic → plus ancienne d'abord.

Tâche :
1. Recense TOUS les ttk.Treeview de l'app (patients, consultations, historique, onglet Comptabilité, Paramètres…) et donne-moi la liste avec leurs colonnes AVANT de modifier.
2. Crée UN outil réutilisable dans ui/components.py (ex. activer_tri(treeview, types={colonne: "date"|"dateheure"|"nombre"|"texte"}, tri_initial=None)) :
   - dates « JJ/MM/AAAA » et « JJ/MM/AAAA HH:MM » triées comme des dates (valeur vide ou invalide toujours en dernier) ; montants (« 35,00 € ») comme des nombres ; texte sans tenir compte des accents ni des majuscules ;
   - 1er clic : dates et nombres décroissants, texte A→Z ; 2e clic : inverse ; clic sur une autre colonne : nouveau tri ;
   - flèche ▲/▼ dans l'en-tête de la colonne triée, et les autres en-têtes remis à leur texte d'origine ;
   - le tri reste actif après rafraîchissement ou recherche : chaque fonction rafraichir_* réapplique le tri courant après avoir rempli la liste ;
   - la sélection et le défilement sont conservés quand c'est possible ; les tags (ex. « manquant ») sont préservés.
3. Branche-le sur chaque Treeview. Les listes hiérarchiques, s'il y en a, ne trient que les éléments de même niveau.

Validation :
- autotest : tri date décroissant puis croissant, montants, texte accentué, tri conservé après rafraîchissement.
- Mesure (dev/perf/README.md) : le tri de la liste des consultations sur la grosse base doit rester < 100 ms. Donne la valeur mesurée.
- Explique avant de modifier. Pas de nouvelle dépendance. Ne commite pas.
```

---

## Étape 4 — Page d'accueil et bouton « Nouveau patient » dans la liste

```
Contexte : PodoGest. Respecte CLAUDE.md. Plan général : @docs/PLAN_TODO.md (étape 4).

Tâche :
1. Page d'accueil : exactement 4 boutons (cartes), dans cet ordre : « Patients », « Nouveau patient », « Consultations » (workspace, onglet Consultations), « Nouvelle consultation ». Même style que les cartes actuelles.
2. Les modèles de documents ne sont plus accessibles depuis l'accueil, uniquement depuis Paramètres. Vérifie que TOUTES les fonctions actuellement accessibles depuis l'accueil (ouvrir le dossier des modèles, réinstaller, etc.) existent bien dans Paramètres. Sinon, déplace-les là-bas, sans en perdre une. Montre-moi la liste avant/après.
3. Onglet Patients : bouton « Nouveau patient » dans la barre au-dessus de la liste (à côté de la recherche/du filtre), qui ouvre l'écran de création comme depuis l'accueil (confirmation d'abandon si une saisie est en cours).
4. Raccourcis clavier existants : rien ne doit casser.

Validation : autotest (ouverture de chaque destination depuis l'accueil, bouton de la liste) et captures avant/après en clair et en sombre. Explique avant de modifier. Ne commite pas.
```

---

## Étape 5 — Section « Développeur » dans Paramètres (protégée par mot de passe)

```
Contexte : PodoGest. Respecte CLAUDE.md, en particulier « Never log patient data ». Plan général : @docs/PLAN_TODO.md (étape 5).

Besoin : une section d'outils pour moi (le développeur), invisible pour la cliente dans l'usage normal, protégée par un mot de passe.

Tâche :
1. Mot de passe :
   - Seul un HASH est stocké dans config.py (PBKDF2-HMAC-SHA256 via hashlib, sel aléatoire, ≥ 200 000 itérations, comparaison avec hmac.compare_digest). Jamais le mot de passe en clair dans le code, les journaux ou reglages.json.
   - Ajoute tools/hash_mot_de_passe_dev.py : il demande le mot de passe (getpass, deux fois) et affiche la ligne à coller dans config.py. tools est exclu de l'exe : vérifie-le dans construire_nuitka.ps1.
   - Accès : un bouton discret « Outils développeur » en bas de Paramètres → demande du mot de passe. Après 3 échecs, attente de 30 s. Déverrouillage valable jusqu'à la fermeture de l'app.
   - Si aucun hash n'est configuré : la section est inaccessible, avec un message qui explique comment en définir un.
   - Explique-moi clairement que c'est une protection LÉGÈRE (un exe Python peut être décompilé) : elle empêche l'accès accidentel, pas un attaquant.
2. Contenu de la section :
   - Emplacements : tous les chemins de config.py (données, base, pièces jointes, modèles, documents, compta, sauvegardes, journaux) avec un bouton « Ouvrir » ; mode d'emplacement (à côté de l'exe / repli LOCALAPPDATA, et pourquoi).
   - Versions : PodoGest, Python, Tk, CustomTkinter, python-docx, openpyxl, Pillow ; exe compilé ou sources.
   - Base : taille, nombre de lignes par table, version du schéma ou liste des colonnes, résultat de PRAGMA integrity_check (bouton).
   - Journal : affichage des N dernières lignes du journal des erreurs (lecture seule) + bouton « Ouvrir le journal ».
   - « Créer un dossier de diagnostic » : un zip horodaté qui contient le journal, reglages.json, un fichier texte avec tout ce qui précède (architecture, chemins, versions, comptages) et la liste des fichiers par dossier (noms et tailles, sans contenu). Une case NON cochée par défaut « Inclure la base de données (contient toutes les données patients) », avec un avertissement explicite si elle est cochée. Le zip est enregistré là où je le choisis (dialogue « Enregistrer sous »).
   - Prévois un emplacement pour le bouton « Effacer la base » (étape 6), sans l'implémenter.
3. Les opérations disque longues (zip, integrity_check) passent par le mécanisme de tâches en arrière-plan existant (phase 2 des optimisations), sans toucher aux widgets depuis le thread.

Validation : autotest (hash correct/incorrect, verrouillage, zip de diagnostic sans base par défaut, aucun nom de patient dans le zip sans base). Explique avant de modifier. Pas de nouvelle dépendance. Ne commite pas.
```

---

## Étape 6 — « Effacer la base » (dans la section Développeur)

```
Contexte : PodoGest. Respecte CLAUDE.md : « Safety-first » (vérifier avant de supprimer, ne jamais écraser, écritures atomiques). Plan général : @docs/PLAN_TODO.md (étape 6). L'étape 5 (section Développeur) doit être faite : vérifie-le d'abord.

Besoin : un bouton « Effacer la base », dans la section Développeur, pour repartir d'une base vide.

Périmètre décidé :
- EFFACÉ : la base (patients, consultations, paiements, historique, documents suivis, dossiers et fichiers suivis…), les documents Word générés (dossier de sortie) et les fichiers compta (Compta\).
- CONSERVÉ : la table prestations (tarifs, TVA, types), les modèles Word (donnees\modeles), les sauvegardes existantes, les préférences de reglages.json (thème, dossier de sortie, sauvegarde auto).
- RÉINITIALISÉ dans reglages.json : uniquement les clés liées aux données effacées (mois compta traités, empreintes compta, date de dernière sauvegarde si pertinent). Liste-les-moi avant de coder.
- Pièces jointes (donnees\patients\) : DÉPLACÉES dans l'archive d'effacement, JAMAIS laissées en place (les identifiants de patients repartent à 1 : risque de mélange entre patients).

Déroulé obligatoire (tout ou rien) :
1. Confirmation 1 : fenêtre récapitulative (nombre de patients, consultations, paiements, documents, fichiers compta, taille des pièces jointes).
2. Confirmation 2 : saisir exactement « EFFACER ».
3. Sauvegarde zip complète avec sauvegarde.py, VÉRIFIÉE. Si elle échoue → abandon total, rien n'est touché.
4. Dossier d'archive horodaté (ex. donnees\sauvegardes\effacement_AAAA-MM-JJ_HH-MM\) qui contient : une copie de podo_gest.db (via l'API backup de SQLite, pas un simple copy pendant que l'app tourne), les documents générés et fichiers compta DÉPLACÉS, les pièces jointes DÉPLACÉES. Vérifie (nombre de fichiers et tailles) avant de supprimer quoi que ce soit.
5. Recréation de la base : nouvelle base vide via init_db(), puis réinsertion des prestations sauvegardées. Tout passe par un fichier temporaire, remplacé de façon atomique (os.replace) seulement quand tout est prêt.
6. Message final avec le chemin de l'archive, puis redémarrage de l'interface (ou fermeture propre avec consigne de relancer : choisis la solution la plus sûre et explique pourquoi).
7. En cas d'erreur à une étape : arrêt, état cohérent (base d'origine intacte tant que l'étape 5 n'est pas terminée), message clair, journal sans donnée patient.
- Les étapes longues passent par le mécanisme de tâches en arrière-plan, avec une fenêtre d'attente modale.
- Aucun redémarrage automatique de la sauvegarde ou de la compta auto pendant l'opération.

Validation : autotest dans un dossier temporaire : effacement complet → base vide, prestations conservées, archive complète et vérifiée, aucune pièce jointe restée dans donnees\patients ; échec simulé de la sauvegarde → rien n'est modifié ; échec simulé à l'étape 5 → base d'origine intacte. Procédure de test manuel avec dev\lancer_test.bat (JAMAIS sur donnees\). Explique avant de modifier. Pas de nouvelle dépendance. Ne commite pas.
```
