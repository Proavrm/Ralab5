# AGENTS.md

## Poste Windows partagé

Les commandes de port 8000 de la section Linux ci-dessous ne concernent que la VM cloud isolée. Sur le dépôt Windows, le serveur de test partagé est unique : port 8010, mode proxy, terminal « RaLab5 Beta Officiel ». Le piloter avec `scripts/ralab5_officiel.ps1`. Les règles `.cursor/rules/environnement-officiel.mdc` et `.cursor/rules/alembic-coordination.mdc` ont `alwaysApply: true` : elles sont chargées dans chaque conversation sur ce dépôt. Ne pas lancer Uvicorn dans un terminal de tâche Cursor. Ne pas migrer `ralab5_beta` sans `-Action Migrate`.

## Cursor Cloud specific instructions

**RaLab5-Beta requer PostgreSQL. SQLite não é suportado.**

RaLab5-Beta is a single-product app: a **FastAPI backend** that serves both the JSON API (`/api/*`) and the built **React/Vite SPA** on one port (8000). Data lives in **PostgreSQL** (`ralab5_beta` locally; isolated `ralab5_beta_tmp_*` for tests). SQLite files under `backend/current_fastapi/data/` are historical leftovers and must not be opened. There is no Docker/Makefile; the `.cmd`/`.ps1` launchers in the repo are Windows-only and do not work on Linux — run the commands below directly.

The update script already installs backend deps into a Python venv at `backend/current_fastapi/.venv` and frontend deps in `frontend/react/`. Do not re-install those manually; the notes below cover only non-obvious run/startup caveats.

### Backend (required service)
- Run from `backend/current_fastapi/`:
  - `source .venv/bin/activate`
  - `export RALAB_AUTH_MODE=passwordless` (local dev; never expose this mode publicly)
  - `export RALAB_DB_ENGINE=postgres`
  - Configure PostgreSQL via the existing `.env.postgres` / launchers. Do not set a `.db` path.
  - `uvicorn api_main:app --host 0.0.0.0 --port 8000`
- Health check: `GET http://127.0.0.1:8000/api/status` returns `{"status":"ok", "frontend_built":..., "auth_mode":...}`. API docs at `/docs`.
- The PostgreSQL schema is applied by migrations. `ensure_ralab5_schema()` only checks the operational Postgres schema; it never creates a SQLite file.

### Login
- Passwordless login shows a user picker from the PostgreSQL `security` schema. Demo users include `marco@nge.fr` (Administrateur), `labo@nge.fr`, `etudes@nge.fr`, `consult@nge.fr`. Select one on the login screen (no password).

### Frontend
- The backend serves the prebuilt SPA from `frontend/react/dist` (gitignored). For the full UI at `:8000` you must build it: `cd frontend/react && npm run build`. Without a build, `/` returns JSON and SPA routes 404 (the API still works).
- Alternatively, hot-reload dev: `cd frontend/react && npm run dev` (Vite on `:5173`, proxies `/api` → `127.0.0.1:8000`). The backend must be running for the proxy to work.

### Tests / lint / build
- Backend tests (from `backend/current_fastapi/`): `RALAB_AUTH_MODE=passwordless RALAB_DB_PURPOSE=test python -m pytest tests/ -q`. Tests use isolated databases `ralab5_beta_tmp_*` and never write `ralab5_beta`.
- Frontend build: `cd frontend/react && npm run build`.
- `npm run lint` currently fails: no ESLint config file is committed. Lint is **not** part of CI (`.github/workflows/ci.yml` only runs backend tests + frontend build), so do not treat lint failures as a regression from your changes.

### Environment note
- `python3.12-venv` (apt) is unavailable and apt mirrors are unreachable in this environment, so the venv is created with `virtualenv` (installed via pip) rather than `python -m venv`.

### Référentiel documentaire FTP
Avant un développement du référentiel FTP, lire `docs/architecture/REFERENTIEL_DOCUMENTAIRE_FTP.md`. L'extraction est intégrale et sans analyse technique. La validation d'un catalogue crée ou rattache une FTP de base non publiée, sans numéro documentaire. Les originaux, les empreintes et les rattachements existants sont réutilisés. La complétude documentaire ne valide pas une FTP. Les modifications non enregistrées sont protégées dans toute l'application, sans publication ni validation à la fermeture. La règle `.cursor/rules/referentiel-documentaire.mdc` en détaille l'application.

### Cycle opérationnel
Avant un développement du cycle opérationnel, lire `docs/architecture/REFERENTIEL_FONCTIONNEL_RALAB5.md`. Les décisions D01 à D11 priment sur le code existant. D10 est permanente : toute méthode, y compris le PMT et toute méthode future, utilise les mécanismes transversaux. D11 est permanente : toute donnée métier opérationnelle d'essai a une source de vérité relationnelle PostgreSQL. Une architecture historique différente ne se conserve pas. Ne supprimer aucun champ, aucune action et aucune fonctionnalité existante sans demande explicite ou validation préalable du responsable du projet. La description visuelle est un mécanisme commun : chaque méthode a un profil, sans duplication des observations existantes et sans conformité déduite d'un constat visuel. La règle `.cursor/rules/referentiel-fonctionnel.mdc` en détaille l'application. Les fichiers `docs/RaLab_referentiel_metier_*.txt` sont antérieurs et ne remplacent pas ce référentiel.

### Architecture relationnelle des essais
Règle permanente validée le 20 décembre 2026, pour tous les agents et pour toute méthodologie d'essai terrain ou laboratoire, présente ou future.

