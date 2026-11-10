# RIOM P2 — dimensionnement et critères 2019

## Modèle conventionnel et géométrie réelle

Le § 8.3.1 fixe, pour le calcul d'une chaussée souple, une couche de base de 15 cm si NE ≤ 100 000 et de 20 cm si NE > 100 000. Le dimensionnement porte ensuite sur la fondation en GNT, subdivisée par tranches de 25 cm, avec E = min(k × E précédent, Emax) depuis la plate-forme (tableaux D.1 et D.2).

Cette règle n'est pas appliquée à RIOM. NE = 365 000 donnerait une base conventionnelle de 20 cm, puis une fondation en GNT à dimensionner. La géométrie de référence reste 15 cm de GNT, module conventionnel 200 MPa, et 52 cm de mâchefer. Le drapeau `appliquee` du modèle conventionnel est faux.

La GNT est la seule couche d'assise granulaire, donc une couche de base. Le tableau D.2 donne alors E = Emax, sans progression en k. Emax vaut 600, 400 ou 200 MPa selon CG1, CG2 ou CG3. Le 200 MPa retenu coïncide avec CG3. La catégorie n'est pas saisie, et le module n'est pas recalculé.

Le mâchefer n'est pas une GNT. Il reste la couche de forme, non subdivisée, avec Eeq en hypothèse. Sa surface est la plate-forme du § 3.1.6. L'arase, à 30 MPa, est le demi-espace. Les interfaces du calcul sont continues : entre deux couches non liées, le libellé devient « aucune », sans intercalaire de glissement.

Les maxima sont ceux des trois abscisses du jumelage, pas un balayage continu. Aucune sortie Alizé indépendante n'existe dans le projet pour le sommet de GNT ni pour la surface de forme. La seule comparaison externe reste l'arase : 678,1 µdéf contre 677,9.

Les non-conformités recalculées après cette lecture sont inchangées : sommet GNT 1 179,3 µdéf, taux 168,8 % ; surface de forme 909,8 µdéf, taux 130,2 %. L'arase reste à 97,0 % et n'est pas le critère du § 8.1.

Hypothèse mécanique de référence : Eeq mâchefer = 150 MPa. Le solveur `ralab_mecanique_v1` n'est pas recalibré. εz au sommet du demi-espace (arase) = 678,1 µdéf, écart de 0,2 µdéf avec l'indice B (677,9).

## Famille

BBME3 5 cm sur GNT 15 cm, sans assise liée : chaussée souple au sens du § 3.1.11 (bitume total ≤ 12 cm, GNT totale ≥ 15 cm). Le mâchefer de 52 cm est la couche de forme. La plate-forme du § 3.1.6 est sa surface, pas l'arase.

Le § 8.3.1, utilisé pour dimensionner une chaussée souple, fixe la couche de base à 20 cm lorsque NE > 100 000 et fait porter le calcul d'épaisseur sur une fondation en GNT subdivisée. La structure étudiée reste 15 cm de GNT et 52 cm de mâchefer. Elle n'est pas redessinée.

Le module 200 MPa de la GNT est le module conventionnel de l'étude. Il coïncide avec Emax d'une GNT de catégorie CG3 en couche de base de chaussée souple (tableaux D.1 et D.2 : EGNT = Emax). La catégorie n'est pas enregistrée dans le cas. Le module n'est pas recalculé. La couche de base n'est pas subdivisée. Le mâchefer n'est pas traité comme une GNT.

## Critères εz pour NE = 365 000

Équation 28, A = 12 000 : εz,adm = 698,8 µdéf.

Le § 8.2 et le § 8.3.2 exemptent la GNT seulement si la chaussée est souple et NE ≤ 250 000. Ici la vérification est exigée. Le § 8.1 l'exige aussi à la surface de la plate-forme, quelle que soit la couche de forme.

| Point | z (mm) | Position | εz (µdéf) | Taux | Avis |
|---|---:|---|---:|---:|---|
| Sommet GNT | 50,01 | axe de roue | 1 179,3 | 168,8 % | non conforme |
| Surface de la couche de forme | 200,01 | axe de roue | 909,8 | 130,2 % | non conforme |
| Arase, demi-espace | 720,01 | centre du jumelage | 678,1 | 97,0 % | référence mécanique, pas le § 8.1 |

