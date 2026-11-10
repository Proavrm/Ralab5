# Audit contradictoire — note 2025-RA-008-D0054-NT0002, indice B

Matrice de contrôle lue : `C:\Users\marco\Downloads\RIOM_P2_Audit_Indice_B_2026-11-07.md`, document de travail du 07/11/2026, non émis et non substitué à la note visée.

Cas archivé : `RIOM_P2_INDICE_B_ORIGINAL`. Géométrie figée : 5 cm BBME3 0/10, 15 cm GNT 0/31,5, 52 cm de mâchefers VERNEA 0/40 sur géotextile, arase PST2/AR1 à 30 MPa. Aucun indice C. Aucune épaisseur modifiée. Le solveur n'a pas été recalé.

## Statut documentaire

La matrice de contrôle rapporte que la fiche VISA n° 03 OCE du 30/09/2026 classe la note en VAR, visa accepté sous réserve, avec quatre observations. Cette fiche n'est pas dans RaLab : le statut est celui cité par la matrice, pas une relecture du visa original. Aucune pièce postérieure n'est présumée.

La même matrice signale deux projets `Indice_C_Calculs_Verifies_VISA03.docx` et `Indice_C_Projet_Reponse_VISA03.docx`. Ils ne sont ni dans RaLab ni dans les téléchargements. Ils ne doivent pas être émis : la matrice indique qu'ils conservent CAM = 1,0 et IA = 116,9 comme favorables, sans les contrôles ajoutés depuis. Ce ne sont pas des preuves de conformité.

## Matrice de divergences

| Référence | Hypothèse initiale | Résultat indice B | Recalcul RaLab | Écart | Explication | Conséquence |
|---|---|---|---|---|---|---|
| Trafic | 50 PL/j, 20 ans, CAM = 1,0, hypothèse d'échange MOE | NE = 365 000, équation 28, 698,8 µdéf | G2 PRO p. 42 : 30 à 50 PL/j, 20 ans, croissance 0, CAM = 0,2, équation 29, 1 331,9 µdéf | hypothèses distinctes | Aucune pièce lue n'impose contractuellement 1,0. Le CCTP ne prescrit pas non plus 0,2 | Les deux scénarios restent côte à côte |
| εz arase, Eeq = 150 | modules 11 728 / 200 / 150 / 30 MPa | 677,9 µdéf | 678,07 µdéf, z = 720,01 mm, centre de jumelage | +0,17 µdéf | Reproduction locale | Calcul reproduit. Ne valide pas tous les critères |
| Seuil Eeq historique | εz d'arase = 698,8 µdéf, CAM = 1,0 | 137,4 MPa | 137,52 MPa sur l'arase | +0,12 MPa | Autre seuil : 89,7 MPa en surface de forme, CAM = 0,2 | Deux points, deux critères. Aucun Eeq mesuré |
| εz sommet GNT | non conclu dans la synthèse B | — | 1 179,32 µdéf, z = 50,01 mm, axe de roue | 168,8 % de 698,8 | Exigé au CAM = 1,0, NE > 250 000 | Vérification complémentaire défavorable sous ces hypothèses |
| εz surface de forme | non conclu dans la synthèse B | — | 909,77 µdéf, z = 200,01 mm, axe de roue | 130,2 % au CAM = 1,0 ; 68,3 % au CAM = 0,2 | § 8.1 | Favorable seulement pour ce critère, à CAM = 0,2 et Eeq = 150 MPa |
| εT BBME3 | observation du visa | — | 284,91 µdéf, z = 49,99 mm, axe de roue | pas d'admissible | Annexe D.3.4 : fatigue du roulement non exigée | Sortie informative, réponse explicite, pas un champ vide |
| Gel SGn | An = 12, hn = 0,52 m, Qg = QM = 0 | QPF = 5,234, IA = 116,9 °C·j | QPF = 5,234. Profil historique 115,59. Scénario §6.2.2 le plus fin stable 116,77 | −0,13 °C·j sur le calcul le plus fin | Extrapolation 116,83 à 116,89, ordre non unique. Pas une erreur démontrée | An = 12 reste une hypothèse. Pas de conformité |
| Gel F6/SGp | rapports de laboratoire en F6 ; sans essai, SGp indicatif, p = 0,4 | non retenu par la note | QPF = 2,5, IA 1D = 53,4 °C·j | autre règle | CBR et Dynaplaque ne classent pas la gélivité | Pièce manquante : essai NF P 98-234-2. Ne remplace pas l'analyse historique par substitution |
| G2 PRO | structure 5+15+18+40 cm de GNT, pas la variante | IA = 133 °C·j | 139,7 sur le profil historique ; 142,2 sur le §6.2.2 | +6,7 puis +9,2 °C·j | Hypothèses du PDF incomplètes. Solveur non calé | Référence externe |
| Planche | note orientée EV1/EV2 statiques | statistiques 82 à 105 MPa, moyenne 91,2 | épaisseur de planche 0,50 m, pas 0,52 m ; provenance non vérifiée | pas d'Eeq | Dynaplaque NF P 94-117-2, portance dynamique | Série non attestée tant que le rapport original n'est pas concilié. Un fichier de simulation ne vaut pas une mesure |

