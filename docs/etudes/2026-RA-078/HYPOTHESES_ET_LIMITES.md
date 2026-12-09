# 2026-RA-078 — hypothèses, limites du moteur et traçabilité

Étude de dimensionnement de la chaussée réservoir du lotissement OAP Croix Saint-Georges à Gannat. Affaire 188, demande 439, référence 2026-RST-D0069, service RST, statut En cours.

Ce dossier versionne les scripts reproductibles et la méthode. Les résultats numériques, les manifestes d'empreinte et les notes de phase sont conservés dans le dossier documentaire de l'affaire, sous `storage/documents/2026-RA-078/`. Ce répertoire est ignoré par Git. Les pièces confidentielles du chantier n'y sont pas déposées tant qu'elles n'ont pas été versées par le circuit documentaire, et elles ne sont pas versionnées ici.

Aucune variante n'est retenue pour impression. Aucune décision du RST n'est enregistrée à ce stade. Le moteur de calcul n'a pas été modifié pour faire aboutir une variante.

## Moteur utilisé

Les deux phases ont été exécutées avec les services mécaniques présents au commit `66e2d70045c3b0595b229e9b7a68edd18badf960`. Entre ce commit et la tête de branche au moment de cette documentation, les fichiers `alize_mecanique.py`, `alize_reglementaire.py`, `alize_familles.py`, `alize_gel.py`, `frost_materials.py` et `alize_material_catalog.py` ne portent aucune différence.

Le trafic retenu est 5 PL/j/sens, 20 ans, croissance 0 %. Le moteur donne NPL = 36 500. CAM 0,5 produit NE = 18 250. CAM 1,0 produit NE = 36 500. Le scénario N = 43 200 est une lecture distincte, pas un NE réglementaire. L'admissible vertical est l'équation 29. La charge est le jumelage FR codé : deux roues de 32,5 kN, 0,662 MPa, entraxe 0,375 m, représentation de l'essieu de référence de 130 kN. Le coefficient de Poisson 0,35 est une hypothèse de calcul.

## Phase antérieure au BBDr

Le roulement était modélisé comme un BB de 6 cm à 7 000 MPa, borne basse du tableau D.9, sans l'assimiler à une formulation BBSG identifiée. Six structures de comparaison ont ensuite été exécutées nativement par `run_complet` sur les fiches 138 à 143. Leur statut de résultat est `current`. Elles restent des références mécaniques. Elles ne valident pas une continuité hydraulique.

Les 3 034 résultats de la grille et le script `gannat_croix_saint_georges.py` sont archivés à part. Ils ne sont pas écrasés par la phase BBDr.

## Phase BBDr

Le jeu normatif codé dans RaLab5 contient BBSG3, GB3 et GB4. Il ne contient pas le tableau D.10. Le module de 3 000 MPa à 15 °C est la valeur indiquée pour un BBDr au paragraphe D.3.5 de la NF P 98-086:2019. Il reste à confirmer. Il n'est lié à aucune formulation FTP. Les quatre produits BBDr du catalogue n'ont pas de module extrait. La formulation Hydrovia® est archivée et n'a pas de module de rigidité extrait.

Les variantes D1 à D6 superposent 6 cm de BBDr, une base granulaire perméable de 0 à 24 cm et 40 cm de réservoir. Les modules du sol, du réservoir et de la base sont des hypothèses paramétriques. L'interface principale sous le BBDr est semi-collée. Le contact entre granulats est continu, afin de ne pas introduire l'intercalaire fictif du moteur. Ce contact n'est pas une adhérence démontrée.

La grille, le script `bbdr_2026_ra_078.py` et la note d'hypothèses sont archivés sous des noms propres. Les fichiers de la phase précédente sont conservés.

## Limites constatées, sans modification du moteur

- Un code commençant par BB est bitumineux. La fatigue εt d'une couche de roulement n'est pas exigée, annexe D.3.4. La déformation élastique en base de BBDr est calculée, sans devenir un verdict de fatigue.
- Un matériau dont le nom ne contient pas GNT et dont la famille est `drainant` n'est pas reconnu comme non lié. Il n'a pas été renommé en GNT.
- La structure reste non classée : le bitume fait 6 cm, aucune GNT n'est comptée, et il n'y a pas d'assise liée.
- La déformation en surface du réservoir n'est pas produite. Le moteur ne place ce point que si le nom contient « couche de forme » ou s'il s'agit d'une GNT non liée. En l'absence de ce point, il confond le sommet du sol avec la plate-forme. Le taux publié compare donc la déformation élastique du sol à l'admissible. Ce n'est pas un verdict réglementaire de plate-forme.
- Entre deux couches reconnues non liées, le moteur n'accepte que l'absence d'intercalaire ou un géotextile. Comme les granulats drainants ne sont pas reconnus non liés, une interface explicite est obligatoire. Le glissement et le semi-collage insèrent une couche virtuelle de 1 mm.
- Le tableau D.16 assimile un code BBDr aux propriétés thermiques d'un BB dense. Le réservoir et la base perméable sont absents du tableau. Ces valeurs n'ont pas été utilisées. Le gel reste non concluant tant que An, hn et les propriétés thermiques propres manquent.
- Aucune perméabilité n'est disponible au catalogue. Les volumes archivés sont géométriques, sur la surface documentaire de 2 660 m². Ils ne sont pas des prix et ne sont pas un volume d'eau stockable.

Ces sept limites sont conservées comme actions d'amélioration du moteur dans `ACTIONS_AMELIORATION_MOTEUR.md`. Le backlog REX associé est dans `docs/architecture/REX_CAPITALISATION_BACKLOG.md`. Aucune modification du moteur n'est autorisée par ces documents.

## Fichiers de calcul versionnés

| Fichier | Empreinte SHA-256 |
|---|---|
| `scripts/gannat_croix_saint_georges.py` | `52861efe019a7c4c4e145fdfb77afa547a4845bbd56af420b6b95da1f52eb6bb` |
| `scripts/bbdr_2026_ra_078.py` | `1010ffea12fa7fb4aa0fdd78b95e27d2e4b53eeb8be21b6bbaf3882038ae6d42` |

Les scripts lisent l'environnement local pour importer les services. Ils n'écrivent ni le moteur, ni les fiches 138 à 143, ni la base de production.
