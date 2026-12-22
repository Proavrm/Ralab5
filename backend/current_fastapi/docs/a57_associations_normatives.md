# A57 — Associations normes, procédures et méthodologies

Contrat API commun, préfixe `/api/qualite`. Le module `qualite` reste exigé par `api_main`.
Les écritures d'administration exigent l'action `validate` du module `qualite`.
Les identifiants sont ceux de la base interrogée. Aucun identifiant local n'est codé.

Les tables `qualite_norme_applications` et `qualite_essai_applications` restent en place.
Les nouvelles tables sont additives : `qualite_methodologie_normes`, `qualite_methodologie_procedures`,
`qualite_essai_references_sujets`, `qualite_essai_references_normatives`,
`qualite_essai_references_procedures`, `qualite_essai_references_historique`.

## Consultation de la configuration

`GET /normes/methodologies`

Réponse : liste des méthodologies du catalogue d'essais. Chaque élément contient
`essai_code`, `essai_label`, `principal`, `complementaires`, `procedures`,
`missing_principal`, `missing_label`.

`GET /normes/methodologies/{essai_code}`

Même objet pour une méthodologie. `404` si le code est inconnu.

`GET /normes/{uid}/associations`

Réponse : `norme_id`, `methodologies` (`essai_code`, `essai_label`, `role`), `procedures`.

## Administration

`PUT /normes/methodologies/{essai_code}`

Corps :

- `principal_norme_id` : identifiant de la norme principale, ou `null`
- `complementary_norme_ids` : liste d'identifiants
- `procedure_ids` : liste d'identifiants
- `justification` : texte obligatoire

Autorisation : identité authentifiée et `qualite.validate`.
`400` si la justification manque, si une norme ou une procédure est introuvable,
ou si la norme principale est aussi déclarée complémentaire.
`403` si l'utilisateur n'est pas habilité.

Cette écriture ne modifie pas les références déjà figées sur les essais.

## Références figées

À la création d'une feuille ou d'un essai, y compris les imports SC, DE et l'import laboratoire historique,
le serveur résout les associations de la méthodologie et enregistre :

- la norme principale et les normes complémentaires, avec l'édition de référence entreprise alors applicable ;
- les versions des procédures associées.

Une feuille en brouillon est déjà commencée. Une modification ultérieure du référentiel ne réécrit pas ces lignes.
Les feuilles et essais créés avant cette structure restent sans gel. Ils ne sont pas recalculés.

`GET /references/{subject_kind}/{subject_id}`

`subject_kind` vaut `feuille` ou `essai`.
Réponse : références figées, procédures figées, historique, et `missing_label`
égal à `Référence normative à configurer` lorsque la norme principale manque.
La disponibilité des PDF est relue à chaque consultation, uniquement pour un dépôt
dont l'édition correspond. Le chemin de consultation est
`/api/qualite/normes/{norme_id}/documents/{document_id}/fichier`.
Aucun chemin Windows historique n'est renvoyé.

`GET /references/{subject_kind}/{subject_id}/validation`

Réponse : `allowed`, `historical`, `reason`, `missing_label`.
Un sujet historique sans gel reste autorisé.
Un sujet gelé est refusé tant que la norme principale et son édition ne sont pas régularisées.
L'absence de procédure n'interdit pas la validation.

La validation technique commune (`validate_subject`) applique ce contrôle.
Les feuilles PMT et les modèles de rapports ne sont pas modifiés dans ce chantier.

## Régularisation et modification exceptionnelle

`POST /references/{subject_kind}/{subject_id}/regularisation`

Corps : `norme_id`, `edition_id`, `justification`.
L'édition doit appartenir à la norme. L'édition n'est pas choisie automatiquement.
Autorisation : `qualite.validate`. L'historique conserve l'auteur, la justification et les identifiants.

`POST /references/{subject_kind}/{subject_id}/modification`

Corps : `principal_norme_id`, `principal_edition_id`, `complementary`, `procedures`, `justification`.
Même autorisation et même traçabilité.

## Erreurs communes

- `400` : données invalides ou justification absente
- `401` : identité absente
- `403` : responsable non habilité
- `404` : méthodologie ou norme introuvable
- `409` : validation technique refusée pour référence normative incomplète

## A118

`POST /normes/{uid}/verifications` enregistre une vérification.
Le formulaire demande l'édition, le statut constaté, la source, le lien éventuel et les observations.
La date vient du serveur. Le responsable vient de l'identité authentifiée.
Un `follow_up` `en_cours` est refusé. Les événements historiques `en_cours` restent lisibles.
La vérification ne modifie pas `reference_edition_id`.