- Toute donnée métier opérationnelle a une source de vérité relationnelle PostgreSQL identifiée. Chaque méthodologie a ses tables techniques. Les informations communes utilisent les structures communes. Aucune table universelle ne regroupe les mesures de toutes les méthodes. Une information déjà disponible par relation n'est pas dupliquée.
- L'identité d'un essai terrain est `core.feuilles_terrain`. L'identité d'un essai laboratoire est `core.essais`. Les tables spécifiques s'y rattachent. Aucun circuit parallèle de création, de numérotation, de validation ou de gestion documentaire.
- Réutiliser le socle commun : laboratoires et organisation ; affaires, demandes, campagnes et interventions ; prélèvements et échantillons ; références et numérotation permanente ; dates de réalisation ; opérateurs et compétences ; matériel et métrologie ; catalogue FTP et versions publiées ; signatures et cycle de vie ; validation et révisions ; implantation et restitution documentaire. Une fonction transversale manquante se développe dans ce socle lorsqu'elle sert plusieurs méthodes.
- Le JSON, y compris une colonne JSONB, reste autorisé pour le transport API, les snapshots documentaires figés, les archives de données sources et les événements de traçabilité justifiés. Il n'est pas la source opérationnelle des mesures, résultats courants, informations générales, critères, associations métier, ni d'une copie complète de feuille relationnelle. Aucune sauvegarde, signature, validation ou correction ne réintroduit le document hydraté comme copie opérationnelle.
- Les moteurs de calcul lisent les valeurs relationnelles. Les résultats individuels se conservent dans les tables de la méthode lorsque leur conservation est nécessaire. Les statistiques dérivées se calculent à partir des mesures. Une révision figée conserve les valeurs validées à l'émission.
- Avant une nouvelle méthodologie : identifier les composants et relations déjà disponibles, définir les données spécifiques, prévoir les migrations PostgreSQL, réutiliser la feuille et le rapport communs. Après validation définitive d'ARCH01, la PMT relationnelle est la référence d'architecture des essais terrain. Réutiliser les mécanismes communs plutôt que d'en recopier le code.
- Ressources SQL des migrations, règle permanente du 21 décembre 2026 : les fichiers SQL lus par une migration publiée restent compatibles avec l'état du schéma correspondant à cette migration. Toute évolution ultérieure qui exige une structure différente dispose d'une ressource versionnée appropriée. La migration qui change le schéma gère explicitement la transition des vues : identifier les dépendances, supprimer temporairement les seules vues concernées sans `DROP CASCADE` non maîtrisé, transformer les colonnes, recréer les vues, préserver droits et fonctionnalités. Ne pas modifier une migration déjà publiée pour absorber ce changement.
- Socle temporel commun ARCH-TEMPS, 20 décembre 2026 : `core.interventions`, `core.feuilles_terrain` et `core.essais` portent chacun `date_debut_prevue`, `heure_debut_prevue`, `date_fin_prevue`, `heure_fin_prevue`, `date_debut_reelle`, `heure_debut_reelle`, `date_fin_reelle` et `heure_fin_reelle` en DATE/TIME. Les anciens noms restent des alias de transport API. Aucune persistance temporelle opérationnelle en JSON. Une date programmée n'est jamais recopiée comme date réelle. Les heures inconnues restent NULL, sans `00:00` fictif et sans remplissage automatique par la date du jour. La préparation et le brouillon peuvent rester sans date réelle. La date réelle de début est obligatoire pour les actions protégées. La date de fin peut rester vide pour une journée unique. Les nuits et les périodes de plusieurs jours sont autorisées. En cours, seule la fin prévisionnelle se modifie. Après réalisation, soumission, validation ou émission, la reprogrammation est interdite. La correction des dates réelles après réalisation passe par le circuit de correction contrôlée. La date de mise en œuvre d'une couche reste une information technique distincte. Le Planning actuel n'est adapté que pour lire et écrire ces colonnes. Le Planning V8-R4 relève d'une autre session. Le contrat technique est `docs/architecture/ARCH_TEMPS_PLANNING.md`.
- Architecture PMT définitive, validée le 20 décembre 2026 : une feuille PMT correspond à une seule surface d'essai. Les anciennes données de recette n'imposent pas de colonnes supplémentaires. `criteria_pmt_min`, `hist_*` et `constat_*` sont retirés après transfert. Les constats historiques sont regroupés dans `description_visuelle`. Les statistiques historiques restent dans l'archive de provenance. Une autre rue, une autre surface indépendante, un autre produit ou des critères de conformité indépendants nécessitent une nouvelle feuille. Une intervention peut contenir plusieurs feuilles PMT. Une feuille peut contenir autant de points de mesure que nécessaire. Les critères sont définis au niveau de `core.pmt_fiche`. Les points sont rattachés directement à la feuille dans `core.pmt`. Les tables `core.feuille_operateurs` et `core.feuille_equipements` sont communes aux méthodologies terrain et portent de vraies clés étrangères vers `core.feuilles_terrain`, le référentiel des opérateurs et `core.qualite_equipment`. Elles ne recopient pas les noms, emails, codes ou désignations déjà disponibles. Aucun rattachement générique `subject_kind` / `subject_id` n'est utilisé pour ces associations. Les essais de laboratoire seront traités ultérieurement, avec leurs propres relations.
- Toute nouvelle méthodologie se teste sur PostgreSQL : création, enregistrement, réouverture, modification, suppression, calculs et statistiques, signatures, validation, correction contrôlée, rapports, intégrité relationnelle, absence de duplication opérationnelle JSON.
- Cette règle n'autorise pas la refonte spontanée des modules existants. Leur mise en conformité est coordonnée progressivement.
