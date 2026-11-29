# FTP 05 — dépôt documentaire

Le dépôt des originaux est distinct de l'extraction des caractéristiques, qui n'est pas commencée.

## Code

Le service `app/services/ftp_document_depot.py` contrôle le PDF, calcule le SHA-256 par flux et écrit un fichier temporaire. La route `/api/referentiel-ftp` exige les droits `referentiel_ftp` : `view`, `create`, `update` ou `validate`. Le dossier `storage/referentiel/ftp/` n'est pas servi par le montage statique.

## Structure

`0016_ftp_depot_documentaire` ajoute des colonnes et élargit l'origine (`interne`, `externe`, `collaboration`, `inconnue`). Elle ne transforme aucune donnée et ne réécrit pas `0015`. Le retour arrière est refusé dès qu'une ligne documentaire existe.

## Stockage

Racine : `storage/referentiel/`, ou `RALAB_FTP_STORAGE` sur un serveur. Les originaux sont classés par les deux premiers caractères de l'empreinte. Le nom fourni par l'utilisateur n'est pas un chemin. La limite est 25 Mo, comme les autres PDF du projet. Une sauvegarde future doit copier PostgreSQL et ce dossier ensemble. Les fichiers d'essai ne partent pas en production.

## Autorisations

Lecture : `view`. Nouveau document : `create`. Nouvelle révision : `update`. Document confidentiel : `validate` en plus de `view`. Réconciliation des fichiers orphelins : `validate`.
