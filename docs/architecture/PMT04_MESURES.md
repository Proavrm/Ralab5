# PMT04 — Acquisition des mesures et moteur de calcul

**Date :** 28 novembre 2026  
**Norme :** NF EN 13036-1:2010, paragraphes 4, 5 et 6  
**Moteur :** `pmt-macrotexture-1`, version `1`  
**Code :** `frontend/react/src/lib/pmt/engine.js`  
**Statut :** moteur de référence unique. La conformité contractuelle reste PMT05. La métrologie reste PMT06. Les rapports ne sont pas modifiés dans cette phase.

## Formule

PMT = 4 × V / (π × Dm²)

- V est le volume utilisé, en mm³.
- Dm est le diamètre moyen de la tache, en mm.
- PMT est la profondeur moyenne de texture, en mm.
- Le calcul conserve la précision du nombre à virgule flottante. Il n'y a pas d'arrondi intermédiaire.
- Exemple : V = 25 000 mm³ et Dm = 200 mm donnent PMT = 2,5 / π, soit environ 0,795775 mm.

La plage 0,25 à 5 mm du domaine d'application est exprimée en PMP. Elle ne rejette pas une valeur de PMT.

## Modes d'acquisition

Chaque point conserve son mode et les saisies des autres modes.

| Mode | Identifiant | Résultat retenu | Provenance |
|---|---|---|---|
| Diamètres individuels | `diametres_individuels` | PMT calculée si au moins quatre diamètres strictement positifs | `calcule_ralab` |
| Diamètre moyen saisi | `diametre_moyen` | PMT calculée à partir du diamètre saisi | `calcule_ralab` |
| PMT saisie | `pmt_directe` | Valeur saisie, sans reconstruction du volume ni du diamètre | `saisi` |
| Résultat historique | `historique_importe` | Profondeur déjà enregistrée, non recalculée | `importe` |

Une série de moins de quatre diamètres a une moyenne arithmétique, mais pas de PMT normative. Un diamètre nul, négatif ou non fini empêche le calcul. Quatre diamètres ne sont jamais fabriqués à partir d'un diamètre moyen.

Le volume commun de la feuille est la valeur initiale d'un point qui n'a pas encore de résultat calculé. Dès le calcul, le point conserve `volume_utilise_mm3`. Changer ensuite le volume commun ne modifie pas ce résultat. Un `volume_specifique_mm3` remplace le volume commun pour ce point seulement.

Le résultat calculé porte `moteur = pmt-macrotexture-1` et `moteur_version = 1`.

## Statistiques

Les statistiques descriptives utilisent les résultats exploitables : nombre, moyenne arithmétique, minimum et maximum. Une ligne vide, une série incomplète ou un diamètre sans PMT ne compte pas comme une mesure réalisée.

Si plusieurs surfaces portent des critères distincts, chaque surface garde sa moyenne. Elles ne sont pas mélangées.

Sans exigence renseignée, la conformité est `non_evaluee` et aucun pourcentage n'est produit. Même lorsqu'un seuil est déjà saisi, cette phase ne déclare pas la conformité : cette évaluation reste PMT05.

## Données conservées

Avant cette phase, `ralab5_beta` contenait 14 feuilles PMT. Les 197 profondeurs historiques sont inchangées. Les feuilles `2026-SP-PMT0004` et `2026-SP-PMT0005`, créées pendant la recette PMT03, contiennent chacune 20 lignes prévisionnelles sans profondeur. Aucune de ces lignes n'a été recalculée.

## Limites

Le rapport continue de lire les champs déjà prévus. Il n'affiche pas encore le mode, la provenance ni le volume propre à chaque point. Les contrôles métrologiques et de compétence ne sont pas développés. Les moteurs PL, PLD et WES ne sont pas modifiés.
