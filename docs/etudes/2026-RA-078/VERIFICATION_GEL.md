# 2026-RA-078 — lecture au gel des structures de 68 cm

Cette lecture utilise le moteur de gel existant. Elle ne modifie pas le calcul `2026-CALC-AL-0143`. Elle n'est pas une note technique et elle ne retient aucune structure. La vérification est non concluante : le sens du résultat change avec la classe de gel du sol et avec le traitement thermique du réservoir.

## Indice de référence

L'objectif demandé est l'hiver rigoureux non exceptionnel, c'est-à-dire l'hiver décennal au sens du §7.1.4 de la NF P 98-086:2019.

La bibliothèque FD P 98-087:2026 du moteur est vide. Aucune valeur 1991-2021 n'y est importée. Le tableau B.9 de la NF P 98-086:2019, période 1951-1997, donne pour la station de Vichy, département 03 :

- hiver rigoureux non exceptionnel : IR = 115 °C.j ;
- hiver exceptionnel : 250 °C.j, gardé en sensibilité.

La station synoptique correspondante est Vichy-Charmeil, indicatif Météo-France 03060001, altitude 249 m, à une quinzaine de kilomètres de Gannat. Le tableau B.9 la retient comme station du département. Une station GANNAT est recensée à 347 m depuis 1949. Son indice de gel n'a pas été recalculé. Le lotissement est plus haut que Vichy-Charmeil. Aucune correction d'altitude n'est appliquée. L'indice 115 est celui du tableau B.9. Il coïncide avec un indice contractuel d'un autre projet, qui n'est pas repris.

Les degrés-jours de chauffage ne sont pas un indice de gel de chaussée.

## Sol support

Le sol documenté est une argile A3m, VBS 6,7, IPI 5,2 à 5,5, en PST1-AR1 susceptible de passer en PST0-AR0, fortement sensible à l'eau. Ces données décrivent la nature et l'état hydrique. Elles ne sont pas un essai de gonflement.

Sans essai NF P 98-234-2, le tableau C.5 donne pour un (C1)A3 une classe indicative SGp et une pente p = 0,4 mm/(°C.h)^0,5. En configuration b, l'équation 13 donne Qg = 1/p = 2,5 (°C.j)^0,5. Cette pente est indicative.

Le scénario conservateur, distinct du tableau C.5, retient une classe SGt et p > 1, donc Qg = 0. Il n'est pas mesuré.

Il n'y a pas de couche non gélive de PST ni de forme. hn = 0 m et Qng = 0. Le coefficient An = 12 (°C.j)^0,5/m du tableau C.9 concerne une grave non traitée non gélive. Il n'agit que si une telle couche est ajoutée. Les couches liées font 4 cm. Le §6.2.1.5 donne QM = 0. La quantité admissible au niveau de la plate-forme est donc QPF = Qg.

Le prolongement thermique du modèle numérique est le sol A du tableau D.16, sur 40 m, comme le prévoit le §6.2.2. Ce sol de calcul ne qualifie pas l'argile A3.

## Propriétés thermiques

Le tableau D.16 et le tableau H.2 n'ont pas de ligne BBDr, ni de ligne pour la GNT sableuse perméable 0/20, ni de ligne pour le matériau réservoir. L'inférence automatique reconnaît le BBDr par le préfixe BB et laisse le réservoir hors tableau.

Les lectures chiffrées utilisent des hypothèses explicites :

- BBDr : ligne BB, ρd = 2 350 kg/m³, w = 1 %, λ = 2,0 / 2,1 W/(m.K), aG = 0,8, bG = 6. Assimilation signalée.
- GNT perméable : ligne GNT, ρd = 2 200 kg/m³, w = 4 %, λ = 1,8 / 2,0, aG = 0,8, bG = 10. La teneur en eau n'est pas mesurée sur le 0/20.
- Réservoir sans ligne : la couche est ignorée par la méthode H.9.
- Réservoir avec la ligne GNT : hypothèse de calcul, pas une identification du matériau.
- Réservoir saturé : porosité documentaire G5 de 30 % et masse volumique des grains de 2 650 kg/m³, d'où ρd = 1 855 kg/m³ et w = 16,17 %. Les conductivités restent celles de la ligne GNT. L'écart numérique vient de la chaleur latente. La porosité de 30 % reste l'hypothèse de stockage du complément G5.

## Lectures

IR = 115 °C.j. Le rapport est IA/IR. La marge est IA − IR, en °C.j.

