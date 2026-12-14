# 2026-RA-078 — échange entre le réservoir et la GNT perméable

Comparaison à partir du calcul `2026-CALC-AL-0143`, identifiant 144. Aucune nouvelle fiche n'est créée. Le moteur n'est pas modifié. Il n'y a pas de couche de forme, pas de note technique et pas d'étude de prix.

Hypothèses conservées : BBDr 4 cm à 3 000 MPa, GNT perméable 0/20 à 150 MPa, réservoir à 100 MPa, sol à 10 MPa, interfaces du calcul 144. Le rappel de la géométrie 24 / 40 redonne 1 489,23 µdéf et 82,19 % en CAM 0,5. Nommer la base « GNT permeable 0/20 » ne change pas cette déformation. La structure devient « souple » dès que la GNT atteint 15 cm, parce que le moteur reconnaît alors une GNT. Le réservoir, laissé en famille drainant, n'est toujours pas reconnu non lié. Le point lu reste le sommet du sol. Ce n'est pas une conformité de plate-forme.

Le plafond de sous-couche codé est 25 cm. Deux passes de 20 cm à 100 MPa donnent la même déformation qu'une couche unique de 40 cm. La progression D.1 depuis le sol de 10 MPa produirait, pour un CG3, 20 MPa puis 40 MPa. Elle ne produit pas les 100 MPa retenus. Elle n'est pas substituée au calcul. Le rapport 150 / 100 = 1,5 reste inférieur au coefficient 2 du CG3. Le rapport 100 / 10 = 10 le dépasse.

Une passe de GNT 0/20 est décrite entre 10 cm, ordre de grandeur de 5×D, et 25 cm, plafond codé. La découpe automatique 25 cm + reliquat n'est pas une passe lorsque le reliquat est de 4 ou 5 cm. Les passes citées sont les passes égales qui respectent cet intervalle.

## Épaisseur totale de 68 cm

| BBDr | GNT | Réservoir | εz sol | CAM 0,5 | CAM 1,0 | Passes GNT | Passes réservoir | Volume géométrique | Stockage à 30 % |
|---:|---:|---:|---:|---:|---:|---|---|---:|---:|
| 4 | 24 | 40 | 1 489,23 | 82,19 % | 95,87 % | 24 cm | 20 + 20 cm | 1 064,0 m³ | 319,2 m³ |
| 4 | 29 | 35 | 1 466,24 | 80,93 % | 94,39 % | 14,5 + 14,5 cm | 17,5 + 17,5 cm | 931,0 m³ | 279,3 m³ |
| 4 | 34 | 30 | 1 444,84 | 79,74 % | 93,01 % | 17 + 17 cm | 15 + 15 cm | 798,0 m³ | 239,4 m³ |
| 4 | 39 | 25 | 1 424,44 | 78,62 % | 91,70 % | 19,5 + 19,5 cm | 25 cm | 665,0 m³ | 199,5 m³ |

Le stockage à 30 % reprend la porosité documentaire du complément G5. Il ne compte que le réservoir. Les vides de la GNT ne sont pas ajoutés. Cette porosité n'est pas une mesure du matériau mis en œuvre. La réduction du réservoir reste soumise à la validation hydraulique.

## Réduction de l'épaisseur totale

Le premier pas de 5 cm porte le total à 63 cm.

| GNT | Réservoir | Total | CAM 0,5 | CAM 1,0 |
|---:|---:|---:|---:|---:|
| 19 | 40 | 63 | 94,23 % | 109,90 % |
| 24 | 35 | 63 | 92,58 % | 107,99 % |
| 29 | 30 | 63 | 91,08 % | 106,23 % |
| 34 | 25 | 63 | 89,67 % | 104,59 % |

Seule la dernière ligne reste sous l'objectif RST de 90 % sur le CAM 0,5. Son CAM 1,0 dépasse 100 %. Les totaux de 58 cm et moins dépassent 100 % dès le CAM 0,5. Une GNT de 9 cm ou de 4 cm n'est pas une passe de mise en œuvre d'un 0/20.

## Proposition au RST

La structure du calcul 144 reste la référence à transmettre. L'échange le plus favorable à épaisseur totale constante, 39 cm de GNT et 25 cm de réservoir, gagne 3,6 points sur le CAM 0,5 et retire 119,7 m³ au stockage documentaire. Il ne justifie pas, à lui seul, de réduire le réservoir. Aucune structure plus mince ne conserve à la fois le CAM 0,5 sous 90 % et le CAM 1,0 sous 100 %. Aucune fiche nouvelle n'est ouverte avant le choix du RST.