La déformation de 765,3 µdéf en base de GNT est encore dans la GNT (E = 200 MPa). Le point de plate-forme est 0,01 mm plus bas, dans le mâchefer (E = 150 MPa). Les deux valeurs ne sont pas interchangeables.

Faire varier Eeq de 60 à 200 MPa ne fait pas passer ces deux critères :

| Eeq (MPa) | εz arase | εz sommet GNT | Taux GNT | εz surface forme | Taux forme |
|---:|---:|---:|---:|---:|---:|
| 60 | 867,5 | 1 154,9 | 165,3 % | 1 738,2 | 248,7 % |
| 137,4 | 699,0 | 1 176,5 | 168,4 % | 974,3 | 139,4 % |
| 150 | 678,1 | 1 179,3 | 168,8 % | 909,8 | 130,2 % |
| 200 | 608,8 | 1 188,7 | 170,1 % | 719,0 | 102,9 % |

Le seuil d'environ 137,5 MPa est celui de l'arase. Il ne satisfait ni le § 8.1 ni le § 8.2. Aucun Eeq de cette plage ne les satisfait. Relever Eeq augmente légèrement l'εz en sommet de GNT.

## Fatigue du BBME3

εT calculée en base du BBME3 = 284,9 µdéf, axe de roue, z = 49,99 mm.

L'annexe D.3.4 indique que la méthode ne vérifie pas en fatigue les couches de roulement et de liaison. Le § 8.3.2 ne retient, pour une chaussée souple, que les déformations verticales. La fiche 147.10B intégrée au cas donne E = 11 728 MPa et ne donne pas ε6. Aucun forfait n'est substitué. εT admissible : non applicable. Taux de fatigue : aucun.

## Module des mâchefers

Non identifié.

Les mesures J+18 (moyenne 91,2 MPa, minimum 82, maximum 105) sont celles de la planche Dynaplaque, 500 mm de mâchefer. La feuille PLD du projet range ce type de résultat sous NF P 94-117-2 et le nomme EV2. Ce n'est pas l'essai statique NF P 94-117-1, et ce n'est pas un module d'Young de couche. Le projet ne contient ni déflexion, ni force, ni diamètre de la planche, ni loi de l'appareil, ni déplacement vertical du cœur multicouche. Sans cette loi, un calcul inverse identifierait un module par une relation choisie, notamment E = EV2 ou E = 2 × EV2. Ces relations ne sont pas appliquées.

Les corrélations CBR restent des estimations de sol fin, non validées pour un mâchefer 0/40 : à CBRi = 51,5, environ 515 MPa (10 × CBR) et 219 MPa (Powell, 1984). Ce ne sont pas des Eeq.

## Gel

IR = 115 °C·j. An = 12 reste une hypothèse. Le tableau C.9 donne A = 12 pour plusieurs sols non traités. Le mâchefer n'y figure pas. La bibliothèque thermique n'a pas de ρd, de teneur en eau ni de conductivité pour le mâchefer : ces valeurs ne sont pas inventées, et la colonne n'est pas complétée.

| Méthode | Colonne | IA (°C·j) |
|---|---|---:|
| Schéma simplifié | hn = 0,52 m, puis 5 cm de BBME et 15 cm de GNT | 58,0 |
| Moteur 1D existant | BBME + GNT + Sol A, sans les 52 cm de mâchefer | 115,6 |
| Indice B | modèle externe | 116,9 |

La proximité 115,6 / 116,9 ne valide pas l'indice B : les colonnes diffèrent. Marge externe IA − IR = 1,9 °C·j. Pas de conformité gel unique.

## VISA 03

1. **20 ans.** Retenu. NE = 365 000. Équation 28 : 698,8 µdéf.
2. **Eeq après planche.** Non identifié. Les 91,2 MPa sont une portance de planche de 500 mm. L'hypothèse de comparaison avec l'indice B reste 150 MPa. Elle ne satisfait pas les § 8.1 et 8.2.
3. **εz GNT et εT BBME.** GNT : 1 179,3 µdéf, taux 168,8 %, non conforme à l'équation 28. Surface de forme : 909,8 µdéf, taux 130,2 %, non conforme. Arase : 678,1 µdéf, 97,0 %, hors critère § 8.1. Fatigue BBME : non applicable (D.3.4).
4. **Gel.** Trois résultats, trois colonnes. An = 12 non confirmé pour le mâchefer. Marge externe 1,9 °C·j.

## Substitution de la GNT de fondation

