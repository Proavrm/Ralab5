# Recette MC01 — création, identification et ouverture

Document de recette pour l’utilisateur. Les libellés MC01-T01 à MC01-T21 reprennent les instructions déjà données. Aucun scénario n’est validé tant que l’utilisateur n’a pas inscrit le résultat observé.

La recette se fait sur des données créées pour l’occasion. Elle ne remplace pas les contrôles techniques déjà faits sur une base isolée, et elle n’autorise pas la suppression des anciennes tables PMT.

Pour chaque scénario, compléter la fiche : date, opérateur, résultat observé, identités et chronos relevés, statut (`Non testé`, `OK`, `KO`, `Bloqué`). L’état initial de tous les scénarios est **Non testé**.

Préparer une affaire, une demande et une intervention de recette. Conserver leurs références. Ne pas utiliser le site public comme base de suppression.

## MC01-T01 — Ouvrir un modèle vierge puis quitter sans enregistrer

- **Prérequis.** Aucune feuille ni aucun essai n’est encore ouvert. Noter le nombre de fiches déjà liées à l’intervention de recette.
- **Étapes.** Ouvrir une feuille vierge, par exemple Profondeur de macrotexture sans identifiant (`/modeles/pmt?vierge=1`), ou une feuille à points sans identifiant. Ne rien enregistrer. Revenir à l’intervention.
- **Résultat attendu.** Aucun nouvel essai.
- **Vérifications.** La liste des fiches de l’intervention n’a pas de ligne nouvelle. L’adresse n’a pas reçu d’identifiant.
- **État.** Non testé.
- **Observations.** L’ouverture ne doit pas créer de ligne. La création, lorsqu’elle a lieu, attend l’action explicite ou le premier enregistrement si l’intervention est connue.

## MC01-T02 — Enregistrer un nouveau formulaire

- **Prérequis.** Scénario T01 réalisé, ou une feuille vierge ouverte avec une intervention connue dans le contexte.
- **Étapes.** Saisir quelques valeurs reconnaissables. Cliquer une fois sur Enregistrer.
- **Résultat attendu.** Création d’un seul essai.
- **Vérifications.** Une seule nouvelle fiche apparaît. L’adresse contient l’identifiant retourné. Les valeurs saisies sont encore à l’écran. La référence affichée est celle de la feuille ou de l’essai créé.
- **État.** Non testé.
- **Observations.** Pour une méthode de laboratoire dédiée, l’objet créé est un essai. Pour une méthode de terrain déjà rattachée à la feuille commune, l’objet créé est une feuille terrain.

## MC01-T03 — Enregistrer de nouveau

- **Prérequis.** La fiche créée en T02 est ouverte, avec son identifiant dans l’adresse.
- **Étapes.** Modifier une valeur. Enregistrer. Actualiser la page. Ouvrir à nouveau la même adresse.
- **Résultat attendu.** Mise à jour du même essai.
- **Vérifications.** L’identifiant et la référence ne changent pas. La valeur modifiée est relue. Aucune seconde fiche n’apparaît sur l’intervention.
- **État.** Non testé.
- **Observations.**

## MC01-T04 — Créer un essai depuis la préparation

- **Prérequis.** Une intervention de recette dont la préparation peut proposer un essai, par exemple PLD.
- **Étapes.** Depuis la préparation, créer cet essai. Ouvrir la fiche proposée.
- **Résultat attendu.** Essai disponible pour réalisation.
- **Vérifications.** La fiche ouverte porte l’identifiant créé, est rattachée à l’intervention, et peut recevoir une saisie.
- **État.** Non testé.
- **Observations.**

## MC01-T05 — Créer un essai depuis une intervention

- **Prérequis.** Intervention de recette ouverte.
- **Étapes.** Utiliser « Créer un essai direct » pour une méthode précise, par exemple DE ou PMT. Attendre la fin de la création.
- **Résultat attendu.** Nouvel essai correctement rattaché.
- **Vérifications.** La fiche s’ouvre sur son identifiant. En revenant à l’intervention, la fiche figure dans la liste de cette intervention, avec sa référence.
- **État.** Non testé.
- **Observations.**

## MC01-T06 — Créer plusieurs PLD sur une intervention

- **Prérequis.** Une intervention sans confondre les PLD déjà présents. Noter leurs identifiants.
- **Étapes.** Créer un premier PLD, revenir à l’intervention, créer un second PLD, puis un troisième.
- **Résultat attendu.** Essais distincts.
- **Vérifications.** Trois identifiants et trois références différents. Chaque fiche garde ses propres valeurs.
- **État.** Non testé.
- **Observations.** Le bouton de création ne doit pas rouvrir la dernière PLD à la place d’en créer une nouvelle.

## MC01-T07 — Ouvrir le premier PLD après création du troisième

- **Prérequis.** Les trois PLD de T06 existent. Noter l’identifiant et une valeur propre du premier.
- **Étapes.** Depuis la liste des fiches de l’intervention, ouvrir la première PLD, pas le bouton de création.
- **Résultat attendu.** Ouverture du premier uniquement.
- **Vérifications.** L’adresse et la référence sont celles du premier. Les valeurs du troisième ne s’affichent pas.
- **État.** Non testé.
- **Observations.**

## MC01-T08 — Ajouter des points à une feuille

