# PodoGest — Plan de la To Do (26/11/2026)

Une étape = une conversation Claude Code. Copier le prompt de l'étape tel quel.
Ordre obligatoire : 5 → 6 (l'effacement vit dans la section Développeur). 3 et 4 sont indépendantes.
Les étapes 1, 2 et 2b (paiements) ont été retirées : les paiements fonctionnent, on n'y retouche pas.

Décisions prises :
- « Effacer la base » : efface la base et les fichiers générés (documents Word, fichiers compta) ; les
  prestations (tarifs) sont conservées ; les pièces jointes sont DÉPLACÉES dans l'archive (jamais laissées
  en place : les numéros de patients repartent à 1, risque de mélange entre patients).
- Section Développeur : protégée par mot de passe.

Pour tester à la main : `dev\lancer_test.bat` (exe) ou `dev\lancer_sources.ps1 -Profil test` (sources) ; données
de test dans `D:\PodoGest_donnees\test`. Jamais sur de vraies données.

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

> **Validée le 02/12/2026 (test manuel réussi).** Décision du développeur : le bouton « Nouveau patient » est en
> bas de la fiche en lecture (et non dans la barre de la liste), ordre des boutons : Documents, Modifier la fiche,
> Nouvelle consultation, Nouveau patient. Détails : `docs\reprise\01_derniers_changements.md`.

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

> **Codée le 02/12/2026, test manuel en attente.** Décisions du développeur : fenêtre séparée ; liste des fichiers
> du diagnostic anonymisée (« fichier_001.docx » + taille). Détails : `docs\reprise\01_derniers_changements.md`.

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
