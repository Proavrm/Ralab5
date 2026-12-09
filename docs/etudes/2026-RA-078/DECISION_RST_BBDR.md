# 2026-RA-078 — décision du RST

Le 9 décembre 2026, le RST retient comme proposition technique conditionnelle :

- BBDr 0/6 : 4 cm, module de bibliothèque 3 000 MPa à 15 °C et 10 Hz.
- Grave de base perméable : 24 cm, module 150 MPa.
- Matériau réservoir : 40 cm, module 100 MPa.
- Sol support : module de Young 10 MPa.
- Couche de forme complémentaire : 0 cm, sous réserve de validation géotechnique et de portance.

La fiche native est `2026-CALC-AL-0143`, identifiant 144, rattachée à la demande 439 `2026-RST-D0069` et à l'affaire 188. Son statut est `À vérifier`. Elle est marquée à retenir pour cette proposition et exclue de l'impression. L'affaire reste `En cours` et la demande reste `En Cours`. Aucune note technique n'est créée.

L'exécution `run_complet` du moteur `ralab_complet_v1` porte l'empreinte `130cc52c6f14f5c3e1ae558f8d76691f88f97ace17986acde4a2a9f8a42a720c`. Le résultat mécanique est `current`. NPL = 36 500 et NE = 18 250 pour le CAM 0,5. La déformation verticale en tête de sol est 1 489,23 µdéf, soit 82,19 % de l'admissible 1 811,84 µdéf. L'avis élastique du moteur sur cette déformation est FAVORABLE. La déformation horizontale en base de BBDr est 491,86 µdéf. La fatigue n'est pas calculable : la couche est une couche de roulement.

Le moteur écrit aussi « Conforme » sur le critère de plate-forme, à la même valeur de 1 489,23 µdéf. Son propre commentaire précise que cette valeur est la déformation du demi-espace, pas la surface de plate-forme, et le niveau retenu est « sommet du demi-espace, confondu avec la plate-forme en l'absence de couche de forme ». La famille de la structure est non classée. Les graves drainantes ne sont pas reconnues comme matériaux non liés et n'ont pas été renommées. Ce résultat n'est pas une conformité réglementaire de la structure, ni une classe de plate-forme.

Réserves conservées :

- La classification des matériaux drainants reste insuffisante.
- La perméabilité, la continuité hydraulique et le volume stockable ne sont pas validés.
- Le module de Young de 10 MPa n'est pas un EV2 d'arase ni un EV2 en tête de base. La portance de mise en œuvre du BBDr reste à établir par des mesures et par une planche d'essai. L'absence de couche de forme reste soumise à cette validation géotechnique.
- Le gel est invalide : An et hn manquent. L'indice HRNE, les propriétés thermiques propres et, s'ils existent, Qg et Qm manquent également. Aucune valeur n'a été inventée.

Les calculs 138 à 143 et les archives des phases précédentes ne sont pas modifiés. Cette décision ne remplace pas le constat, daté du même jour, qu'aucune décision n'existait encore avant cette sélection.
