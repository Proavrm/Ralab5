# 2026-RA-078 — finalisation du dimensionnement BBDr

Proposition mécanique pour transmission au demandeur, sous réserve de validation du RST. Ce n'est pas une note technique et ce n'est pas une étude de prix. Aucune fiche de calcul supplémentaire n'est créée. Les phases précédentes restent dans le dossier de l'affaire.

Les taux ci-dessous comparent la déformation élastique verticale en tête de sol à l'admissible de l'équation 29. La structure est non classée : les granulats drainants ne sont pas reconnus comme matériaux non liés, et ils n'ont pas été renommés. Ce taux n'est pas un verdict de plate-forme. L'objectif de 90 % sur le CAM 0,5 est un objectif de robustesse du RST. Le scénario N = 43 200 est une lecture distincte.

Trafic : 5 PL/j/sens, 20 ans, croissance 0 %. NPL = 36 500. NE CAM 0,5 = 18 250. NE CAM 1,0 = 36 500. Admissibles : 1 811,8 µdéf, 1 553,4 µdéf et 1 496,4 µdéf. Surface 2 660 m². Interface sous le BBDr : semi-collée. Contact entre granulats : continu, sans intercalaire fictif. Module du BBDr : 3 000 MPa à 15 °C et 10 Hz, valeur de bibliothèque ALIZÉ-LCPC v1.5 page 31 et tableau D.10. La fiche Hydrovia 24DTL0221-04 du 08/05/2024, BBDr 1 0/6, BBDr 6 roul 50/70, ne contient pas de module mesuré. Les cases de rigidité et de fatigue y sont vides. L'appellation BBDr 6 désigne D = 6,3 mm.

Épaisseur du BBDr 0/6 : la pratique associée à la NF EN 13108-7 retient une épaisseur moyenne de 3 à 4 cm, et 2 cm au minimum en tout point. 4 cm est compatible. 5 cm et 6 cm ont été calculés dans la grille et ne sont pas retenus.

Les 180 résultats déjà archivés pour un BBDr de 6 cm, sans couche de forme, sont reproduits à l'identique. La grille complémentaire compte 1 620 calculs, sans échec.

## Trois structures candidates

Toutes sont en BBDr 4 cm et réservoir 40 cm, sans couche de forme. Le couple retenu garde les deux modules au plus à 200 MPa, respecte 90 % sur le CAM 0,5 et 100 % sur le CAM 1,0, puis évite de demander le module le plus élevé au réservoir.

| Rôle | Sol | BBDr | Base perméable | Réservoir | Forme | Total | Modules retenus | CAM 0,5 | CAM 1,0 | N = 43 200 |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| Optimisée | 20 MPa | 4 cm | 15 cm | 40 cm | 0 | 59 cm | réservoir 100 MPa, base 150 MPa | 80,5 % | 93,9 % | 97,4 % |
| Intermédiaire | 15 MPa | 4 cm | 20 cm | 40 cm | 0 | 64 cm | réservoir 100 MPa, base 100 MPa | 85,7 % | 100,0 % | 103,8 % |
| Robuste, recommandée | 10 MPa | 4 cm | 24 cm | 40 cm | 0 | 68 cm | réservoir 100 MPa, base 150 MPa | 82,2 % | 95,9 % | 99,5 % |

Autres couples minimaux, même géométrie :

- Sol 20 MPa : réservoir 150 / base 100 (74,5 % et 86,9 %) ; réservoir 75 / base 200 (83,9 % et 97,8 %).
- Sol 15 MPa : réservoir 75 / base 200 (81,3 % et 94,8 %, N = 98,4 %). Le couple retenu 100 / 100 place le CAM 1,0 à 99,96 % et le scénario N = 43 200 à 103,8 %.
- Sol 10 MPa : réservoir 150 / base 100 (77,1 % et 89,9 %) ; réservoir 75 / base 200 (84,8 % et 98,9 %).

