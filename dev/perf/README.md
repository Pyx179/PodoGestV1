# Banc de mesure de performance — PodoGest

Scripts de mesure utilisés pour l'audit (`docs\AUDIT_PERFORMANCE.md`). Ils travaillent **uniquement sur une base
synthétique**, rangée hors du projet dans `D:\PodoGest_donnees\bench` (le « modèle »). Chaque mesure travaille sur
une **copie** de ce modèle dans un dossier temporaire : le modèle n'est jamais modifié, et vos vraies données ne
sont jamais touchées.

Ces scripts ne font pas partie de l'application (non inclus dans l'exe).

## Prérequis

Depuis la racine du projet, venv activé :

```powershell
.\.venv\Scripts\Activate.ps1
```

## 1. Générer la base de test (une seule fois)

800 patients, ~7 300 consultations, 150 Mo de pièces jointes, dans `D:\PodoGest_donnees\bench` :

```powershell
python dev\perf\generer_donnees.py . "D:\PodoGest_donnees\bench" 800 150
```

Pour ouvrir cette base à la main dans l'application (sur une copie neuve, effacée à chaque lancement) :
`.\dev\lancer_sources.ps1 -Profil bench`.

## 2. Mesurer

Interface complète (≈ 2 min, la fenêtre s'ouvre et se pilote seule : ne pas y toucher) :

```powershell
python dev\perf\mesures.py . "D:\PodoGest_donnees\bench" dev\perf\resultats\archive\avant_1.json
```

Lancer **3 fois** (`avant_1`, `avant_2`, `avant_3`) et comparer les médianes. Un profil cProfile est écrit à côté
(`avant_1_profil.txt`).

Accès aux données (SQL) :

```powershell
python dev\perf\mesures_sql.py . "D:\PodoGest_donnees\bench"
```

Coût unitaire des widgets CTk / Tk :

```powershell
python dev\perf\micro.py
```

Accumulation des gestionnaires de molette :

```powershell
python dev\perf\bind_all.py . "D:\PodoGest_donnees\bench"
```

## 3. Hypothèse H1 (défilement saccadé sous Windows)

Même mesure avec la barre de défilement CTk sans `update_idletasks()` forcé :

```powershell
$env:PG_EXP_SCROLLBAR = "1"; python dev\perf\mesures.py . "D:\PodoGest_donnees\bench" dev\perf\resultats\archive\exp_scrollbar.json; Remove-Item Env:PG_EXP_SCROLLBAR
```

Le banc force l'affichage après chaque cran : l'effet ressenti à la souris se vérifie aussi **à la main**
(molette rapide dans le formulaire biomécanique).

Depuis la phase 7, H1 est dans le code (`ui/components.regrouper_maj_barre`, actif par défaut). Essai A/B sur le
même code, H1 désactivé :

```powershell
$env:PG_SANS_H1 = "1"; python dev\perf\mesures.py . "D:\PodoGest_donnees\bench" dev\perf\resultats\archive\ab_sans_h1_1.json; Remove-Item Env:PG_SANS_H1
```

À la main, avec l'exe : `dev\lancer_test.bat` (H1 actif) contre `dev\lancer_test_sans_h1.bat` (barres d'origine).

## Après chaque phase d'optimisation

Relancer `mesures.py` vers `dev\perf\resultats\archive\apres_phaseN_1.json` (3 fois) et comparer aux fichiers `avant_*`.

Les fichiers bruts (`.json`, `.log`, `_profil.txt`) vont dans `resultats\archive\`, ignoré par Git. Le tableau des
médianes de toutes les séries est dans **`resultats\SYNTHESE.md`**, généré par `python dev\perf\synthese.py`
(ajouter la nouvelle série à `SERIES` dans ce script, puis relancer).
Les valeurs de référence mesurées sous Linux pendant l'audit sont dans `resultats\reference_linux_avant.json`
(ne les compare pas directement à des mesures Windows : compare Windows avec Windows).
