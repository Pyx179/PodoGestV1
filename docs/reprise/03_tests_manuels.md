# Test manuel : tri des colonnes, 4e passage (To Do, étape 3 — 30/11/2026) — RÉUSSI

Lancer l'exe avec `dev\lancer_test.bat` (base `D:\PodoGest_donnees\test\`), **jamais** sur de vraies données.

Les trois premiers passages sont réussis. Ce 4e passage vérifie la désélection simplifiée (demande du développeur) :
seuls le patient sélectionné et la bande du titre « Patients » désélectionnent.

| ☐ | # | Action | Résultat attendu |
|---|---|---|---|
| ☐ | 1 | Onglet **Patients**, fiche en lecture : recliquer sur le patient sélectionné. | Plus aucun patient sélectionné, la fiche affiche « Sélectionnez un patient dans la liste ». |
| ☐ | 2 | Resélectionner un patient, puis cliquer sur le titre « Patients » ou dans le vide à côté (au-dessus de la recherche). | Même chose : désélection. |
| ☐ | 3 | Patient sélectionné : cliquer dans la zone vide sous les noms (si la liste est courte), dans les marges autour de la liste, autour du bouton « Supprimer le patient ». | **Pas** de désélection. |
| ☐ | 4 | Patient sélectionné : cliquer dans la recherche, sur le filtre, sur la barre de défilement, sur un en-tête, dans la fiche à droite. | Pas de désélection ; chaque élément garde son rôle. |
| ☐ | 5 | « Modifier la fiche », changer un champ, cliquer sur le titre « Patients » → « Oui ». | Retour à **sa fiche en lecture**, le patient reste sélectionné. |

## Si un test échoue

- Noter le numéro de l'étape et ce qui s'est passé (une capture d'écran aide).
- Joindre le journal : `D:\PodoGest_donnees\test\local\PodoGest\logs\`.
