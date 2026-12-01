# Environnement officiel RaLab5 Beta

Poste Windows, dépôt `RaLab5-Beta`, branche `beta/0.1.0-postgresql`.

Le serveur partagé écoute sur `127.0.0.1:8010` en mode proxy. Le site public est `https://ralab5-test.ralaboratory.com`. Le tunnel Cloudflare existant n'est pas recréé ni modifié.

## Terminal

Le terminal s'appelle **RaLab5 Beta Officiel**. Il est ouvert hors des tâches Cursor, par le planificateur de tâches de la session utilisateur, ou à défaut par un processus détaché du job de l'agent. Les logs HTTP, les erreurs backend et le démarrage s'y lisent en direct. Fermer une tâche Cursor ne ferme pas ce terminal.

## Commandes

Depuis la racine du dépôt :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\ralab5_officiel.ps1 -Action Status
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\ralab5_officiel.ps1 -Action Start
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\ralab5_officiel.ps1 -Action Stop
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\ralab5_officiel.ps1 -Action Restart
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\ralab5_officiel.ps1 -Action Build
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\ralab5_officiel.ps1 -Action Heads
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\ralab5_officiel.ps1 -Action Migrate -Revision <id>
```

`scripts\start_ralab5_cloudflare.ps1` appelle `Start` puis se termine. Le serveur continue.

`Start` ne lance pas de build. `Build` ne recompile pas lorsque `frontend\react\dist` est déjà plus récent que les sources. La compilation écrit d'abord dans `dist.next`. Le dossier `dist` servi n'est remplacé qu'après succès. Un échec laisse le dernier build en place.

Le verrou nommé `Local\RaLab5BetaEnv` empêche deux builds, remplacements de `dist`, arrêts, redémarrages ou migrations de `ralab5_beta` simultanés. L'opération en cours est écrite dans `scripts\.runtime\lock.json`. Un verrou dont le processus a disparu est repris.

Un build réussi écrit `frontend/react/dist/build-info.json` : commit, indicateur de modifications locales, empreinte du résultat, date. `GET /api/status` reprend ces champs et ajoute le commit, l'empreinte et l'heure de démarrage du backend. La fenêtre Version de l'interface les affiche. Aucun chemin ni secret n'y figure.

`-Action Heads` liste les têtes Alembic sans migrer. `-Action Migrate -Revision <id>` est le seul passage pour migrer `ralab5_beta`, après lecture de `.cursor/rules/alembic-coordination.mdc`.

## À ne pas faire

- Lancer Uvicorn ou `scripts\start_ralab5_test.ps1` dans un terminal de tâche Cursor pour occuper le port 8010.
- Arrêter un processus du port 8010 qui n'est pas le terminal officiel.
- Modifier le service Cloudflared ou sa configuration.
- Lancer la suite de tests complète, un push ou un déploiement depuis cette procédure.

Les tests isolés restent sur une base `ralab5_beta_tmp_*` et un port temporaire.