La variante ne change pas la GNT de 15 cm. Son rôle de réglage ne retire pas le critère du § 8.2 : le matériau reste une GNT, NE = 365 000 est au-dessus de 250 000, et le libellé « réglage » ne change pas la famille souple.

### Modules estimés à partir des CBR immergés

| w (%) | CBRi | Powell (MPa) | NAASRA (MPa) | Heukelom (MPa) |
|---:|---:|---:|---:|---:|
| 15,05 | 26,3 | 142,7 | 114,9 | 263 |
| 19,49 | 47,0 | 206,8 | 153,6 | 470 |
| 21,85 | 51,5 | 219,3 | 160,8 | 515 |

Powell : E = 17,6 × CBR^0,64. NAASRA : E = 22,4 × √CBR. Heukelom : E ≈ 10 × CBR. Les trois relations décrivent des sols supports. Heukelom n'est pas retenu à ces CBR : son domaine est un sol fin de faible portance. Aucune de ces valeurs n'est un module mesuré.

150 MPa est une hypothèse de vérification. Elle est dans l'intervalle Powell (142,7 à 219,3) et proche de la valeur NAASRA au CBR 47 (153,6). La borne prudente de Powell est 142,7 MPa, au CBR 26,3.

### Planche du 28/09/2026

La base ne contient aucun essai PLD, aucune déflexion et aucun document de planche pour la demande SBA (2025-SP-D0008). Les chiffres utilisés restent ceux de la note déjà saisie : mâchefer 0/40, 500 mm, géotextile classe 7, Dynaplaque NF P 94-117-2. À J+18 : moyenne 91,2 MPa, minimum 82, maximum 105, 19/19 points ≥ 80. Ce n'est pas un EV2 statique et ce n'est pas un module d'Young.

L'inversion n'est pas faite. Il manque le diamètre réellement utilisé, la déflexion ou l'effort de chaque point, la relation de l'appareil et le module d'arase au droit de chaque point. Si la lecture est un module équivalent de demi-espace et que l'arase est plus souple que le mâchefer, le module de couche est supérieur à 82–105 MPa. Cette inégalité n'identifie pas 150 MPa.

### Plateforme renforcée

Modèle A : BBME3, GNT 15 cm à 200 MPa, mâchefer 52 cm, arase 30 MPa. C'est la représentation qui conserve la surface de forme, niveau du § 8.1.

Modèle B : les 52 cm de mâchefer et l'arase sont remplacés par un demi-espace à 80 MPa, module conventionnel d'une classe PF2qs. Ce n'est pas la lecture Dynaplaque de 91,2 MPa. À ce demi-espace, εz de plate-forme = 1 454,5 µdéf (208,1 %) et le sommet de GNT reste à 1 162,2 µdéf (166,3 %). Le modèle B n'est pas retenu.

### DCE et variante, même trafic

Admissible, équation 28 : 698,8 µdéf. Fatigue du BBME3 : non applicable. La GNT de base reste à 200 MPa. La fondation du DCE est calculée à 200 MPa. Pour un support à 150 MPa, le tableau D.2 en hypothèse CG3 donne aussi 200 MPa, car min(2 × 150, 200) = 200 et 18 cm font une seule sous-couche. CG1 et CG2 donneraient 450 et 375 MPa, donc une fondation plus raide que la base : ce profil contredit la croissance du module vers le haut. Ils ne sont pas des modules applicables.

| Structure | Eeq | εz sommet GNT base | εz sommet GNT fondation | εz surface de forme | εz arase | εT base BBME |
|---|---:|---:|---:|---:|---:|---:|
| Variante 5+15+52 | 142,7 | 1 177,7 (168,5 %) | — | 946,1 (135,4 %) | 690,0 (98,7 %) | 287,6 |
| Variante 5+15+52 | 150 | 1 179,3 (168,8 %) | — | 909,8 (130,2 %) | 678,1 (97,0 %) | 284,9 |
| Variante 5+15+52 | 219,3 | 1 191,7 (170,5 %) | — | 664,4 (95,1 %) | 586,8 (84,0 %) | 265,8 |
| DCE 5+15+18+40 | 150 | 1 187,9 (170,0 %) | 717,7 (102,7 %) | 553,5 (79,2 %) | 577,4 (82,6 %) | 273,3 |
| DCE 5+15+18+40 | 219,3 | 1 189,3 (170,2 %) | 723,4 (103,5 %) | 405,6 (58,0 %) | 519,8 (74,4 %) | 267,9 |

