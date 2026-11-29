# Documentation RaLab5

Index de la documentation du dépôt. Pour le contexte projet complet, voir [`../CONTEXT.md`](../CONTEXT.md).

---

## Documents actifs (racine `docs/`)

| Fichier | Usage |
|---|---|
| [`architecture/REFERENTIEL_FONCTIONNEL_RALAB5.md`](architecture/REFERENTIEL_FONCTIONNEL_RALAB5.md) | Référence officielle du cycle opérationnel (décisions D01 à D10). Le chapitre 21 est le plan général de mise en conformité. |
| [`architecture/RALAB5_MOBILE_ROADMAP.md`](architecture/RALAB5_MOBILE_ROADMAP.md) | Feuille de route mobile MOB01 à MOB10. Planifié — non commencé. Support de présentation DSI. |
| [`HANDOFF_RALAB5_OVERVIEW.md`](HANDOFF_RALAB5_OVERVIEW.md) | Vue d'ensemble produit et architecture |
| [`DEPLOY_CLOUDFLARE_WINDOWS_README.md`](DEPLOY_CLOUDFLARE_WINDOWS_README.md) | Déploiement Windows + Cloudflare Tunnel |
| [`HANDOFF_DEPLOY_CLOUDFLARE_WINDOWS.txt`](HANDOFF_DEPLOY_CLOUDFLARE_WINDOWS.txt) | Procédure deploy Cloudflare (handoff) |
| [`HANDOFF_PUBLIC_TEST_NO_VPN.txt`](HANDOFF_PUBLIC_TEST_NO_VPN.txt) | Test public sans VPN |
| [`HANDOFF_CLOUDFLARE_NAMED_TUNNEL_ACCESS_KEY.txt`](HANDOFF_CLOUDFLARE_NAMED_TUNNEL_ACCESS_KEY.txt) | Tunnel nommé + access key |
| [`GLOBAL_IMPORTER_ARCHITECTURE.md`](GLOBAL_IMPORTER_ARCHITECTURE.md) | Architecture des importeurs historiques |
| [`MOCKUP_LABORATOIRES_ADMIN_20260618.md`](MOCKUP_LABORATOIRES_ADMIN_20260618.md) | Mockup admin laboratoires |
| [`TOOLS_INDEX.md`](TOOLS_INDEX.md) | Index des scripts CLI `backend/current_fastapi/tools/` |
| [`cloudflared_ralab5_example.yml`](cloudflared_ralab5_example.yml) | Exemple config Cloudflare (proxy) |
| [`cloudflared_ralab5_access_key_example.yml`](cloudflared_ralab5_access_key_example.yml) | Exemple config Cloudflare (access key) |

---

## Guides opérationnels (`docs/guides/`)

| Fichier | Sujet |
|---|---|
| [`HANDOFF_SC_IMPORT_AS_MANUAL_20260611.md`](guides/HANDOFF_SC_IMPORT_AS_MANUAL_20260611.md) | Import SC « as manual » |
| [`HANDOFF_DE_TO_GENERIC_20260501.md`](guides/HANDOFF_DE_TO_GENERIC_20260501.md) | Migration modèle DE vers générique |

---

## Archive (`docs/archive/handoffs/`)

62 handoffs itératifs de développement (labo, interventions, préparation, requalification, etc.).
Conservés pour historique — ne pas utiliser comme procédure courante.

---

## Autres fichiers

- `RaLab_referentiel_metier_*.txt` — référentiel métier antérieur (versions v2–v5). Le cycle opérationnel suit `architecture/REFERENTIEL_FONCTIONNEL_RALAB5.md`.
- `commit_message*.txt`, `ralab4_*.txt` — artefacts RaLab4 (historique)

---

## Variables d'environnement

Voir [`.env.example`](../.env.example) à la racine du dépôt.
