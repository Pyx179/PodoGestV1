# PodoGest — Audit de performance (phase de diagnostic)

*25/11/2026 — aucun fichier source modifié à ce stade.*

## 1. Méthode et limites

- **Code** : lecture intégrale des 19 modules (7 847 lignes), `ui/app.py` compris.
- **Banc de mesure** : l'application réelle (`ui.App`) pilotée par script, sur une **base synthétique** : 800 patients, 7 343 consultations (⅓ biomécaniques avec tableaux remplis), 300 pièces jointes (150 Mo), 15 documents générés suivis, base de 25,7 Mo. Aucune donnée réelle.
- **Environnement** : Python 3.12, **Tk 8.6.14, CustomTkinter 6.0.0, python-docx 1.2.0, openpyxl 3.1.5** (les mêmes versions que ta `.venv`), mais sous **Linux / X11 (écran virtuel)**, pas sous Windows.
  - Les **rapports entre les mesures** sont fiables : nombre de widgets, nombre de reconstructions, coût Python/Tk, accès SQL.
  - Les **valeurs absolues de rendu** (redimensionnement, défilement) **ne sont pas celles de Windows**. Sous Windows, chaque widget Tk est une fenêtre native (HWND) : le coût de défilement et de redimensionnement y est en général plus élevé. Ces points sont marqués **hypothèse** tant qu'ils n'ont pas été mesurés sur ton PC.
- Chaque valeur est la **médiane de 3 passes** (5 répétitions par passe). Le temps est mesuré jusqu'à ce que l'écran soit à jour (`update()`).
- Outils : `time.perf_counter`, `cProfile`, `tracemalloc`, `EXPLAIN QUERY PLAN`, micro-mesures du coût unitaire des widgets.

## 2. Ligne de base mesurée

| Opération | Mesure | Remarque |
|---|---:|---|
| Démarrage : construction de `App()` | **1 441 ms** | 1 333 widgets créés, dont 716 pour l'écran « Nouveau patient » |
| Démarrage : imports (`database` + `ui.app`) | 127 ms | dont openpyxl ≈ 82 ms, python-docx ≈ 51 ms |
| Accueil → Patients (un patient déjà sélectionné) | **896 ms** | **3 reconstructions** de la fiche |
| Sélection d'un patient (15 consultations) | 301 ms | 261 widgets détruits puis recréés |
| Sélection d'un patient avec 15 documents générés | **634 ms** | carte « Documents générés » + accès disque |
| **Une frappe** dans la recherche patients | **867 ms** | **3 reconstructions** de la fiche à chaque touche |
| Enregistrer une fiche modifiée | **861 ms** | dont 3 reconstructions ; l'écriture SQL ne prend que 1,4 ms |
| Ouvrir « Nouvelle consultation » (fiche) en biomécanique | **873 ms** | 459 widgets |
| Changer le type de consultation (Soins ↔ Biomécanique) | ≈ 400 ms par changement | tout est détruit puis recréé |
| Ouvrir l'écran « Nouvelle consultation » | 223 ms | reconstruit à chaque ouverture |
| Ouvrir le détail d'une consultation biomécanique | 413 ms | ≈ 120 libellés CTk |
| Accordéon « Bilan biomécanique » : replier / déplier | 12 / 28 ms | ✔ correct |
| « Tout replier » / « Tout déplier » (création) | 7 / 24 ms | ✔ correct |
| Redimensionnement, formulaire biomécanique | **93 à 115 ms par étape** | ≈ 9 images/s en X11 |
| Redimensionnement, fiche en lecture | 56 ms par étape | |
| Maximiser / restaurer (formulaire de création) | 149 / 109 ms | |
| Défilement (un cran de molette) | 1,4 à 2,1 ms | **non représentatif de Windows** (voir H1) |
| Bascule thème sombre | 202 ms | 1 472 widgets redessinés |
| Onglets Consultations / Comptabilité / Historique / Paramètres | 80 / 39 / 8 / 11 ms | ✔ correct |
| **Sauvegarde automatique au démarrage** (150 Mo de PJ) | **2 513 ms d'interface gelée** | proportionnel au volume des pièces jointes |
| Comptabilité automatique au démarrage | 81 ms par mois généré | ✔ négligeable (1 mois par mois) |
| Génération d'un document Word | ≈ 30 ms | ✔ négligeable |

**SQLite n'est pas en cause** : toutes les requêtes prennent entre 0,02 et 25 ms (voir §4-B).
**Pas de fuite mémoire** : le nombre de widgets est stable après 30 changements de patient. La mémoire Python remonte au premier lot (cycles pas encore collectés) puis redescend au second lot (−732 Ko). Seule exception : la petite accumulation décrite en M2.