## Note d'audit interne

- **Calcul original reproduit.** NE = 365 000, εz d'arase 678,07 µdéf, admissible 698,8 µdéf, seuil d'arase 137,52 MPa.
- **Valeur documentaire non reproduite.** IA = 116,9 °C·j. La formule simplifiée donne 57,96 °C·j. Le modèle 1D, même QPF, plateforme à 0,20 m, donne 115,59 °C·j.
- **Hypothèse.** CAM = 1,0 comme choix d'échange MOE. SGn et An = 12. Eeq = 150 MPa. La mention d'un coefficient conservateur n'est pas une preuve d'essai.
- **Erreur démontrée.** Aucune dans l'arithmétique reproduite. La matrice et le recalcul ne transforment pas un écart d'hypothèse en faute de la note.
- **Vérification normative complémentaire.** CAM = 1,0 : GNT et surface de forme au-dessus de l'équation 28. CAM = 0,2 : surface de forme à 68,3 %, module minimal 89,7 MPa, contrôle de GNT non exigé. Fatigue du BBME3 non applicable.
- **Donnée expérimentale manquante.** Gonflement au gel, rapport original de planche, réconciliation avec toute série simulée, fiche de visa originale.

## Réponse au VISA 03

1. **Durée.** Calcul reproduit pour 20 ans et CAM = 1,0. Le CAM = 0,2 de la G2 PRO est une hypothèse distincte, non une prescription de CCTP démontrée. Contestable si l'un des deux est présenté comme le seul trafic du marché.
2. **Module après essais.** Hypothèse. Le seuil 137,4 MPa est un calcul d'arase au CAM = 1,0, reproduit à 137,52 MPa. Le seuil 89,7 MPa est un autre critère. La planche ne fournit pas Eeq. Pièce manquante : le rapport original et la loi de passage Dynaplaque vers module.
3. **GNT et traction.** La note ne conclut pas ces points. RaLab les calcule. Au CAM = 1,0, GNT et surface de forme dépassent l'admissible : constat de calcul, pas une erreur d'arithmétique de la note. εT est informatif, annexe D.3.4.
4. **Gel.** Hypothèse SGn non démontrée. QPF = 5,234 est reproduit. IA = 116,9 ne l'est pas à l'identique. Le scénario F6/SGp est défavorable à IR = 115 °C·j et doit être documenté sans annuler, par simple substitution, le calcul historique.

## Gel SGn, hypothèse An = 12

An = 12 n'est pas une valeur directement applicable au mâchefer VERNEA 0/40. L'annexe C.3.3 fournit une méthode, par la classe de sol du tableau C.9. Ce tableau n'est pas dans RaLab, et aucun rapport disponible ne donne la classe qui fermerait la correspondance. Le coefficient est conservé, sans être remplacé, comme hypothèse de calcul du classement SGn retenu pour cette étude. Ce n'est pas un résultat d'essai.

Chaîne, plateforme à 0,20 m, les 52 cm seulement dans Qng :