Les positions sont l'axe de roue pour les sommets de GNT et la surface de forme, le centre du jumelage pour l'arase. Le DCE à 150 MPa laisse aussi la GNT de base et la GNT de fondation au-dessus de 100 %. La variante améliore l'arase par rapport à une forme plus mince seulement si l'on compare les 678 µdéf aux 577 µdéf du DCE : non, le DCE a une arase moins sollicitée. La substitution augmente la déformation en surface de forme (553,5 → 909,8 µdéf à Eeq 150) et ne corrige pas le sommet de GNT.

À l'estimation Powell la plus haute (219,3 MPa), la surface de forme de la variante passe à 95,1 %, marge faible. Le sommet de GNT reste à 170,5 %. La substitution n'est pas justifiée au sens des critères obligatoires.

## CAM 0,2 et CAM 1,0

Les déformations ne dépendent pas du CAM. Seuls l'admissible, les points exigés et la base conventionnelle changent. Les épaisseurs restent 15 cm de GNT et, pour la variante, 52 cm de mâchefer.

La partie Voiries de la G2 PRO, citée dans la reprise du dossier, retient 20 ans et CAM = 0,2 pour la structure souple. Le fichier G2 PRO n'est pas dans le dossier, et le CCTP n'a pas confirmé ce CAM. La note indice B retient CAM = 1,0 comme hypothèse conservatrice de vérification. Les deux cas restent distincts.

| Cas | CAM | NE | Équation | εz,adm | Critère GNT § 8.2 | Base conventionnelle § 8.3.1 |
|---|---:|---:|---|---:|---|---|
| A, G2 PRO | 0,2 | 73 000 | 29 | 1 331,9 µdéf | non requis | 15 cm, non appliquée à la géométrie |
| B, indice B | 1,0 | 365 000 | 28 | 698,8 µdéf | requis | 20 cm, non appliquée à la géométrie |

À Eeq = 150 MPa, les déformations sont inchangées. Le taux change avec l'admissible.

| Structure | CAM | Sommet GNT base | Sommet GNT fondation | Surface de forme, § 8.1 | Arase, informatif |
|---|---:|---|---|---|---|
| Variante | 0,2 | 1 179,3 µdéf, 88,5 %, informatif | — | 909,8 µdéf, 68,3 %, favorable | 678,1 µdéf, 50,9 % |
| DCE | 0,2 | 1 187,9 µdéf, 89,2 %, informatif | 717,7 µdéf, 53,9 %, informatif | 553,5 µdéf, 41,6 %, favorable | 577,4 µdéf, 43,4 % |
| Variante | 1,0 | 1 179,3 µdéf, 168,8 %, non conforme | — | 909,8 µdéf, 130,2 %, non conforme | 678,1 µdéf, 97,0 % |
| DCE | 1,0 | 1 187,9 µdéf, 170,0 %, non conforme | 717,7 µdéf, 102,7 %, non conforme | 553,5 µdéf, 79,2 %, favorable | 577,4 µdéf, 82,6 % |

Avec CAM = 0,2, les bornes Powell 142,7 et 219,3 MPa laissent aussi la surface de forme favorable. Avec CAM = 1,0, le sommet de GNT reste non conforme à ces deux bornes. À 219,3 MPa, la surface de forme de la variante passe à 95,1 %, marge faible, sans effacer le dépassement de GNT.

Le plan 05.PL.07 et la note NT0002 §2.2 prescrivent 15 cm de GNT 0/31,5 en couche de base, plus 18 cm de fondation. Aucun article de CCTP sur l'épaisseur de mise en œuvre n'est dans le dossier. La base conventionnelle de 20 cm du cas B n'est pas appliquée.

## Finalisation : module minimal, portances, gel

La géométrie vérifiée reste 5 cm de BBME3, 15 cm de GNT 0/31,5 et 52 cm de mâchefers. Le PDF `G2 PRO-ind0.pdf` n'est pas dans l'arborescence RaLab. Les données utilisées sont celles des pages 42 à 44 du dossier E25jpe5854B : 30 à 50 PL/j, 20 ans, croissance nulle, CAM = 0,2 pour la chaussée souple, PST2/AR1, IR = 115 °C·j, support très gélif, mâchefers admis en couche de forme. L'IA de 133 °C·j est celle de la structure de référence en enrobé de la G2 PRO. Elle n'est pas recalculée comme IA de la variante.

