# Test manuel de l'étape 2 (paiements par consultation, attestations en lecture seule)

Lancer l'exe avec `dev\lancer_test.bat` (base `D:\PodoGest_donnees\test\`), **jamais** sur de vraies données.
L'exe est maintenant construit en Python 3.12 : ce test sert aussi de première vérification à la main de ce build.

Les 10 étapes précédentes (plusieurs paiements, « Ajouter un paiement », dernière consultation par date) sont
validées par le développeur. Ce test couvre la dernière modification : **une attestation ne crée et ne
modifie plus jamais de paiement**.

| ☐ | # | Action | Résultat attendu |
|---|---|---|---|
| ☐ | 1 | Créer un patient « Biomécanique » avec une consultation payée « analyse de marche » (Bancontact). Ouvrir ses détails. | 1 paiement listé, bouton « ＋ Ajouter un paiement ». |
| ☐ | 2 | Dans les détails, cliquer « Attestation semelles ». | Message « Paiement non enregistré » : pas de paiement « semelles », ajoutez-le d'abord via « ＋ Ajouter un paiement ». Aucune fenêtre d'attestation, aucun paiement créé. |
| ☐ | 3 | « ＋ Ajouter un paiement » → semelles, Virement, enregistrer. | Détails : 2 paiements. Liste Consultations : « 2 paiements ». |
| ☐ | 4 | « Attestation semelles ». | Date, prix, TVA et moyen de paiement repris du paiement semelles, **grisés** (non modifiables). Note : « Pour corriger ce paiement : onglet Comptabilité ». |
| ☐ | 5 | Générer. | Document généré avec ces valeurs. Les détails ne changent pas (toujours les 2 mêmes paiements). |
| ☐ | 6 | Comptabilité : modifier le prix du paiement semelles (ex. 175). Revenir aux détails, puis rouvrir « Attestation semelles ». | Détails : 175,00 €. L'attestation affiche 175. |
| ☐ | 7 | Consultation **Soins** sans paiement → « Attestation soins » (depuis les détails, puis depuis le bouton « Documents » de la fiche). | Refusée les deux fois avec le même message. La consultation reste « ● Manquant ». |

## Si un test échoue

- Noter le numéro de l'étape et ce qui s'est passé (une capture d'écran aide).
- Joindre le journal : `D:\PodoGest_donnees\test\local\PodoGest\logs\`.
