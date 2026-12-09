# 2026-RA-078 — actions d'amélioration du moteur de dimensionnement

**Affaire :** 2026-RA-078 — Gannat, lotissement OAP Croix Saint-Georges.  
**Demande :** 439 · référence 2026-RST-D0069 · service RST.  
**Statut de ce document :** conservation documentaire. Aucune modification du moteur.

Les sept actions ci-dessous reprennent le contenu exact de la section « Limites constatées, sans modification du moteur » de `docs/etudes/2026-RA-078/HYPOTHESES_ET_LIMITES.md`. Rien n'a été inventé. Elles constituent le backlog d'amélioration du moteur issu de l'étude ; elles ne sont pas exécutées par ce document.

## Les sept actions

1. Un code commençant par BB est bitumineux. La fatigue εt d'une couche de roulement n'est pas exigée, annexe D.3.4. La déformation élastique en base de BBDr est calculée, sans devenir un verdict de fatigue.

2. Un matériau dont le nom ne contient pas GNT et dont la famille est `drainant` n'est pas reconnu comme non lié. Il n'a pas été renommé en GNT.

3. La structure reste non classée : le bitume fait 6 cm, aucune GNT n'est comptée, et il n'y a pas d'assise liée.

4. La déformation en surface du réservoir n'est pas produite. Le moteur ne place ce point que si le nom contient « couche de forme » ou s'il s'agit d'une GNT non liée. En l'absence de ce point, il confond le sommet du sol avec la plate-forme. Le taux publié compare donc la déformation élastique du sol à l'admissible. Ce n'est pas un verdict réglementaire de plate-forme.

5. Entre deux couches reconnues non liées, le moteur n'accepte que l'absence d'intercalaire ou un géotextile. Comme les granulats drainants ne sont pas reconnus non liés, une interface explicite est obligatoire. Le glissement et le semi-collage insèrent une couche virtuelle de 1 mm.

6. Le tableau D.16 assimile un code BBDr aux propriétés thermiques d'un BB dense. Le réservoir et la base perméable sont absents du tableau. Ces valeurs n'ont pas été utilisées. Le gel reste non concluant tant que An, hn et les propriétés thermiques propres manquent.

7. Aucune perméabilité n'est disponible au catalogue. Les volumes archivés sont géométriques, sur la surface documentaire de 2 660 m². Ils ne sont pas des prix et ne sont pas un volume d'eau stockable.

## Provenance

| Source | Accès | Rôle |
|---|---|---|
| `docs/etudes/2026-RA-078/HYPOTHESES_ET_LIMITES.md` | Versionné Git | Texte repris intégralement pour les sept points. |
| `storage/documents/2026-RA-078/anomalies_moteur_2026-RA-078.txt` | Hors Git (dossier documentaire affaire) | Liste connexe de constatations moteur et d'exécution. Elle compte neuf points ; elle n'a pas été fusionnée ni réécrite ici. |
| `storage/documents/2026-RA-078/retour_experience_circuit_2026-RA-078.txt` | Hors Git | Retour d'expérience du circuit métier (demande, numérotation, legacy, documentation). Ce n'est pas la liste des sept actions moteur. |

## Lien REX

Ces actions motivent l'évolution documentée dans `docs/architecture/REX_CAPITALISATION_BACKLOG.md` : un REX peut porter une limitation fonctionnelle ou technique, ou une amélioration méthodologique, sans créer de FNC artificielle.
