# FTP 06 — Analyse documentaire manuelle

Le dépôt de la phase 05 reste le point d'entrée. RaLab5 prépare un prompt et contrôle le JSON collé par l'utilisateur. Aucun appel n'est fait vers Copilot, Microsoft Graph ou un autre service.

## Code

- Le générateur `ftp_prompt` produit `ralab5.ftp.prompt.v1`.
- Le contrat accepté est `ralab5.ftp.import.v2`. Le contrat `ralab5.ftp.import.v1` des illustrations reste refusé par le backend : il ne distingue pas les natures, les intervalles, les booléens, les séries ni la révision active.
- `ftp_extraction` contrôle le JSON, fige l'interprétation et conserve le JSON original. Il ne crée ni produit, ni version technique, ni résultat publié.
- Les routes sont sous `/api/referentiel-ftp`, avec les droits `referentiel_ftp`.

## Structure

`0017_ftp_extraction_documentaire` ajoute les colonnes de trace sur `referentiel.extraction` et la table `referentiel.parametre_synonyme`. `0015` et `0016` ne sont pas réécrites. Aucune donnée de catalogue n'est insérée.

## Catalogue proposé, non chargé

Familles : bitumineux, granulats, liants hydrauliques, bétons, sols, géosynthétiques, matériaux traités, métaux.

Le détail des paramètres proposés est dans `app/services/ftp_catalogue.py`. Il ne faut pas le charger en production sans validation du catalogue. Les tests insèrent uniquement les paramètres nécessaires à une base isolée.

## Stockage et sauvegarde

Les originaux restent dans `storage/referentiel/ftp/`. Une sauvegarde future doit prendre PostgreSQL et ce dossier ensemble. Les fichiers d'essai et la base locale ne sont pas destinés au VPS.

## Autorisations

Consulter le prompt et les extractions demande `view`. Enregistrer une extraction demande `update`. Un document confidentiel demande aussi `validate`.
