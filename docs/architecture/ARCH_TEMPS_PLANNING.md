# ARCH-TEMPS — contrat technique pour le Planning V8-R4

Ce document décrit le socle temporel commun livré par la session principale. Il ne décrit pas le Planning V8-R4, qui reste à concevoir dans la session Planning.

## Tables et colonnes

Les trois objets portent les mêmes huit colonnes.

| Table | Identité | Programmation | Réalisation |
|---|---|---|---|
| `core.interventions` | intervention | `date_debut_prevue`, `heure_debut_prevue`, `date_fin_prevue`, `heure_fin_prevue` | `date_debut_reelle`, `heure_debut_reelle`, `date_fin_reelle`, `heure_fin_reelle` |
| `core.feuilles_terrain` | essai terrain | mêmes colonnes | mêmes colonnes |
| `core.essais` | essai laboratoire | mêmes colonnes | mêmes colonnes |

Types PostgreSQL :

- dates : `date`
- heures : `time without time zone`
- valeur inconnue : `NULL`

`core.pmt_fiche` ne porte plus `date_prevue`, `date_fin_prevue`, `heure_debut` ni `heure_fin`. Ces informations sont lues et écrites sur la feuille.

`date_mise_en_oeuvre` reste une information technique de couche. `date_envoi` et `duree_heures` ne font pas partie de ce socle.

Les valeurs historiques ambiguës sont listées dans `core.arch_temps_ambiguities` (`object_kind`, `object_id`, `field_name`, `raw_value`, `reason`).

## Correspondance des anciens champs

| Ancien champ | Colonne définitive |
|---|---|
| `interventions.date_intervention` | `date_debut_prevue` |
| `interventions.date_fin` | `date_fin_prevue` |
| `interventions.heure_debut` | `heure_debut_prevue` |
| `interventions.heure_fin` | `heure_fin_prevue` |
| `pmt_fiche.date_prevue` / préparation `date_prevue` | `feuilles_terrain.date_debut_prevue` |
| `pmt_fiche.date_fin_prevue` | `feuilles_terrain.date_fin_prevue` |
| `pmt_fiche.heure_debut` / `heure_fin` | `feuilles_terrain.heure_debut_prevue` / `heure_fin_prevue` |
| `feuilles_terrain.date_feuille` | `date_debut_reelle` |
| période certaine dans `date_feuille`, par exemple `04-05/03/2026` | début `date_debut_reelle`, fin `date_fin_reelle` |
| `essais.date_debut` | `date_debut_reelle` |
| `essais.date_fin` | `date_fin_reelle` |
| préparation JSON `date_prevue` / heures prévues | colonnes prévues de l'essai ou de la feuille |

Une ancienne date programmée n'est jamais reprise comme date réelle. Les heures manquantes restent `NULL`.

## Relations

- Une intervention a son propre créneau.
- Chaque feuille et chaque essai a son propre créneau, indépendant de l'intervention.
- Plusieurs essais d'une même intervention peuvent avoir des horaires différents.
- Les écarts de préparation restent justifiés par les mécanismes existants.

## Services backend

- `app.services.temporal_parse` : conversion des formes certaines, sans invention d'heure.
- `app.services.temporal_socle` : lecture, écriture, cohérence de période, règles de reprogrammation.
- `app.services.realisation_date` : date réelle obligatoire pour les actions protégées.
- `app.core.domain_connection.rewrite_temporal_sql` : les anciens noms SQL restent acceptés et sont réécrits.

## Contrats API

Transport encore accepté :

- intervention : `date_intervention`, `date_fin`, `heure_debut`, `heure_fin` pour la programmation ; `date_debut_reelle`, `heure_debut_reelle`, `date_fin_reelle`, `heure_fin_reelle` pour la réalisation.
- feuille : `date_feuille` ou `meta.date_essai` pour le début réel ; `date_prevue` et heures prévues dans la préparation ; heures et date de fin réelles dans `meta` ou à la racine du payload selon la méthode.
- essai laboratoire : `date_debut` et `date_fin` pour la réalisation ; préparation `date_prevue`, `date_fin_prevue`, `heure_debut`, `heure_fin`.
- Planning actuel : `PATCH /api/planning/items/{kind}/{uid}` avec `start` et `ech` écrit uniquement la programmation.

Les réponses exposent aussi les colonnes définitives. Les dates sortent en `AAAA-MM-JJ`. Les heures sortent en `HH:MM`. Une valeur absente sort vide ou `null`, jamais `00:00`.

## Lecture et écriture

- Lire les colonnes DATE/TIME, pas le JSON, pour toute décision opérationnelle.
- Écrire `NULL` plutôt qu'une chaîne vide.
- Ne pas copier la programmation vers la réalisation.
- Ne pas remplir une date absente avec la date du jour.
- Une date de fin exige une date de début et ne peut pas lui être antérieure, sauf nuit où l'heure de fin est antérieure à l'heure de début.
- La date de fin peut rester vide pour une journée unique.
- La métrologie reste évaluée à la date réelle.

## Modification selon les statuts

Statuts réellement utilisés : `Planifiée` / prévu, `En cours`, `Réalisée` / `Terminé`, `À valider`, `Validé technique`, `Émis`, `Correction demandée`.

| Statut | Programmation | Dates réelles |
|---|---|---|
| Prévu / Planifié / Brouillon | modification autorisée | saisie autorisée |
| En cours | seule la fin prévisionnelle | saisie autorisée |
| Terminé / Réalisé | interdite | correction contrôlée seulement |
| À valider / Validé / Émis | interdite | circuit de cycle de vie existant |
| Correction demandée | selon le circuit de correction | correction autorisée |

Les protections sont appliquées côté serveur, y compris pour un appel API direct.

## Nuits et périodes

- `Nuit 07-08/03/2024` devient début `2024-03-07`, fin `2024-03-08`.
- `04-05/03/2026` devient début `2026-03-04`, fin `2026-03-05`.
- Une nuit peut n'avoir qu'une date de début si la fin n'est pas connue ; l'heure de fin antérieure à l'heure de début reste autorisée.
- Une période de plusieurs jours renseigne `date_fin_*`.

## Migration

Révision Alembic : `0042_arch_temps`, parent `0041_pmt_finalisation`.

`postgres/operational_views.sql` reste la ressource de `0003_install_objects` et conserve `interventions.date_intervention`. Les vues du schéma ARCH-TEMPS sont dans `postgres/operational_views_0042.sql`. La révision `0042` identifie les vues dépendantes des colonnes temporelles historiques, les supprime sans `CASCADE` si elles n'ont pas d'autre dépendant, retire les anciennes colonnes, puis recrée les vues depuis la ressource versionnée.

La session Planning ne doit pas créer de colonnes temporelles parallèles. Elle lit et écrit ce socle.