La structure recommandée pour le message au demandeur est la structure robuste. Le module de Young du sol n'est pas mesuré. Les études décrivent une argile colluviale A3m, une PST1-AR1 pouvant passer en PST0-AR0. Retenir la structure de 20 MPa supposerait ce module acquis. La réduction à 15 MPa ou à 20 MPa reste possible si ce module de Young est démontré, sans conversion d'un EV2.

La déformation horizontale en base de BBDr est calculée. Elle ne constitue pas un critère de fatigue : la couche est une couche de roulement, annexe D.3.4, et la fiche produit ne fournit ni ε6 ni pente de fatigue.

## Plate-forme et suppression de la couche de forme

Le calcul utilise le module de Young du demi-espace, 10, 15 ou 20 MPa. Ce n'est pas l'EV2 d'arase, ni l'EV2 en tête de plate-forme, ni la portance de mise en œuvre du BBDr. Aucune conversion n'est faite.

Le moteur ne justifie pas une classe de plate-forme. La famille reste non classée. Sans couche nommée couche de forme, son critère de plate-forme se confond avec la déformation du sol. Cette valeur n'est pas relue comme une classe PF.

La suppression de la couche de forme est un résultat élastique des trois structures ci-dessus. Elle suppose que le réservoir et la base atteignent les modules du couple retenu, et qu'une planche d'essai montre que ces couches peuvent être répandues et compactées sur l'arase réelle. Si l'arase est en PST0, ou en PST1 dégradée par l'eau, la planche peut imposer une forme alors que le modèle élastique n'en demande pas.

Contrôles proposés, distincts les uns des autres :

- EV2 à l'arase du sol, avant le réservoir.
- EV2 en tête de base perméable, avant le BBDr. C'est la plate-forme de mise en œuvre de l'enrobé.
- Planche d'essai : stabilité du réservoir et de la base sous le finisseur, propreté, couche d'accrochage, perméabilité du BBDr au drainomètre, et modules réellement obtenus. Les EV2 mesurés ne sont pas transformés en modules de Young.

Une forme complémentaire de 10 cm à 200 MPa, hypothèse déjà utilisée et non mesurée, permettrait sur un sol de 10 MPa un BBDr 4 cm, une base de 20 cm, un réservoir à 50 MPa et une base à 100 MPa, avec un taux CAM 0,5 de 79,4 %. Cette variante reporte l'exigence sur la forme. Elle n'est pas retenue.

## Gel

La vérification ne peut pas être achevée. Le moteur s'arrête sans An ni hn, et aucune valeur n'est inventée. Il manque aussi l'indice de gel de référence du projet pour un hiver rigoureux non exceptionnel, à confirmer comme exigence du projet, les propriétés thermiques propres au BBDr, au réservoir et à la base, ainsi que Qg et Qm s'ils existent. Le tableau D.16 assimilerait le BBDr à un BB dense : cette assimilation n'est pas utilisée. L'indice de Riom n'est pas repris. Les études géotechniques ne sont pas versées dans le dossier, donc An, hn et l'indice local n'y sont pas lus.

Conséquence : les épaisseurs proposées ne sont pas une couverture hors gel. Si l'argile A3m est gélive, la couverture pourra devoir être augmentée lorsque An, hn et l'indice HRNE seront connus. La proposition reste mécanique.

## Réserves hydrauliques et géotechniques

La fiche Hydrovia ne donne pas de perméabilité. Les vides et la perméabilité du réservoir et de la base ne sont pas connus. Les porosités de 30 % et de 49,6 % des études antérieures ne sont pas reportées sur ces matériaux. Le volume géométrique n'est pas un volume stockable. La continuité hydraulique depuis le BBDr jusqu'au réservoir n'est pas démontrée. Le G5 reste la référence hydraulique. La stabilité du drain, la circulation de chantier et le comportement à l'état saturé restent à vérifier sur la planche d'essai.
