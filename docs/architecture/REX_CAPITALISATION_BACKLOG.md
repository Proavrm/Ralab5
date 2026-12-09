# RaLab5 — Backlog fonctionnel REX & Capitalisation

**Statut :** Différé — Documenté, non commencé.  
**Origine :** étude 2026-RA-078 — Gannat (OAP Croix Saint-Georges), affaire 188, demande 439, référence 2026-RST-D0069.  
**Date d'inscription :** 9 décembre 2026  
**Emplacement :** `docs/architecture/REX_CAPITALISATION_BACKLOG.md`

Ce document inscrit une évolution du module REX. Il n'autorise aucun développement, aucune modification du code, aucune migration PostgreSQL et aucune modification des données métier.

## Position dans le projet

Le REX issu des FNC et le circuit QSSE actuel restent inchangés tant qu'une instruction de développement explicite n'est pas donnée.

Cette évolution ne crée pas de FNC artificielle pour permettre un REX. Elle ne modifie pas Matériel, Métrologie, Implantation, Planning, ni les moteurs PL / PLD / WES / dimensionnement.

Elle ne change pas les priorités déjà engagées (PMT, FTP, PL / PLD / WES, Implantation). Le Planning reste différé par D08 / D09 du référentiel fonctionnel.

## Contexte Gannat

L'étude 2026-RA-078 a produit un retour d'expérience technique et méthodologique (limites du moteur de dimensionnement, circuit demande / calcul / documentation). Ce retour n'est pas une non-conformité de chantier. Il ne doit pas être forcé dans une FNC pour entrer dans REX & Capitalisation.

Les sept actions d'amélioration du moteur, reprises sans invention, sont conservées dans `docs/etudes/2026-RA-078/ACTIONS_AMELIORATION_MOTEUR.md`.

## Évolution à développer (backlog)

| Référence | Besoin | Objectif |
|---|---|---|
| REX-CAP-01 | Création d'un REX indépendamment d'une FNC | Ouvrir un dossier REX sans exiger une fiche FNC source. |
| REX-CAP-02 | Origines multiples | Gérer plusieurs origines : FNC, expérience positive, étude technique, innovation, amélioration méthodologique, limitation fonctionnelle ou technique. |
| REX-CAP-03 | Rattachement métier facultatif | Permettre le rattachement facultatif à une affaire, une demande, une étude ou un calcul. |
| REX-CAP-04 | Actions d'amélioration multiples | Associer plusieurs actions d'amélioration à un même REX. |
| REX-CAP-05 | Suivi individuel des actions | Gérer chaque action : priorité, responsable, échéance, statut et suivi jusqu'à clôture. |
| REX-CAP-06 | Non-régression QSSE / FNC | Conserver intégralement le fonctionnement actuel des REX issus des FNC et du circuit QSSE existant. |

## Règles permanentes pour le futur développement

- Ne pas créer de FNC artificielle pour autoriser un REX.
- Ne supprimer aucun champ, aucune action et aucune fonctionnalité REX / QSSE existante sans validation explicite du responsable du projet.
- Réutiliser les mécanismes transversaux ; ne pas créer une architecture parallèle par origine.
- Documenter les permissions et le cycle de validation avant toute migration.

## Documents liés

| Document | Rôle |
|---|---|
| `docs/etudes/2026-RA-078/ACTIONS_AMELIORATION_MOTEUR.md` | Sept actions d'amélioration du moteur (contenu exact des limites constatées). |
| `docs/etudes/2026-RA-078/HYPOTHESES_ET_LIMITES.md` | Source versionnée des limites moteur. |
| `docs/etudes/2026-RA-078/FINALISATION_BBDR.md` | Finalisation BBDr Gannat. |
| `docs/architecture/REFERENTIEL_FONCTIONNEL_RALAB5.md` | D08 FNC ; REX étudié séparément ; travaux différés. |

## Historique

| Version | Date | Contenu |
|---|---|---|
| 1.0 | 09/12/2026 | Inscription du backlog à partir du dossier 2026-RA-078 — Gannat. Documentation seule. |
