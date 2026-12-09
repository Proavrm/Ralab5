# Assets page d’accueil RaLab

Source : archive `RaLab_Accueil_Assets.zip` (Mission 02 — intégration des ressources graphiques).

## Règles d’usage (README archive)

- Les trois `hero.webp` sont des **recadrages du panneau gauche** des compositions retenues (**630 × 941 px**), sans déformation.
- Ils préservent les décors approuvés. Le marquage NGE et les marquages intégrés au décor restent **dans les pixels**.
- **Ne pas superposer un second logo** au même endroit sur le hero.
- Utiliser ces images dans le **panneau visuel gauche (~38 %** de la composition desktop), avec `object-fit: cover` et un point focal adapté.
- **Ne pas les étirer sur toute la page.** La partie droite est reconstruite en HTML/CSS.
- Les compositions complètes (`references/`) sont des **références visuelles** — jamais une interface interactive.
- Les **fonds alternatifs** sont fournis uniquement à titre de comparaison ; ne pas les substituer automatiquement aux hero retenus.
- Les ouvrages et personnes sont des illustrations générées, non des photos documentaires.
- La zone d’accès réutilise l’authentification existante (aucun formulaire supplémentaire en mode proxy).

## Emplacements intégrés

| Édition   | Fichier intégré                         |
|-----------|-----------------------------------------|
| Default   | `default/hero.webp`                     |
| Noël      | `noel/hero.webp`                        |
| Nouvel An | `nouvel-an/hero.webp`                   |

Copies de comparaison / références (hors runtime SPA) :
Project store → `media/accueil-references/` (compositions + fond-alternatif).

## Ressources complémentaires manquantes (carrousel)

À fournir séparément sous `carousel/` (ou par édition) — slots UI déjà réservés :

- `infrastructures-routieres.webp`
- `genie-civil.webp`
- `laboratoire-essais.webp`
- `expertises-terrain.webp`
- `etudes-techniques.webp`
- `equipes-en-action.webp`

Optionnels non fournis dans le ZIP : `interior.webp`, `ouvrages.webp`, `equipes.webp` par édition.

## Contraintes process

Intégration des ressources uniquement. **Aucun build, start, restart, commit ou déploiement** sans synchronisation générale et autorisation de Marco.

**POINT DE SYNCHRONISATION — BUILD / RESTART REQUIS**