- **Prérequis.** Une feuille déjà créée, par exemple SC, SO ou PL, avec son identifiant noté.
- **Étapes.** Ajouter un point ou une ligne de mesure. Enregistrer.
- **Résultat attendu.** Aucun nouvel essai.
- **Vérifications.** L’identifiant de la feuille est inchangé. L’intervention n’a pas de fiche supplémentaire. Le point ajouté est relu sur la même feuille.
- **État.** Non testé.
- **Observations.**

## MC01-T09 — Ouvrir deux objets ayant le même identifiant numérique dans des tables différentes

- **Prérequis.** Choisir un nombre N présent à la fois comme essai de laboratoire et comme feuille terrain, si un tel couple existe dans les données de recette. Sinon, ouvrir séparément `/essais/N` et la feuille terrain N pour un N connu d’un seul des deux.
- **Étapes.** Ouvrir l’essai par son entrée laboratoire. Ouvrir la feuille par son entrée terrain. Ne pas passer de l’un à l’autre par le seul nombre.
- **Résultat attendu.** Aucun croisement d’identité.
- **Vérifications.** Chaque écran montre l’objet de sa propre liste. Une feuille PMT ne s’ouvre pas comme un ancien essai de même numéro, ni l’inverse.
- **État.** Non testé.
- **Observations.** Le même nombre peut exister dans des tables différentes. Il ne désigne pas le même contrôle.

## MC01-T10 — Ajouter un essai à un échantillon existant

- **Prérequis.** Un échantillon de recette qui a déjà au moins un essai. Noter cet essai.
- **Étapes.** Depuis l’échantillon, créer un nouvel essai d’une méthode de laboratoire. L’ouvrir.
- **Résultat attendu.** Nouvel essai sans écrasement.
- **Vérifications.** L’essai précédent est toujours présent, avec ses résultats. Le nouveau a un autre identifiant et est rattaché au même échantillon.
- **État.** Non testé.
- **Observations.**

## MC01-T11 — Ouvrir un identifiant inexistant

- **Prérequis.** Choisir un identifiant très grand, absent des listes, par exemple 999999999.
- **Étapes.** Ouvrir `/essais/999999999`, puis une feuille terrain du même nombre.
- **Résultat attendu.** Message explicite, aucune création.
- **Vérifications.** Aucune fiche nouvelle sur l’intervention de recette. L’écran ne propose pas un autre essai à la place.
- **État.** Non testé.
- **Observations.**

## MC01-T12 — Revenir à une intervention après enregistrement

- **Prérequis.** Une fiche créée et enregistrée en T02 ou T05. Noter sa référence.
- **Étapes.** Revenir à l’intervention. Ouvrir la fiche depuis la liste.
- **Résultat attendu.** Essai correctement identifié.
- **Vérifications.** La référence, l’intervention et les valeurs enregistrées sont les mêmes.
- **État.** Non testé.
- **Observations.**

## MC01-T13 — Double clic sur Créer

- **Prérequis.** Intervention de recette. Noter le nombre de fiches.
- **Étapes.** Double-cliquer sur « Créer un essai direct » pour une méthode, par exemple PMT.
- **Résultat attendu.** Aucune création involontaire supplémentaire.
- **Vérifications.** Une seule fiche nouvelle. Le bouton indique « Création… » pendant l’opération et ne lance pas un second envoi.
- **État.** Non testé.
- **Observations.**

## MC01-T14 — Double clic sur Enregistrer

- **Prérequis.** Une fiche ouverte, avec des valeurs modifiées non encore enregistrées.
- **Étapes.** Double-cliquer sur Enregistrer.
- **Résultat attendu.** Aucun doublon.
- **Vérifications.** Une seule fiche, le même identifiant, les valeurs enregistrées une fois.
- **État.** Non testé.
- **Observations.**

## MC01-T15 — Actualisation après enregistrement

- **Prérequis.** Fiche enregistrée, identifiant visible dans l’adresse.
- **Étapes.** Actualiser le navigateur. Contrôler la référence et les valeurs.
- **Résultat attendu.** Même essai.
- **Vérifications.** L’adresse, la référence et les données restent celles de la fiche enregistrée.
- **État.** Non testé.
- **Observations.**

## MC01-T16 — Erreur et nouvelle tentative

- **Prérequis.** Une création ou un enregistrement qui échoue de façon visible, ou une fiche dont l’identifiant a bien été reçu.
- **Étapes.** Après un message d’erreur, corriger la cause si elle est connue, puis enregistrer à nouveau. Si l’identifiant est déjà dans l’adresse, enregistrer sur cette fiche.
- **Résultat attendu.** Aucun doublon involontaire.
- **Vérifications.** Le second envoi met à jour la fiche déjà créée lorsque son identifiant est connu. Il ne crée pas une seconde fiche.
- **État.** Non testé.
- **Observations.** Si la création a réussi côté serveur mais que le navigateur n’a jamais reçu l’identifiant, un nouvel envoi peut créer une seconde fiche. Ce cas reste une limite connue. Le noter dans le résultat observé s’il se produit, sans le compter comme une validation.

## MC01-T17 — Transmission de la préparation

- **Prérequis.** Une préparation PL, PLD ou WES saisie sur l’intervention, et une feuille vide non verrouillée de la même méthode.
- **Étapes.** Créer ou ouvrir cette feuille vide. Comparer les informations de préparation avec celles de l’intervention.
- **Résultat attendu.** Informations conservées.
- **Vérifications.** Les éléments de préparation prévus pour cette méthode sont présents sur la feuille. Une feuille qui a déjà des mesures n’est pas réécrite.
- **État.** Non testé.
- **Observations.** Ce scénario concerne la préparation portance. Il ne redéfinit pas les formules.