**Coût unitaire mesuré des widgets** (création + premier affichage) : CTkEntry 4,9 ms, CTkTextbox 7,8 ms, CTkFrame à coins arrondis 3,7 ms, CTkFrame transparent 2,5 ms, CTkButton 3,4 ms, CTkLabel 2,2 ms. Équivalents Tk natifs : tk.Entry 1,2 ms, tk.Label 1,1 ms, tk.Frame **0,17 ms**.

→ **Cause principale de la lenteur** : l'interface **détruit et recrée des centaines de widgets CustomTkinter** (coûteux à l'unité) à chaque navigation, **parfois trois fois de suite**. Deux opérations lourdes tournent aussi sur le fil de l'interface (la sauvegarde, la copie de pièces jointes).

## 3. Cartographie (chemins d'exécution concernés)

- `main.py` → `init_db()` (2 ms) → `purger_historique_supprimes()` (1,6 ms) → `installer_modeles_par_defaut()` → `App()`. Le constructeur crée **les 4 vues d'un coup** : accueil, workspace (5 onglets dont Comptabilité et Paramètres), création patient (formulaire complet, tableaux biomécaniques compris), nouvelle consultation. `after(1500)` lance la sauvegarde, `after(3000)` la comptabilité, **toutes deux sur le fil de l'interface**.
- Clic sur un patient : `<<TreeviewSelect>>` → `_selection_changee` → `charger_patient_fiche` → destruction de tout `zone_contenu_fiche`, 5 lectures SQL, `listdir`/`stat` du dossier de sortie, reconstruction complète, puis `_installer_defilement_centralise` (parcours récursif de tous les widgets).
- `rafraichir_liste()` est appelée par : la frappe dans la recherche, le filtre, `ouvrir_workspace`, l'enregistrement d'une fiche, la restauration, la création d'un patient et les paiements.
- Formulaires de consultation (fiche et écran indépendant) : construits à l'ouverture, **détruits puis reconstruits à chaque changement de type**.

## 4. Constats

Légende : ✅ **confirmé par la mesure** · 🔎 **hypothèse** (plausible, à vérifier sous Windows)

### CRITIQUE

**C1 ✅ — La fiche patient est reconstruite 3 fois quand la liste est rafraîchie**
- **Où** : `ui/app.py`, `rafraichir_liste()` et `_selection_changee()`.
- **Pourquoi** : `rafraichir_liste()` appelle `charger_patient_fiche()` directement. En plus, `liste.delete(...)` puis `liste.selection_set(...)` émettent **chacun** un `<<TreeviewSelect>>` différé (vérifié : 2 événements, même pour une re-sélection identique). Quand ces événements sont traités, le patient est de nouveau sélectionné : chacun relance une reconstruction complète.
- **Effet** : 3 × ≈ 300 ms. Cela coûte ≈ 870 ms **par frappe** dans la recherche, ≈ 900 ms pour Accueil → Patients et ≈ 860 ms après chaque enregistrement de fiche.
- **Correction** :
  1. Mémoriser le patient dont la fiche est affichée en lecture (`self._fiche_affichee`). `_selection_changee` ignore une sélection qui désigne la fiche déjà affichée. La mémoire est remise à `None` dès que la zone est remplacée (édition, consultation, fichiers, vidage).
  2. Pour la recherche et le filtre, ne pas reconstruire la fiche si le patient affiché reste dans la liste : le contenu de la fiche n'a pas changé.
- **Effets de bord** : cliquer à nouveau sur le patient déjà affiché ne « rafraîchit » plus la fiche. Ce n'était pas une fonction voulue, et tous les rafraîchissements réels appellent `charger_patient_fiche()` directement. La protection des saisies non enregistrées reste inchangée.
- **Mesure** : compteur de reconstructions (3 → 1, ou 0 pour la recherche) et durées ci-dessus.

