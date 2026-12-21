# PMT05 — Validité, exploitabilité et conformité

**Date :** 29 novembre 2026  
**Norme :** NF EN 13036-1:2010  
**Moteur :** `pmt-macrotexture-1`, formule et modes d'acquisition inchangés  
**Source officielle des critères :** fiche relationnelle PMT, rattachée à `core.feuilles_terrain`. `meta.criteres` reste l'objet d'échange API et d'interface.

## Distinctions

- Calculable : la formule du paragraphe 6 produit une PMT à partir du volume et du diamètre du mode choisi.
- Exploitable : la PMT retenue est un nombre fini supérieur ou égal à zéro. Une valeur saisie ou importée peut l'être sans diamètres ni volume reconstruits.
- Validité technique : non vérifiée. Aucun formulaire de contrôle normatif n'est ajouté, et une mesure calculable n'est pas déclarée valide.
- Conformité : comparaison aux seuls critères contractuels actifs.

Le domaine d'application 0,25 à 5 mm, exprimé en PMP, ne rejette pas une PMT et n'est pas un seuil contractuel.

## Recommandation et effectif

La recommandation du paragraphe 5.4, au moins quatre mesures ponctuelles sur la surface, est affichée et ne bloque pas la conclusion. Le nombre de points prévu n'est pas utilisé comme minimum. Un minimum contractuel n'est évalué que lorsqu'il est enregistré explicitement dans les critères officiels de la fiche, exposés à l'interface par `meta.criteres.nombre_min_mesures`.

## Critères

Les trois critères, leur activation, leur source et leur référence sont lus et écrits sur la fiche relationnelle, depuis le modal de préparation et depuis la feuille de réalisation. `meta.criteres` n'est que l'objet d'échange. Il n'y a pas de seconde copie éditable.

- seuil individuel minimal ;
- PMT moyenne minimale ;
- proportion minimale de mesures atteignant un seuil.

Aucun seuil n'est imposé par défaut. Un critère inactif est non applicable. Un critère actif incomplet, ou sans mesure exploitable, est non évalué. L'égalité au seuil est conforme. Les critères officiels sont ceux de la fiche PMT. L'ancien seuil historique `criteria_pmt_min` est transféré dans `individuel_pmt_min_mm` sans activer le critère. Une divergence avec la source officielle est signalée sur la feuille. Aucune de ces valeurs n'est supprimée. Neuf feuilles historiques conservent le seuil `0,4` sans critères officiels actifs. Ce seuil n'est pas évalué.

## Statistiques et conclusion

Pour la surface unique de la feuille : nombre de mesures exploitables, moyenne arithmétique, minimum, maximum, écart-type expérimental de diviseur n − 1. L'écart-type est absent lorsque n est inférieur à 2. Une autre surface indépendante fait l'objet d'une autre feuille. Les mesures exploitables non conformes restent dans les statistiques. Les statistiques historiques importées ne sont pas recalculées.

La conclusion est non conforme dès qu'un critère actif l'est. Sans critère non conforme, un critère actif non évalué empêche une conclusion conforme. Sans critère actif, la conclusion est non évaluée. Si des lignes prévues sont encore vides et que les critères renseignés seraient conformes, la feuille affiche une synthèse provisoire.