## MC01-T18 — Identifiant incompatible

- **Prérequis.** Une feuille qui n’est pas un PMT, et l’ancien paramètre `pmt_essai_id` s’il est encore connu.
- **Étapes.** Ouvrir `/modeles/pmt/{id}` avec l’identifiant d’une feuille d’une autre méthode. Ouvrir aussi `/modeles/pmt?pmt_essai_id=1` sans identifiant de feuille.
- **Résultat attendu.** Aucune ouverture incorrecte.
- **Vérifications.** Un message indique que l’identifiant n’est pas une feuille terrain PMT. Aucune ancienne fiche PMT n’est affichée à la place. Aucune feuille d’une autre méthode n’est modifiée.
- **État.** Non testé.
- **Observations.**

## Constats du 27 novembre 2026 — intervention 2026-SP-I0031

Recette commencée par l’utilisateur. Les scénarios ne sont pas validés.

Deux feuilles ont été créées : `2026-SP-PMT0001` et `2026-SP-PMT0002`. Leurs identifiants sont distincts. Ce point du scénario de création multiple est constaté.

Constats de la première passe. Une correction est en place et reste à revoir. Les scénarios ne sont pas validés.

- Le plan affichait deux lignes PMT. La correction regroupe par code de méthode, conserve « Créer la fiche » et indique le nombre de fiches. À revérifier sur `2026-SP-I0031`.
- Les deux listes sont remplacées par « Fiches de l'intervention », puis par un tableau compact commun à toutes les méthodes. Le 27 novembre 2026 au soir, l'enregistrement `core.essais` 1061 a été supprimé après copie vérifiée vers `feuille:106` (`2026-SP-PMT0003`). Aucun filtre de masquage n'est ajouté.
- Les compteurs comptaient toute feuille comme une coupe. La correction compte SC et SO comme des coupes, les autres feuilles et les essais de laboratoire comme des essais, et sépare les points de mesure des points d'implantation. À revérifier.
- Les feuilles terrain étaient absentes du Laboratoire. `GET /api/consultation/fiches` réunit `core.essais` et `core.feuilles_terrain` pour la liste, le statut, l'ouverture et le rapport. La recherche avancée reste MC03.

Le code GEN est conservé. Son fonctionnement n'est pas modifié.

## MC01-T19 — Création d’un PMT

- **Prérequis.** Intervention de recette.
- **Étapes.** Créer un PMT depuis l’intervention, ou enregistrer une feuille PMT vierge dont l’intervention est connue.
- **Résultat attendu.** Utilisation de l’architecture commune cible.
- **Vérifications.** L’adresse est `/modeles/pmt/{id}`. La référence affichée est la référence de la feuille. La fiche est rattachée à l’intervention, à la demande et à la campagne de cette intervention. Le rapport ouvert depuis cette fiche reprend la même référence comme chrono.
- **État.** Constat partiel, non validé.
- **Observations.** Le 27 novembre 2026, sur `2026-SP-I0031`, la création a produit `2026-SP-PMT0001`. Le plan, les compteurs et l’absence au Laboratoire ont été constatés. Une correction est en place et n’est pas encore revue par l’utilisateur. Les formules et la conclusion ne font pas partie de ce scénario.

## MC01-T20 — Plusieurs PMT dans une intervention

- **Prérequis.** L’intervention de T19.
- **Étapes.** Créer un second PMT, puis un troisième. Ouvrir chacun depuis la liste.
- **Résultat attendu.** Identités distinctes et ouverture exacte.
- **Vérifications.** Trois identifiants, trois références. Ouvrir le premier ne montre pas le troisième.
- **État.** Constat partiel, non validé.
- **Observations.** Le 27 novembre 2026, `2026-SP-PMT0002` a été créé à côté de `2026-SP-PMT0001`. Le troisième essai de l'intervention est `feuille:106`, référence `2026-SP-PMT0003`, issue du transfert de l'essai 1061. Cet essai source a été retiré le soir même. La liste, les compteurs et l'ouverture restent à recontrôler par l'utilisateur. Le scénario n'est pas validé.

## MC01-T21 — Ouverture et enregistrement PMT

- **Prérequis.** Un des PMT de T19 ou T20, avec des valeurs saisies.
- **Étapes.** Enregistrer. Ouvrir le rapport. Revenir à la feuille. Enregistrer une modification. Actualiser.
- **Résultat attendu.** Aucune identité concurrente.
- **Vérifications.** La feuille, le rapport et la ligne de l’intervention portent la même référence. Le chrono du rapport n’est pas une autre numérotation saisie dans les métadonnées. La validation, si elle est lancée, vise `PMT:{id de cette feuille}`.
- **État.** Non testé.
- **Observations.** Les révisions historiques doivent continuer à montrer la référence capturée au moment de la validation. La gestion future des chronos de MC02 n’est pas exercée ici.

## Consultation du 27 novembre 2026 au soir

Ces corrections sont en place. La recette utilisateur n'est pas validée.