**C2 ✅ — La sauvegarde automatique gèle l'interface (démarrage et fermeture)**
- **Où** : `ui/app.py`, `_lancer_sauvegarde_auto()` (appelée par `_sauvegarde_au_demarrage`, `_fermer`, « Sauvegarder maintenant ») et `sauvegarde.sauvegarder_zip`. Même chose pour « Exporter vers un fichier… » et « Restaurer ».
- **Pourquoi** : copie de la base, compression de toutes les pièces jointes et vérification (`testzip` relit toute l'archive), le tout sur le fil Tk. La « fenêtre d'attente » n'est dessinée qu'une fois (`update()`) : sa barre ne bouge pas, et au-delà de quelques secondes Windows affiche « Ne répond pas ».
- **Effet** : 2,5 s pour 150 Mo, proportionnel au volume. Avec des vidéos d'analyse de marche, cela peut atteindre plusieurs dizaines de secondes, 1,5 s après chaque démarrage si la dernière sauvegarde a plus de 24 h.
- **Correction** : exécuter `sauvegarde.sauvegarder_auto` dans **un thread de travail unique**. Le résultat revient par une `queue.Queue` lue par `after(100)` sur le fil Tk. **Aucun widget n'est touché depuis le thread.** La fenêtre d'attente reste **modale** (`grab_set`) : l'utilisateur ne peut pas modifier les données pendant la copie. Ainsi la garantie actuelle tient (pas de pièce jointe à moitié copiée dans l'archive), mais l'interface reste fluide : barre animée, fenêtre déplaçable, pas de « Ne répond pas ». À la fermeture, `destroy()` n'est appelé qu'après le résultat.
- **Effets de bord** : SQLite reste sûr (connexions créées dans le thread qui les utilise ; `backup()` gère la cohérence). Il faut traiter le cas « fermeture demandée pendant une sauvegarde de démarrage ».
- **Mesure** : délai maximal entre deux traitements d'événements Tk pendant la sauvegarde (aujourd'hui 2 513 ms ; cible < 100 ms).

### ÉLEVÉ

