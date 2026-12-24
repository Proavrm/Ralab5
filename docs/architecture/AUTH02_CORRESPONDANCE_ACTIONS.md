# AUTH02 — Correspondance des actions d’autorisation

La matrice existante est étendue. Il n’y a pas de second catalogue.

Les six actions historiques restent. Les actions détaillées s’y ajoutent.
Une action historique n’ouvre une action détaillée que si cette action
était déjà portée par l’historique. La validation n’ouvre aucune création.

| Action historique | Actions détaillées reprises |
|---|---|
| `view` | `view` |
| `create` | `create`, `campaign_create`, `intervention_create`, `prelevement_create`, `echantillon_create`, `sheet_create` |
| `update` | `update`, `submit`, `correction` |
| `validate` | `validate`, `correction_request`, `revision_create`, `submit`, `issue` |
| `sign` | `sign`, `issue`, `reissue` |
| `close` | `close`, `delete` |

Les 31 exceptions individuelles déjà enregistrées restent en base.
À la résolution, une exception historique est reportée sur les actions
détaillées correspondantes, sauf si une exception détaillée existe déjà
pour la même case.

Les postes `responsable_agence_etudes` et `responsable_grand_travaux`
entrent dans la matrice sans droit automatique.