### Scénario principal, CAM = 0,2

NE = 73 000. Équation 29. Admissible 1 331,9 µdéf à la surface de la plateforme. À Eeq = 150 MPa, hypothèse et non mesure, la surface de forme est à 909,8 µdéf, taux 68,3 %. Le sommet de GNT, 1 179,3 µdéf, n'est pas un critère exigé à ce NE.

La recherche dichotomique du moteur donne un module minimal de **89,7 MPa** pour que cette surface passe sous 1 331,9 µdéf. Ce seuil n'est pas un module mesuré et n'est pas un rétrocalcul de la Dynaplaque. Les estimations Powell, 142,7 à 219,3 MPa, et NAASRA, 114,9 à 160,8 MPa, sont au-dessus de ce seuil. Heukelom n'est pas retenu.

### Sensibilité, CAM = 1,0

NE = 365 000. Équation 28. Admissible 698,8 µdéf. À 150 MPa, le sommet de GNT est à 168,8 % et la surface de forme à 130,2 %. Les deux critères sont exigés. La variante n'est pas justifiée dans ce scénario.

### Portances

Le classeur `SBA_Riom_Portances.xlsx` contient 19 points et six campagnes. À J+18, la moyenne recalculée est 91,2 MPa, le minimum 82, le maximum 105, et 19 points sur 19 sont au moins à 80 MPa. Ces chiffres, une fois arrondis, sont ceux de la note. Le classeur reste de provenance non vérifiée : le tableau `SBA Comparatif portances.xlsx`, le rapport original et le classeur de simulation ne sont pas dans RaLab. Aucune validation de chantier n'est autorisée. Une série simulée ne peut pas être validée.

### Gel

Les mâchefers sont pris en F6. Sans essai de gonflement, la classe indicative est SGp, pente pp = 0,4 mm/(°C·h)^0,5. Ils ne sont pas classés SGn : Qng = 0. Le support est SGt, pg > 1. QM = 0 selon le §6.2.1.5, la structure n'ayant que 5 cm de couche liée.

L'équation 14 est appliquée à la couche SGp elle-même. Un appel précédent posait hp = 0 et Ap = 0, ce qui donnait Qg = 0 et une IA simplifiée de 12,6 °C·j. Cette valeur n'est pas conservée : elle ignorait les 52 cm. La protection vaut Ap·hp²/(hp+0,10). Avec le coefficient Ap = 12 des exemples déjà codés, ce n'est pas une mesure sur le mâchefer, la protection à 0,52 m vaut 5,23 et dépasse le plafond min(4, 1/pp) = 2,5. Qg vaut donc 2,5. Le même plafond est atteint pour tout Ap ≥ 5,73. L'annexe C.3.3 n'est pas dans le dépôt ; aucun coefficient propre au mâchefer n'est inventé. L'équation 13, qui donnerait 0 sur le support SGt, n'est pas substituée à l'équation 14.

| hp (m) | Protection | Qg |
|---:|---:|---:|
| 0 | 0 | 0 |
| 0,20 | 1,60 | 1,60 |
| 0,40 | 3,84 | 2,50 |
| 0,52 | 5,23 | 2,50 |

QPF = Qng + Qg + QM = 2,5. Les 52 cm sont dans cette quantité, et seulement là. La colonne thermique au-dessus de la plateforme est 5 cm de BBME et 15 cm de GNT. Le support très gélif est placé juste sous z = 0,20 m dans le modèle 1D. Les 52 cm ne sont pas remis dans le maillage.

La méthode simplifiée, avec les coefficients du tableau G.10, donne It = 6,25 °C·j, h = 0,20 m, a = 0,8, b = 9, IS = 9,05 °C·j et IA = 22,9 °C·j. Le modèle 1D, sur la même plateforme et le même QPF, donne IS = 30,4 °C·j et IA = 53,4 °C·j. L'écart vient de la méthode : la formule simplifiée est une borne distincte du calcul de Fourier. Aucune des deux n'atteint IR = 115.

