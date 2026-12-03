# Test manuel : outils développeur (To Do, étape 5 — 02/12/2026)

Lancer l'exe avec `dev\lancer_test.bat` (base `D:\PodoGest_donnees\test\`), **jamais** sur de vraies données.
Le mot de passe est déjà défini et l'exe actuel (build du 02/12/2026 23:10, = v1.0.0) le contient : commencer au
**point 2**. Le point 1 (hash vide) est **sauté** : il demanderait un build sans hash ; il est couvert par l'autotest.
Les étapes de test peuvent créer des fichiers (zip de diagnostic) : les supprimer après.

| ☐ | # | Action | Résultat attendu |
|---|---|---|---|
| — | 1 | (Sauté, couvert par l'autotest) (Hash vide) Paramètres → tout en bas à droite, « Outils développeur ». | Bouton discret (gris, sans fond). Message « Aucun mot de passe développeur n'est configuré » avec la marche à suivre ; rien ne s'ouvre. |
| ☐ | 2 | Paramètres → tout en bas à droite, « Outils développeur ». | Petite fenêtre « Mot de passe développeur » ; les caractères tapés s'affichent en « • ». Échap ou Annuler la ferme. |
| ☐ | 3 | Taper 3 fois un mauvais mot de passe (Entrée). | 1er et 2e : « Mot de passe incorrect » (essais restants). 3e : saisie et « Valider » grisés, compte à rebours de 30 s, puis de nouveau utilisables. Le bon mot de passe pendant l'attente : impossible à saisir. |
| ☐ | 4 | Bon mot de passe. | Fenêtre « Outils développeur » : Emplacements, Versions, Base de données, Journal, Dossier de diagnostic, Zone dangereuse (« Effacer la base… » grisé). |
| ☐ | 5 | Fermer la fenêtre, recliquer sur « Outils développeur ». | La fenêtre se rouvre SANS redemander le mot de passe. Après fermeture et relance de PodoGest : il est redemandé. |
| ☐ | 6 | Emplacements : « Ouvrir » sur un dossier (Données), sur un fichier (Base de données), et sur un emplacement absent s'il y en a un. | Dossier ouvert ; Explorateur avec le fichier sélectionné ; message « n'existe pas (encore) » (rien n'est créé). Le mode d'emplacement indique la redirection de test. |
| ☐ | 7 | Versions, Base de données, Journal. | Versions remplies (PodoGest 1.0.0, « exécutable compilé »). Tables avec leurs nombres de lignes et colonnes. « Vérifier l'intégrité » : fenêtre d'attente puis « Intégrité : ok » en vert. Journal : dernières lignes, non modifiable ; « Ouvrir le journal » l'ouvre dans l'Explorateur. |
| ☐ | 8 | « Créer un dossier de diagnostic… » (case NON cochée), enregistrer sur le Bureau. | Nom proposé `PodoGest_diagnostic_AAAA-MM-JJ_HH-MM-SS.zip`. Fenêtre d'attente, puis message « base non incluse ». Dans le zip : diagnostic.txt, liste_fichiers.txt, journal\, reglages.json, PAS de podo_gest.db. Ouvrir liste_fichiers.txt : documents générés et pièces jointes en `fichier_001.docx` … (aucun nom de patient). |
| ☐ | 9 | Cocher « Inclure la base de données… ». | Avertissement rouge sous la case. « Créer… » → confirmation explicite ; « Non » : rien n'est créé ; « Oui » : zip avec podo_gest.db. Supprimer ensuite ce zip. |
| ☐ | 10 | Mode sombre, puis rouvrir les outils. | Fenêtres lisibles dans les deux thèmes. |

## Si un test échoue

- Noter le numéro de l'étape et ce qui s'est passé (une capture d'écran aide).
- Joindre le journal : `D:\PodoGest_donnees\test\local\PodoGest\logs\`.
