# PodoGest — projet prêt pour Nuitka

1. Copier ici le dossier `modeles_defaut\` (les 6 modèles Word .docx) — non fourni dans ce zip.
2. `py -3.12 -m venv .venv ; .\.venv\Scripts\Activate.ps1`
3. `.\construire_nuitka.ps1`  (options : `-UnSeulFichier`, `-Console`)
   Si PowerShell refuse : `powershell -ExecutionPolicy Bypass -File .\construire_nuitka.ps1`
4. Résultat : `dist\PodoGest\PodoGest.exe`. Bac à sable sans toucher aux vraies données : `dev\lancer_test.bat`
   (données dans `D:\PodoGest_donnees\test`). Ne pas lancer `dist\PodoGest\PodoGest.exe` directement : il créerait
   ses données dans `dist\`, effacé à chaque build.
5. Vérification d'une installation : `PodoGest.exe --autotest`.

Lancer depuis les sources : `.\dev\lancer_sources.ps1 -Profil test` (ou `vierge`, `bench`, `sources`). Toutes les
données de développement sont hors du projet, dans `D:\PodoGest_donnees\`. `python main.py` seul refuse de
démarrer (garde-fou) ; `python main.py --autotest --console` fonctionne toujours (dossier temporaire).

Organisation des dossiers et documentation : voir `CLAUDE.md` et `docs\`.

## Emplacement des données (exécutable installé chez le client)
Tout est stocké à côté de `PodoGest.exe` : `donnees\` (base, pièces jointes, modèles, sauvegardes, journal, réglages) et `documents\` (documents générés, Compta).
Installer le dossier dans un endroit où l'on peut écrire (pas `C:\Program Files`), ex. `D:\PodoGest\`.
Mise à jour : remplacer les fichiers de l'application en GARDANT `donnees\` et `documents\`.
