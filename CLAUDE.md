# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

PodoGest is a Windows desktop app (Python 3.12, CustomTkinter) for a podiatry practice: patient records, consultations, Word document generation (attestations, reports), attached files, payments/monthly accounting (Excel), and automatic backups. It is distributed as a Nuitka-compiled `.exe`. Code, comments, identifiers, UI text and commit-facing docs are in **French**; keep that convention.

## Commands

```powershell
py -3.12 -m venv .venv ; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt                      # runtime: customtkinter, python-docx, openpyxl, pillow

.\dev\lancer_sources.ps1 -Profil test               # run from sources with data in D:\PodoGest_donnees\test (.venv python)
.\dev\lancer_sources.ps1 -Profil vierge              # first launch: wipes D:\PodoGest_donnees\vierge ONLY (asks; -Oui to skip)
.\dev\lancer_sources.ps1 -Profil bench               # fresh copy of the bench DB (bench_session\); the bench model is never modified
.\dev\lancer_sources.ps1 -Profil sources             # the former dev data (previously <project>\donnees + documents)
#   extra args go to main.py (e.g. --console); if blocked: powershell -ExecutionPolicy Bypass -File .\dev\lancer_sources.ps1 -Profil test
python main.py                                       # REFUSED from sources without a profile (guard, see Data location)
python main.py --autotest --console                  # self-check in a temp dir, prints report (exit 0 = OK); no profile needed

.\construire_nuitka.ps1                              # build dist\PodoGest\PodoGest.exe + dist\PodoGest_client.zip, then runs --autotest
.\construire_nuitka.ps1 -UnSeulFichier               # onefile build
.\construire_nuitka.ps1 -Console                     # keep a console window (diagnostics)
#   if blocked: powershell -ExecutionPolicy Bypass -File .\construire_nuitka.ps1

dev\lancer_test.bat     # run the built exe against persistent test data (D:\PodoGest_donnees\test)
dev\lancer_vierge.bat   # run the built exe as a first-time install (D:\PodoGest_donnees\vierge, wiped each time)
#   never launch dist\PodoGest\PodoGest.exe directly: it would create donnees\ in dist\, which every build deletes
dev\lancer_test_sans_h1.bat  # same as lancer_test, with the H1 scrollbar optimisation off (PODOGEST_SANS_H1=1)

python tools/relier_paiements.py "<donnees dir>" [--appliquer]   # one-off DB repair script (dry run without --appliquer)
```

Note: the local `.venv` runs Python 3.12.10 (target version). Bench results up to phase 7 were measured on 3.14: compare new measurements with 3.12 runs only.

The autotest deletes its temp folder (`%TEMP%\podogest_autotest_*`) when everything is OK, keeps it on failure for diagnosis, and purges leftovers older than 1 hour at the next run.

There is no pytest suite or linter config. The test harness is `autotest.py` (`--autotest`): it redirects all data paths to a temp dir, then exercises DB, Word templates, document generation, Excel accounting, backups, settings and opens the GUI. Add checks there as new `etape(...)` entries. A report is also written to `%TEMP%\PodoGest_autotest.txt`.

