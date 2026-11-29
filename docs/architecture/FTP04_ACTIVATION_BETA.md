# FTP 04 — activation locale du schéma referentiel

Document de traçabilité. Il enregistre l'activation de `0015_referentiel_ftp` sur la base de développement `ralab5_beta`. Il ne décrit pas une recette métier et n'autorise aucun transfert vers le VPS.

## Nature de la révision

`0015_referentiel_ftp` est une évolution structurelle additive. Elle crée le schéma vide `referentiel` et ses objets. Elle ne transforme aucune donnée, n'insère aucune fiche technique, aucun produit et aucun laboratoire. La base locale ne remplace pas la base de production.

La révision dépend uniquement de `0014_drop_legacy_essais_terrain`. Ses numéros et ceux des révisions précédentes restent inchangés. Les commits concernés sont `ec82184c43bff1a2ad3f67bf1f6b347fc5a4d490` et `194805e84092ed044069b4b44d922d5ecfdb1cd3`.

## Inclusion dans une release

Une future mise à jour de production déjà en `0014` peut appliquer `0015` sans charger les données de la Beta : le schéma arrive vide. Pour tenir le chantier FTP hors d'une release, il faut exclure ces deux commits et ne pas créer de révision ultérieure qui révise `0015`.

La base de développement est désormais en `0015`. La prochaine révision écrite sur cette branche aura pour parent `0015_referentiel_ftp`. Une évolution PMT qui doit rester indépendante du FTP s'écrit depuis un parent `0014`, sur une branche qui ne contient pas `0015`.

## Activation du 29 novembre 2026

La sauvegarde précédant l'activation est hors du dépôt :

`%LOCALAPPDATA%\RaLab5-ftp-activation-2026-11-29\ralab5_beta-avant-0015.dump`

- Format custom, 3 220 137 octets.
- SHA-256 `e44ca40b7ca4946fee77dc568455ec03ca5b02257d2f563c9ef73bfcf2d96659`.
- Restauration vérifiée dans `ralab5_beta_tmp_ftp_avant_0015` : révision `0014`, schémas, colonnes, contraintes, index, triggers, comptes et empreintes de lignes identiques. Cette base isolée a été supprimée après le contrôle.

Après `alembic upgrade 0015_referentiel_ftp` sur `ralab5_beta` :

- Révision `0015_referentiel_ftp`.
- 36 tables `referentiel`, toutes vides, 11 fonctions, 21 déclencheurs.
- Les 169 tables déjà présentes conservent leur nombre de lignes, 23 752 au total.
- Les empreintes de lignes sont identiques, sauf `public.alembic_version`, passé de `0014` à `0015`, et `security.user_presence.last_seen_at`, mis à jour par la session ouverte pendant l'opération. Les identités de présence sont inchangées.
- `core.laboratoires` reste SP, PDC, LC et SEG. Aucune ligne `LC2`.
- `core.essais` reste à 52 lignes, `core.feuilles_terrain` à 70, `core.echantillons` à 23.
- Deux clés étrangères étaient déjà non validées avant l'activation : `core.qualite_metrology_check_item` et `core.qualite_norme_document_familles`. Elles n'ont pas été modifiées.

Le VPS, le site de test et les interfaces FTP ne sont pas concernés par cette activation.