Pour atteindre IA = 115 °C·j avec cette colonne 1D, il faudrait QPF = 5,21. Le QPF retenu est 2,5. Au-delà d'environ 0,28 m, le plafond de l'équation 14 maintient Qg à 2,5 : épaissir encore la couche SGp ne relève pas QPF. Placer le contrôle à 0,72 m, sous une analogie GNT des mâchefers, tout en gardant QPF = 2,5, donnerait 213 °C·j. Ce placement compte la forme deux fois et n'est pas retenu. Le classement SGn avec An = 12 donnerait QPF = 5,23 et IA = 115,6 °C·j sur la colonne corrigée. Il n'est pas justifié et n'est pas retenu.

La G2 PRO est traitée de la même façon. La plateforme est à 0,38 m. Les 40 cm de GNT de forme ne sont pas une classe GTR. Les compter en SGn avec An = 12 est l'hypothèse du tableau C.9 pour des sols non traités, pas une lecture du PDF. QPF = 3,84. La colonne 1D est les 38 cm de chaussée, puis le sol. IA = 139,7 °C·j. L'annonce de la G2 est 133. L'écart restant est +6,7 °C·j. Le pas de temps et le modèle de capacité H.1 ne le déplacent pas. Remettre les 40 cm sous la plateforme tout en les laissant dans QPF redonnait 101,6 °C·j. Descendre le contrôle à 0,78 m gonfle l'indice à 316 °C·j. Le solveur n'est pas calé sur 133. L'écart de 5 % est hors de la bande de qualification du moteur. Les rejeux indépendants restent ceux de la batterie : Combronde à −0,85 %, qualifié, et Athenza à +1,74 %, à analyser.

### Clôture du classement

Sans essai NF P 98-234-2, le F6 reste en SGp indicatif, p = 0,4, et QPF = 2,5. Le texte de l'annexe C.3.1.5 n'est pas dans le dépôt. Aucune pente de gonflement, classe mesurée ou condition de maturation VERNEA n'y est non plus. La planche du 28 septembre 2026 est une portance.

La limite favorable d'un SGp mesuré, p ≤ 0,25, donne QPF = 4. L'IA simplifiée est 39,1 °C·j et l'IA 1D est 84,9 °C·j. Les deux restent sous 115. Ce cas n'est pas retenu : la pente 0,25 n'est pas mesurée.

En SGn, le seuil numérique est An = 11,95, QPF = 5,21, IA = 115,0 °C·j. An = 11 donne 104,2 °C·j. An = 12 donne 115,6 °C·j, soit 0,6 °C·j de marge. An = 13 et 14 donnent 127,5 et 140,0 °C·j. Seul An = 12 est le coefficient déjà cité du tableau C.9, et le mâchefer n'y figure pas. La bande de qualification à 1 % vaut 1,2 °C·j sur un indice de 115. La marge de 0,6 °C·j est à l'intérieur de cette bande, et l'écart G2 PRO reste de +6,7 °C·j, soit 5 %. Aucune conclusion favorable n'est défendue.

### Conformité

La variante n'est pas déclarée conforme. Le critère de plateforme du CAM = 0,2 est satisfait pour un module d'au moins 89,7 MPa, donc pour l'hypothèse 150 MPa, mais ce module n'est pas mesuré. Le gel en classe SGp indicative ne couvre pas l'hiver de référence. Le scénario CAM = 1,0 dépasse la GNT et la plateforme.

## Fichiers

- `app/services/alize_familles.py` — famille, exemption à 250 000, taux § 8.1 et § 8.2
- `app/services/alize_mecanique.py` — point `surface_plateforme`, sans changer `epsZ_calc`
- `app/services/alize_reglementaire.py` — statut de fatigue, roulement non applicable
- `app/services/alize_riom_planche.py` — critères, estimations CBR (Powell, NAASRA, Heukelom) et réponse VISA
- `app/services/alize_riom_substitution.py` — comparaison DCE / variante et demi-espace PF2qs
- `app/services/alize_riom_verification.py` — module minimal, contrôle des portances, cas de gel
- `app/services/alize_sensibilite.py` — recherche du plus petit module sous un seuil
- `tests/test_alize_familles.py`
- `tests/test_alize_riom_substitution.py`
- `tests/test_alize_riom_verification.py`

Tests exécutés : `test_alize_familles.py`, `test_alize_riom_p2.py`, `test_alize_riom_planche.py`, `test_nf_p98_086_2019_reglementaire.py` — 80 passés.

Non développé : calcul inverse de plaque, déplacement vertical, propriétés thermiques du mâchefer. Les données ou les caractéristiques matériau manquent.