- Sauvegarde `ralab5_beta-avant-suppression-1061.dump`, restaurée dans `ralab5_beta_tmp_pmt1061_verify`, puis cette base temporaire a été supprimée. `ralab5_beta` n'a pas été restaurée par-dessus.
- `core.essais` 1061 supprimé dans une transaction, après égalité des 32 diamètres et profondeurs avec `feuille:106`, y compris la ligne source. Aucune autre ligne d'essai n'a été supprimée. Cette absence a été annulée plus tard le même soir : l'ouverture de l'intervention a recréé `core.essais` 1063. Voir le constat suivant.
- Les feuilles 97 à 105 ont `volume_materiau_mm3 = 25000`. Le texte `25 000 m3` reste dans la provenance. La feuille 106 n'a pas de volume. Les profondeurs n'ont pas été recalculées.
- Juste après la suppression, l'intervention `2026-SP-I0031` portait 3 essais, 32 lignes, 0 coupe et 0 point d'implantation. La recette suivante a retrouvé 4 essais et 64 lignes à cause de l'essai 1063.
- La recherche directe du Laboratoire compte les correspondances réelles et les pagine par 20. Un retard n'apparaît que si une échéance prévisionnelle explicite est dépassée et que l'essai est encore à réaliser. La date d'essai ne suffit pas.
- Les statuts existants ne sont pas réécrits. `feuille:106` reste « Programmé » malgré ses mesures. Les neuf feuilles historiques restent Importé ou Brouillon. Aucun essai importé n'est passé à « Validé technique ».

## Recette du 27 novembre 2026, 23 h — anomalies constatées

Ce constat a été enregistré avant la correction autorisée le même soir. Le traitement figure dans la section suivante. La recette utilisateur reste non validée.

- L'intervention `2026-SP-I0031` affichait 4 essais et 64 lignes. `ESSAI-1063` a été créé le 27 novembre 2026 à 22:59:41 par `POST /api/essais/interventions/{id}/sync`, appelé automatiquement à l'ouverture de l'intervention parce que les observations conservent l'import PMT. Le même mécanisme a créé l'essai PLD `1062` le même jour.
- Le filtre « Essais actifs » retenait `programme`, `planifie` et `en cours`. `Planifiée` devenait `planifiee` et disparaissait. `Programmé` restait visible.
- Le retour des feuilles ouvertes depuis le Laboratoire ne recevait pas l'adresse d'origine. Plusieurs feuilles revenaient alors vers les Outils.
- La feuille 106 contenait 25 points mesurés, puis deux lignes de synthèse et cinq lignes vides.
- Le portail affichait 0 essai à lancer parce que la correction des retards exigeait une échéance explicite. Les 36 « à relire » venaient des essais non terminés qui ont une synthèse, y compris les imports.

## Correction du 27 novembre 2026 au soir — non recettée

La recette manuelle de l'utilisateur n'est pas validée.

- `POST /api/essais/interventions/{id}/sync` ne crée plus d'essai. Il liste les essais déjà liés. L'ouverture de l'intervention ne l'appelle plus. Le bouton ne fait qu'actualiser la liste. Les observations d'import ne sont plus une file de création. Une méthode de terrain n'est pas créée dans `core.essais`.
- Sauvegarde `backups/mc01-anomalies-2026-11-27/ralab5_beta-avant-suppression-1063.dump` (3 255 136 octets), restaurée dans `ralab5_beta_tmp_pmt1063_verify`, contrôlée (essai 1063, feuille 106, 12 feuilles PMT, 172 points anciens), puis cette base temporaire a été supprimée. `ralab5_beta` n'a pas été restaurée par-dessus.
- Les 25 premiers points de `essai:1063` et de `feuille:106` ont les mêmes diamètres et profondeurs. Aucun rapport, aucune révision et aucune feuille ne référencent 1063. Seule la ligne `core.essais` 1063 a été supprimée. L'essai PLD 1062 est conservé.
- `feuille:106` conserve 25 points. La somme des profondeurs reste 18,05 mm, soit une moyenne arithmétique de 0,722 mm. Les sept lignes retirées de la collection sont dans `meta.provenance.lignes_sources_retirees`. Les statistiques historiques enregistrées sont 25 mesures, profondeur moyenne historique 0,72 mm et 100 % historique. Ce pourcentage n'est pas une conformité vérifiée par RaLab5. Volume et seuil restent vides. Les feuilles 97 à 105 ne sont pas modifiées.
- Après écriture : 12 feuilles PMT, 197 points de mesure, 0 PMT dans `core.essais`, intervention `2026-SP-I0031` avec 3 feuilles et 0 essai de laboratoire. Les cinq tables anciennes restent (9 essais, 172 points, 7 campagnes).
- Les formes Planifié / Planifiée, Programmé / Programmée et Importé / Importée sont équivalentes à la consultation. « À lancer » regroupe planifié et programmé, avec ou sans échéance. « Actifs » ajoute « en cours ». « En retard » exige une échéance prévisionnelle explicite dépassée. Un import n'est pas « à relire ». « À valider » lit le statut du cycle. Les statuts enregistrés ne sont pas réécrits.
- Le retour utilise `return_to`. Sans origine, la destination est le parent métier, puis `/labo/workbench?tab=essais`. Les Outils ne sont plus le repli systématique. Ouverts depuis les Outils, le retour y revient.
- La synthèse de consultation n'affiche plus `points: 0` ni les clés JSON. La profondeur moyenne historique stockée de la feuille 106 se lit « Profondeur moyenne historique 0,72 mm ».

## Recette utilisateur du 28 novembre 2026