| Lecture | V0 24/40 | V1 29/35 | V2 34/30 | V3 39/25 |
|---|---:|---:|---:|---:|
| H.9, réservoir hors tableau | 56,41 ; 0,49 ; −58,59 | 66,70 ; 0,58 ; −48,30 | 78,01 ; 0,68 ; −36,99 | 90,36 ; 0,79 ; −24,64 |
| H.9, réservoir sur la ligne GNT, Qg = 2,5 | 167,50 ; 1,46 ; +52,50 | identique | identique | identique |
| H.9, même ligne, scénario Qg = 0 | 72,99 ; 0,63 ; −42,01 | identique | identique | identique |
| Modèle 1D, propriétés GNT identiques | 207,31 ; 1,80 ; +92,31 | non calculé | non calculé | 207,31 ; 1,80 ; +92,31 |
| Modèle 1D, réservoir à w = 16,17 % | 335,33 ; 2,92 ; +220,33 | non calculé | non calculé | 302,38 ; 2,63 ; +187,38 |

La méthode H.9 ne distingue pas les quatre structures lorsque le réservoir reçoit les mêmes coefficients que la GNT : l'épaisseur totale et les coefficients sont les mêmes. Elle les distingue seulement si le réservoir est ignoré. Dans ce cas, aucune ne couvre l'indice 115.

Le modèle 1D donne le même indice aux deux structures lorsque les propriétés sont identiques. Avec le réservoir plus humide, l'indice passe de 335 °C.j pour 40 cm de réservoir à 302 °C.j pour 25 cm. Réduire le réservoir au profit de la GNT diminue alors la protection thermique. Au moment où la quantité admissible atteint la plate-forme, le front calculé est à 0,78 m, soit une dizaine de centimètres sous la structure de 68 cm. Cette profondeur correspond à une quantité Qg positive. Elle n'est pas une profondeur d'arrêt mesurée.

L'hiver exceptionnel de 250 °C.j reste au-dessus des lectures H.9 et de la lecture 1D à propriétés identiques. Il passe sous les deux lectures 1D du réservoir saturé. Cet hiver n'est pas l'objectif retenu.

## Couverture complémentaire

La formule de l'équation 14 n'est pas rejouée. Qg de la configuration b est conservé, et seule la protection Qng d'une couche non gélive, An = 12, est ajoutée. Aucune couche n'est introduite dans la structure.

- Réservoir hors tableau, structure V0 : 30 cm portent Qng à 2,70 et l'indice H.9 à 125,84, marge +10,84.
- Scénario Qg = 0 et ligne GNT : 20 cm portent Qng à 1,60 et l'indice H.9 à 128,57, marge +13,57.
- Classe indicative et ligne GNT : la couverture complémentaire est nulle pour l'indice 115.

## Comparaison mécanique, hydraulique et thermique

Les taux mécaniques sont ceux de la comparaison déjà archivée, au CAM 0,5 et au CAM 1,0. Le stockage à 30 % est la porosité documentaire du complément G5 appliquée au seul réservoir.

| | V0 | V1 | V2 | V3 |
|---|---:|---:|---:|---:|
| GNT / réservoir | 24 / 40 cm | 29 / 35 cm | 34 / 30 cm | 39 / 25 cm |
| εz en tête de sol | 1 489,23 | 1 466,24 | 1 444,84 | 1 424,44 |
| CAM 0,5 | 82,19 % | 80,93 % | 79,74 % | 78,62 % |
| CAM 1,0 | 95,87 % | 94,39 % | 93,01 % | 91,70 % |
| Volume géométrique du réservoir | 1 064,0 m³ | 931,0 m³ | 798,0 m³ | 665,0 m³ |
| Stockage à 30 % | 319,2 m³ | 279,3 m³ | 239,4 m³ | 199,5 m³ |
| Gel H.9 si le réservoir est qualifié comme une GNT | couvert pour 115 | couvert | couvert | couvert |
| Gel H.9 si le réservoir reste hors tableau | non couvert | non couvert | non couvert | non couvert |
| Gel 1D si le réservoir est plus humide | 335 °C.j | — | — | 302 °C.j |

Le classement mécanique favorise la structure la plus riche en GNT. Le stockage et, dans l'hypothèse humide, la protection thermique favorisent le réservoir le plus épais. Le gel ne départage pas les quatre structures tant que le réservoir n'a pas de propriétés propres.

## Verdict

La vérification au gel n'est pas concluante. Aucune structure n'est retenue, et aucune fiche nouvelle n'est créée.

Les paramètres qui bloquent la conclusion sont :

- la pente de gonflement au gel du sol A3, essai NF P 98-234-2 ;
- les masses volumiques, teneurs en eau et conductivités du BBDr, de la GNT perméable et du réservoir, y compris à saturation temporaire ;
- l'indice HRNE calculé sur la station GANNAT, ou importé dans la bibliothèque FD P 98-087 pour le département 03, afin de situer le tableau B.9 de Vichy par rapport à l'altitude du site.

Tant que la pente mesurée reste inconnue, les deux lectures H.9 encadrent le résultat : 167,50 °C.j avec la classe indicative, 72,99 °C.j avec le scénario conservateur. Seule la première couvre l'indice 115, et seulement si le réservoir est introduit avec la ligne thermique de la GNT.