- Qng = 12 × 0,52² / 0,62 = 5,234. Qg = 0. QM = 0. QPF = 5,234.
- Formule simplifiée, tableau G.10 : It = 27,39 °C·j, h = 0,20 m, a = 0,8, b = 9, IS = 33,57 °C·j, IA = 57,96 °C·j.
- Modèle 1D retenu, bibliothèque BBME, GNT et sol A, pas 0,005 j, maille 5 mm : IS = 73,91 °C·j, IA = 115,59 °C·j, front à 0,43 m, temps 16,22 j. La conversion IA = IS / 0,7 + 10 est cohérente.

L'écart de ce profil historique avec 116,9 °C·j est de −1,31 °C·j. La formule simplifiée ne peut pas le produire. Le seul changement de profil initial donne 116,19 °C·j. La convergence du chemin normatif est traitée plus bas. Les paramètres internes de la note ne sont pas dans RaLab. Ce n'est pas une erreur démontrée.

Précision, sans changer le solveur :

| Variante | IA (°C·j) |
|---|---:|
| Pas 0,0025 j | 115,57 |
| Pas retenu 0,005 j | 115,59 |
| Pas 0,01 j | 115,56 |
| Maille 2,5 mm | 115,90 |
| Maille retenue 5 mm | 115,59 |
| Maille 10 mm | 114,92 |
| Capacités du tableau H.1 | 115,58 |
| Profil initial du § 6.2.2 | 116,19 |

Le pas de temps bouge l'indice de 0,03 °C·j. La maille va de 114,92 à 115,90. La marge +0,59 °C·j est du même ordre que cet effet de maille, et elle disparaît avec une maille de 10 mm. Les propriétés thermiques n'ont qu'une valeur de catalogue chacune. Leur incertitude n'est pas une plage mesurée. Combronde reste qualifié à −0,85 %. Athenza reste à analyser à +1,74 %.

La G2 PRO annonce 133 °C·j. Le recalcul retenu sur le profil historique donne 139,7. Le chemin normatif, même plateforme et même QPF = 3,84, donne 142,24 °C·j. L'écart passe de +6,7 à +9,2 °C·j. Le moteur n'est pas calé sur 133. Le PDF n'est pas dans RaLab : An, QM, le jeu thermique et la loi de surface de la G2 ne sont pas relus.

Sous l'hypothèse SGn et An = 12, le seuil numérique sur la maille historique reste An = 11,95. L'IA du profil historique est 115,59 °C·j. Cette marge-là n'est pas supérieure à l'effet de maille de ce profil. Le cas `RIOM_P2_INDICE_B_ORIGINAL` conserve ce résultat.

## Scénario normatif et convergence

Le défaut de `propagate_frost` n'est pas le § 6.2.2. Il pose 1 °C depuis la surface jusqu'à la plateforme, puis une droite jusqu'à 14 °C sur les 10 m suivants. C'est le profil des rejeux historiques et du cas indice B archivé. Le changer déplacerait ces archives.

Le chemin `propagate_frost_2019` applique le scénario de cette vérification :

- température initiale 1 °C en surface, droite jusqu'à 14 °C à 10 m sous la plateforme, 14 °C au-delà ;
- base maintenue à 14 °C ;
- surface selon l'équation 18, Ts = 1 − 6 t / (t + 0,3), déjà la loi de surface du solveur ;
- capacités du tableau H.1 ;
- propriétés du tableau D.16. Pour BBME, GNT et sol A, elles coïncident avec le catalogue historique.

À 5 mm et 0,005 j, ce chemin donne IA = 116,18 °C·j. L'écart de 0,01 °C·j avec le 116,19 obtenu en ne changeant que le profil initial est l'effet des capacités H.1.

Série au pas 0,00125 j. L'erreur relative est prise par rapport à IA = 116,77 °C·j, inchangé quand le pas passe à 0,000625 j.

| Maille | IS | IA | Temps QPF | Front | Erreur relative |
|---|---:|---:|---:|---:|---:|
| 10 mm | 73,87 | 115,53 | 16,21 j | 0,430 m | −1,06 % |
| 5 mm | 74,33 | 116,19 | 16,31 j | 0,430 m | −0,50 % |
| 2,5 mm | 74,57 | 116,52 | 16,35 j | 0,427 m | −0,21 % |
| 1,25 mm | 74,68 | 116,68 | 16,38 j | 0,429 m | −0,08 % |
| 0,625 mm | 74,74 | 116,77 | 16,39 j | 0,428 m | 0 |

