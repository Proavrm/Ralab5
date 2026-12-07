# Application ciblée de 0036_pin_security

Cette procédure n'est pas à exécuter tant que la publication commune n'est pas validée. Elle ne s'applique pas à une base autre que celle qui est explicitement désignée au moment de la publication.

## État attendu avant l'opération

- La branche officielle contient le correctif FTP `dae1080` et les développements de sécurité des PIN validés.
- Les têtes déjà appliquées restent `0029_impl_spatial` et `0035_ftp_catalogue_informations`.
- `0018_signature_pin` n'est pas estampillée. Ses colonnes de PIN existent déjà et ne doivent pas être réécrites.
- `0036_pin_security` dépend seulement de `0018`. Elle ne rejoint pas les branches FTP ni Implantation.
- `0028_core_point_metier` reste non appliquée. Ne pas lancer `alembic upgrade heads`.

## Sauvegarde

1. Arrêter les écritures applicatives le temps de la copie, sans changer le mode d'authentification public.
2. Produire une sauvegarde PostgreSQL complète de la base cible avec `pg_dump` en format personnalisé.
3. Restaurer cette sauvegarde dans une base temporaire dont le nom commence par `ralab5_beta_tmp_`.
4. Vérifier sur cette copie le nombre de comptes, la présence des empreintes de PIN déjà enregistrées et les deux têtes Alembic.
5. Supprimer la base temporaire seulement après cette vérification. Ne pas restaurer par-dessus la base cible.

## Migration

Depuis `backend/current_fastapi`, avec `RALAB_DATABASE_URL` pointant uniquement vers la base cible :

```
alembic upgrade 0036_pin_security
```

La commande applique `0018` puis `0036`. `0018` ajoute les colonnes de PIN seulement si elles manquent. Les empreintes existantes restent en place. Les têtes attendues ensuite sont `0029_impl_spatial`, `0035_ftp_catalogue_informations` et `0036_pin_security`.

## Vérification

- Un PIN déjà défini se vérifie encore.
- Une signature historique et sa révision officielle sont inchangées.
- La création d'un premier PIN sans autorisation est refusée.
- Aucune table de `0028` n'est apparue.
- Le service public n'est relancé qu'au moment de la publication coordonnée, après cette vérification.