The build requires `ressources\logo.ico` and the 6 `.docx` templates in `modeles_defaut\`.

## Data location (important)

`config.py` decides where data lives, computed once at import:
- **From sources**, `main.py` refuses to start unless `PODOGEST_DOCUMENTS` is set (`config.controler_lancement_sources()`, called right after the `--autotest` dispatch; `config.DEPUIS_SOURCES` = neither Nuitka's `__compiled__` nor `sys.frozen`). Use `dev\lancer_sources.ps1`: nothing is ever created in the project folder. The compiled exe is not affected.
- Default (exe): next to the exe: `donnees\` (SQLite `podo_gest.db`, `patients\` attachments, `modeles\`, `logs\`, `sauvegardes\`, `reglages.json`) and `documents\` (generated docs, `Compta\`).
- Fallback to `%LOCALAPPDATA%\PodoGest` + `Documents\PodoGest_documents` if the app folder is not writable or is inside OneDrive (the SQLite DB must never be synced).
- If env var `PODOGEST_DOCUMENTS` is set (sandbox/tests), the fallback is forced and documents go there; the `dev\*.bat` scripts and `dev\lancer_sources.ps1` also override `LOCALAPPDATA`/`APPDATA` and clear the OneDrive vars, so the DB lives in `<profile>\local\PodoGest\`.

Modules (`database`, `stockage`, `sauvegarde`, `logs`, …) read paths like `config.DB_PATH` **at import time**, so `config.utiliser_dossier_donnees(dir)` must be called before importing them (see `autotest.lancer`).

## Architecture

Flat module layout: business modules at the root, GUI in `ui/`. Business modules do not depend on the UI.

- `main.py` — entry point: `--autotest` dispatch, then `init_db()`, history purge, default-template install, `ui.App().mainloop()`.
- `config.py` — paths, theme colors (tuples `(light, dark)`), and the **declarative form schema**: `SECTIONS` of `Champ` objects. A section's `portee` is `"patient"` (columns of the `patients` table) or `"consultation"` (stored in `consultations.donnees_json`); `categorie` restricts it to `"soins"` or `"biomeca"`. Also `DOCUMENTS` (template registry: file, origin fiche/consultation, category, prompted inputs), `CATALOGUE_DEFAUT` (initial price list), and `MODELES_ANCIENNES_VERSIONS` (SHA-256 of previously shipped templates, for safe updates).
- `database.py` — all SQLite access. Schema is created/migrated in `init_db*()` with `CREATE TABLE IF NOT EXISTS` + `ALTER TABLE ADD COLUMN` for missing columns (patient columns are derived from `SECTIONS`, so adding a patient `Champ` auto-migrates). Multi-row actions use the `transaction()` context manager (all or nothing), e.g. creating a patient + first consultation + payment + history. `historique` stores previous states for restore; deleted-patient history is purged after `JOURS_HISTORIQUE_PATIENT_SUPPRIME` days. After first creation, the `prestations` table is authoritative over `CATALOGUE_DEFAUT`.
  - **Payments** (`paiements`): a consultation may have SEVERAL payments but AT MOST ONE per `type_prestation` (no deposit/balance), enforced by the unique index `ux_paiements_consultation_prestation (consultation_id, type_prestation)` (migrated from the old one-payment-per-consultation index in `init_db_paiements`) and by `_inserer_paiement` / `modifier_paiement` (ValueError on a same-type duplicate). "Paiement manquant" = the consultation has NO payment. Readers: `lister_paiements_consultation`, `lire_paiement_consultation_prestation`; `lire_paiement_consultation` is kept for compatibility and returns the first one. Consultation lists carry `nb_paiements` and `a_paiement` (computed in the same query, no N+1). `enregistrer_paiement_consultation` is the single entry point for paying an existing consultation ("Ajouter un paiement" in the details window, regularisation in Comptabilité).
  - **Attestations never create or modify a payment** (developer's decision): an attestation proves a recorded payment. If its prestation (`PRESTATION_PAR_DOCUMENT`) is not paid for the consultation, generation is refused (`ui/dialogues.verifier_paiement_attestation`, checked in `App._dialogue_document`; `DialogueDocument` raises ValueError as a safeguard). Otherwise date, price, VAT and payment method are taken from that payment and shown read-only; corrections go through the Comptabilité tab.
  - **"Last consultation"** means the most recent by consultation DATE (`_cle_recente`: date, then id; unreadable dates last), not the last entered: `derniere_consultation` and the order of `lister_consultations_patient` (fiche card, fiche history, default type of a new consultation).
- `documents.py` — builds the flat `{normalized key: text}` dict injected into templates (case/accent-insensitive keys, `ALIAS` for legacy placeholder names, table fields flattened like `palpation_talon_g`). Word-independent.
- `word_generator.py` — fills `{{placeholder}}` in `.docx` templates (handles placeholders split across runs), checks the payment-method box, never overwrites templates or outputs; unknown placeholders are left empty and reported. Installs/updates default templates from `modeles_defaut\` only if the user hasn't modified them (hash check).
- `stockage.py` — attachments copied to `donnees\patients\<id>\`; folder tree tracked in DB; tracking of generated documents (unchanged / modified / annotated re-import).
- `compta.py` / `compta_auto.py` — monthly Excel accounting file (live formulas, mirrors the client's `PAYEMENT_PATIENT.xlsx`); auto-generation of past months at first launch of a month, never overwriting existing files, staleness tracked via payment fingerprints stored in settings.
- `sauvegarde.py` — zip backups (DB + attachments + templates), verified before rotating old ones; restore.
- `reglages.py` — user preferences in `reglages.json` (atomic write, only keys in `DEFAUTS` allowed, never patient data).
- `logs.py` — rotating log. **Never log patient data** (names, field contents, exception messages); only IDs, actions, exception type + traceback lines.
- `ui/app.py` — main `App(ctk.CTk)` window (home, patient creation, workspace tabs Patients/Comptabilité/Paramètres). **Any creation, modification or deletion of a payment must end with `App._paiements_modifies(patient_id, mois="AAAA-MM")`**: it re-reads from the DB everything showing a payment status (Consultations list, fiche if shown read-only — never a form being edited, Comptabilité tab, Historique, open "Détails de la consultation" windows tracked in `_details_ouverts`). The details window lists all payments of a consultation and has an « Ajouter un paiement » button (`_ajouter_paiement_consultation`, reusing `DialogueRegularisation` from `comptabilite.py` with `prestations_exclues` / `toutes_prestations`). Other `ui/` files are tabs or reusable pieces: `components.py` (`ChampUI` renders a `Champ`), `paiement.py` (payment block reused in every consultation-saving screen), `dialogues.py` (document generation dialog), `fichiers.py`, `comptabilite.py`, `parametres.py`, `taches.py` (long operations — backup, restore, attachment copy — run in one worker thread that never touches a widget; result returned via a queue polled with `after`; modal wait window; one operation at a time).

## Conventions

- Dates are stored/displayed as French strings `JJ/MM/AAAA` (and `JJ/MM/AAAA HH:MM`); months as `"AAAA-MM"`.
- Safety-first behavior is deliberate throughout: never overwrite user files/templates, never mix patients' data in a document, atomic writes, verify before deleting. Preserve these guarantees when changing code.
- New modules that must be in the exe may need `--include-*` flags in `construire_nuitka.ps1` (the `ui` package and `autotest` are included explicitly; `tools` is excluded).

- Audit de performance et plan par phases : docs/AUDIT_PERFORMANCE.md (bench: dev/perf/README.md, results summary: dev/perf/resultats/SYNTHESE.md)
- To Do plan (one step = one conversation, prompts to copy as is): docs/PLAN_TODO.md
- Handover notes between conversations: `docs\reprise\` (`01_derniers_changements.md` = read first, `02_prochaine_etape.md`, `03_tests_manuels.md`). After each step: autotest, build (`construire_nuitka.ps1`, click OK on the final autotest window), update `docs\reprise\`.
- Git: branch `main`, remote `origin` = https://github.com/Pyx179/PodoGestV1 (private). Commit and push only when the developer asks. `.gitignore` excludes data, `dist\`, `.venv\`, caches and raw bench results (`dev/perf/resultats/archive/`).

## Organisation des dossiers

```
<projet>\                 code (modules à la racine), autotest.py, main.py, CLAUDE.md, README.md,
                          LISEZMOI_CLIENT.txt (copié par le build depuis la racine), requirements*.txt, construire_nuitka.ps1
  ui\                     interface
  modeles_defaut\         6 modèles Word livrés      } embarqués dans l'exe (--include-data-dir)
  ressources\             logo.ico, logos clair/sombre }
  tools\                  scripts ponctuels (exclus de l'exe)
  dev\                    lancer_*.bat, lancer_sources.ps1 ; perf\ (banc, resultats\SYNTHESE.md) ; design\sources_logo\ (NON embarqué)
  docs\                   AUDIT_PERFORMANCE.md, PLAN_TODO.md, reprise\
  dist\                   sortie du build (ignoré, effacé à chaque build)

D:\PodoGest_donnees\      TOUTES les données, hors du projet (jamais dans Git)
  test\  vierge\          profils des lanceurs (local\PodoGest = base ; documents\)
  bench\                  modèle de la base synthétique du banc (jamais ouvert directement) ; bench_session\ = copie de travail
  sources\                anciennes données de développement (profil « sources »)
  anciens\                archives d'anciennes versions (ex-%LOCALAPPDATA% / %APPDATA%\PodoGest)
```
## Compactage (`/compact` et compactage automatique)

Le résumé de compactage doit permettre de reprendre le travail **sans rien redemander au développeur** et **sans refaire une erreur déjà corrigée**. Avant un `/compact` au milieu d'une étape, mets d'abord à jour `docs\reprise\02_prochaine_etape.md`.

**À garder absolument (précis et concis) :**
- **La tâche en cours** : étape de `docs/PLAN_TODO.md` (numéro + titre) ou demande hors plan, phase atteinte, ce qui est fait, ce qui reste à faire, et le **prochain geste** exact.
- **Les décisions du développeur** prises dans la conversation, au mot près, y compris les refus, les options choisies et les cas limites acceptés (ex. « attestations : ne créent jamais de paiement »). Ce sont elles qui priment sur le plan écrit.
- **Les consignes de travail en vigueur** : « ne commite pas », fichiers ou zones à ne pas toucher.
- **Les fichiers modifiés** : chemin + fonction(s) + raison en une ligne ; ce qui est commité ou non.
- **Les changements de structure** : migrations de schéma, nouvelles colonnes ou index, nouvelles fonctions et signatures, invariants ajoutés (ex. appel obligatoire à `App._paiements_modifies`).
- **L'état des vérifications** : autotest OK ou en échec (nom de l'`etape` en échec + message d'erreur exact, court) ; build Nuitka OK ou non ; tests manuels faits ou restants.
- **Les mesures** : valeurs médianes avant/après utiles, nom des fichiers `.json`, interpréteur Python utilisé (3.12 attendu).
- **Les problèmes ouverts** : bugs non résolus, causes confirmées vs **hypothèses non vérifiées** (le marquer), questions posées au développeur et encore sans réponse.
- **Les pistes écartées**, en une ligne chacune : « écarté : X, parce que Y », pour ne pas les retenter.

**À ne pas garder :**
- Les sorties complètes de commandes : autotest, build Nuitka, pip, git, banc de mesure, traces cProfile, journaux. Seulement le résultat (OK / échec + l'erreur utile).
- Le contenu intégral des fichiers lus et les diffs déjà appliqués : ils se relisent sur le disque.
- Le contenu de `CLAUDE.md`, `docs/PLAN_TODO.md`, `docs/AUDIT_PERFORMANCE.md` et `docs\reprise\` : ils sont relus au besoin.
- Les explorations sans conclusion (listes de `grep`, fichiers parcourus) et les tentatives abandonnées au-delà de la ligne « écarté ».
- Les échanges de politesse, reformulations et explications déjà acceptées.
- **Jamais, sous aucune forme** : des données patients (noms, contenus de champs, noms de documents ou de dossiers patients, extraits de base), des mots de passe ou leurs empreintes (section Développeur), le contenu de `reglages.json`.

**Après un compactage :** relis `docs\reprise\01_derniers_changements.md` et `02_prochaine_etape.md`, puis les fichiers concernés, avant de modifier quoi que ce soit.