Le même 0,625 mm au pas 0,005 j donne IA = 110,32 °C·j. Au pas 0,0025 j il revient à 116,72, puis 116,77 à 0,00125 j et encore 116,77 à 0,000625 j. Le point 110,32 est une instabilité du pas de temps. Il n'est pas la référence. À 1,25 mm, 0,0025 j et 0,00125 j donnent le même 116,68.

Les trois triplets au pas 0,00125 j donnent des ordres 1,00, 1,04 et 0,83, et des extrapolations 116,85, 116,83 et 116,89 °C·j. L'ordre n'est pas unique. Il n'y a donc pas une extrapolation de Richardson unique. La plage estimée vers une maille nulle est 116,83 à 116,89 °C·j. Le calcul le plus fin réellement exécuté reste 116,77 °C·j.

| Origine | IA (°C·j) | Écart au calcul le plus fin |
|---|---:|---:|
| Note indice B | 116,9 | +0,13 |
| Profil historique, maille 5 mm | 115,59 | −1,18 |
| §6.2.2, maille 5 mm, pas 0,005 j | 116,18 | −0,59 |
| Calcul le plus fin stable | 116,77 | 0 |
| Plage extrapolée | 116,83 à 116,89 | +0,06 à +0,12 |
| IR | 115 | −1,77 |

L'écart résiduel du calcul le plus fin avec la note est −0,13 °C·j. La plage extrapolée s'arrête à 0,01 °C·j sous 116,9. Ce rapprochement vient du profil initial et du raffinement. An, QPF et les épaisseurs n'ont pas été ajustés.

Sur ce scénario, toutes les mailles stables restent au-dessus de IR = 115. La marge du calcul le plus fin est +1,77 °C·j, supérieure au dernier pas de maille, 0,09 °C·j. La limite n'est plus la discrétisation. Elle reste l'hypothèse An = 12.

L'annexe C.3.3 permet d'attribuer A à partir de la classe de sol correspondante du tableau C.9. Cette méthode existe. Elle n'est pas fermée ici. VERNEA est cité en F6, et la G2 PRO est indiquée comme portant une classe AM-B1. Le PDF n'est pas dans RaLab, ni le tableau C.9. B1, dans le code, est une classe GTR renvoyée vers Sa1 pour la sensibilité mécanique. Ce n'est pas un coefficient A. La caractéristique manquante est la ligne de C.9 de la classe de sol réellement justifiée, avec les essais d'identification qui rattachent ce mâchefer F6 à cette classe. SGn et An = 12 sont conservés comme hypothèse d'étude.

Rejeux avec le profil du § 6.2.2, sans modifier les paramètres des cas : Combronde 151,81 contre 152,325, soit −0,34 %, qualifié. Athenza 91,57 contre 89,7, soit +2,09 %, hors de la bande de 2 %. Le profil historique laissait Athenza à +1,74 %, à analyser. Le défaut du solveur n'est pas basculé sur le § 6.2.2.

## Indice FD P 98-087:2026

La bibliothèque départementale est vide. Les périodes prévues sont 1951–2021, 1971–2021 et 1991–2021, avec la distinction HE / HRNE. Aucune valeur du Puy-de-Dôme n’est inventée. Le scénario climatique alternatif reste non vérifié, et il n’est pas déclaré favorable. Le dimensionnement conserve IR = 115 °C·j, IA = 116,9 °C·j et la structure 5 + 15 + 52 cm. La marge documentaire est +1,9 °C·j. Elle ne recalcule pas IA. Le cas historique n’est pas modifié.

## Décision

La géométrie reste celle en cours d'exécution. La démonstration de l'indice B est reproductible à l'arase et plus étroite qu'une conformité globale. Avec le CAM = 0,2 cité par la G2 PRO, le critère vertical de la surface de forme est favorable à Eeq = 150 MPa, sans que ce module soit mesuré. Au gel, le scénario normatif conduit à 116,77 °C·j sur le calcul le plus fin, et à une plage extrapolée 116,83 à 116,89 °C·j. L'écart avec 116,9 °C·j n'est pas une erreur démontrée. An = 12 n'est pas établi par la correspondance de l'annexe C.3.3. Aucune conformité d'ensemble n'est déclarée. Le dossier n'est pas réémis.
