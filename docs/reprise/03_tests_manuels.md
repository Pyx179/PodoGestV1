# Test manuel : bouton « Documents » de la fiche (29/11/2026)

Lancer l'exe avec `dev\lancer_test.bat` (base `D:\PodoGest_donnees\test\`), **jamais** sur de vraies données.

Le test précédent (attestations en lecture seule) est réussi pour les étapes 1 à 6. L'étape 7 échouait :
depuis la fiche, le bouton « Documents » ne proposait que les fiches patient. Ce test vérifie la correction.

| ☐ | # | Action | Résultat attendu |
|---|---|---|---|
| ☐ | 1 | Patient avec une consultation **Soins** sans paiement et une consultation **Biomécanique** payée « analyse de marche ». Fiche → « 📄 Documents ▾ ». | Menu en 3 groupes : **Fiches patient** (Soins, Biomécanique), **Attestations** (soins, analyse de marche, semelles), **Rapports** (compte rendu clinique). Chaque attestation et rapport indique « consultation du JJ/MM/AAAA » (la plus récente du type). |
| ☐ | 2 | Lire les attestations du menu. | Soins et semelles : « (paiement non enregistré) ». Analyse de marche : sans cette mention. |
| ☐ | 3 | Cliquer « Attestation … Soins de pédicurie ». | Message « Paiement non enregistré », le même que dans les détails. Aucune fenêtre. La consultation reste « ● Manquant ». |
| ☐ | 4 | Cliquer « Attestation … Analyse de marche ». | Fenêtre d'attestation, valeurs du paiement grisées. Générer : document créé, paiements inchangés. |
| ☐ | 5 | Cliquer « Rapport — Compte rendu clinique ». | Fenêtre du rapport (destinataire), génération OK. |
| ☐ | 6 | Cliquer « Fiche patient — Soins ». | Fiche générée comme avant. |
| ☐ | 7 | Patient sans consultation. | Bouton « Documents » grisé. |
| ☐ | 8 | Patient **Soins** uniquement. | Menu : fiches (Biomécanique grisée), « Attestation soins » seulement, pas de groupe « Rapports ». |

## Si un test échoue

- Noter le numéro de l'étape et ce qui s'est passé (une capture d'écran aide).
- Joindre le journal : `D:\PodoGest_donnees\test\local\PodoGest\logs\`.