Ces constats sont validés par l'utilisateur. Ils ne couvrent pas les retards, ni la restauration des filtres constatée ensuite, ni l'harmonisation du rapport PMT.

### Intervention `2026-SP-I0031`

- Trois essais PMT, 25 points de mesure, aucune coupe.
- Une seule ligne PMT dans le plan et trois fiches indépendantes.
- Aucune recréation d'essai après actualisation.

### Laboratoire

- Douze PMT sans filtre restrictif.
- Trois PMT actifs selon les statuts actuels.
- Aucun ESSAI-1063.

### Navigation

- Laboratoire vers feuille PMT, feuille vers rapport, rapport vers la même feuille, feuille vers Laboratoire.

### Résultats

- 25 points dans `2026-SP-PMT0003`.
- Synthèse historique de 0,72 mm.
- La profondeur erronée de 100 mm n'apparaît plus.
- Les résultats restent après actualisation.

### Encore non vérifié

- L'absence de faux retards. Aucune échéance prévisionnelle n'est enregistrée sur les essais ni sur les feuilles : les champs lus sont `date_prevue`, `echeance` et `date_echeance`. `date_debut` et `date_fin` ne comptent pas. Le classement actuel ne retient donc aucun essai en retard. Cette vérification reste ouverte.
- La restauration de la recherche, de l'année, du laboratoire, du statut, de l'onglet, du tri et de la pagination. Le retour atteignait le Laboratoire, mais ces éléments restaient dans l'état React. Ils sont maintenant écrits dans l'adresse. La liste du Laboratoire n'a pas de pagination propre ; celle du portail est le paramètre `page`.

### Compteur des essais à lancer

Le rapport technique comptait 27 statuts planifiés ou programmés dans les deux tables. Le portail en affichait 26. L'objet exclu est `essai:1053`, PLD, statut `Programmé`, intervention 1332, demande 235, avec `date_fin` au 2021-10-21. L'API le renvoie. Le portail le traitait comme terminé à cause de cette date, avant de lire le statut. `essai:1052`, statut `Programme` sans accent, n'a pas de date de fin et faisait déjà partie des 26. Une date de fin ne retire plus un essai planifié, programmé ou en cours. Le libellé du compteur ne parle plus d'une date posée au calendrier.

## Registre des anomalies de consolidation PLD

Ce registre décrit l'état constaté avant la consolidation du 28 novembre 2026. `essai:1062` a ensuite été porté par la feuille `2025-SP-PLD1062`, puis la ligne source a été supprimée. Les 21 points n'ont pas été recalculés.

| Élément | Constat |
| --- | --- |
| Identité | `essai:1062`, code PLD, type « Portances des plates-formes Dynaplaque », statut Programmé |
| Rattachement | Intervention `2025-SP-I0003` (`intervention:1482`), opérateur Sylvain LHOPITAL, date `2025-11-13` |
| Provenance | Import d'intervention, fichier de portance « Clermo… », feuille source `131125 CdF Voirie`, signature `d9ffb69afb167161a04f3a734f39342668b2e7f2` |
| Résultats | 21 points, diamètre de plaque, moyenne EV2, minimum, maximum, taux et conclusion déjà stockés |
| Feuille commune | Aucune feuille sur cette intervention. Les feuilles PLD existantes sont `2026-SP-PLD0001` (intervention 1332) et `2026-SP-PLD0002` (intervention 1935), toutes deux Planifiée et sans lien avec 1062 |
| Dépendances | Aucun rapport. Le support officiel d'une PLD est `core.feuilles_terrain` |
| Traitement | Transféré le 28 novembre 2026 vers la feuille `2025-SP-PLD1062`. La ligne source est supprimée. Les feuilles `2026-SP-PLD0001` et `2026-SP-PLD0002` restent distinctes. |

## Suppression des structures historiques — 28 novembre 2026

La consolidation PLD, DF, SO, PA et PER était validée. La suppression a suivi une sauvegarde vérifiée.

La sauvegarde `backups/mc01-suppression-2026-11-28/ralab5_beta-avant-suppression-structures.dump` (3 226 858 octets) a été restaurée dans `ralab5_beta_tmp_mc01drop`. Les empreintes des essais, des feuilles, de `core.essais_terrain` et des rapports étaient identiques. La base temporaire a été supprimée. `ralab5_beta` n'a pas été écrasée. Les sauvegardes précédentes sont conservées. Le code local, y compris les fichiers non suivis, est archivé dans le même dossier.

Avant suppression : 61 essais, 70 feuilles, 13 lignes dans `core.essais_terrain`, 122 fiches opérationnelles, 120 fiches terminées, 2 feuilles PMT planifiées sans mesure, 12 feuilles PMT et 197 points, 9 feuilles PLD et 30 points, 1 DF, 9 SO, 1 PA, 1 PER.

Les rapports étaient déjà liés à la feuille officielle. Seul l'ancien lien a été retiré, sans nouveau rapport, sans nouvelle révision et sans changement du cycle :

| Rapport | Ancien lien | Feuille officielle | Identité |
| --- | --- | --- | --- |
| 2026-RST-D0048-R03 | essais_terrain 1 | 2026-RST-PA0001 | feuille 1, statut Émis |
| 2026-RST-D0048-R04 | essais_terrain 7 | 2026-RST-SO0001 | feuille 2, statut Émis |
| 2026-RST-D0048-R05 | essais_terrain 11 | 2026-RST-PER0001 | feuille 3, statut Émis |

