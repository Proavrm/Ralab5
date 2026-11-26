# Comparaison ALIZÉ / RaLab5 — scénario NF P 98-086:2019

Campagne exécutée avec `propagate_frost_2019`, discrétisation de production (pas 0,005 j, maille fine 5 mm jusqu'à 4 m). Le solveur historique n'est pas la référence.

Les cibles proviennent de `frost_validation.REFERENCES`. Le dépôt ne contient pas les fichiers de calcul Alizé ni le profil initial utilisé pour produire ces cibles.

## Cas insuffisant

| Cas | IA stockée | Donnée manquante |
|---|---:|---|
| VENISSIEUX | 166,587 | Structure absente. Aucun rejeu. |

Les cas A75 ont un QPF stocké sans la décomposition An, hn, Qg, Qm. La comparaison utilise ce QPF. Elle ne reconstitue pas la quantité de gel admissible.

## Résultats

| Cas | Structure | QPF | IA ALIZÉ | IA 2019 | Écart | Écart relatif |
|---|---|---:|---:|---:|---:|---:|
| ATHENZA_9_GB4 | 6 cm BBSG + 9 cm GB4, zpf 0,15 m, An 12, hn 0,50 m | 5,00 | 89,7 | 91,571 | +1,871 | +2,09 % |
| ATHENZA_10_GB4 | 6 cm BBSG + 10 cm GB4, zpf 0,16 m, An 12, hn 0,50 m | 5,00 | 92,8 | 94,952 | +2,152 | +2,32 % |
| A75_GB5 | 7 cm BB + 7 cm GB, zpf 0,14 m | 9,7 | 225,9 | 225,987 | +0,087 | +0,04 % |
| A75_MARCHE | 5 cm BB + 23 cm GNT, zpf 0,28 m | 8,5 | 267,3 | 267,410 | +0,110 | +0,04 % |
| A75_OPTIMISEE | 7 cm BB + 18 cm GNT, zpf 0,25 m | 10,9 | 349,0 | 350,799 | +1,799 | +0,52 % |
| MANUEL_ALIZE | 7 cm BB + 11 cm GB + 18 cm GC + 35 cm GNT, zpf 0,71 m, Qng 2,24, Qg 2,68, Qm 0,45 | 5,37 | 377,2 | 385,561 | +8,361 | +2,22 % |
| COMBRONDE_CHAUSSEE_PL | 6 cm BB + 15 cm GNT, support PF aux propriétés Sol A, zpf 0,21 m, An 12, hn 0,40 m, Qg 2,50 | 6,34 | 152,325 | 151,809 | −0,516 | −0,34 % |
| BHNS_NE0 | 6 cm BB + 8 cm GB, zpf 0,14 m, An 12, hn 0,60 m | 6,171 | 117,07 | 116,719 | −0,351 | −0,30 % |
| BHNS_NE1 | 6 cm BB + 11 cm GB, zpf 0,17 m, hn 0,56 m | 5,702 | 116,83 | 116,335 | −0,495 | −0,42 % |
| BHNS_NE2 | 6 cm BB + 12 cm GB, zpf 0,18 m, hn 0,55 m | 5,585 | 117,45 | 117,052 | −0,398 | −0,34 % |
| BHNS_NE3 | 6 cm BB + 13 cm GB, zpf 0,19 m, hn 0,53 m | 5,350 | 115,09 | 114,490 | −0,600 | −0,52 % |
| BHNS_NE4 | 6 cm BB + 14 cm GB, zpf 0,20 m, hn 0,52 m | 5,234 | 115,48 | 115,028 | −0,452 | −0,39 % |
| BHNS_NE5 | 6 cm BB + 15 cm GB, zpf 0,21 m, hn 0,51 m | 5,117 | 116,14 | 115,445 | −0,695 | −0,60 % |
| BHNS_NE6 | 6 cm BB + 8 cm GB + 8 cm GB, zpf 0,22 m, hn 0,50 m | 5,000 | 116,46 | 115,793 | −0,667 | −0,57 % |
| BHNS_NE7 | 6 cm BB + 8 cm GB + 9 cm GB, zpf 0,23 m, hn 0,49 m | 4,883 | 116,65 | 116,036 | −0,614 | −0,53 % |

## Lecture

A75_GB5 et A75_MARCHE se comparent à 0,04 %. A75_OPTIMISEE est à 0,52 %. La famille BHNS reste entre −0,30 % et −0,60 %. Combronde est à −0,34 %.

ATHENZA et le manuel Alizé restent autour de +2 %. Leurs cibles sont dans le dépôt, mais pas le calcul Alizé qui les a produites. Le même scénario 2019 reproduit A75 à 0,04 % : l'écart de 2 % n'est pas un décalage général de la discrétisation de production. Aucun coefficient n'a été ajusté pour rapprocher ces deux cibles.

## Correction retenue

Le préparateur 2019 refusait la chaussée de Combronde : le support de 40 m était nommé PF, avec les propriétés du Sol A, et n'était pas reconnu. La colonne déjà longue est maintenant conservée. Après cette correction, Combronde est comparable. Les propriétés thermiques du support n'ont pas été remplacées.
