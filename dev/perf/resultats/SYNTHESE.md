# Banc de performance — synthèse des résultats

Généré automatiquement depuis les fichiers `.json` de `archive/` (aucune valeur saisie à la main).
Chaque case = **médiane des passes** (normalement 3) ; « — » = indicateur absent de la série.
Base synthétique : 800 patients, ~7 300 consultations, 150 Mo de pièces jointes (voir `dev/perf/README.md`).
Temps en millisecondes. Comparer Windows avec Windows uniquement.

## Séries

| Colonne | Série | Fichiers | Passes | Python |
|---|---|---|---:|---|
| Avant | avant toute optimisation | `avant_N.json` | 3 | 3.14 (Windows) |
| P1 | après phase 1 | `apres_phase1_N.json` | 3 | 3.14 (Windows) |
| av. P3 | avant phase 3 (= après phase 2, non mesurée seule) | `avant_phase3_N.json` | 3 | 3.14 (Windows) |
| P3 | après phase 3 | `apres_phase3_N.json` | 3 | 3.14 (Windows) |
| P4 | après phase 4 | `apres_phase4_N.json` | 3 | 3.14 (Windows) |
| av. P5 | avant phase 5 | `avant_phase5_N.json` | 3 | 3.14 (Windows) |
| P5 | après phase 5 | `apres_phase5_N.json` | 3 | 3.14 (Windows) |
| av. P6 | avant phase 6 | `avant_phase6_N.json` | 3 | 3.14 (Windows) |
| P6 | après phase 6 | `apres_phase6_N.json` | 3 | 3.14 (Windows) |
| av. P7 | avant phase 7 | `avant_phase7_N.json` | 3 | 3.14 (Windows) |
| P7 | après phase 7 (H1 actif) | `apres_phase7_N.json` | 3 | 3.14 (Windows) |
| A/B sans H1 | même code que P7, H1 désactivé | `ab_sans_h1_N.json` | 3 | 3.14 (Windows) |
| Réf. Linux | audit initial, Linux/X11 — **non comparable à Windows** | `reference_linux_avant.json` (à côté de ce fichier) | 1 (médiane déjà calculée) | 3.12 (d'après l'audit) |

## Indicateurs principaux