Les neuf essais sources supprimés sont 1013, 1014, 1015, 1052, 1053, 1054, 1062, 1055 et 974. Leurs feuilles officielles sont 110, 111, 112, 113, 114, 115, 116, 117 et 20. `source_essai_id` n'est pas une clé étrangère : les anciennes identités restent. Les feuilles 83 et 84 n'ont pas changé. Les six profils PA, les quatre coupes SO et les trois points PER restent dans les feuilles 1, 2 et 3.

La migration `0014_drop_legacy_essais_terrain` a retiré `core.essais_terrain` et la colonne `core.rapports.essai_terrain_id` dans une transaction, sans `CASCADE`. Aucune autre dépendance entrante n'existait. Le retour arrière est la sauvegarde. Une installation PostgreSQL vide n'a pas recréé la table : `extra=[]`. L'écart de structure de cette installation est consigné en E-20. Le décompte FNC est consigné en E-21. L'initialisation du cycle entre deux bases d'une même suite est consignée en E-22. Ces trois écarts ne sont pas corrigés.

Après suppression : 52 essais, 70 feuilles, table absente, 122 fiches, 120 terminées, 2 planifiées. Les moteurs, les règles normatives, les rapports et les formulaires SO, SC, PA et PER n'ont pas été modifiés. Cette section n'est pas une validation utilisateur.

## Gabarit de test — 28 novembre 2026

`ralab5_beta` n'a pas été modifié : 52 essais et 70 feuilles. Le gabarit contenait huit des neuf essais sources et aucune des feuilles PLD ou DF de destination. L'essai 1062 n'y était pas ; aucune feuille n'a été inventée pour lui.

La sauvegarde `backups/mc01-gabarit-2026-11-28/ralab5_beta_test-avant-coherence.dump` fait 2 161 259 octets. Les sept feuilles 110 à 115 et 117 ont été créées à partir des résultats du gabarit. Les neuf points et la moyenne 31,976 de l'essai 1054 sont identiques à la feuille opérationnelle. La feuille 20 a reçu les champs de provenance manquants ; ses points et son en-tête d'origine sont restés. Les observations différentes de l'essai 974 sont conservées dans `meta.observations_source`. Les six profils PA, les quatre coupes SO et la provenance PER ont été ajoutés aux feuilles 1, 2 et 3, dont les points existants n'ont pas été remplacés.

Les huit lignes sources ont ensuite été supprimées. Le gabarit compte 52 essais et 55 feuilles. Il ne reprend pas les autres feuilles présentes seulement dans `ralab5_beta`. Les trois rapports du gabarit restent sur les feuilles 1, 2 et 3. La révision Alembic reste `0014_drop_legacy_essais_terrain`.

## PMT02 — exécutée le 28 novembre 2026

Avant suppression, les tables historiques contenaient : `core.pmt_campaigns` (7), `core.pmt_campaign_interventions` (0), `core.pmt_essais` (9), `core.pmt_essais_points` (172), `core.pmt_reports` (0). Leurs 172 points sont aussi dans les feuilles 97 à 105. La feuille 106 conserve 25 points de mesure. Le total des points de mesure des feuilles PMT est de 197.

La sauvegarde `backups/pmt02-drop-2026-11-28/ralab5_beta-avant-suppression-pmt.dump` (3 255 486 octets) a été restaurée dans `ralab5_beta_tmp_pmt02`. Les empreintes des essais, des feuilles et des cinq tables historiques étaient identiques. La base temporaire a ensuite été supprimée. `ralab5_beta` n'a pas été écrasée.

La migration `0013_drop_legacy_pmt_tables` a retiré les cinq tables dans une transaction, sans `CASCADE`. La révision Alembic est `0013_drop_legacy_pmt_tables`. Le retour arrière est cette sauvegarde. Après suppression : 61 essais, 62 feuilles, 12 feuilles PMT, 197 points, deux feuilles planifiées sans mesure, aucun PMT dans `core.essais`.

La suppression autorisée a retiré les lectures de `pmt_essais`, les routes `/api/pmt-essais`, l'importateur PMT, la redirection de l'ancien essai consolidé, les blocs de création dans `postgres/structure.sql` et les tests qui exigeaient ces tables. Les 197 points restent dans les feuilles. GEN n'est pas concerné. Les autres méthodes ne sont pas consolidées. La recette utilisateur de PMT02 n'est pas déclarée validée.

## Harmonisation du rapport PMT — en attente de recette

Le rapport PMT passe par `RapportTerrainShell`, comme PL, PLD, WES et DF. Le bandeau « Work PMT », le titre « Rapport runtime — PMT » et la navigation locale sont retirés. La relecture et la préparation du courrier restent désactivées dans la barre commune.

La lecture d'une feuille expose `affaire_reference` et `affaire_chantier` de l'affaire liée à la demande. Aucune copie n'est enregistrée sur la feuille. Pour `2026-SP-PMT0003` et `2026-SP-PMT0001`, l'affaire lue est `2026-RA-008`. Pour `2025-SP-PMT0001`, elle est `2021-RA-002`. Le numéro de demande n'est pas utilisé à la place.

La date de rédaction n'est affichée que si `date_redaction` est enregistrée. Ces trois feuilles n'en ont pas : la case reste vide. La date d'essai `04-05/03/2026` reste la date d'essai. Elle ne remplace pas la date de rédaction. La refonte des dates reste MC02.

