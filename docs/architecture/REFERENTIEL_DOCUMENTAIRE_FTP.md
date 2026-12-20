# Référentiel documentaire FTP

Le référentiel FTP est une bibliothèque commune aux laboratoires autorisés. Les règles suivantes sont permanentes.

- L'extraction documentaire est intégrale. Elle recopie les intitulés, les valeurs, les unités et les conditions. Elle ne corrige pas les divergences. Une cellule vide n'est pas une valeur nulle. Une croix dans une colonne d'essai n'est ni un résultat ni la preuve qu'un rapport existe.
- Les originaux sont conservés. Les empreintes SHA-256 et les rattachements de `referentiel.document` restent le seul stockage. Un même fichier peut être rattaché à plusieurs entités sans copie physique.
- Chaque information structurée reste traçable jusqu'au document source. Les informations générales d'un catalogue restent à la racine du catalogue. Les informations propres à une référence restent dans `donnees_documentaires`. Un tiret est une valeur. La colonne dédiée à une caractéristique alimente son champ ; une divergence est conservée.
- La validation d'un catalogue crée ou rattache une FTP de base pour chaque référence, identifiée par l'organisation, le site de production et le code. Cette FTP reprend l'identité disponible. Elle ne reçoit ni numéro documentaire, ni version publiée, ni document original, ni résultat d'essai. Elle n'est pas utilisable dans les modules de calcul. Une correspondance ambiguë est choisie avant la validation. Une nouvelle validation ne crée pas de doublon. Les références déjà présentes, notamment le catalogue SEG, ne sont pas reprises rétroactivement.
- Les documents techniques associés sont demandés et suivis. Les états sont : à vérifier, à demander, demandé, reçu, non disponible, non applicable. L'historique des demandes, relances, réponses et réceptions est conservé. L'absence d'un document ne bloque pas l'enregistrement d'une FTP ni d'une référence. La complétude n'est pas une validation technique.
- La bibliothèque est mutualisée entre les laboratoires autorisés. La recherche documentaire ne dépend pas de l'existence d'une FTP. Un catalogue n'est pas un prérequis au dépôt d'un autre document.
- L'extraction, la complétude documentaire et l'analyse technique restent séparées. Cette séparation ne crée pas d'intégration PMT, ALIZÉ ou d'une autre méthodologie.
- Les modifications non enregistrées sont protégées dans toute l'application. Fermer un écran ne publie pas une FTP, ne valide pas une importation et n'approuve aucune donnée.

Les modules futurs lisent les informations structurées et les documents associés par les services communs du référentiel : dépôt, rattachement, extraction de catalogue et dossier documentaire.

## Couches du moteur

1. L'extraction recopie le document original. Elle ne classe pas et ne corrige pas.
2. La correspondance relie une information au dictionnaire technique. Elle ne décide pas de la section de la fiche.
3. L'affectation fonctionnelle place l'information dans une section selon sa nature, indépendamment du titre du tableau et du fabricant.
4. La présentation graphique et documentaire restitue la fiche, le PDF et le JSON à partir de cette affectation.

Une information reconnue par le dictionnaire peut rejoindre sa section technique même si le tableau d'origine porte un autre titre. La correspondance et l'affectation restent deux opérations distinctes.

## Affectation fonctionnelle

`technicalRole` et `documentaryPlacement` sont les règles communes. `groupSheet` applique ces règles à toutes les familles.

- Désignation normative et norme produit : classification documentaire.
- Agrément et certification : informations documentaires.
- Observation restrictive : restrictions et conditions d'emploi, immédiatement après le domaine d'emploi. Le texte original est conservé. Une lecture explicite peut accompagner un libellé abrégé sans modifier la source.
- MVRg, MVRe, module de richesse, surface spécifique, teneur minimale et teneur totale en liant de la formule : caractéristiques générales de la formule. Une masse volumique liée à un essai nommé reste dans cet essai. Une MVRg liée à un constituant reste avec ce constituant.
- Grade numérique du liant : identification du liant.
- Pénétrabilité, TBA et répartition : caractéristiques des liants. Une série dont un axe est le liant rejoint la même section. Un résultat scalaire déjà présent dans cette série n'est pas répété.
- Les informations sans destination certaine restent dans les informations non rattachées. Une information documentaire n'est pas un paramètre d'essai manquant.

## Structure des enrobés

Identification documentaire, identification du produit, classification, domaine d'emploi, restrictions, organisations, formulation, composition, caractéristiques générales de la formule, granulométrie, caractéristiques des liants, essais, informations non rattachées, documents associés.

La composition restitue la désignation, la nature, la provenance, le dosage et la base lorsqu'ils sont documentés. Une nature lue dans le libellé du point, par exemple « Filler calcaire », reste une lecture du texte documenté. Une provenance absente reste vide. Un total n'est ajouté que si les dosages partagent une base, et il est identifié comme calculé par RaLab5.

## Granulométrie

Le composant commun reste `GranulometryView` et `granulometryLayout`. Il n'existe pas de second moteur graphique.

- Enrobés : la courbe de formulation est visible dès l'ouverture et sélectionnée. Les courbes de constituants restent sélectionnables lorsqu'elles existent. Aucune courbe absente n'est créée.
- Granulats et FTAE : Vsi, Vss, Vsi-u et Vss+u restent des marqueurs ponctuels. Aucun fuseau normatif continu n'est inventé. Les courbes statistiques restent continues lorsque les données le permettent. Les fines à 0,063 mm rejoignent uniquement leur population documentaire. Les populations FTAE restent distinctes. Aucune extrapolation.
- L'échelle des tamis est logarithmique. L'axe des passants va de 0 à 100 %. La grille principale et la grille secondaire sont tracées. Le PDF reprend la même représentation.

## Organisations

La fiche présente un tableau Rôle, Organisation ou site, Provenance, Action. L'édition est individuelle. Pendant l'édition seulement, l'utilisateur sélectionne ou crée une organisation, sélectionne ou crée un site compatible, ou indique Non connu ou Non applicable. Les informations extraites et l'historique des associations sont conservés. Une association manuelle n'est pas présentée comme extraite du PDF. Aucun doublon de référentiel n'est créé pour faciliter l'affichage.

## Divergences

Un seul mécanisme distingue la divergence documentaire, le conflit de résultats, la correspondance à vérifier, l'information non rattachée, la valeur absente, l'avertissement non bloquant et la décision humaine. Les décisions conservent l'auteur, la date et le commentaire. Ignorer une divergence ne confirme pas la conformité. Une cellule vide n'est pas un résultat mesuré et ne crée pas de conflit. ITSD et ITSW restent distincts lorsque les conditions diffèrent. Des résultats réellement mesurés et contradictoires restent un conflit tant que le conditionnement n'est pas validé.

## Validité et historique

Traitement, disponibilité et validité restent indépendants. Un engagement expiré reste consultable et n'est pas proposé par défaut pour une nouvelle étude. Les périodes de prélèvement, de fabrication ou de stock ne sont pas une durée de validité.

Les extractions, les brouillons enregistrés et les versions publiées ne sont pas réécrits pour masquer une anomalie historique. Un code affiché n'est pas un code stocké. Une version publiée conserve ses codes figés.

## Non-régression

Le corpus permanent est SEG 060P, P2R F160, VICAT 742007, VICAT 812007, VICAT 832007, FTAE P2R Stock 11 et SEC BB 0/10 clair. Un test vérifie la valeur, l'affectation fonctionnelle, la visibilité initiale et l'absence de duplication. La présence d'une donnée dans le JSON ne suffit pas. Les fixtures de test ne modifient pas les données réelles.