| Indicateur | Avant | P1 | av. P3 | P3 | P4 | av. P5 | P5 | av. P6 | P6 | av. P7 | P7 | A/B sans H1 | Réf. Linux |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `startup_total_ms` | 4 371.9 | 4 258.8 | 4 525.2 | 4 388.4 | 4 418.6 | 4 486.9 | 1 399.5 | 1 470.9 | 1 459.9 | 1 643.4 | 1 433.3 | 1 316.0 | 1 632.4 |
| `widgets_apres_demarrage` | 1 336 | 1 336 | 1 336 | 1 336 | 1 336 | 1 336 | 175 | 175 | 175 | 175 | 175 | 175 | 1 333 |
| `selection_patient_ms` | 976.4 | 996.9 | 1 004.2 | 993.3 | 993.3 | 897.2 | 843.9 | 871.1 | 853.6 | 874.5 | 1 008.3 | 951.8 | 301.1 |
| `selection_patient1_docs_generes_ms` | 1 647 | 1 610.9 | 1 655.6 | 1 607.5 | 1 669.6 | 857 | 821.7 | 848.6 | 828.8 | 832.4 | 921.1 | 873.5 | 634 |
| `accueil_vers_patients_avec_patient_ms` | 1 892.5 | 1 032.5 | 1 040.9 | 1 018 | 1 106.3 | 928.4 | 865.3 | 873.2 | 868.9 | 886.2 | 946.9 | 918.7 | 895.8 |
| `frappe_recherche_patients_ms` | 2 096.8 | 1 024.3 | 1 025.3 | 1 017 | 1 037.1 | 922.1 | 873.7 | 877.8 | 885.1 | 931.2 | 943.1 | 960.7 | 866.8 |
| `enregistrer_fiche_ms` | 1 912.1 | 1 019.3 | 1 023.1 | 1 024.8 | 951.8 | 932.1 | 901 | 908.4 | 902 | 900.8 | 916 | 931.5 | 861.3 |
| `formulaire_consultation_biomeca_ms` | 2 665 | 2 306.6 | 2 442.6 | 239 | 270.7 | 239.9 | 218.7 | 224.8 | 174.3 | 179.1 | 187.5 | 192.2 | 873.4 |
| `changer_type_consultation_ms` | 2 223.3 | 2 123 | 2 168.8 | 90.6 | 103 | 92.8 | 93.1 | 93.2 | 48.5 | 51.8 | 56.8 | 60.1 | 798 |
| `ouvrir_nouvelle_consultation_ms` | 815.3 | 774.9 | 788.7 | 165.6 | 191.4 | 169.1 | 166.4 | 168.1 | 166.3 | 175.5 | 189.1 | 181.4 | 222.6 |
| `details_consultation_biomeca_ms` | 890.3 | 896.7 | 902.3 | 885.7 | 931.7 | 907.7 | 910.7 | 918.6 | 681.2 | 689 | 747.2 | 704.8 | 412.6 |
| `resize_formulaire_consultation_ms_par_etape` | 1 189.5 | 1 165.5 | 1 154.1 | 1 144.9 | 1 396.3 | 1 301.2 | 1 179.5 | 1 214.9 | 663 | 675.6 | 690.9 | 690.8 | 92.7 |
| `resize_fiche_ms_par_etape` | 616.5 | 607 | 598.7 | 608.2 | 596.1 | 590.8 | 535.3 | 557.3 | 537.7 | 542.4 | 551.2 | 572.7 | 55.5 |
| `scroll_formulaire_consultation_ms_par_cran` | 17.9 | 17.3 | 17.2 | 16.6 | 18.4 | 17.7 | 15.3 | 15.7 | 9.3 | 9.4 | 9.6 | 9.7 | 2.1 |
| `bascule_theme_sombre_ms` | 1 155.3 | 1 208.5 | 1 187.5 | 1 869.4 | 1 769.4 | 1 790.8 | 1 764 | 1 792.9 | 1 305.4 | 1 197.6 | 1 328.5 | 1 208.9 | 201.6 |
| `gel_sauvegarde_demarrage_ms` | 7 762 | 7 583 | 36 | 45 | 39 | 53 | 39 | 41 | 37 | 55 | 32 | 49 | 2 513 |

## Phase 5 : première ouverture des écrans et préconstruction

Mesures d'un script dédié (`mesures_premiere_ouverture.py`), indicateurs différents du banc principal.

| Indicateur | av. P5 (1re ouverture) | P5 (1re ouverture) | P5 + préconstruction |
|---|---:|---:|---:|
| `startup_ms` | 3 787.8 | 964.1 | 976.5 |
| `widgets_apres_demarrage` | 1 336 | 175 | 175 |
| `ouvrir_creation_premiere_ms` | 625.7 | 2 294.3 | 653.2 |
| `ouvrir_creation_suivantes_ms` | 227.2 | 222.2 | 228.5 |
| `ouvrir_nouvelle_consultation_premiere_ms` | 1 239.8 | 1 408.5 | 784.3 |
| `ouvrir_nouvelle_consultation_suivantes_ms` | 168 | 163 | 171.8 |
| `onglet_comptabilite_premiere_ms` | 127.4 | 194.7 | 115.3 |
| `onglet_parametres_premiere_ms` | 115.7 | 765.3 | 105.4 |
| `preconstruction_ms_max` | — | — | 1 719 |
| `preconstruction_ms_total` | — | — | 3 482.1 |
| `widgets_apres_preconstruction` | — | — | 1 807 |

Passes : av. P5 (1re ouverture) = 3, P5 (1re ouverture) = 3, P5 + préconstruction = 3 ; Python : av. P5 (1re ouverture) = non déterminé, P5 (1re ouverture) = non déterminé, P5 + préconstruction = non déterminé.

## Ajouter une série

Écrire les nouvelles mesures dans `dev/perf/resultats/archive/` (voir `dev/perf/README.md`), puis
ajouter la série à `SERIES` dans `dev/perf/synthese.py` et relancer `python dev\perf\synthese.py`.