Le rapport n'appelle plus le calcul PMT. Il affiche les diamètres et les profondeurs stockés. `2026-SP-PMT0003` présente 25 points, la moyenne historique importée de 0,72 mm et le pourcentage historique, avec la mention qu'il n'est pas une conformité vérifiée par RaLab5. Le volume reste vide. `2025-SP-PMT0001` présente 8 points, le volume stocké de 25 000 mm³ et la moyenne historique importée de 0,6863 mm. La moyenne 0,69 mm déjà enregistrée dans le résumé de la feuille est affichée à part, comme résultat stocké. `2026-SP-PMT0001` n'a aucun point : aucune profondeur n'est fabriquée.

Les rapports PL, PLD, WES et DF conservent leur en-tête par défaut : l'affaire suit `affaire_ref` puis la référence de demande, et la date d'édition suit la date d'essai. Le code laboratoire `SP` n'est pas imprimé comme adresse. Le PMT ne transmet pas de ligne de laboratoire, donc l'en-tête institutionnel commun s'applique, comme pour ces quatre rapports.

Cette section décrit l'implémentation. Elle n'est pas une validation utilisateur. Les retards restent non vérifiés : aucune échéance prévisionnelle n'est stockée, ce qui est distinct d'une absence confirmée d'essais en retard.

## Recette utilisateur du 28 novembre 2026 — rapports

Constats confirmés par l'utilisateur :

- 27 essais à lancer.
- Recherche directe par chrono.
- Consultation de la feuille PMT.
- Volume de 25 000 mm³.
- Résultats historiques conservés.
- Numéro d'affaire présent.

Constats non conformes relevés avant la correction suivante :

- Le cadre de signature n'apparaissait que sur la dernière page.
- Le bouton Retour du rapport était absent.
- La pagination de l'impression n'occupe qu'une partie de la largeur. Cet écart est E-18. Il n'est pas corrigé ici.
- L'impression et l'export avant approbation ne respectaient pas la décision permanente.

La correction place le cadre de signature sur chaque page du cadre commun, ajoute Retour et Feuille essai, et interdit l'impression et l'export PDF tant que la révision consultée n'est pas `Validé technique` ou `Émis`. Le nom affiché est celui de l'approbateur enregistré. La fonction et le visa restent vides : le cycle ne les enregistre pas. Cette correction attend une nouvelle recette. Les autres vérifications ne sont pas déclarées validées. Les retards restent non vérifiés.

## Cadre de signature du 28 novembre 2026

La recette a confirmé la présence du cadre sur chaque page, puis son placement. Le cadre était sorti du document, en pleine largeur, et l'emplacement d'origine restait vide à droite des conclusions.

La correction remet le cadre dans `RapportConclusionBlock`, colonne droite de 60 mm, sur la dernière page. Les pages intermédiaires réservent le même bloc bas droit avec `RapportSignatureReserve`, sans second tableau et sans cadre de conclusions vide. Les mesures PMT et la pagination de 22 lignes par page ne changent pas : le cadre occupe la même hauteur que les trois lignes d'origine. E-18, la largeur utile à l'impression, reste ouvert. Cette présentation attend une nouvelle recette.

## Inventaire Importé du 28 novembre 2026

Décision permanente : `Importé` et `Importée` désignent l'origine, pas un statut opérationnel. L'inventaire ci-dessous est l'état lu avant la correction. La section suivante enregistre les transitions appliquées. Aucune validation technique n'a été attribuée.

Essais de `core.essais`, 26 lignes, toutes au statut `Importé`, cycle `Brouillon`, avec date de début, date de fin et résultats. Aucune révision dans `core.essai_revisions`. `validated_at` est vide.

| Méthode | Nombre | Réalisation | Cycle |
| --- | --- | --- | --- |
| ID | 15 | Dates et résultats présents | Brouillon |
| WE | 10 | Dates et résultats présents | Brouillon |
| SO | 1 | Dates et résultats présents | Brouillon |

Feuilles de `core.feuilles_terrain`, 48 lignes. Toutes ont une date de feuille et des résultats. Aucune révision.

| Méthode | Nombre | Statut enregistré | Cycle |
| --- | --- | --- | --- |
| DE | 18 | Importée | Brouillon |
| DE | 1 | Importée | Émis |
| SC | 12 | Importée | Brouillon |
| SC | 3 | Importée | Correction demandée |
| PMT | 8 | Importé | Brouillon |
| SO | 6 | Importée | Brouillon |

La provenance reste dans les champs existants. Les 26 essais ont des observations. Quarante feuilles ont des observations. Les huit feuilles PMT portent la provenance dans `resultats_json`. L'ancienne table `core.pmt_essais` contient encore huit lignes `Importé`, avec fichier source : elle n'est pas le support opérationnel et n'entre pas dans la transition proposée.

D'autres objets portent le même libellé et ne font pas partie de cette transition d'essais : 1 affaire, 12 demandes, 47 interventions, 17 échantillons.

La précision du 28 novembre 2026 remplace la proposition de statut `Brouillon`. Les essais présents sont des essais réalisés, sauf les deux feuilles PMT vierges. Leur statut opérationnel est `Terminé`. Le cycle de validation reste celui qui était enregistré.

## Statuts opérationnels du 28 novembre 2026