**E1 ✅ — Les formulaires de consultation sont reconstruits à chaque ouverture et à chaque changement de type**
- **Où** : `ouvrir_formulaire_consultation`, `_afficher_champs_consultation_fiche`, `_afficher_champs_nouvelle_consultation`, `_construire_champs_consultation`.
- **Pourquoi** : 459 widgets en biomécanique (54 CTkEntry rien que pour les tableaux). Tout est détruit puis recréé à chaque bascule Soins ↔ Biomécanique, et le formulaire « Soins » est construit pour rien quand le dernier type était biomécanique.
- **Correction** : construire **une fois** les sections (Consultation, Soins, Biomécanique) dans un conteneur **persistant**, puis afficher ou masquer par type, comme le fait déjà l'écran de création. À l'ouverture, on vide les champs au lieu de les recréer. Lors d'un changement de type, on vide les champs propres à l'ancien type, ce qui reproduit exactement le comportement actuel (ces valeurs sont aujourd'hui perdues). Pour la fiche, le formulaire doit vivre dans un cadre frère de la zone de lecture : la zone de lecture est détruite à chaque chargement, pas lui.
- **Effets de bord** : la détection de « saisie non enregistrée » continue de s'appuyer sur `self.saisies_consultation`, limité au type affiché. Le coût est déplacé à la première ouverture, puis ≈ 0.
- **Mesure** : ouverture 873 ms → estimé < 150 ms ; changement de type ≈ 400 ms → estimé < 30 ms (**estimations**).

**E2 ✅ — Chaque sélection reconstruit toute la fiche ; la carte « Documents générés » est lourde**
- **Où** : `charger_patient_fiche`, `_carte_documents_generes`, `_afficher_valeurs`.
- **Pourquoi** : 261 widgets recréés à chaque clic. Chaque ligne de document compte 2 cadres CTk, 2 libellés et 2 boutons (≈ 15 ms la ligne), d'où 634 ms avec 15 documents. `stockage.etats_documents_generes` fait aussi `listdir` et `stat` sur le dossier de sortie, sur le fil de l'interface. Il ne prend que 3 ms ici, mais 🔎 il peut être **bien plus lent sur un dossier OneDrive** (fichiers « en ligne seulement », antivirus).
- **Correction (ciblée)** : alléger les éléments répétés plutôt que réécrire l'écran.
  - (a) Remplacer les **cadres purement structurels** (`grille`, `item`, `ligne_f`, `boutons`…) qui ont la couleur de leur parent par des `tk.Frame` (0,17 ms au lieu de 2,5 ms), avec une petite classe qui suit le thème.
  - (b) Calculer l'état des documents en différé (`after_idle`), après l'affichage de la fiche : la fiche apparaît d'abord, l'état des documents suit.
- **Effets de bord** : rendu visuel identique, car seuls les cadres invisibles changent.
- **Mesure** : sélection 301 ms → estimé 150–180 ms ; patient avec documents 634 ms → estimé < 300 ms.

**E3 ✅ — Démarrage : toutes les vues sont construites d'avance**
- **Où** : `App.__init__` (création, nouvelle consultation, Comptabilité, Paramètres).
- **Correction** : construction **à la première utilisation** de l'écran de création, de l'écran « Nouvelle consultation » et des onglets Comptabilité et Paramètres. Ces écrans sont ensuite **préconstruits pendant les temps morts** (`after_idle`, par morceaux), une fois la fenêtre affichée et la sauvegarde terminée.
- **Effets de bord** : des attributs existent plus tard. Il faut vérifier tous les accès (`self.panneau_compta`, `self.saisies_creation`, `_raccourci_enregistrer`, `_formulaire_actif`…) ; ces attributs sont déjà testés à `None` à plusieurs endroits.
- **Mesure** : constructeur 1 441 ms → estimé 450–600 ms.

### MOYEN

**M1 ✅ / 🔎 — Redimensionnement et défilement : trop de widgets CTk affichés**
- **Où** : `ChampUI` type `tableau` (`ui/components.py`), détail d'une consultation (`ouvrir_details_consultation`).
- **Pourquoi** : chaque widget CTk se redessine (Canvas, coins arrondis) quand sa largeur change. Le profil d'une étape de redimensionnement le confirme : 189 redessins, dont 75 CTkEntry et 64 CTkFrame. 🔎 Sous Windows, chaque widget Tk est une fenêtre native : déplacer ou redessiner des centaines de HWND rend aussi le défilement saccadé.
- **Correction (changement visuel, ton accord est nécessaire)** : remplacer les **cellules des tableaux biomécaniques** (54 champs + 37 libellés) par des `tk.Entry` / `tk.Label` légers, aux couleurs du thème clair/sombre (bordure fine, coins carrés au lieu d'arrondis). Le reste du formulaire garde son apparence. Même idée pour les cellules en lecture du détail d'une consultation.
- **Mesure** : redimensionnement par étape en biomécanique (93–115 ms) et temps d'ouverture du détail (413 ms). Gain **à estimer** après prototype.

**M2 ✅ — Accumulation de gestionnaires globaux de molette**
- **Où** : `ouvrir_details_consultation` crée un `CTkScrollableFrame`, dont le constructeur fait `bind_all("<MouseWheel>", …, add=True)` et `bind_all` sur les touches Maj, **jamais retirés** à la fermeture.
- **Mesure** : 4 gestionnaires au démarrage, **24 après 20 ouvertures**. Chaque cran de molette hors zone à défilement centralisé les exécute tous, et chacun garde une référence à une fenêtre détruite. Le surcoût est faible mais croît sans limite pendant une journée de travail.
- **Correction** : mémoriser les scripts `bind all` avant de créer la zone, puis les rétablir à la destruction du dialogue (aide locale dans `app.py`).

**M3 ✅ — Copie des pièces jointes sur le fil de l'interface**
- **Où** : `ui/fichiers.py`, `ajouter_fichiers()` et `importer_dossier()`.
- **Pourquoi** : `shutil.copy2` d'un ou plusieurs fichiers, potentiellement lourds (vidéos), interface gelée pendant la copie.
- **Correction** : même mécanisme de thread que C2, panneau désactivé pendant la copie, résultat via la file d'attente.

**M4 ✅ — Recherche patients sans temporisation**
- **Où** : `saisie_recherche.bind("<KeyRelease>")` (et la recherche des consultations).
- **Pourquoi** : une requête et un rechargement de la liste à chaque relâchement de touche, y compris pour les flèches, Maj ou Ctrl.
- **Correction** : temporisation de 200 ms (`after` / `after_cancel`) et aucune action si le texte n'a pas changé. Combiné à C1, une saisie rapide de « Dupont » ne coûte qu'un seul rafraîchissement.

**M5 ✅ — L'écran « Nouvelle consultation » recharge les 800 patients dans la liste déroulante à chaque ouverture**
- **Pourquoi** : `configure(values=…)` recrée 800 entrées de menu. 🔎 Un menu de 800 lignes est lent à ouvrir sous Windows.
- **Correction** : ne recharger que si la liste des patients a changé (compteur de version incrémenté à chaque création, modification ou suppression).

### FAIBLE

- **F1 ✅ — Imports lourds au démarrage** : openpyxl (82 ms), importé par `database` via `compta`, et python-docx (51 ms), importé par `ui.app` via `word_generator.ouvrir_dossier`. Import différé dans les fonctions qui les utilisent : −130 ms estimés au démarrage depuis les sources (moins une fois compilé avec Nuitka).
- **F2 ✅ — Onglet Comptabilité** : `lister_consultations_sans_paiement` puis `compter_sans_paiement_par_mois` parcourent deux fois toutes les consultations (15 + 14 ms). On peut fusionner en une seule passe.
- **F3 ✅ — `compta_auto.generer_mois_ecoules` réécrit `reglages.json` à chaque démarrage**, même sans changement. N'écrire qu'en cas de modification.
- **F4 ✅ — SQLite** : aucune action nécessaire. Les plans utilisent les index (`idx_consultations_patient`, `ux_paiements_consultation`…). Le seul `SCAN` utile concerne `historique.patient_id`, pendant la purge (1,6 ms). Je **ne recommande pas** le passage en WAL : gain faible ici, et il ajoute des fichiers `-wal`/`-shm` qui compliquent les sauvegardes et la restauration.
- **F5 ✅ — `_installer_defilement_centralise`** reparcourt récursivement tout l'arbre à chaque reconstruction. Le coût est faible ; il diminuera de lui-même avec E1 et E2.

### Hypothèses à confirmer sous Windows

- **H1 🔎 — Défilement saccadé** : `CTkScrollbar._draw()` (dans la bibliothèque) appelle `update_idletasks()` à chaque mise à jour de la barre. À chaque cran de molette, Tk exécute donc tout le travail d'affichage en attente de manière synchrone, ce qui empêche le regroupement des crans successifs. Sous X11, je n'ai mesuré aucun effet (le banc force déjà l'affichage) ; ce n'est donc **pas confirmé**. Je propose un essai A/B **sur ton PC** : regrouper les mises à jour de la barre de défilement des zones de l'application (`after_idle`), sans modifier la bibliothèque.
  - **Phase 7 (26/11/2026, Windows)** : essai fait. Le banc ne montre **aucun gain** au défilement (±1 %, dans le bruit) ; la bascule du thème sombre semble ~10 % plus lente avec H1 (3 passes sur 3, mais le bruit du banc est du même ordre). Le banc force l'affichage après chaque cran : il ne peut pas voir le regroupement des crans. **Verdict par le test à la main** (`dev\lancer_test.bat` contre `dev\lancer_test_sans_h1.bat`). **Verdict (test à la main) : défilement meilleur avec H1 → conservé.**
- **H2 🔎 — Coût natif Windows** (HWND, antivirus, OneDrive) des opérations ci-dessus. À vérifier avec le même banc lancé sous Windows.

## 5. Plan proposé (petites phases, tests après chacune)

| Phase | Contenu | Fichiers | Risque | Changement visible |
|---|---|---|---|---|
| 1 | C1 (reconstructions multiples) + M4 (temporisation) + M2 (molette) | `ui/app.py` | faible | aucun, sauf la réactivité |
| 2 | C2 (sauvegarde, export, restauration en arrière-plan) + M3 (copie des PJ) | `ui/app.py`, `ui/fichiers.py`, nouveau `ui/taches.py` (thread + file d'attente) | moyen | barre de progression animée |
| 3 | E1 (formulaires de consultation persistants) + M5 | `ui/app.py` | moyen | aucun |
| 4 | E2 (fiche plus légère, état des documents en différé) | `ui/app.py`, `ui/components.py` | faible | aucun |
| 5 | E3 (démarrage paresseux + préconstruction) + F1, F2, F3 | `ui/app.py`, `compta.py`, `word_generator.py`, `compta_auto.py`, `database.py` | moyen | aucun |
| 6 | M1 (cellules de tableau légères) — **fait (25/11/2026)** : redimensionnement −45 %, détail −26 % (`dev/perf/resultats/archive/apres_phase6_*`, synthèse : `dev/perf/resultats/SYNTHESE.md`) | `ui/components.py`, `ui/app.py` | moyen | coins carrés dans les tableaux |
| 7 | H1 et validation sous Windows — **code fait (26/11/2026)** : barre regroupée (`regrouper_maj_barre`), interrupteur A/B ; banc Windows : aucun gain mesurable au défilement, à confirmer à la main (`dev/perf/resultats/archive/avant_phase7_*`, `apres_phase7_*`, `ab_sans_h1_*`) | `ui/components.py`, `ui/app.py`, `ui/parametres.py`, `dev/perf/` | faible | aucun |

**Validation après chaque phase** : `python main.py --autotest --console`, de nouvelles étapes `etape(...)` dans `autotest.py`, puis le banc de mesure complet (avant/après sur la même base) :
- nombre de reconstructions de la fiche ;
- aucune opération Tk dans le thread de travail (vérification par `threading.current_thread()` dans le rappel) ;
- création, modification et suppression de patients ;
- consultations, paiements, documents, sauvegarde et restauration ;
- thème clair et sombre.

Une procédure de test manuelle sera fournie pour ce qui ne s'automatise pas : glisser-redimensionner, molette, maximiser.

Nouvelles dépendances : **aucune**.