Sauvegarde `backups/mc01-statut-termine-2026-11-28/ralab5_beta-avant-statut-termine.dump` (3 254 071 octets). Elle a été restaurée dans `ralab5_beta_tmp_statut2811`, comparée à `ralab5_beta` (61 essais, 62 feuilles, mêmes empreintes), puis cette base temporaire a été supprimée. `ralab5_beta` n'a pas été restaurée par-dessus.

Une transaction a ensuite modifié uniquement la colonne `statut`. Les mesures, les résultats, les dates, les rattachements, les observations, les cycles, `validated_at`, `validated_by` et les révisions sont restés identiques. `core.essai_revisions` reste vide. Aucune révision, validation, signature ou émission n'a été créée.

| Objets | Avant | Après | Cycle conservé |
| --- | --- | --- | --- |
| 15 ID, 10 WE, 1 SO | Importé | Terminé | Brouillon |
| 1 ID, 1 CBR, 1 CBRI, 1 DF, 1 GR, 7 PLD, 1 PN, 1 VBS, 2 WE | Programmé ou Programme | Terminé | Brouillon |
| 1 IPI | Programmé | Terminé | À valider |
| 18 DE | Importée | Terminé | Brouillon |
| 1 DE, `2023-SP-DE0001` | Importée | Terminé | Émis |
| 12 SC | Importée | Terminé | Brouillon |
| 3 SC | Importée | Terminé | Correction demandée |
| 8 PMT historiques | Importé | Terminé | Brouillon |
| 1 PMT | Brouillon | Terminé | Brouillon |
| 1 PMT, `2026-SP-PMT0003` | Programmé | Terminé | Brouillon |
| 6 SO | Importée | Terminé | Brouillon |
| 2 PLD, 2 SC, 2 SO | Planifiée | Terminé | Brouillon |
| 1 VC, `2026-SP-VC0001` | Planifiée | Terminé | Émis |
| 18 essais et 3 feuilles déjà Terminé | Terminé | Terminé | inchangé |
| `2026-SP-PMT0001` et `2026-SP-PMT0002` | Planifiée | Planifiée | Brouillon |

Après écriture : 61 essais `Terminé`, 60 feuilles `Terminé`, 2 feuilles `Planifiée`. Aucun essai ni aucune feuille opérationnelle ne porte `Importé`. Les 33 observations d'essai et les 22 observations de feuille qui mentionnent l'import sont inchangées. Les feuilles PMT conservent aussi la provenance dans `resultats_json`.

La feuille `2023-SP-DE0001` a un cycle `Émis`, `validated_at` vide et `validated_by` vide. Aucune ligne de `core.essai_revisions` et aucun événement de `core.essai_events` ne portent cette feuille. Le JSON de résultats contient un historique local de 13 actions, dont la plus récente est une émission datée du 22/05/2026 à 08:47. Cet historique ne constitue pas une révision officielle. Le cycle `Émis` a été laissé en l'état. Le statut opérationnel `Terminé` vient de la réalisation de l'essai.

Les écritures futures d'un essai ou d'une feuille importés posent `Terminé` dans `import_essais_de.py`, `import_essais_sc.py`, `historical_lab_import_service.py` et `reconcile_rebuilt_lab_history.py`. Les séries, les échantillons, les interventions, les affaires et l'ancienne table `pmt_essais` ne sont pas réécrits. Aucun import n'a été lancé.

Compteurs du Laboratoire sur les 123 fiches de consultation : 2 essais à lancer (`2026-SP-PMT0001`, `2026-SP-PMT0002`), 0 en cours, 0 à relire, 0 à valider dans la file ouverte. Le cycle conserve 1 essai `À valider`, 3 feuilles `Correction demandée` et 3 objets `Émis`. Ces objets sont terminés sur le plan opérationnel. Cette correction attend une nouvelle recette. E-18 reste ouvert. E-19 réserve 1 affaire, 12 demandes, 47 interventions et 17 échantillons.

## Fiche à compléter par l’utilisateur

| ID | Date | Opérateur | Résultat observé | Identités relevées | Statut |
| --- | --- | --- | --- | --- | --- |
| MC01-T01 | | | | | Non testé |
| MC01-T02 | | | | | Non testé |
| MC01-T03 | | | | | Non testé |
| MC01-T04 | | | | | Non testé |
| MC01-T05 | | | | | Non testé |
| MC01-T06 | | | | | Non testé |
| MC01-T07 | | | | | Non testé |
| MC01-T08 | | | | | Non testé |
| MC01-T09 | | | | | Non testé |
| MC01-T10 | | | | | Non testé |
| MC01-T11 | | | | | Non testé |
| MC01-T12 | | | | | Non testé |
| MC01-T13 | | | | | Non testé |
| MC01-T14 | | | | | Non testé |
| MC01-T15 | | | | | Non testé |
| MC01-T16 | | | | | Non testé |
| MC01-T17 | | | | | Non testé |
| MC01-T18 | | | | | Non testé |
| MC01-T19 | 27/11/2026 | Utilisateur | Feuille `2026-SP-PMT0001` créée. Ligne de plan supplémentaire, compteur « coupe », absente du Laboratoire. | `2026-SP-I0031`, `2026-SP-PMT0001` | Constat partiel |
| MC01-T20 | 27/11/2026 | Utilisateur | `2026-SP-PMT0002` distinct de `2026-SP-PMT0001`. Deux lignes PMT restent dans le plan. | `2026-SP-I0031`, `2026-SP-PMT0001`, `2026-SP-PMT0002` | Constat partiel |
| MC01-T21 | | | | | Non testé |
