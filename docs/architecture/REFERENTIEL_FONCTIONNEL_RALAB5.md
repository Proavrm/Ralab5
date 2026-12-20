# RaLab5 — Référentiel fonctionnel

**Version :** 1.42 — socle temporel commun ARCH-TEMPS, 20 décembre 2026  
**Date :** 27 novembre 2026  
**Périmètre :** cycle opérationnel du laboratoire, essais terrain et laboratoire, prestations techniques  
**Emplacement :** `docs/architecture/REFERENTIEL_FONCTIONNEL_RALAB5.md`  
**Statut :** référence officielle du cycle opérationnel. Décisions D01 à D11 approuvées. Ce document ne constitue ni une recette, ni une autorisation de modifier le code.

## Mode d'emploi

Ce document définit le fonctionnement cible du RaLab5. Il ne constitue ni un constat de recette, ni une autorisation de modifier le logiciel. Le code actuel permet d'identifier les mécanismes existants ; il ne prime pas sur les décisions métier approuvées.

Les mentions suivantes distinguent les niveaux de maturité :

- **[VALIDÉ]** : règle métier approuvée par le responsable du projet.
- **[EXISTANT]** : mécanisme identifié dans le code par les audits, sans présumer de sa validation opérationnelle.
- **[ÉCART]** : divergence entre le fonctionnement actuel et une règle cible, ou limitation identifiée.
- **[À PRÉCISER]** : règle détaillée ou choix d'implémentation non arbitré.
- **[DIFFÉRÉ]** : développement à traiter lors d'une étape dédiée.

Les prescriptions de conception qui précisent une décision sans avoir été explicitement arbitrées sont signalées comme telles. En cas de contradiction ou d'ambiguïté, demander une décision métier avant de développer.

Ne supprimer aucun champ, aucune action et aucune fonctionnalité existante sans demande explicite ou validation préalable du responsable du projet. Cette règle est permanente pour tous les développements présents et futurs.

### Sources et limites

- Audits Cursor du 27/11/2026 : fonctionnement natif des essais, chronos et dates ; DE comme référence terrain ; audit global du cycle manuel (sections A à L).
- Décisions métier D01 à D09 approuvées dans les échanges du 27/11/2026. La décision finale sur l'année du chrono remplace les propositions antérieures fondées sur l'année de création informatique. D10, architecture commune des essais, et D11, persistance relationnelle PostgreSQL, sont des règles permanentes ultérieures.
- Les audits sont des lectures du code et, pour certains constats, de la base locale de test. Aucun scénario opérationnel complet n'a été exécuté. Des fonctions et certaines lignes ont été citées dans les audits. Ce référentiel ne reprend pas un inventaire complet des clés étrangères. Les anciens fichiers `docs/RaLab_referentiel_metier_*.txt` restent des documents de travail antérieurs. En cas de contradiction sur le cycle opérationnel, D01 à D11 et le présent document priment.
- Les valeurs historiques et les résultats importés actuellement présents ne constituent pas un référentiel métier. Le développement vise en priorité la création et la réalisation manuelles. Aucun import, nettoyage ou effacement de données n'est autorisé par ce document.

## 0. Registre des décisions approuvées

| ID | Décision | Règle cible |
|---|---|---|
| D01 | Création selon le point d'entrée | Préparation : confirmation de la préparation/programmation ; intervention : création explicite ; feuille vierge : premier enregistrement ; prélèvement/réception : confirmation des essais ; échantillon : ajout d'un nouvel essai. Planning à définir séparément. |
| D02 | Année du chrono | Année de réalisation réelle de l'essai. Avant réalisation, la date de création sert de date provisoire ; la date réelle la remplace. En cas de changement d'année, attribution d'un chrono dans la séquence de l'année correcte. |
| D03 | Historique des chronos | Aucun chrono attribué ne peut être réattribué à un autre essai, y compris après suppression, abandon ou changement d'année. Historique conservé et recherche par ancien chrono. |
| D04 | Identité et ouverture | Plusieurs essais de même méthode possibles dans une intervention. Ouvrir exclusivement l'objet sélectionné ; ne jamais ouvrir automatiquement le dernier essai du même code. Créer et ouvrir sont deux actions distinctes. |
| D05 | Origine du matériau | Fiche de prélèvement si collecte par le laboratoire ; fiche de réception si matériau fourni. Aucun prélèvement fictif. Les deux parcours conduisent aux échantillons. |
| D06 | Rapports | Visualisation, impression, téléchargement, enregistrement et envoi possibles. Aucun fichier PDF stocké dans la base de données. |
| D07 | Contre-essai | Nouvel essai indépendant, avec sa propre identité et son chrono, lié à l'essai initial sans écrasement de celui-ci. |
| D08 | FNC | Création uniquement sur décision de l'utilisateur autorisé ; aucune création automatique sur un résultat non conforme. |
| D09 | Planning | Prochain développement transversal. Ne pas fixer maintenant ses fonctionnalités définitives ni empêcher la création, l'organisation ou la programmation future des objets. |
| D10 | Architecture commune des essais | Règle permanente, pour MC01 et pour toute méthode future. Création, identification, rattachements, chronos, dates, stockage, enregistrement, ouverture, navigation, recherche, rapport, validation et révisions sont transversaux. Les différences admises portent sur la norme, les paramètres, les mesures, les calculs, la validité, la conformité et la présentation. Une architecture historique différente n'est pas une justification. Une exception exige une nécessité technique démontrée et une validation explicite. Le PMT rejoint le circuit terrain. Deux supports laboratoire et terrain peuvent rester distincts. Ils ne doivent pas produire deux comportements. |
| D11 | Persistance relationnelle PostgreSQL des essais | Règle permanente, validée le 20 décembre 2026, pour toute méthode terrain ou laboratoire, présente ou future. Toute donnée métier opérationnelle a une source de vérité relationnelle identifiée. Chaque méthode a ses tables techniques. Les informations communes utilisent les structures communes. Aucune table universelle de mesures. Aucune duplication d'une information déjà disponible par relation. L'identité terrain est `core.feuilles_terrain`. L'identité laboratoire est `core.essais`. Le JSON et le JSONB restent autorisés pour l'API, les snapshots figés, les archives sources et la traçabilité justifiée. Ils ne sont pas la source opérationnelle des mesures, résultats, informations générales, critères, associations ou d'une copie de feuille hydratée. Après validation définitive d'ARCH01, la PMT relationnelle est la référence d'architecture des essais terrain. La mise en conformité des autres modules existants est coordonnée progressivement. |

---

## 01. Architecture fonctionnelle générale

### 1.1 Objets et relations

```mermaid
flowchart TD
    A[Affaire RST] --> D[Demande]
    A --> P[Passation facultative]
    P -->|Génère ou lie| D
    D --> C[Campagne facultative]
    D --> I[Intervention directe]
    C --> I
    D --> NT[Note technique : intervention particulière]
    I --> F[Essai terrain / feuille dédiée]
    I --> PR[Fiche de prélèvement]
    D --> RE[Fiche de réception : cible]
    PR --> E[Échantillon]
    RE --> E
    E --> L[Essai laboratoire]
    I -->|Accès direct selon méthode| L
    I -.-> IM[Implantation : développement dédié]
    F --> R[Rapport]
    L --> R
    R --> V[Validation et révisions]
    V --> EM[Émission et actions documentaires]
```

Le schéma exprime des relations fonctionnelles, pas une obligation de créer une table par nœud. Le rattachement précis de la fiche de réception dans l'interface reste à concevoir.

**[EXISTANT]** L'affaire est la racine obligatoire du circuit contractuel ; passation et campagne sont facultatives. Une intervention peut porter des essais terrain et des prélèvements simultanément. La note technique est une nature particulière d'intervention rattachée directement à la demande. Un essai laboratoire peut aussi être rattaché directement à l'intervention suivant le parcours disponible.

**[VALIDÉ]** La méthode technique ne détermine pas les règles transversales de création, d'identification, de navigation et de gestion. Un essai possède une identité propre, indépendamment de ses points ou de ses mesures élémentaires.

### 1.2 Deux circuits techniques, une logique de gestion

| Circuit | Identité | Références existantes |
|---|---|---|
| Laboratoire | `core.essais` | IPI, PN, et les autres feuilles de laboratoire dédiées |
| Terrain | `core.feuilles_terrain`, série associée `core.series_essais_terrain` | DE, DF, PL, PLD, WES, PMT et les autres essais de terrain |

**[VALIDÉ — D10]** Le PMT n'est pas un cas particulier de gestion, ni pour MC01 ni pour les développements suivants. Sa profondeur de macrotexture reste propre à la méthode. Tout le reste rejoint le circuit terrain. L'identité opérationnelle d'un essai terrain est `core.feuilles_terrain`. Les tables historiques `core.pmt_reports`, `core.pmt_essais_points`, `core.pmt_essais`, `core.pmt_campaign_interventions` et `core.pmt_campaigns` ont été supprimées le 28 novembre 2026 par la migration `0013_drop_legacy_pmt_tables`, après sauvegarde vérifiée. `core.essais_terrain` a été supprimée le même jour par `0014_drop_legacy_essais_terrain`. Aucune couche de compatibilité ne les remplace. Les essais de laboratoire, y compris CFE, restent dans `core.essais`. Les essais de terrain restent dans `core.feuilles_terrain`.

**[VALIDÉ — D11]** L'identité de feuille ou d'essai n'interdit pas les tables techniques de la méthode. La PMT rattache `core.pmt_fiche` et `core.pmt` à `core.feuilles_terrain`. Une feuille PMT correspond à une seule surface d'essai. Les critères sont ceux de la fiche. Les points sont rattachés directement à la feuille. Les opérateurs et les équipements des feuilles terrain sont portés par `core.feuille_operateurs` et `core.feuille_equipements`, avec de vraies clés étrangères, sans recopie des noms, emails, codes ou désignations du référentiel. Les mesures, critères et informations générales opérationnelles ne dépendent pas de `resultats_json`, de `payload_json` ni d'une colonne JSONB. **[EXISTANT]** Plusieurs méthodes terrain conservent encore des résultats dans `resultats_json`, et des essais laboratoire dans `resultats`. Cet état de code est un écart à D11. Il ne définit pas l'architecture cible. Leur mise en conformité est coordonnée progressivement, sans refonte spontanée.

La DE reste la référence fonctionnelle du circuit terrain, sans reproduire ses défauts de stockage. IPI et PN restent la référence du circuit laboratoire. Aucune table unique de mesures n'est imposée. Les deux identités restent distinctes tant qu'elles rendent le même service à l'utilisateur. Après validation définitive d'ARCH01, la PMT relationnelle devient la référence d'architecture des essais terrain.

## 02. Affaires et passations

**[EXISTANT]** L'affaire identifie le chantier et son contexte contractuel : référence RST, client, agence, intervenants, contacts et documents. La référence est fournie à la création. Une affaire peut recevoir plusieurs demandes.

La passation est un objet facultatif rattaché à une affaire. Elle transmet les informations et documents nécessaires et peut générer ou lier une demande. Elle n'est pas une condition préalable à toute prestation du laboratoire. Les demandes issues d'une passation présentent actuellement des restrictions de modification des prestations.

**[À PRÉCISER]** Les règles détaillées de modification des informations héritées, de synchronisation des documents et de clôture relèvent du module concerné. Ne pas imposer une nouvelle règle d'héritage à partir de ce seul document.

## 03. Demandes

La demande représente la prestation sollicitée auprès du laboratoire. Elle peut être créée depuis une affaire existante, directement ou via la passation. Elle rassemble les besoins, les prestations, le laboratoire, la priorité et les documents nécessaires.

**[EXISTANT]** `affaire_rst_id` est obligatoire. Une demande peut porter plusieurs interventions, avec ou sans campagne. La demande constitue un point de consultation des essais laboratoire et des feuilles terrain.

Une demande ne doit pas être confondue avec un essai déjà créé. La sélection d'une méthode dans l'expression du besoin ne suffit pas à prouver l'existence d'un essai individuel.

**[VALIDÉ]** Une demande créée depuis une affaire existante présélectionne cette affaire. Les prestations demandées restent dans la demande. Elles s'affichent en lignes compactes : famille, description du besoin, volume estimé, statut, détail et accès au module correspondant. Les neuf ajouts de familles restent disponibles. Une prestation ne crée ni intervention ni essai.

**[À PRÉCISER]** Les règles détaillées de sélection des prestations, de validation, d'annulation, de clôture et de propagation des modifications ne sont pas arbitrées par les décisions D01 à D09.

## 04. Campagnes

Une campagne organise un ensemble de contrôles ou de prestations dans une demande : périmètre, objectifs, zones, période prévisionnelle, méthodes et critères envisagés.

**[EXISTANT]** La campagne est facultative. Les interventions sont créées séparément. `types_essais_prevus` et `criteres_controle` sont actuellement des informations textuelles. La campagne ne crée pas automatiquement les interventions ni les essais et ne liste pas directement l'ensemble des essais réalisés.

Ces constats ne constituent pas à eux seuls des anomalies. Une campagne n'est ni une intervention ni une méthode d'essai. Ne pas transformer la liste de types de campagnes en catalogue d'essais ou de tâches élémentaires.

**[À PRÉCISER]** Le degré de structuration du programme, les fréquences, les seuils et leurs liens avec les essais futurs seront définis selon les besoins métier et le développement du Planning.

## 05. Interventions

L'intervention constitue le contexte opérationnel du travail. Elle est liée à une demande ; la campagne est facultative. Elle porte notamment la nature du travail, les dates, les opérateurs et les informations utiles à la réalisation.

### 5.1 Variantes

| Variante | État constaté / cible |
|---|---|
| Contrôle terrain ponctuel | Circuit présent ; accès transversal à corriger |
| Campagne avec plusieurs interventions | Présent ; sorties créées séparément |
| Plusieurs méthodes dans une intervention | Possible dans le modèle ; parcours à tester |
| Plusieurs essais de même méthode | Autorisé par D04 ; sélection et création à corriger |
| Prélèvement seul | Circuit existant |
| Intervention mixte : terrain et prélèvement | Possible d'après le code ; test manuel nécessaire |
| Intervention complémentaire | Ajout d'essai possible avec limites actuelles |
| Intervention reportée ou annulée | Date modifiable, statut `Annulée` ; déroulement détaillé à préciser |
| Intervention sur plusieurs jours | Case « Plusieurs jours » dans « Date / créneau » ; `date_fin` seulement si elle est cochée |
| Prestation sans essai | Note technique existante, une par demande d'après l'audit |

### 5.2 Règles

**[VALIDÉ — D04]** Une intervention ne limite pas le nombre d'essais d'une méthode. Chaque essai est sélectionné individuellement. L'ouverture de l'essai demandé ne crée pas de nouvel objet et ne redirige jamais vers un autre essai. La recherche d'une méthode officielle présente un seul résultat : le code terrain et la fiche de compétence du même code sont regroupés, avec la désignation, la catégorie et la norme disponibles. Deux méthodes de codes différents restent distinctes. Aucun catalogue supplémentaire n'est créé.

**[VALIDÉ]** Le technicien choisi dans l'annuaire officiel lors de la préparation conserve son identité officielle sur la feuille. Cette reprise ne confirme pas sa participation réelle et ne convertit pas un nom historique en compte. Le circuit de signature n'est pas modifié.

**[EXISTANT]** Le passage de l'intervention à `En cours` ou `Réalisée` impose un technicien. Cela ne constitue pas une vérification d'habilitation.

**[VALIDÉ]** Une intervention se crée par le même sélecteur depuis la demande, y compris lorsqu'aucune campagne n'existe, depuis la liste des interventions, depuis les vues Planning et Board de la préparation, et depuis une campagne. La campagne reste facultative. Cette création n'enregistre pas de campagne fictive. Le sélecteur propose huit familles : essais et contrôles terrain, prélèvements, visites et constats, reconnaissances géotechniques, suivi et assistance technique, instrumentation et matériel, relevés topographiques, autre intervention. Les méthodes d'essai se choisissent dans la fiche, et une intervention peut en contenir plusieurs. La finalité reste distincte de la famille et n'est pas imposée de façon unique. Les visites conservent la distinction entre visite chantier, constat, recontrôle, contre-visite, visite G3 et réunion technique. Une création depuis une campagne propose une famille cohérente au lieu de recopier le type de campagne. Les libellés déjà enregistrés restent consultables et ne sont pas convertis. Les notes techniques G3 et l'étude de dimensionnement conservent leur circuit.

**[VALIDÉ]** Le champ existant « Date / créneau » porte une seule date prévue par défaut. La case « Plusieurs jours » affiche la date de fin. Les colonnes opérationnelles de programmation sont `date_debut_prevue`, `heure_debut_prevue`, `date_fin_prevue` et `heure_fin_prevue`. Les alias de transport `date_intervention`, `date_fin`, `heure_debut` et `heure_fin` restent acceptés. Les heures sont facultatives. Une heure encore présente seulement dans `observations` est lue tant que la colonne correspondante est vide, puis enregistrée dans la colonne : les horaires n'ont plus deux sources indépendantes. Si l'heure de fin est antérieure à l'heure de début et qu'aucune date de fin n'est renseignée, cette fin appartient au lendemain et l'affichage est « Nuit du … ». Une période explicite s'affiche « Du … au … ». Une date seule garde l'affichage d'une journée. Les dates de réalisation des essais restent indépendantes de cette période. Un séjour continu utilise le début et la fin. Les créneaux séparés par une interruption ne sont pas représentés par cette période ; ils restent pour le Planning.

**[VALIDÉ]** La création explicite d'une intervention, sa consultation et la création d'un essai de terrain rattaché ne dépendent pas de `demande_enabled_modules`. Une prestation demandée décrit un besoin et n'autorise pas l'enregistrement. Une intervention non prévue peut être enregistrée sans campagne et sans prestation préalable, dans le respect de l'identité, des permissions, du périmètre, de la demande, de l'affaire et du laboratoire. Les essais de laboratoire et les échantillons conservent leur contrôle de module jusqu'à leur recette. La table, les données historiques, la passation et le circuit des notes techniques restent en place. Une note technique peut encore activer `etude_technique`. Les autres créations n'activent pas de module et ne créent pas d'objet automatiquement.

**[VALIDÉ]** La fiche d'intervention regroupe les champs existants en identification, organisation, contact et accès, consignes. L'annuaire complet n'est plus affiché en permanence : la fiche permet de rechercher un contact, d'ouvrir l'annuaire, de saisir un contact structuré, les horaires, les consignes et l'accès. Ces informations restent reprises par la feuille de mission. Les personnes prévues utilisent l'annuaire des identités officielles tout en conservant le texte historique. Elles restent distinctes des opérateurs qui réalisent et signent un essai. Aucun champ ni aucune action de la fiche n'est retiré.

**[VALIDÉ]** Une intervention sans campagne s'affiche dans « Interventions hors campagne ». Elle n'est pas présentée comme une campagne, et elle n'entre pas dans le nombre de campagnes. La consultation et la création d'intervention restent disponibles.

**[À PRÉCISER]** Changement de ressources, report, annulation partielle et clôture. Ne pas modifier automatiquement les dates d'essais déjà réalisés lorsque l'intervention est reprogrammée sans règle métier validée.

## 06. Préparation technique

La préparation définit ce qui sera réalisé : méthodes, zones, support, matériau, couche, objectifs, critères, nombre de points prévu, documents, opérateurs et équipements envisagés, selon la méthode et les informations effectivement disponibles.

**[VALIDÉ — D01]** Distinguer une simple intention d'essai, une préparation confirmée/programmée, une création explicite et la réalisation. La confirmation d'un essai dans la préparation crée l'objet qui sera ensuite ouvert pour réalisation. La consultation seule ne crée rien. Le cadre d'identification de la préparation affiche un résumé compact des prestations demandées, dans les vues Planning et Board. Ces prestations restent gérées dans la demande.

**[EXISTANT]** Pour PL, PLD et WES, `observations.portance_preparation` est encore recopié dans `resultats_json.preparation` d'une feuille vide et non verrouillée. Une feuille déjà mesurée ne doit pas être réécrite quand la préparation de l'intervention change. Le besoin fonctionnel de préparation technique de la portance est conservé. Son stockage JSON n'est pas une source cible au sens de D11. La DE ne dispose pas de cette même préparation technique ; il ne faut pas supprimer celle de la portance pour imiter la DE. La reprise relationnelle de ces méthodes reste coordonnée, sans refonte spontanée.

**[VALIDÉ — PMT03]** La préparation technique d'un essai se fait à la création de sa feuille, dans un modal commun. La feuille officielle est ensuite la source unique des informations prévues et réalisées. L'intervention organise la mission et présente la synthèse des feuilles rattachées. Elle ne conserve pas une seconde préparation technique. L'annulation du modal ne crée ni feuille, ni chrono, ni brouillon. Seules les informations nécessaires à la création sont obligatoires. Aucun seuil contractuel n'est introduit par défaut. Le nombre d'essais ponctuels prévu crée des lignes prévisionnelles vides sur la même feuille. Ces lignes ne sont pas des résultats et n'entrent pas dans les statistiques ni dans le nombre réalisé. Le PMT est la première adaptation de ce principe. Il n'entre pas dans `PORTANCE_METHODS`. La norme de référence est NF EN 13036-1:2010 (P 98-831-1). Les critères historiques déjà enregistrés ne sont pas réécrits. Une feuille qui a déjà une mesure ne reçoit pas une préparation appliquée après coup. La recette manuelle de cette préparation est constatée le 28 novembre 2026. Le détail est dans `docs/architecture/PMT03_PREPARATION.md`.

**[VALIDÉ — PMT04]** L'acquisition des mesures et le calcul de la profondeur moyenne de texture utilisent un seul moteur, `pmt-macrotexture-1`, selon NF EN 13036-1:2010 §6 : PMT = 4 × V / (π × Dm²). Les modes sont les diamètres individuels, le diamètre moyen saisi, la PMT saisie et le résultat historique importé. Une série de moins de quatre diamètres ne produit pas de PMT. Une PMT saisie n'est pas présentée comme un calcul de RaLab5 et ne reconstruit ni volume ni diamètre. Le volume commun n'altère pas une mesure déjà calculée. Les résultats historiques ne sont pas recalculés. Le détail est dans `docs/architecture/PMT04_MESURES.md`.

**[VALIDÉ — PMT05]** La calculabilité, l'exploitabilité, la validité technique et la conformité contractuelle restent distinctes. Une PMT calculable n'est pas déclarée valide : aucun formulaire de contrôle normatif n'est ajouté, et la validité technique reste non vérifiée. Une PMT saisie ou importée est exploitable lorsque sa valeur est un nombre positif ou nul, sans inventer les diamètres ou le volume manquants. Le domaine 0,25 à 5 mm n'est pas un seuil. La recommandation du paragraphe 5.4, au moins quatre mesures ponctuelles, est informative et ne bloque pas la conclusion. Le nombre de points prévu n'est pas un minimum contractuel. Un nombre minimal n'est pris en compte que s'il est explicitement enregistré dans les critères officiels de la fiche. La source officielle des trois critères est la fiche relationnelle PMT : seuil individuel, moyenne minimale et proportion minimale, avec leur activation, leur source et leur référence. `meta.criteres` reste l'objet d'échange API et d'interface. Le modal de préparation et la feuille de réalisation lisent et écrivent ces mêmes critères, sans en faire une seconde source opérationnelle. L'enregistrement ne recopie plus ces critères dans `criteria_pmt_min` ni dans `criteria_source`. L'ancien seuil `criteria_pmt_min` est transféré dans `individuel_pmt_min_mm` sans activer le critère. S'il diffère de la source officielle, la feuille le signale et aucune de ces valeurs n'est supprimée. Neuf feuilles historiques de `ralab5_beta` conservent le seuil `0,4` sans critère actif ; ce seuil n'est pas évalué, n'est pas activé et n'est pas effacé. Les colonnes de recette `criteria_pmt_min`, `hist_*` et `constat_*` ne font pas partie de l'architecture définitive. Les anciens constats sont regroupés dans `description_visuelle`. Les statistiques historiques restent dans l'archive de provenance. Lors de la reprise officielle, le seuil opérationnel de PMT0003 est corrigé à `0,4` mm conformément au classeur vérifié, sans réécrire les révisions figées. PMT0004 conserve sa date réelle du 01/12/2026. Les statistiques sont calculées pour la surface unique de la feuille : effectif exploitable, moyenne arithmétique, minimum, maximum et écart-type expérimental de diviseur n − 1, absent si n est inférieur à 2. Une autre surface indépendante fait l'objet d'une autre feuille PMT. Les mesures exploitables non conformes restent dans ces statistiques. Chaque critère actif est évalué seul. Les états sont Conforme, Non conforme, Non évalué et Non applicable. Sans critère actif, la conclusion est Non évaluée. Un critère actif non conforme entraîne une conclusion non conforme. Sans critère non conforme, un critère actif non évalué empêche de conclure à la conformité. Tant que des lignes prévues restent vides, une synthèse qui serait conforme est affichée comme provisoire. Les statistiques historiques importées ne sont pas recalculées. La formule, les modes d'acquisition, le tableau de mesures et les rapports ne sont pas modifiés. Le détail est dans `docs/architecture/PMT05_VALIDITE.md`.

**[VALIDÉ]** La préparation est transversale. L'action « Préparation » précède « Ouvrir » pour chaque fiche, terrain ou laboratoire, et ouvre `FeuilleCreationModal`. La partie commune programme l'essai : période de l'intervention, date ou plusieurs jours, heures, technicien prévu, matériel prévu adapté à la méthode, quantité prévue adaptée à la méthode et instructions. La partie technique n'affiche que les paramètres déjà développés pour la méthode. Pour le PMT, elle reste intégralement celle du modal. Pour PL, PLD et WES, les zones, critères et points déjà présents sur la feuille officielle restent la préparation technique. L'ouverture de la feuille ne recopie pas le document d'intervention. Si la feuille a des zones, le panneau de l'intervention lit et enregistre ces zones sur la feuille. Si la feuille n'en a pas, le document d'intervention est conservé et n'est pas effacé. S'il n'y a qu'une zone, la quantité commune ajuste son nombre de points. S'il y en a plusieurs, le total est affiché et le détail des zones n'est pas remplacé par un second nombre. Les autres méthodes n'affichent que la partie commune. Aucun paramètre technique ne leur est inventé, et les sections PMT ne leur sont pas montrées. Chaque essai conserve sa programmation dans sa préparation officielle, sur `core.feuilles_terrain` ou `core.essais`. Une programmation hors de la période de l'intervention est signalée et n'est pas corrigée automatiquement. La modification explicite ne réécrit ni la réalisation, ni les résultats, ni les volumes, ni la provenance, ni les documents. Pour le PMT, la feuille conserve sa surface unique et les lignes prévisionnelles utiles ne sont pas supprimées. Une consultation ou une annulation n'écrit rien. Si aucune valeur prévue ne change, `updated_at` ne change pas. Chaque modification réelle est tracée dans `core.essai_events`. Une fiche verrouillée se consulte et ne s'enregistre pas. Sans programmation explicite, l'affichage « Prévue » reprend la date réelle déjà enregistrée, sans créer de préparation. Le Planning et le mobile, non commencés, devront ouvrir ce même modal. La durée prévue de l'essai reste distincte du temps d'occupation des techniciens et des équipements. La recette manuelle de cette évolution n'est pas encore constatée.

**[VALIDÉ]** Une fiche a deux interfaces et une seule source. Le modal de préparation renseigne et modifie la fiche officielle. À la réouverture, il affiche les valeurs actuelles de cette fiche. Une modification dans le modal est visible dans la feuille, et une modification dans la feuille est visible dans le modal. Il n'y a pas une seconde copie à synchroniser, ni par `valeurs_heritees`, ni par un report inverse. La section, la couche, le produit, la formulation, la date de mise en œuvre, l'objectif, la source, les opérateurs, le matériel et les instructions du PMT sont les champs de la fiche. Les critères de réception du PMT en font partie : le modal et la feuille de réalisation lisent et écrivent les mêmes critères officiels de la fiche, avec l'activation, le seuil, la source et la référence de chaque exigence. `meta.criteres` n'est que l'objet d'échange. Aucune des deux interfaces ne tient une copie séparée. Le profil et les positions sont ceux des lignes. Une série de profils déjà différents n'est pas remplacée par une seule valeur. Le nombre de points affiché reprend le nombre enregistré, ou le nombre de lignes lorsqu'aucun nombre n'a été enregistré. Changer ce nombre prépare des lignes vides et ne supprime pas une mesure réalisée. La programmation prévue, avec ses dates et ses heures, est enregistrée une fois. Elle se consulte et se modifie dans le modal de préparation, y compris pour le futur Planning. La feuille de réalisation n'affiche que « Date essai ». Si aucune date réelle n'est enregistrée, ce champ montre la date de début prévue et le technicien peut la modifier. Cet affichage n'écrit pas la date réelle et ne change pas l'enregistrement. Une date réelle déjà enregistrée n'est pas remplacée par la date prévue. Une date réelle confirmée n'est pas déplacée par une reprogrammation. Une date seulement proposée ne change pas le chrono. Une reprogrammation ou un changement de période d'intervention qui crée un écart avec la période de l'intervention ou avec une date réelle déjà enregistrée est refusée tant que l'utilisateur n'a pas annulé, corrigé les dates ou confirmé avec un motif. Le motif, l'auteur, la date et les anciennes et nouvelles valeurs sont tracés. Les dates réelles, les résultats et les programmations des autres fiches ne sont pas modifiés automatiquement. Le même principe vaut pour les fiches terrain et laboratoire, sur `core.feuilles_terrain` et `core.essais`. Une consultation n'écrit rien. Lorsqu'une information historique existe à plusieurs emplacements et que la valeur officielle n'est pas certaine, elle n'est pas supprimée.

**[VALIDÉ]** L'existence d'une préparation n'est pas un état d'initialisation. La demande affiche sa référence et l'action « Ouvrir la préparation ». La mention « non initialisée » ne décrit pas une préparation déjà accessible dont seuls d'anciens champs de configuration sont vides. La phase et les informations de suivi restent affichées lorsqu'elles sont renseignées. Ouvrir cette préparation ne la crée pas, ne change pas sa phase et n'active aucun module.

**[À PRÉCISER]** Moment exact de confirmation d'une préparation et intégration future au Planning. La création d'une intervention ou d'une campagne n'implique pas automatiquement la création de tous les essais mentionnés dans du texte.

## 07. Prélèvements et réceptions

**[VALIDÉ — D05]** Deux origines distinctes du matériau :

```mermaid
flowchart LR
    P[Fiche de prélèvement] --> E[Échantillon ou échantillons]
    R[Fiche de réception] --> E
    E --> L[Essais laboratoire]
```

- **Prélèvement** : collecte effectuée par le laboratoire, avec les informations de provenance et de réalisation.
- **Réception** : matériau fourni au laboratoire par le client, le chantier ou un tiers. La fiche doit être une fiche de réception, et non un prélèvement fictif.

Les deux parcours convergent vers le même circuit d'échantillons et d'essais. La confirmation des essais associés relève de D01.

**[EXISTANT]** Le prélèvement peut créer l'échantillon et les essais sélectionnés au statut `Programmé`. L'API permet un échantillon sans prélèvement, rattaché à une demande.

**[ÉCART]** Le parcours utilisateur habituel part du prélèvement ; la fiche de réception distincte n'est pas attestée comme implémentée.

**[À PRÉCISER]** Composition exacte de la fiche de réception, numérotation, rattachements, réceptionnaire, fournisseur, état et quantité du matériau, documents, cas de réception multiple. Ces éléments sont des besoins à spécifier, pas des champs dont l'existence est affirmée.

## 08. Échantillons

L'échantillon identifie l'unité de matériau à laquelle sont rattachés les essais de laboratoire. Il doit être distingué du prélèvement, de la réception et de l'essai.

**[EXISTANT]** Un échantillon peut être créé depuis un prélèvement ou directement via l'API, avec demande. Le laboratoire et la fiche échantillon permettent d'ajouter des essais. Les essais programmés depuis le prélèvement peuvent être créés avant ouverture de leur feuille.

**[VALIDÉ — D01/D04/D05]** L'ajout d'un essai à un échantillon existant ne crée pas un nouveau prélèvement fictif. L'ouverture d'un essai déjà créé réutilise son identité. Un essai supplémentaire possède son propre identifiant, même s'il utilise la même méthode.

**[À PRÉCISER]** Fractionnement, sous-échantillons, quantités consommées, étiquetage, conservation, élimination et règles de rattachement des échantillons multiples. L'audit global n'établit pas que ces fonctions sont toutes disponibles.

## 09. Création et identification des essais

### 9.1 Déclencheurs (D01)

| Point d'entrée | Action utilisateur cible | Création en base | Contexte |
|---|---|---|---|
| Préparation | Confirmer la préparation / programmer l'essai | À la confirmation | Contexte de préparation récupéré |
| Intervention | Créer explicitement un nouvel essai | À la création | Intervention, demande, campagne éventuelle |
| Feuille vierge ouverte directement | Enregistrer un nouvel essai | Au premier enregistrement | Contexte à identifier et valider |
| Prélèvement | Confirmer les essais à réaliser | À la confirmation | Échantillon et contexte associé |
| Réception | Confirmer les essais à réaliser | À la confirmation | Échantillon et contexte associé |
| Échantillon existant | Ajouter un nouvel essai | À l'ajout confirmé | Échantillon existant |
| Essai existant, quelle que soit l'entrée | Ouvrir l'essai sélectionné | Aucune nouvelle création | Identité existante |
| Planning | À définir lors du développement dédié | À définir | Ne pas anticiper le comportement définitif |

**[VALIDÉ]** La création dépend du point d'entrée et de l'intention utilisateur, pas seulement de la famille de méthode. Une simple ouverture pour consultation ne crée pas d'essai. Quitter une feuille vierge directement ouverte avant son premier enregistrement ne doit pas créer de ligne. En revanche un essai explicitement programmé ou créé existe déjà avant saisie des résultats.

**[VALIDÉ — règle permanente]** Consulter un objet métier ne crée jamais un autre objet métier, pour toutes les méthodes présentes et futures. Ouvrir une intervention, une demande, une campagne, une feuille ou un rapport n'est pas une action de création d'essai. Les observations d'import restent une provenance : elles ne constituent pas une file d'attente de création. Une méthode de terrain n'est jamais créée dans `core.essais`. L'identité officielle reste `core.feuilles_terrain` pour ces méthodes, et `core.essais` pour les essais de laboratoire. Les tables techniques de méthode se rattachent à cette identité.

**[À PRÉCISER]** Parcours exact d'une feuille ouverte sans affaire, demande, intervention ou échantillon préalablement sélectionnés : informations exigées et éventuelle création des parents. Ne pas créer silencieusement de parents fictifs. L'audit actuel exige une affaire pour toute demande.

### 9.2 Identité et ouverture (D04)

- Le code de méthode (`PLD`, `DE`, `IPI`, etc.) identifie le type, jamais un essai particulier.
- Un essai dispose d'un identifiant propre, d'un chrono et d'un support technique dédié.
- L'ouverture utilise l'identité exacte de l'objet sélectionné. Si l'identifiant n'est pas unique entre familles de stockage, utiliser également son type/source (modalité technique à implémenter ou réutiliser).
- L'action « créer un nouvel essai » ne doit jamais ouvrir à la place un essai déjà présent.
- L'action « ouvrir un essai » ne doit jamais en créer un nouveau.
- Ne jamais choisir automatiquement le plus récent à partir du seul couple intervention/méthode.
- Plusieurs essais de même méthode peuvent coexister. Ajouter des points ou des mesures à un essai existant ne crée pas un nouvel essai.
- Le choix entre une nouvelle feuille et l'ajout de points appartient à l'utilisateur, selon le contrôle à réaliser. Ne pas imposer une séparation automatique par zone ou couche.

```mermaid
flowchart TD
    I[Intervention ou échantillon] --> A[Action utilisateur]
    A -->|Nouvel essai| N[Créer une nouvelle identité]
    A -->|Ouvrir essai sélectionné| O[Résoudre identité exacte]
    N --> F[Feuille dédiée de cet essai]
    O --> F
    F -->|Ajouter un point ou une mesure| F
```

### 9.3 Niveaux techniques

| Niveau | Signification |
|---|---|
| Intervention | Contexte opérationnel pouvant regrouper plusieurs essais |
| Essai / feuille | Contrôle identifié, pouvant comporter plusieurs points |
| Point | Emplacement ou unité de mesure selon la méthode |
| Mesure élémentaire | Lecture, sollicitation, répétition ou donnée brute du point |

Exemple : deux feuilles PLD sur la même intervention, chacune contenant plusieurs points. Les deux essais ont des identités distinctes ; aucun point n'est assimilé à une feuille indépendante par défaut.

### 9.4 État du code et écarts

- IPI/PN : brouillon sans identifiant dans `FeuilleLaboShell`, puis `POST /essais` au premier enregistrement ; `PUT /essais/{id}` ensuite. Le prélèvement peut créer des essais programmés immédiatement.
- Terrain : `InterventionPage.openDirectEssaiDraft` et `POST /feuilles-terrain` créent série et feuille avant saisie ; `PUT /feuilles-terrain/{id}` ensuite. Le bouton actuel peut rouvrir la dernière feuille du code : **écart D04**.
- `PreparationPage.openEssaiCreation`, `EchantillonPage.handleCreateEssai`, `LaboPage.createEssaiFromContext` constituent d'autres points d'entrée identifiés lors des audits.
- Le comportement direct depuis une feuille vierge, notamment terrain, doit être aligné sur D01 sans présumer que tous les formulaires savent déjà le gérer.

### 9.5 Inventaire des circuits de gestion

Relevé du catalogue au 27 novembre 2026. MC01 ne crée pas les feuilles techniques manquantes. L'identité cible est `essai:{id}` ou `feuille:{id}`.

| Groupe | Codes | État | Création et ouverture actuelles | Cible D10 |
|---|---|---|---|---|
| Terrain à feuille dédiée | DE, DF, FWD, PL, PLD, WES, PMT | Feuille et rapport présents. | `feuilles_terrain`. Ouverture de l'identifiant choisi. | Même identité de feuille. Les tables techniques de méthode s'y rattachent. Créer seulement sur action explicite ou au premier enregistrement d'une feuille vierge. |
| Terrain spécialisé, même identité | SC, SO, VC | SC et SO ont une saisie de couches ou de coupe. VC a sa page. | Même identité de feuille. | Ne pas réécrire leurs éditeurs techniques dans MC01. |
| Terrain à feuille, formulaire non développé | PA, PER | Une feuille officielle existe. Le formulaire dédié et le rapport dédié restent à développer. | `feuilles_terrain`, ouverture de la feuille générique. Aucun formulaire provisoire. | Développer plus tard la feuille technique et le rapport, sans créer une identité parallèle. Les tables techniques de la méthode, lorsqu'elles existent, se rattachent à la feuille. |
| Terrain générique | GEN, ADH, ACO | GEN est conservée comme feuille générique. ADH et ACO ont une route de rapport générique. | Feuille de terrain lorsqu'une ligne existe. | Même identité de feuille. GEN n'est pas fondue dans une méthode. |
| Laboratoire, y compris CFE | MVA, CFE, EL, WE, GR, LCP, VBS, BM, MB, MBF, ID, PN, IPI, CBRI, IM, CBR, ES, TX, PH, MO, CA | Feuille et rapport présents. IM et BM réutilisent une feuille voisine. CFE reste sur l'identité laboratoire. | `core.essais`. | Conserver cette identité. Ouvrir l'identifiant d'essai. Les tables techniques de méthode s'y rattachent. |
| Catalogue sans feuille de réalisation | HAP, AMI, GPR, DS, QS, EAU, INF, EE, EA, EXT, PCG, ORN, ITSR, SCB, ARR | Présents au catalogue. Aucune feuille technique dédiée et aucune ligne à transférer. | Pas d'identité parallèle. | Création commune selon la famille lorsque le formulaire sera développé. |

Le 28 novembre 2026, les sept essais PLD, l'essai DF et l'essai SO 974 ont été transférés vers leurs feuilles officielles, puis les neuf lignes sources ont été supprimées. Les feuilles PLD `2026-SP-PLD0001` et `2026-SP-PLD0002` restent des objets distincts. Les six profils PA, les quatre coupes SO et les trois points PER sont conservés dans les feuilles `2026-RST-PA0001`, `2026-RST-SO0001` et `2026-RST-PER0001`. `core.essais_terrain` n'existe plus. L'ancienne identité reste dans `source_essai_id` et dans la provenance JSON. Les formulaires PA, PER, SO et SC ne sont pas développés dans cette étape.

## 10. Chronos, dates et historique

### 10.1 Règles métier (D02/D03)

**[VALIDÉ]** L'année de réalisation effective de l'essai détermine l'année du chrono. La création informatique reste une information distincte et permanente.

Format métier de référence pour les essais terrain : `AAAA-LABO-CODE0001` (exemple `2026-SP-PLD0001`). Le principe de numérotation séquentielle persistante et d'historique est transversal ; les détails des autres formats doivent être contrôlés avant modification.

Avant réalisation, la date de création est utilisée provisoirement. Une date prévisionnelle peut exister séparément. Après réalisation, la date effective remplace la date provisoire de l'essai. Une correction de date dans la même année ne change pas le chrono. Si l'année change, un numéro est attribué dans la séquence de l'année correcte, sans modifier l'identifiant informatique ni les rattachements.

Exemple exceptionnel :

| Événement | Date | Chrono |
|---|---|---|
| Création anticipée | 28/12/2026 | `2026-SP-PLD0001` |
| Réalisation effective | 05/01/2027 | `2027-SP-PLD0003` (exemple, selon la séquence disponible) |
| Recherche de l'ancien chrono | Après modification | Retrouve le même essai et son chrono actuel |

Le numéro initial reste réservé. Aucun chrono attribué, même provisoire, ne peut être réattribué après abandon, suppression ou changement d'année. Le mécanisme de séquence ne doit pas se limiter au maximum des lignes encore présentes.

Conserver l'historique des références : identifiant de l'essai, ancienne et nouvelle référence, motif, date de modification, utilisateur. La recherche doit reconnaître les références antérieures. Le mode de conservation technique (table dédiée, journal existant ou autre) reste à décider après analyse du code. Si un essai est supprimé, conserver au minimum la trace de la référence réservée ; la politique de consultation des objets supprimés reste à préciser.

### 10.2 Dates distinctes

| Date | Sens |
|---|---|
| Création informatique | Instant de création, non remplacé par la réalisation |
| Réception | Réception de la demande ou du matériau, selon l'objet |
| Prévisionnelle | Date de planification |
| Intervention | Créneau prévu et créneau réel distincts ; période si nécessaire |
| Essai | Date effective de réalisation ; début et fin si applicable. Chaque essai a son propre créneau, indépendant de l'intervention |
| Rédaction | Date de rédaction du rapport |
| Validation | Date de validation technique |
| Émission | Date d'émission |
| Révision | Date d'une révision ou action de correction |

**[VALIDÉ — ARCH-TEMPS]** Chaque intervention, feuille terrain et essai porte sa programmation et sa réalisation en DATE/TIME. La préparation et le brouillon peuvent rester sans date réelle. La date réelle de début est obligatoire pour signature, validation et émission. Les heures réelles restent facultatives. Aucune heure fictive, aucun remplissage automatique par la date du jour, aucune copie automatique du prévisionnel vers le réel. Une date de fin renseignée doit être cohérente avec le début. Les opérations nocturnes et sur plusieurs jours sont autorisées. La date de fin peut rester vide pour une journée unique. Les contrôles métrologiques restent calés sur la date réelle. Prévu ou planifié : la programmation se modifie. En cours : seule la fin prévisionnelle se modifie. Terminé, réalisé, soumis, validé ou émis : la reprogrammation est interdite. Les opérations réalisées restent consultables. La correction des dates réelles après réalisation passe par le circuit de correction contrôlée. Ces protections s'appliquent côté serveur, interface et API directe. Les dates et heures prévues de la PMT appartiennent à `core.feuilles_terrain`. Les essais de laboratoire utilisent les colonnes communes de `core.essais`. La date de mise en œuvre d'une couche reste distincte. Le Planning V8-R4 n'est pas développé dans cette étape.

**[À PRÉCISER]** Si un essai couvre deux années, choisir la date de référence métier (début ou fin) avant de coder. Définir également le traitement d'une correction d'année sur un essai déjà validé ou émis, en conservant les révisions et références historiques. Aucun changement silencieux d'une révision figée.

### 10.3 Règles actuelles observées (non prescriptions)

| Objet | Référence actuelle | Origine actuelle de l'année |
|---|---|---|
| Affaire | Référence saisie | Référence fournie |
| Demande | `AAAA-LABO-D0001` | Réception |
| Campagne | `AAAA-LABO-C001` | Demande |
| Intervention manuelle | `AAAA-LABO-INT0001` | Demande |
| Note technique | `AAAA-REGION-NT0001` | Demande |
| Feuille terrain manuelle | `AAAA-LABO-CODE0001` | Création informatique |
| Essai laboratoire | Référence affichée à partir du contexte et de l'ID | Contexte |
| Prélèvement | `next_prelevement_reference` | Date intervention |
| Échantillon | Référence de `create_echantillon` | Contexte demande |
| Révision | `revision_no` par sujet | Sans objet |

L'import DE, hors circuit manuel, écrit encore des interventions au préfixe `AAAA-LABO-I0001`, avec l'année du groupe de demande. La création manuelle utilise `AAAA-LABO-INT0001`. D02 ne transforme pas ce parcours d'import en règle manuelle.

**[ÉCART]** Les chronos des essais terrain actuels prennent l'année de création, et le compteur peut réutiliser le dernier numéro supprimé. Le chrono laboratoire n'est pas une référence métier séquentielle persistante distincte de l'ID dans le mécanisme audité. Ces écarts concernent D02/D03. La divergence entre chrono et date d'une demande ou d'une intervention n'est pas automatiquement un défaut ; les règles des objets autres que les essais ne sont pas redéfinies par D02.

## 11. Réalisation des essais

### 11.1 Tronc commun

Ouvrir l'essai exact → récupérer son contexte et sa préparation → renseigner les conditions réelles → identifier les ressources réellement utilisées → saisir les points et mesures → calculer les résultats selon la méthode → enregistrer → consulter le rapport → soumettre au cycle de validation.

La feuille dédiée demeure le support de réalisation. Elle ne doit pas créer un autre essai lors de la sauvegarde d'un essai existant. Les mesures brutes, résultats, observations et informations de contexte doivent rester associés au même essai. Leur source opérationnelle est relationnelle, selon D11.

**[VALIDÉ]** Chaque PMT individuel affiché dans le tableau des mesures est la valeur déjà calculée par le moteur `pmt-macrotexture-1`. La formule, les statistiques et les résultats enregistrés ne sont pas recalculés par cet affichage.

**[EXISTANT]** Les essais laboratoire et terrain utilisent des identités distinctes, `core.essais` et `core.feuilles_terrain`. Les tables techniques de méthode s'y rattachent. Les grilles DE, PL, PLD et WES ne correspondent pas systématiquement à des lignes de `core.points_terrain`. Ne pas confondre points de mesure et points d'implantation. Un stockage encore porté par JSON ou JSONB n'est pas une source opérationnelle cible.

**[À PRÉCISER]** Règles communes de saisie incomplète, reprise, abandon et annulation ; validité, conformité et statistiques spécifiques à chaque méthode. Les formules et critères normatifs restent traités dans les phases techniques prévues et ne sont pas arbitrés ici.

### 11.2 Portance

PL, PLD et WES utilisent le socle terrain existant, avec leur préparation technique et leurs formulaires propres. Les phases 1 à 6 sont décrites comme développées, non recettées intégralement. Les phases suivantes restent suspendues jusqu'à décision de reprise. Ne pas confondre les grandeurs propres aux méthodes ni modifier les moteurs dans le cadre de l'alignement fonctionnel. La feuille officielle porte leurs zones, critères et points. L'ouverture ne recopie plus `observations.portance_preparation` sur la feuille. Le panneau de l'intervention affiche les zones de la feuille lorsqu'elles existent et les enregistre sur cette feuille. Le document d'intervention n'est pas effacé lorsqu'il reste le seul emplacement connu. Les moteurs et les grandeurs propres aux méthodes ne sont pas modifiés.

### 11.3 Macrotexture

Le PMT se réalise sur une feuille terrain. Sa préparation est saisie et modifiée dans le même modal, puis enregistrée sur la feuille. La feuille de réalisation consulte et modifie les mêmes critères officiels de la fiche. `meta.criteres` reste l'objet d'échange. L'intervention n'a pas de panneau de préparation PMT : le tableau des feuilles affiche le chrono, la méthode, les dates prévue et réalisée, le nombre prévu, le nombre réalisé, le statut et le suivi. L'action « Préparation » précède « Ouvrir » pour toutes les fiches. La partie technique du modal reste celle du PMT ; les autres méthodes y trouvent la programmation commune. Le calcul descriptif est le moteur `pmt-macrotexture-1`, documenté dans `docs/architecture/PMT04_MESURES.md`. La conformité contractuelle du PMT est évaluée selon PMT05, à partir des critères officiels de la fiche relationnelle, sans modifier les rapports. Le matériel utilisé et les opérateurs sont lus à la date réelle de l'essai. Sans date réelle, la date prévue sert d'évaluation prévisionnelle et reste distinguée d'une évaluation réelle. L'instantané déjà enregistré n'est pas remplacé par la situation actuelle. Un kit complet ou plusieurs matériels du même rôle peuvent être sélectionnés. Le volume de mesure n'est pas repris du volume d'un équipement. PMT06 n'ajoute pas de blocage. Les principes de préparation sont consignés dans `docs/architecture/PMT03_PREPARATION.md`.

### 11.4 Description visuelle et état apparent

**[VALIDÉ]** La description visuelle et l'état apparent forment un mécanisme commun à toutes les méthodes présentes et futures, en laboratoire comme sur le terrain. Chaque méthode a un profil. Le profil choisit les emplacements utiles à sa technique. Aucun emplacement n'est imposé à une méthode pour laquelle il n'est pas pertinent. Une méthode sans constat visuel utile reste dans le mécanisme, avec un profil vide jusqu'à sa reprise.

Quatre natures restent distinctes : constatation visuelle, conditions d'essai, observation de mesure, conclusion technique. Une constatation visuelle ne modifie ni la conformité, ni la validité, ni un critère de réception. Aucune valeur n'est proposée par défaut. La source unique est la fiche officielle. Un champ existant qui répond déjà au besoin est conservé. Il n'est pas recopié dans un second champ.

Le PMT est la première application. Sa fiche porte la description visuelle, l'état apparent et les anomalies visibles de sa surface unique. Les observations déjà présentes sur les points restent des observations de mesure. La météo reste une condition d'essai. La conclusion et ses commentaires restent la conclusion. Aucune observation générale supplémentaire n'est ajoutée.

Les autres formulaires ne sont pas modifiés à cette étape. À la reprise de chaque méthode, son profil est analysé et seules les constatations adaptées sont intégrées. Cette reprise concerne toutes les méthodes du catalogue, y compris celles qui resteront sans constat visuel.

| Étape | Méthodes | Travail |
|---|---|---|
| Faite | PMT | Profil opérationnel sur la feuille officielle |
| Reprise | PL, PLD, WES, DE, DF, FWD | Relier les champs existants, sans les dupliquer |
| Reprise | SC, SO, VC | Conserver les descripteurs et les photos déjà en place |
| Reprise | ID, PH, MO, CA, TX, MVA, CFE, EL, WE, GR, LCP, VBS, BM, MB, MBF, PN, IPI, CBRI, IM, CBR, ES | Relier la description ou les observations déjà stockées |
| Reprise | PA, PER, GEN, ADH, ACO | Profil au moment du formulaire dédié |
| Future | HAP, AMI, GPR, DS, QS, EAU, INF, EE, EA, EXT, PCG, ORN, ITSR, SCB, ARR, et toute méthode nouvelle | Le profil accompagne la création du formulaire |

Le rapport PMT restitue uniquement les constatations enregistrées. Dans le modèle actuel, elles restent dans les renseignements généraux. Dans Concept 03, elles sont dans « Surface et produit contrôlés ». Elles ne sont pas placées dans les commentaires de conclusion. Aucune nouvelle gestion documentaire ou photographique n'est créée. Les moteurs, les critères et le cycle de validation restent inchangés.

**[VALIDÉ — PMT07]** Une méthode peut avoir plusieurs modèles de présentation. Les données officielles, le contenu technique et le modèle restent distincts. Le PMT propose le modèle actuel et Concept 03. Le choix se fait dans la consultation du rapport. Il ne modifie ni la fiche, ni les résultats, ni les critères, ni le chrono. Le modèle est conservé dans la révision officielle. Une révision déjà validée ou émise garde sa présentation : c'est la règle définitive envisagée. Elle est suspendue pendant la phase temporaire de comparaison décrite plus bas. Le cycle de validation reste unique. L'identifiant de rapport suit `PMT:123`. Concept 03 reprend la maquette V8 : logo, Century Gothic, couleurs, bandeau, sections sans numéro, tableaux, statistiques, visas et pied de page. La pagination suit la hauteur réelle du contenu. La page « Plan d'implantation » suit automatiquement la dernière page de résultats et de signatures. Elle fait partie du rapport officiel : même référence, même indice, pagination continue, même validation technique et visa du validateur. L'orientation peut être portrait ou paysage. Le rapport peut compter une ou plusieurs pages d'implantation. L'ensemble forme un seul document, sans impression séparée. Cette disposition vaut pour toutes les méthodes et tous les modèles, présents et futurs. Le modèle graphique V8 reste commun : cartouche compact, visa et pied de page. La prévisualisation n'enregistre rien. Le dessin du plan réel est fourni par le module commun d'implantation, développé séparément. Aucun plan n'est inventé. Le module d'implantation existant reste inchangé. Le rédacteur du rapport n'est pas encore une identité enregistrée : son cadre reste vide. L'opérateur n'est pas repris comme rédacteur ni comme validateur.

**[VALIDÉ]** La structure d'un rapport est permanente. Chaque modèle affiche toujours les intitulés et les sections prévus. Une valeur absente reste vide. Elle ne supprime pas le champ, ne supprime pas la section et ne déclenche pas une réorganisation. Aucune valeur n'est inventée. Cette règle vaut pour toutes les méthodes et tous les modèles, présents et futurs. Elle n'impose pas l'impression des lignes de mesure prévisionnelles vides. La page d'implantation reste dans le rapport ; son dessin n'est pas inventé. Un rapport de résultats n'ajoute pas systématiquement des lignes vierges. Le Concept 03 PMT applique cette règle. L'identité du laboratoire et son adresse viennent du référentiel officiel, sans la région. L'affaire des renseignements généraux est l'affaire NGE. L'affaire RST et la demande restent en pied de page. L'avertissement « Document non validé » reste visible avant la validation technique.

**[TEMPORAIRE — comparaison des modèles]** Pendant la comparaison du modèle actuel et de Concept 03, le choix du modèle est une préférence de consultation. Il ne modifie pas le contenu signé, n'invalide pas les signatures et n'exige pas une nouvelle validation. L'impression et l'export PDF sont permis avant et après la validation technique, pour les deux modèles, sans exiger les signatures préalables. Ces opérations ne changent pas le statut, ne créent pas une validation et ne constituent pas une émission officielle. Cette disposition est limitée à la phase d'essai. Les règles définitives de verrouillage du modèle, d'impression et d'exportation restent à définir. Le circuit des trois signatures, les PIN et le renouvellement des signatures ne changent pas.

**[VALIDÉ]** La page « Plan d'implantation » suit la dernière page de résultats des deux modèles PMT, actuel et Concept 03. Elle conserve la référence et l'indice du rapport, avec une pagination continue. L'impression et l'export PDF forment un seul document. Le choix portrait ou paysage se fait dans la consultation du rapport. Le dessin n'est pas inventé : la page reste disponible, sans plan, tant que le module commun d'implantation ne le fournit pas. Il n'y a plus de prévisualisation séparée depuis le rapport. La pagination de Concept 03 ajoute les lignes de résultats tant qu'elles tiennent dans la page. Elle ne réserve pas de ligne pour les blocs suivants. Les statistiques, puis la conclusion, puis les signatures viennent seulement après le dernier point. Les signatures complètes restent ensemble sur la dernière page de résultats. Le visa du validateur reste sur les autres pages. Les en-têtes de tableau se répètent. La limite qui interdisait de réduire les marges, les polices et les hauteurs est levée pour la seule présentation Concept 03 approuvée le 30 novembre 2026. Le modèle historique n'est pas concerné.

**[VALIDÉ]** Un rapport imprimé doit pouvoir être complété à la main. Conserver l'intitulé ne suffit pas. Chaque champ prévu garde un espace d'écriture suffisant, même lorsque sa valeur est vide. Les hauteurs minimales, les marges internes et les espacements du modèle sont respectés. Les lignes de résultats enregistrées de Concept 03 font 5,5 mm. Une page de résultats en contient au plus 20. Les autres modèles conservent 6 mm tant qu'ils n'ont pas adopté cette base. Les champs prévus pour une écriture manuscrite, la conclusion, les observations et les visas gardent leur réserve. Les critères de réception, les statistiques, la conclusion, les observations et les signatures conservent un espace exploitable. Une ligne vierge destinée au remplissage manuel est distincte d'une mesure enregistrée. Elle n'entre jamais dans les résultats. Le contenu n'est pas comprimé pour tenir artificiellement sur une seule page. La pagination dynamique existe pour l'éviter. Cette règle vaut pour tous les rapports de RaLab5, présents et futurs.

**[VALIDÉ — 30/11/2026]** La présentation Concept 03 approuvée est la base graphique commune des futurs modèles de rapport. Le modèle historique reste inchangé. L'en-tête fait 15,5 mm et les lignes de résultats enregistrées font 5,5 mm. Une page contient au plus 20 points. Au-delà, les statistiques, la conclusion et les signatures suivent les derniers points sur la page suivante. Point et Profil restent à gauche. Position, diamètre moyen et PMT sont centrés. Description visuelle, état apparent et anomalies visibles tiennent sur une même ligne lorsque le texte le permet, et reviennent à la ligne sinon. Le volume commun est porté par le titre des résultats. La conclusion conserve 12 mm et les observations 7 mm. Les trois cadres alignent le nom, la fonction, la date et le visa. La date affichée suit JJ/MM/AAAA à HH:mm sans modifier l'horodatage conservé. Une image de signature occupe sa place dans le cadre et peut allonger la page. Quinze à vingt points restent l'objectif d'une première page dans des conditions courtes. Vingt points sont le maximum d'une page. La pagination suit le contenu réel. Les statistiques et la conclusion suivent l'ensemble des résultats, une seule fois. Le plan d'implantation reste après la dernière page de signatures. Aucune compression supplémentaire n'est appliquée.

## 12. Équipements, métrologie et compétences

Distinguer ressources prévues et ressources réellement utilisées. Les informations utiles à la traçabilité doivent accompagner l'essai, et la préparation ne doit pas réécrire les conditions d'un essai déjà réalisé.

**[EXISTANT]** La sélection du matériel, le verdict d'utilisabilité et l'instantané daté sont communs à toutes les méthodes. Le laboratoire effectif reste celui du matériel : le laboratoire utilisateur l'emporte sur le propriétaire. Le PMT interroge le rôle `macrotexture` à la date réelle de l'essai, ou à la date prévue si la date réelle est absente. Cette seconde lecture est prévisionnelle. L'instantané complet renvoyé par le service est conservé ; un instantané historique n'est pas recalculé. Les contrôles sont distingués selon leur libellé : métrologique, dimensionnel, état, consommable. Les plans métrologiques existants ne sont pas réécrits. Les quatre kits SVV-INS-022 à SVV-INS-025 ont le type `macrotexture` et restent au laboratoire LC. Aucune composition interne ne leur est imposée. Les opérateurs sont identifiés par l'adresse officielle choisie dans l'annuaire. La compétence lue est la dernière évaluation du catalogue dont la date n'est pas postérieure à la date de l'essai. À défaut, la fiche indique « Compétence non évaluée ». Une absence d'évaluation n'est pas une absence de compétence. Le texte affiché reprend la définition enregistrée du niveau, de N0 à N5, sans règle supplémentaire. La compétence officielle PMT est « Mesure de la profondeur de macrotexture (PMT) », référence NF EN 13036-1. La compétence « Détermination de la macrotexture - PMT » (NF EN 13036-01) est conservée inactive : elle n'avait aucune évaluation. Si plusieurs compétences actives portent le même code, aucune n'est choisie automatiquement. L'évaluateur et le formateur restent distincts du validateur technique. Les avertissements sont présentés à la réalisation et confirmés à la soumission, sans nouveau blocage.

**[À PRÉCISER]** Les niveaux de blocage, le matériel externe et les indisponibilités restent à décider. Les plans métrologiques des kits seront validés selon leur composition réelle. Aucune durée de validité des habilitations n'est inventée.

## 13. Rapports et documents

**[VALIDÉ — D06]** Aucun PDF ne doit être stocké dans la base de données. Ce principe ne signifie pas que l'on renonce à enregistrer un document dans un espace de fichiers approprié.

Distinguer :

| Objet | Destination |
|---|---|
| Mesures et résultats | Support de données de l'essai |
| Vue du rapport | Interface de consultation à partir de l'essai ou de sa révision |
| Révision validée | Données figées dans le mécanisme de révisions |
| PDF généré | Hors base de données |
| Référence documentaire, version, date et autres métadonnées | Base de données si nécessaire selon le mécanisme retenu |

Actions cibles : visualiser, imprimer, télécharger, enregistrer, envoyer, consulter les révisions. Ne pas imposer maintenant un emplacement de stockage ou un protocole d'envoi.

**[EXISTANT]** Les rapports IPI/PN relisent l'essai ; les rapports terrain relisent la feuille. `core.rapports` existe mais les vues auditées n'y insèrent pas de rapport. L'émission ne constitue pas un archivage PDF. Le cycle de révision fournit un support figé distinct de la copie de travail.

**[VALIDÉ — 28/11/2026]** Les rapports partagent une architecture commune. Chaque page comporte le cadre de signature : nom, fonction et visa. Ces mentions viennent du cycle de validation de la révision consultée. L'opérateur de l'essai n'est pas le signataire. Une mention absente reste vide. Le cadre conserve les proportions d'origine, 60 mm de large, et se ferme dans les bordures du document. Sur la dernière page, il occupe la partie droite des conclusions et des commentaires. Sur les pages intermédiaires, le même emplacement bas droit est réservé. Aucun second tableau de signature n'est ajouté sous le document.

Le retour d'un rapport reprend l'adresse d'origine, y compris la recherche, l'année, le laboratoire, le statut, l'onglet, le tri et la pagination. L'accès à la feuille reste une action distincte.

La prévisualisation à l'écran reste disponible avant l'approbation. L'impression et l'export PDF officiels sont interdits tant que la révision consultée n'est pas `Validé technique` ou `Émis`. Une nouvelle copie de travail n'hérite pas de l'approbation d'une révision précédente. Une révision historique approuvée conserve son propre état. L'émission et la diffusion officielle suivent leurs règles propres.

**[À PRÉCISER]** Modalités d'enregistrement et d'envoi, référence du fichier, accès, gestion des destinataires, preuve d'émission, conservation et rapports regroupés. Ne pas assimiler la conservation d'un PDF hors base à une obligation d'enregistrer tous les rapports en PDF. Les règles de mise en page et modèles NGE seront traités dans la phase rapports. L'écart de largeur utile à l'impression est enregistré en E-18 et n'est pas corrigé dans cette décision.

## 14. Validation, émission et révisions

Réutiliser le cycle transversal existant, avec séparation de la copie de travail et de la révision figée.

**[VALIDÉ — 28/11/2026]** L'origine des données est une information de traçabilité. Elle ne constitue jamais un statut opérationnel. `Importé` et `Importée` ne sont pas des états de réalisation, de validation, d'impression, d'émission ou de révision. Un essai importé suit les mêmes règles qu'un essai créé manuellement. Le fichier source, la feuille source, la date d'importation et l'origine restent dans les mécanismes de provenance déjà présents. Aucune table nouvelle n'est créée pour cela.

**[VALIDÉ — 28/11/2026]** Le statut opérationnel d'un essai réalisé est `Terminé`. Il est indépendant du cycle de validation. Un essai terminé peut rester en `Brouillon`, `À valider`, `Correction demandée` ou `Émis` : `Terminé` ne vaut pas une approbation. `Brouillon` reste l'état de travail d'une saisie en cours. Il ne se confond pas avec `Planifié`, `Programmé`, `En cours` ou `Validé technique`.

**[EXISTANT]** Libellés identifiés dans le service de cycle de vie : `Brouillon`, `À valider`, `Validé technique`, `Refusé`, `Correction demandée`, `Émis`. Le 28 novembre 2026, les essais et feuilles réalisés de `ralab5_beta` ont reçu le statut opérationnel `Terminé`. Les deux feuilles PMT vierges `2026-SP-PMT0001` et `2026-SP-PMT0002` restent `Planifiée`. Le cycle de chaque objet est inchangé. La feuille `2023-SP-DE0001` conserve le cycle `Émis` sans révision officielle ; son statut opérationnel est `Terminé` parce que l'essai est réalisé. Aucune révision n'a été fabriquée.

| Action | Autorisation constatée | Effet constaté |
|---|---|---|
| Consulter | `view` | Fiche ou rapport |
| Préparer, saisir, soumettre | `update` | Copie de travail, soumission |
| Valider ou refuser | `validate` | Révision et verrouillage |
| Émettre | `sign`, repli sur `validate` | Passage à `Émis` |
| Déverrouiller | `validate` | Motif obligatoire |

Ces permissions sont les actions techniques relevées par l'audit, pas une attribution de responsabilités nominatives ou une validation de la politique d'accès définitive.

La validation et le refus s'appuient sur `core.essai_revisions`, avec `revision_no` et `validated_at`. Une correction après verrouillage doit conserver l'ancienne révision et suivre le mécanisme autorisé. La consultation d'une révision historique ne doit pas relire silencieusement la copie courante à sa place.

**[VALIDÉ — 29/11/2026]** Les signatures de documents utilisent un mécanisme commun. Le PMT et Concept 03 en sont la première application. Trois actes restent distincts : réalisation (« Terminer et signer »), rédaction (« Signer la rédaction ») et validation technique (« Valider et signer »). Le rédacteur est désigné explicitement parmi les utilisateurs du périmètre. Une même personne peut cumuler des responsabilités lorsque ses droits le permettent. Chaque signature est confirmée par le PIN personnel du titulaire, vérifié seulement sur le serveur, stocké sous forme de hash avec sel, et protégé contre les tentatives répétées. Un administrateur ne signe pas à la place d'un autre utilisateur. Le signataire est celui de la session. Le périmètre du laboratoire est contrôlé. Chaque acte conserve l'identité, le nom, la fonction, la responsabilité, l'horodatage serveur, l'image, l'échelle, les décalages, le document, la version du contenu et l'empreinte SHA-256. Ces éléments sont figés. Une modification ultérieure du profil ne les change pas. L'image est un visa graphique, pas une signature électronique qualifiée. Une modification technique renouvelle les trois actes. Une modification de rédaction, de présentation ou d'implantation documentaire renouvelle la rédaction et la validation. L'émission sans modification n'en renouvelle aucun. Les signatures devenues non applicables restent dans l'historique. Le statut opérationnel `Terminé` ne se confond pas avec la signature de réalisation. La rédaction signée n'est pas une validation technique. L'émission reste une action distincte, sans second visa. Concept 03 affiche, dans les trois cadres existants, les actes réellement effectués. Les pages intermédiaires et le plan d'implantation reprennent le visa du validateur de la révision consultée.

**[VALIDÉ — 30/11/2026]** La prévisualisation de session reste l'outil d'administration et de développement. Elle permet de parcourir la configuration des signatures, le PIN, les trois actes, les corrections et l'émission. Le jeton porte l'auteur de la prévisualisation. Les actes ainsi faits sont des essais : ils ne deviennent pas des signatures officielles, ne changent pas le statut du circuit et n'écrivent pas le PIN du titulaire. Le fonctionnement de l'ouverture de session n'est pas réduit.

Le PIN personnel reste dans l'onglet Signatures. La création est faite par le titulaire. La modification demande l'ancien PIN, le nouveau et sa confirmation. L'oubli confirme l'adresse officielle. En mode proxy, l'identité déjà présentée par le proxy doit être celle du compte. Les modes sans mot de passe et à clé commune n'ont pas d'autre secret personnel ; ils ne sont pas désactivés et Cloudflare Access n'est pas modifié. Un administrateur ne consulte pas le PIN d'un autre utilisateur.

Les techniciens prévus, les opérateurs réels, les signataires et les intervenants externes sont distincts. Le choix se fait dans l'annuaire officiel, selon le périmètre déjà existant, sans droit d'administration. Plusieurs personnes peuvent être sélectionnées. Les homonymes restent distingués par leur adresse. Les noms historiques restent du texte et ne sont pas convertis en comptes. Un intervenant externe n'a pas de compte. Être prévu dans la préparation ne confirme pas la participation. Seul un opérateur réel identifié signe sa propre réalisation. Plusieurs signatures de réalisation sont possibles. Toutes ne sont pas exigées. La rédaction peut être préparée avant la fin de la réalisation, mais elle se signe après au moins une signature de réalisation applicable, par le rédacteur désigné. La validation exige cette réalisation, la signature applicable du rédacteur, le droit de validation et le PIN. Une même personne peut cumuler des responsabilités, chacune par un acte distinct. Le renouvellement sélectif et l'historique sont conservés. Les rapports gardent leurs cadres et les visas figés. L'émission ne crée pas de second visa. Les révisions déjà validées ou émises ne sont pas reprises.

**[À PRÉCISER]** Matrice complète des transitions, traitement du refus, rôles métier, émission et dates associées, actions après émission, annulation et archivage. Aucun nouveau statut ni changement des permissions n'est autorisé par ce référentiel seul. Sur un poste dont l'identité proxy est déjà celle du titulaire, la réinitialisation du PIN oublié ne distingue pas une autre personne qui reprend le même navigateur. Aucun secret personnel supplémentaire n'existe dans les modes sans mot de passe et à clé commune.

## 15. Contre-essais et non-conformités

### 15.1 Contre-essai (D07)

**[VALIDÉ]** Un contre-essai est un nouvel essai avec identité, chrono, date, mesures, résultats et rapport propres. Il conserve une relation vers l'essai initial. Il ne remplace pas ses mesures et ne modifie pas rétroactivement sa conclusion.

Ne pas confondre contre-essai, répétition d'une mesure dans une méthode, correction de saisie ou révision d'un rapport. Le mécanisme de lien et son interface restent à concevoir ; l'audit constate qu'aucun objet de contre-essai lié n'est actuellement implémenté.

### 15.2 FNC (D08)

**[VALIDÉ]** Un résultat non conforme peut conduire à une analyse technique, une observation, un contre-essai ou une FNC. La création de la FNC dépend exclusivement d'une décision de l'utilisateur autorisé. Aucune FNC automatique sur un seuil non atteint.

Si une FNC est créée depuis un essai, conserver le contexte de provenance utile (affaire, demande, intervention, essai). Le mécanisme exact de liaison au schéma `qsse`, les permissions et l'éventuel REX seront étudiés séparément. Ne pas modifier le module QSSE dans le développement actuel.

**[DIFFÉRÉ — 09/12/2026]** L'évolution REX & Capitalisation (REX indépendant d'une FNC, origines multiples, rattachements facultatifs, actions d'amélioration suivies) est inscrite dans `docs/architecture/REX_CAPITALISATION_BACKLOG.md`. Origine : étude 2026-RA-078 — Gannat. Ne pas créer de FNC artificielle pour un REX. Conserver intégralement les REX issus des FNC et le circuit QSSE actuel. Cette inscription n'autorise aucun développement.

## 16. Recherche et navigation

**[VALIDÉ — D04]** Toute ouverture cible l'essai explicitement choisi. Les identifiants numériques de `core.essais` et `core.feuilles_terrain` peuvent se chevaucher : ils ne sont pas interchangeables. Une recherche ne doit pas ouvrir une autre feuille en cas d'absence de correspondance.

Le fonctionnement cible est la consultation cohérente de tous les essais depuis le Laboratoire, indépendamment du stockage. Les anciens chronos doivent permettre de retrouver l'essai après renumérotation (D03).

| Entrée | État identifié par l'audit |
|---|---|
| Affaire | Accès indirect par demandes |
| Demande | Arbre contenant les deux familles |
| Campagne | Pas de liste directe d'essais réalisés |
| Intervention | Chaîne liée ; ouverture automatique de la dernière feuille par code à corriger |
| Laboratoire | `GET /essais` uniquement ; terrain absent |
| Préparation | Création disponible selon la famille |
| Échantillon | Création et consultation des essais associés |
| Outils | Liste combinée essais et feuilles terrain |
| Planning | Essais laboratoire visibles ; intégration terrain à traiter |
| Tableaux de bord | Listes basées sur `GET /essais` |
| Rapports | Vue dédiée à partir de l'objet ou de la révision |

**[ÉCART]** Les feuilles terrain n'apparaissent pas dans la recherche du Laboratoire. Le mécanisme de liste combinée des Outils et celui de la demande sont des références existantes à examiner avant d'introduire un nouveau service. Le choix d'architecture API et UI reste à valider. Ne pas modifier le Planning par anticipation.

## 17. Planning

**[VALIDÉ — D09 / DIFFÉRÉ]** Le Planning constitue le prochain développement transversal. Il ne doit pas être limité aujourd'hui à l'affichage des objets existants.

Le futur référentiel du Planning précisera notamment création et programmation d'interventions ou d'essais, ressources, affectations, disponibilités, charge de travail, conflits, reprogrammation et suivi. Ces fonctions sont des sujets à étudier, non des fonctionnalités déjà validées dans le détail.

**[EXISTANT]** L'audit décrit un planning qui consulte des objets déjà créés, avec une couverture incomplète des feuilles terrain. L'absence actuelle de création depuis le Planning n'est pas une règle cible. L'agenda de la préparation s'ouvre sur la semaine de réception de la demande lorsqu'aucune opération n'est planifiée. Lorsqu'il en existe, il s'ouvre sur une date d'opération, en tenant compte du contexte de navigation. L'accès au début de l'affaire est conservé. Cette ouverture ne modifie aucune date enregistrée.

Préserver la possibilité d'intégrer ultérieurement le Planning au socle des essais, sans inventer maintenant de nouvelles règles de création, de statut ou de réservation de ressources pour lui. Les créneaux multiples séparés par une interruption, ainsi que la disponibilité des techniciens et des équipements, restent dans ce développement. La nuit sans date de fin et le séjour continu ne créent pas de nouveau créneau. La programmation d'un essai a pour seule source la préparation de sa fiche. Le Planning devra consulter et modifier cette préparation, y compris par le même modal, sans seconde source. La durée prévue de l'essai n'est pas le temps d'occupation des techniciens ni des équipements.

## 18. Implantation

La suspension de cette section est levée uniquement pour le raccordement opérationnel du module commun Implantation au parcours PMT : support de nivellement, panneau d'intervention, préparation et feuille PMT, restitution des rapports, orientation et transition des plans historiques. Cette levée ne refond pas le moteur graphique et ne raccorde pas les autres méthodologies. Leurs canevas restent en service.

Le plan publié appartient à l'affaire. Une intervention peut en désigner plusieurs, et une représentation peut servir plusieurs interventions. Retirer ce lien ne supprime ni la représentation, ni ses révisions, ni ses points. Une feuille qui l'utilise encore la laisse visible. Chaque feuille PMT, et plus tard chaque zone de portance, conserve son propre choix de représentation et de révision publiée, à côté des références historiques `plan_uid` et `plan_reference`. Aucun ancien plan n'est converti d'après son nom ou sa référence. La feuille `2026-SP-PMT0004` attend une sélection explicite.

Les lignes PMT restent les points métier. Leur identifiant existant est conservé. Une ligne nouvelle reçoit un identifiant unique et reste rattachée à la feuille. Une autre surface indépendante fait l'objet d'une autre feuille PMT. L'association graphique réutilise `pmt_ligne`. Elle ne crée pas de point terrain parallèle et ne modifie ni diamètre, ni volume, ni résultat, ni critère. Dissocier conserve le point graphique. Supprimer une ligne associée demande un traitement explicite.

La restitution de travail est une composition par feuille. Une surface n'est pas une page. La validation technique copie cette composition dans la révision existante, après contrôle qu'elle correspond aux dernières sélections, associations, positions et cadrages. L'émission lit cette copie. Une correction en prépare une nouvelle sans écraser la précédente. Une consultation n'écrit rien. Les signatures suivent les règles déjà approuvées du PMT. L'atelier ne les contourne pas. Portrait et Paysage restent des choix, avec une présélection possible selon le cadrage.

Le support de nivellement est initialisé une fois pour l'intervention lors de la création ou de la modification explicite d'un plan qui lui est rattaché, lors de l'association explicite d'une représentation, et lors de la sélection explicite d'une représentation depuis une feuille. Plusieurs représentations ne produisent pas plusieurs documents. Deux interventions qui partagent une représentation ont chacune leur support. La publication seule et la consultation d'une intervention n'en créent pas. Les relevés supplémentaires restent volontaires. Les données déjà présentes, notamment NI0001 et NI0002, sont conservées.

L'altitude inconnue reste absente. Une cote locale égale à zéro reste valable lorsqu'elle est définie. La cote de référence, l'altitude mesurée, la cote de projet et les profondeurs métier restent des informations distinctes. Tant que la relation explicite entre le point implanté, le point terrain et le relevé n'est pas arrêtée, aucune colonne Z n'est ajoutée au point graphique et aucune cote n'est imposée au PMT. Cette réserve ne retarde pas le raccordement planimétrique.

**[EXISTANT]** Les plans historiques restent accessibles depuis la demande et l'intervention. Les points graphiques et les lignes de mesure ne sont pas le même objet. Les feuilles autres que le PMT conservent leur canevas jusqu'à leur propre raccordement.

## 19. Règles de développement des nouveaux essais

### 19.0 Persistance relationnelle (D11)

**[VALIDÉ — D11]** Toute donnée métier opérationnelle dispose d'une source de vérité relationnelle PostgreSQL clairement identifiée. Chaque méthodologie possède ses tables techniques adaptées à ses mesures, paramètres et résultats. Les informations communes utilisent les structures relationnelles communes. Aucune table universelle ne regroupe les mesures de toutes les méthodologies. Une information déjà disponible par relation n'est pas dupliquée.

Les essais terrain ont pour identité `core.feuilles_terrain`. Les essais laboratoire ont pour identité `core.essais`. Les tables spécifiques se rattachent à ces identités. Aucun circuit parallèle de création, de numérotation, de validation ou de gestion documentaire n'est créé.

Les mécanismes communs existants sont réutilisés pour les laboratoires et l'organisation, les affaires, demandes, campagnes et interventions, les prélèvements et échantillons, les références et la numérotation permanente, les dates de réalisation, les opérateurs et compétences, le matériel et la métrologie, le catalogue FTP et ses versions publiées, les signatures et le cycle de vie, la validation et les révisions, l'implantation et la restitution documentaire. Une fonctionnalité transversale manquante se développe dans le socle commun lorsqu'elle s'applique à plusieurs méthodes.

Le JSON est autorisé pour le transport API, les snapshots documentaires figés, les archives de données sources et les événements de traçabilité justifiés. Il est interdit comme source opérationnelle des mesures et résultats courants, des informations générales, des critères de conformité, des associations métier et d'une copie complète de feuille relationnelle. Ces règles valent aussi pour les colonnes JSONB. Aucune sauvegarde, signature, validation ou correction ne réintroduit une copie opérationnelle du document hydraté.

Les moteurs de calcul exploitent les valeurs relationnelles. Les résultats individuels sont enregistrés dans les tables spécifiques lorsque leur conservation est nécessaire. Les statistiques dérivées sont calculées à partir des mesures. Les révisions documentaires figées conservent les valeurs effectivement validées lors de leur émission.

Avant toute nouvelle méthodologie : identifier les composants communs et les relations déjà disponibles, définir les données spécifiques, prévoir les migrations PostgreSQL, réutiliser les composants communs de la feuille et du rapport. Après validation définitive d'ARCH01, la PMT relationnelle devient la référence d'architecture des essais terrain. Réutiliser les mécanismes communs plutôt que d'en reproduire le code.

Toute nouvelle méthodologie est testée sur PostgreSQL : création, enregistrement, réouverture, modification, suppression, calculs et statistiques, signatures, validation, correction contrôlée, rapports, intégrité relationnelle et absence de duplication opérationnelle JSON.

Cette décision n'interrompt pas les corrections ARCH01 en cours. Elle n'autorise pas la refonte spontanée des autres modules existants. Leur mise en conformité est coordonnée progressivement.

### 19.1 Instructions permanentes pour les développements

Avant toute modification liée à un essai ou au cycle opérationnel :

1. Lire ce référentiel et les référentiels spécifiques applicables.
2. Identifier le point d'entrée, l'objet métier, sa source de données et son identité exacte.
3. Examiner les composants, endpoints et services communs existants avant de créer un nouveau mécanisme.
4. Distinguer la particularité technique de la méthode des règles transversales D01 à D11.
5. Décrire les écarts du code et les conséquences de la modification ; signaler toute décision non arbitrée.
6. Ne pas changer de périmètre sans validation : aucune refonte parallèle, migration, import ou correction d'un autre module par opportunité.
7. Vérifier les cas de création, ouverture, sauvegarde, recherche, rapport et révision concernés ; respecter la validation opérationnelle manuelle de l'utilisateur.
8. Mettre à jour le référentiel uniquement lorsque l'utilisateur valide une nouvelle règle. Documenter les changements de règle sans les confondre avec une mise à jour de l'état du code.

Les données de test et leur format historique ne doivent jamais dicter la nouvelle architecture. Elles pourront être recréées manuellement ; cela ne constitue pas une autorisation de supprimer les données actuelles.

### 19.2 Cartographie technique indicative issue de l'audit

| Domaine | Composants / services signalés | Stockage principal |
|---|---|---|
| Affaire / passation | `api/affaires.py`, `api/passations.py` | `core.affaires_rst`, `core.passations` |
| Demande | `api/demandes_rst.py`, `DemandesRstRepository.add` | `core.demandes` |
| Campagne | `api/intervention_campaigns.py` | `core.campagnes` |
| Intervention | `api/interventions.py`, `api/intervention_requalification.py`, `InterventionPage` | `core.interventions` |
| Essai laboratoire | `api/essais.py`, `FeuilleLaboShell` | `core.essais` |
| Feuille terrain | `api/feuilles_terrain.py`, `create_feuille_terrain`, `_next_feuille_reference` | `core.series_essais_terrain`, `core.feuilles_terrain` |
| DE | `ModeleDEPage`, `DeFeuilleWorksheet`, `RapportDEPage` | Identité `core.feuilles_terrain`. Le JSON encore présent est un écart D11, pas la source cible. |
| Portance | Pages dédiées PL/PLD/WES, préparation portance, cadre commun | Identité `core.feuilles_terrain`. Le JSON encore présent est un écart D11, pas la source cible. |
| PMT | `ModelePMTPage`, préparation PMT, `RapportPMTPage` | Identité `core.feuilles_terrain` ; une surface et ses critères dans `core.pmt_fiche` ; points dans `core.pmt` ; opérateurs et équipements dans `core.feuille_operateurs` et `core.feuille_equipements`. Référence d'architecture terrain après validation définitive d'ARCH01. |
| Prélèvement / échantillon | `POST /prelevements`, `POST /echantillons` | `core.prelevements`, `core.echantillons` |
| Cycle de vie | `EssaiLifecycleBar`, `app/services/essai_lifecycle.py` | `core.essai_revisions` |
| Planning | `api/planning.py` | Consultation d'objets existants |
| Implantation | Pages plans existantes | `core.plans_implantation`, `core.points_terrain` selon usage |

`core.essais_terrain` a été supprimée le 28 novembre 2026. `core.rapports` reste le support documentaire. Une feuille officielle se rattache par `feuille_terrain_id`. `core.essais`, `core.feuilles_terrain` et `core.series_essais_terrain` restent en place. L'audit du 27 novembre 2026 a cité des fonctions précises. Il n'avait pas produit l'inventaire complet des clés étrangères ; cet inventaire a été repris avant la suppression.

### 19.3 Registre des écarts

Ce registre qualifie les différences entre le code lu le 27 novembre 2026 et les décisions D01 à D11. D10 et D11 sont permanentes. Il n'autorise aucune correction. Une différence d'architecture n'est une anomalie que lorsqu'elle contredit une règle validée. La priorité est une proposition d'ordre, pas un engagement de développement.

MC01 est implémenté dans le circuit manuel le 27 novembre 2026. E-01, E-03, E-06 et E-14 sont corrigés dans le code et vérifiés techniquement. Ils ne sont pas validés opérationnellement. Le PMT manuel est une feuille terrain. Le 28 novembre 2026, PMT02 a retiré les tables historiques, l'ancienne API et l'importateur `import_essais_pmt.py`. Les feuilles et leurs points n'ont pas été réécrits.

| ID | Module | Règle | Actuel | Attendu | Fichiers | Conséquence | Dépendances | Priorité | Tests |
|---|---|---|---|---|---|---|---|---|---|
| E-01 | Création | D01 | MC01 implémenté, recette manuelle en attente. Le moment de création suit le point d'entrée. Charger une feuille vierge ne crée plus de ligne. Le prélèvement crée toujours les essais à la confirmation. | Le moment de création suit le point d'entrée, pas la famille. Ouvrir ne crée pas. Quitter une feuille vierge non confirmée ne laisse pas de ligne. | `InterventionPage.openDirectEssaiDraft`, `create_feuille_terrain`, `FeuilleLaboShell`, `PrelevementPage` | Une feuille vide consomme un chrono. Un IPI abandonné n'en laisse pas. | E-03, E-05, E-17 | 1 | S11, S01, S04, S05 |
| E-02 | Recherche | D04 | Laboratoire, planning et tableaux de bord lisent `GET /essais`. Les Outils et la demande voient aussi les feuilles. | Le Laboratoire retrouve le même essai, laboratoire ou terrain, et ouvre son identité exacte. | `LaboHomePage`, `api/planning.py`, `ToolsPage`, `DemandePage` | Une DE, un PL, un PLD ou un WES réalisé est absent du laboratoire. | E-14. Le planning reste D09. | 1 | S17 |
| E-03 | Navigation | D04 | MC01 implémenté, recette manuelle en attente. Créer ajoute un essai. Ouvrir utilise l'identifiant de la ligne choisie. | Créer et ouvrir sont distincts. Aucune sélection par le seul code. | `findLinkedFeuilleTerrainByCode`, `openDirectEssaiDraft` | Le second essai de la même méthode n'est pas atteint par ce bouton. | E-01, E-14 | 1 | S03, S08 |
| E-04 | Chronos | D02, D03 | Essai laboratoire affiché à partir de l'identifiant. Feuille : compteur `AAAA-LABO-CODE`. Intervention manuelle : `INT`. Import DE : `I`. Note : `NT`. | Les essais suivent une référence métier persistante. Les autres objets ne sont pas redéfinis par D02. | `build_essai_reference`, `_next_feuille_reference`, `_next_ref`, `_next_de_feuille_reference`, `_next_nt_ref` | Deux formes peuvent être lues comme la même série. | E-05, E-17 | 2 | S15, S16 |
| E-05 | Dates | D02 | La feuille manuelle prend l'année informatique. Changer `date_intervention` ne change pas `reference`. | L'année du chrono d'essai suit la réalisation. Même année : chrono conservé. Autre année : nouveau chrono, même identité, ancien chrono conservé. | `create_feuille_terrain`, `update_intervention` | Le numéro et la date de réalisation divergent. | E-04, E-17 | 2 | S13, S15 |
| E-06 | PMT | D10, D11 | MC01 implémenté, recette manuelle en attente. Le circuit manuel lit et écrit `core.feuilles_terrain`. Les tables, l'API et l'importateur anciens ont été supprimés le 28 novembre 2026 par `0013_drop_legacy_pmt_tables`. ARCH01 rattache ensuite `core.pmt_fiche` et `core.pmt` à la feuille, avec une surface par feuille. | Le PMT est une feuille terrain. L'identité reste `core.feuilles_terrain`. Les tables techniques de la méthode s'y rattachent. Le circuit parallèle d'identité, l'API historique et l'importateur restent supprimés. Aucune couche de compatibilité. Après validation définitive d'ARCH01, cette persistance relationnelle devient la référence d'architecture des essais terrain. | `ModelePMTPage`, `RapportPMTPage`, `pmt_relational.py`, `essai_lifecycle.KIND_PMT`, `DemandePage`, `FeuilleTerrainPage` | Un circuit parallèle d'identité recréerait deux stockages pour un même contrôle. | E-01, E-03, E-14. Validation définitive d'ARCH01. | Prérequis immédiat de MC01 | MC01-T19, T20, T21 |
| E-07 | Rapports | D06 | Les vues relisent l'essai ou la feuille. L'émission n'archive pas de PDF. `core.rapports` n'est pas alimenté par ces vues. | Aucun PDF en base. Visualiser, imprimer, télécharger, enregistrer et envoyer restent à spécifier hors base. | `RapportDEPage`, `RapportIpiPage`, `issue_subject` | L'émission est un statut, pas un document conservé. | Développement rapports | Différé | S18 |
| E-08 | Validation | 28/11/2026. L'origine n'est pas un statut. Le statut opérationnel d'un essai réalisé est `Terminé`. | Corrigé dans les données et dans les écritures d'essai et de feuille. `Importé` n'est plus proposé comme statut opérationnel. Le cycle de validation est inchangé. | Un essai importé suit le même circuit qu'un essai manuel. La provenance reste dans les champs existants. Aucune approbation n'est attribuée par l'import. | `EssaiLifecycleBar`, `import_essais_de.py`, `import_essais_sc.py`, `historical_lab_import_service.py`, `essaiConsultation.js` | Le libellé d'origine n'écarte plus ces essais du circuit commun. | Les statuts des affaires, demandes, interventions et échantillons restent pour E-19. Les tables PMT anciennes ont été retirées par PMT02. | Corrigé techniquement, recette en attente | Transaction du 28/11/2026 |
| E-09 | Campagne | Non qualifié de défaut | `types_essais_prevus` et `criteres_controle` sont du texte. La campagne ne crée pas les interventions. | Campagne facultative. Structuration ultérieure avec le Planning. | `create_intervention_campaign`, `CampaignPage` | Le texte de programme ne devient ni un essai ni un seuil. | D09 | À préciser | S02 |
| E-10 | Préparation | Conserver le gel | PL, PLD et WES copient `portance_preparation` vers une feuille vide non verrouillée. La DE n'a pas ce mécanisme. | Garder la copie portance. Ne pas réécrire une feuille déjà mesurée. Ne pas supprimer cette préparation pour imiter la DE. | `preparation_document`, `portance_family.py` | Une préparation saisie après la première mesure n'entre pas dans la feuille. | E-01 | 3 | S02 |
| E-11 | Compétences | Différé | Le catalogue existe. L'ouverture d'une feuille ne bloque pas sur une habilitation. Le matériel DE est contrôlé à l'enregistrement. | Réutiliser les modules existants. Les blocages seront décidés à part. | `api/admin.py`, `TrialEquipmentSelect`, `assert_trial_equipment_lab` | Un opérateur peut être saisi sans contrôle d'habilitation. | Modules équipements et compétences protégés | Différé | Non défini |
| E-12 | Contre-essai | D07 | Aucun lien vers un essai initial. | Nouvel essai indépendant, lié, sans écrasement. | Aucun service dédié | La vérification complémentaire n'est pas tracée. | E-01, E-04 | 4 | S09 |
| E-13 | Planning | D09 | Consultation d'objets déjà créés, surtout `core.essais`. Aucune création. | Développement transversal ultérieur. Ne pas figer le planning sur la consultation. | `api/planning.py`, `PlanningPage` | Le planning ne programme pas le travail. | E-02 | Différé | Après le référentiel Planning |
| E-14 | Identité | D04 | MC01 implémenté, recette manuelle en attente. Une feuille s'ouvre par son identifiant de feuille. Le préfixe `PMT:` désigne cette feuille, pas `core.pmt_essais`. | Ouvrir la source et l'identité sélectionnées. Ne jamais les interchange. | `buildTerrainFeuilleOpenPath`, `buildEssaiOpenPath`, `EssaiPage` | Le même nombre peut désigner trois objets. | E-02, E-03 | 1 | S17, S03 |
| E-15 | FNC | D08 | Aucune FNC n'est créée depuis un résultat d'essai. | Conforme au principe. La liaison manuelle reste à concevoir, sans modifier QSSE maintenant. | `essai_lifecycle.py`, schéma `qsse` | Une non-conformité reste dans l'essai. | QSSE protégé | Différé | S19 |
| E-16 | Réception | D05 | L'API accepte un échantillon sans prélèvement. L'écran usuel part du prélèvement. Pas de fiche de réception distincte. | Fiche de réception propre. Aucun prélèvement fictif. | `EchantillonCreate`, `PrelevementPage` | Un matériau apporté ne peut pas être qualifié correctement. | E-01 | 3 | S06 |
| E-17 | Historique des chronos | D03 | Le prochain numéro de feuille est le maximum encore présent plus un. | Aucun chrono attribué n'est réutilisé. Historique consultable. Recherche par l'ancien chrono. | `_next_feuille_reference`, `delete_feuille_terrain` | Supprimer le dernier numéro le rend disponible. | E-04, E-05 | 2 | S16, S15 |
| E-18 | Impression | 28/11/2026 | La prévisualisation d'impression du rapport PMT n'occupe qu'une partie de la largeur de la page. | A4, orientation, marges, échelle, largeur utile, centrage, sauts de page, en-tête, pied de page et signature doivent correspondre entre l'écran et le PDF. | `rapport-nge.css`, `RapportTerrainShell` | Le document imprimé paraît étroit. La correction graphique est différée. L'interdiction d'imprimer avant approbation est traitée à part. | Phase rapports | Différé | Recette manuelle |
| E-19 | Statuts hors essai | 28/11/2026. L'origine n'est pas un statut. | 1 affaire, 12 demandes, 47 interventions et 17 échantillons portent encore `Importé` ou `Importée`. | Reprendre chaque famille selon son propre cycle. Ne pas leur appliquer le statut d'essai `Terminé`. | `affaires_rst`, `demandes`, `interventions`, `echantillons` | Le libellé d'origine reste visible sur ces objets. | Hors de la correction des essais du 28/11/2026 | À reprendre | Inventaire du 28/11/2026 |
| E-20 | Installation vierge | 28/11/2026 | Une base créée par Alembic seul n'a pas `core.qualite_norme_decisions` ni les colonnes de cycle déjà présentes sur `ralab5_beta`, dont `echantillons.current_immutable_revision_id`. Les tables historiques ne sont pas recréées. | Décrire ces objets dans l'installation lorsqu'une décision le demandera. Ne pas les inventer dans une ancienne migration. | `test_install_empty_database.py`, `postgres/structure.sql` | L'installation vide et la base de travail n'ont pas la même structure. | Antérieur à la suppression des tables historiques | Consigné, non corrigé | Comparaison du 28/11/2026 |
| E-21 | Comptage FNC | 28/11/2026 | Le contrôle de phase 13 lit 514 FNC dans le fichier SQLite et 494 dans le gabarit PostgreSQL. | Ne pas modifier les données QSSE pour égaliser ce comptage. | `test_postgres_phase13.py` | Le tableau QSSE de ce test ne passe pas. | Les migrations QSSE 0009 à 0012 n'ont pas supprimé de FNC | Consigné, non corrigé | Phase 13 du 28/11/2026 |
| E-22 | Initialisation du cycle | 28/11/2026 | `ensure_essai_lifecycle_schema` retient `_SCHEMA_READY` pour tout le processus. Une suite combinée peut sauter l'initialisation sur une seconde base. Le gabarit n'a pas les colonnes `lifecycle_status`. La phase 12 passe lorsqu'elle est lancée seule. | Isoler l'initialisation par base. | `app/core/database.py`, `test_postgres_phase12.py` | La phase 12 peut échouer après un autre test de la même session. | E-20 | Consigné, non corrigé | Suite du 28/11/2026 |

E-01 à E-15 reprennent l'audit global. D10 reclasse E-06 : le PMT entre dans MC01 pour la création, l'identité et l'ouverture. D11 précise E-06 : les tables techniques PMT rattachées à `core.feuilles_terrain` ne sont pas un circuit parallèle. E-07, E-09, E-11, E-13 et E-15 restent différés. E-08 est appliqué aux essais et aux feuilles : l'origine n'est pas un statut, et un essai réalisé porte le statut opérationnel `Terminé`. E-16 et E-17 tracent des cibles approuvées encore absentes. E-18 reste ouvert. E-19 réserve la correction des autres objets. E-20, E-21 et E-22 sont consignés et ne sont pas corrigés.

## 20. Validation opérationnelle

### 20.1 Principe

La lecture du code n'est pas une recette. Les tests métier sont effectués manuellement par l'utilisateur, avec des données créées pour les scénarios. Cursor peut réaliser les contrôles techniques explicitement autorisés, mais ne doit pas créer librement des données métier pour remplacer cette recette. Ne pas effacer ni réimporter les données existantes dans le cadre de la recette sans autorisation.

### 20.2 Scénarios de référence

| ID | Parcours manuel | Critère fonctionnel principal |
|---|---|---|
| S01 | Affaire → demande → intervention directe → PLD → rapport | Identité et résultats conservés, accès correct |
| S02 | Demande → campagne → plusieurs interventions PL/PLD/WES | Rattachements et préparation corrects |
| S03 | Deux PLD sur la même intervention | Deux identités ; ouverture exacte ; aucune sélection automatique |
| S04 | DE créée et saisie manuellement | Enregistrement, réouverture et rapport cohérents |
| S05 | Prélèvement → échantillon → IPI/PN | Essais programmés puis ouverts sans doublon |
| S06 | Matériau fourni par client → réception → échantillon | Pas de prélèvement fictif |
| S07 | Intervention mixte | Terrain et prélèvement coexistent |
| S08 | Essai complémentaire | Nouveau contrôle sans écraser le premier |
| S09 | Contre-essai | Identité distincte, lien vers l'essai initial |
| S10 | Report / annulation | Traçabilité conservée ; règles détaillées à préciser |
| S11 | Ouverture vierge abandonnée / essai programmé abandonné | Comportements distincts conformes à D01 |
| S12 | Validation → correction motivée → nouvelle révision | Ancienne révision consultable, copie de travail maîtrisée |
| S13 | Intervention multi-jours | Dates séparées et chrono d'essai correct ; cas détaillés à préciser |
| S14 | Note technique | Parcours sans essai, sans campagne selon code actuel |
| S15 | Changement d'année de réalisation | Nouveau chrono dans la bonne séquence, même identité, ancien chrono retrouvable |
| S16 | Suppression/abandon d'un essai puis création | Ancien chrono jamais réattribué |
| S17 | Recherche depuis Laboratoire et demande | Même essai ouvert depuis les deux entrées |
| S18 | Rapport : visualisation, impression, téléchargement, enregistrement, envoi | Actions disponibles selon développement ; aucun PDF en base |
| S19 | Résultat non conforme | Aucune FNC automatique ; création sur décision explicite si fonction disponible |

Tous les scénarios sont **à tester**. Les cibles non implémentées doivent d'abord faire l'objet d'un développement autorisé ; leur présence dans la recette ne signifie pas qu'elles sont disponibles.

### 20.3 Fiche de recette proposée

Pour chaque scénario : version/commit testé, date, opérateur de recette, préconditions, actions, résultat attendu, résultat observé, identités et chronos utiles, anomalies, preuves, statut (`Non testé`, `OK`, `KO`, `Bloqué`, `Non applicable`) et décision de correction. Les contrôles de non-régression doivent porter sur les parcours voisins réellement affectés.

### 20.4 Conditions de reprise

Le référentiel est intégré au dépôt. Il n'autorise pas la mise en conformité du code. L'ordre du chapitre 21 est une proposition. La reprise des phases PL, PLD et WES, comme chaque correction d'écart, attend une instruction explicite. Le Planning, l'Implantation, la métrologie, les compétences, les rapports détaillés, QSSE et les importateurs conservent leurs périmètres.

## 21. Plan de mise en conformité proposé

Proposition uniquement. Aucune de ces étapes n'est commencée par l'intégration du document.

1. **MC01, prérequis immédiat : le PMT.** Le PMT opérationnel est une feuille terrain pour la création, l'identité, l'ouverture, le rapport et la validation. L'identité reste `core.feuilles_terrain`. Les tables techniques de la méthode s'y rattachent. PMT02, le 28 novembre 2026, a retiré les tables historiques et l'importateur ancien après vérification des dépendances. Créer et ouvrir restent distincts : une feuille ne naît pas au simple affichage.
2. **Chronos des essais.** E-04, E-05 et E-17 pour D02 et D03. Ne pas renuméroter les affaires, demandes, campagnes, interventions ni les données de test dans le même geste.
3. **Recherche du laboratoire.** E-02, une fois l'identité de source fixée. Le Planning reste hors de cette étape.
4. **Réception et préparation.** E-16 pour D05. E-10 : conserver le gel de la préparation portance. Ne pas inventer les champs de la fiche de réception encore marqués à préciser.
5. **Contre-essai.** E-12 pour D07, une fois la création et le chrono stables.
6. **Travaux différés.** E-07 actions documentaires hors base, E-09 structuration de campagne, E-11 compétences, E-13 Planning, E-15 liaison FNC, REX-CAP backlog REX & Capitalisation (`docs/architecture/REX_CAPITALISATION_BACKLOG.md`). E-19 reprend plus tard les statuts d'affaire, de demande, d'intervention et d'échantillon. Le PMT n'est pas différé : D10 le place dans MC01. Les autres importateurs Excel ne sont pas repris dans ce plan, hors le statut opérationnel écrit sur l'essai ou la feuille.

Les moteurs PL, PLD et WES, les équipements, la page Implantation et QSSE ne font pas partie de ce plan. Les importateurs autres que celui du PMT non plus. L'importateur PMT est seulement concerné par la suppression du circuit parallèle, après validation.

L'axe mobile MOB01 à MOB10 est planifié et non commencé. Il est documenté dans `docs/architecture/RALAB5_MOBILE_ROADMAP.md`. Il ne s'insère pas dans l'ordre ci-dessus. Il ne suspend ni la feuille de route PMT, ni les phases PL, PLD et WES déjà engagées.

## 22. Axe mobile

**[PLANIFIÉ — NON COMMENCÉ]** Le mobile est un axe stratégique du RaLab5. Il couvre les essais de terrain et de laboratoire : saisie sur smartphone et tablette, photographies, notes vocales, travail hors connexion, lecture des fiches minutes avec confirmation humaine, QR code, intégration au Planning et acquisition depuis les instruments compatibles.

Les dix phases MOB01 à MOB10 sont conservées. Aucune n'est commencée. Le détail, les principes permanents et le support de présentation à la DSI de NGE sont dans `docs/architecture/RALAB5_MOBILE_ROADMAP.md`.

Cette mention ne change pas les priorités en cours. La feuille de route PMT se poursuit. Les développements PL, PLD et WES déjà engagés sont conservés. Le Planning reste différé. Aucun développement mobile n'est autorisé par ce référentiel.

---

## Historique du document

| Version | Date | Modification |
|---|---|---|
| 1.0 | 27/11/2026 | Décisions D01 à D09 et consolidation des audits. Intégration au dépôt comme référence officielle du cycle opérationnel. |
| 1.1 | 27/11/2026 | Décision D10 : architecture de gestion commune, PMT inclus. Inventaire des circuits et reclassement de E-06 dans MC01. |
| 1.2 | 27/11/2026 | D10 devient permanente pour toute méthode future. Le PMT est un prérequis immédiat de MC01. Suppression de son circuit parallèle préparée, sans compatibilité permanente. |
| 1.2 | 27/11/2026 | Règle permanente : la consultation ne crée pas d'objet métier. Les observations d'import ne sont pas une file de création. |
| 1.2 | 28/11/2026 | Rapports communs : signature sur chaque page, retour vers l'origine, prévisualisation avant approbation, impression et PDF interdits avant `Validé technique` ou `Émis` de la révision consultée. |
| 1.3 | 28/11/2026 | Le cadre de signature reste dans le document, en bas à droite. L'origine des données n'est pas un statut opérationnel. Les transitions `Importé` restent proposées, sans réécriture des données. |
| 1.4 | 28/11/2026 | Les essais réalisés portent le statut opérationnel `Terminé`. Le cycle de validation reste indépendant. Les deux feuilles PMT vierges restent `Planifiée`. E-19 enregistre les autres objets encore libellés `Importé`. |
| 1.5 | 28/11/2026 | Classification des supports officiels. CFE reste au laboratoire. GEN est conservée. PA et PER ont une feuille, sans formulaire dédié. Les essais historiques PLD, DF et SO ne sont plus le support opérationnel ; leurs lignes sources et `core.essais_terrain` restent jusqu'à validation de la suppression. |
| 1.6 | 28/11/2026 | Suppression des neuf essais sources et de `core.essais_terrain` par `0014_drop_legacy_essais_terrain`. Les trois rapports historiques restent rattachés aux feuilles officielles. Aucune compatibilité avec l'ancien stockage. |
| 1.7 | 28/11/2026 | Le gabarit `ralab5_beta_test` reçoit les feuilles officielles des essais sources qui y étaient présents. E-20, E-21 et E-22 sont consignés, sans correction. |
| 1.8 | 28/11/2026 | PMT03 : préparation technique PMT hors de la portance, critères sans seuil imposé, copie figée à la première mesure. PL, PLD et WES restent à leurs phases 1 à 6. |
| 1.9 | 28/11/2026 | La préparation se fait à la création de la feuille. La feuille est la source unique. L'intervention en donne la synthèse. Le PMT utilise ce modal. PL, PLD et WES conservent leur préparation actuelle jusqu'à leur reprise, qui rejoindra ce principe. |
| 1.10 | 28/11/2026 | PMT04 : moteur unique `pmt-macrotexture-1`, quatre modes d'acquisition, volume conservé par mesure, statistiques sans conformité en l'absence d'exigence. PMT03 est recetté manuellement. PMT05 et PMT06 ne sont pas commencés. Les moteurs PL, PLD et WES ne sont pas modifiés. |
| 1.11 | 28/11/2026 | Dates d'intervention : une date par défaut, case « Plusieurs jours » dans « Date / créneau », `date_fin` explicite, heures dans les colonnes officielles, nuit reportée au lendemain sans date de fin. Les créneaux interrompus restent pour le Planning. |
| 1.12 | 28/11/2026 | Axe mobile MOB01 à MOB10 planifié et non commencé. Référencé sans changement des priorités : la feuille de route PMT se poursuit, PL, PLD et WES déjà engagés sont conservés. |
| 1.13 | 28/11/2026 | Préparation PMT modifiable dans le modal existant : programmation propre à chaque essai, résultats conservés, lignes utiles conservées, traçabilité dans `core.essai_events`. Le Planning et le mobile ne sont pas commencés. PL, PLD et WES ne changent pas. |
| 1.14 | 28/11/2026 | La préparation devient transversale. L'action et la programmation commune valent pour toutes les fiches. La partie technique du PMT est conservée. PL, PLD et WES réutilisent leur préparation existante, sans seconde quantité ni seconde source. Les paramètres techniques manquants ne sont pas inventés. |
| 1.15 | 28/11/2026 | Continuité entre la préparation et la réalisation. Les valeurs prévues initialisent la réalisation et restent modifiables. Une valeur réelle confirmée n'est pas écrasée. Une date proposée ne change pas le chrono. Un écart de dates exige un motif. Plusieurs opérateurs restent sur la même fiche. |
| 1.16 | 29/11/2026 | Le modal et la feuille lisent et écrivent la même fiche. La programmation prévue reste affichée à côté de la date réelle, sans la remplacer. Une consultation n'écrit rien. Les zones déjà portées par une feuille PL, PLD ou WES ne sont plus recopiées depuis l'intervention. |
| 1.17 | 29/11/2026 | Le modal ne montre que la programmation prévue. La feuille de réalisation ne montre que « Date essai », préremplie avec la date de début prévue tant qu'aucune date réelle n'est enregistrée. L'enregistrement et la protection des dates réelles ne changent pas. |
| 1.18 | 29/11/2026 | PMT05 : exploitabilité distincte de la validité, critères officiels dans `meta.criteres`, statistiques par surface et écart-type expérimental. Les seuils historiques, dont `0,4` sur neuf feuilles, sont conservés et signalés. Le modal, l'enregistrement, les rapports, PMT06 et le Planning ne sont pas modifiés. |
| 1.19 | 29/11/2026 | Les critères de réception se saisissent dans le modal et dans la feuille, tous deux sur `meta.criteres`. Le seuil historique `0,4` n'est pas activé. Aucun champ, action ou fonctionnalité existant ne se supprime sans demande explicite. La formule, le tableau de mesures, les rapports, PMT06 et le Planning ne sont pas modifiés. |
| 1.20 | 29/11/2026 | PMT06 : les kits SVV-INS-022 à 025 reçoivent le type macrotexture et restent au laboratoire LC. Le matériel et les compétences sont lus à la date de l'essai. Les deux compétences actives PMT ne sont pas départagées. Aucun blocage nouveau, et le moteur, les critères, les résultats, les rapports, PMT07 et le Planning ne sont pas modifiés. |
| 1.21 | 29/11/2026 | La compétence officielle PMT est « Mesure de la profondeur de macrotexture (PMT) », NF EN 13036-1. L'autre fiche PMT est conservée inactive. Les niveaux N0 à N5 sont affichés selon leur définition enregistrée. |
| 1.22 | 29/11/2026 | Le constat visuel est commun à toutes les méthodes. Chaque profil choisit ses emplacements. Le PMT décrit la surface, son état apparent et ses anomalies, sans nouvelle observation générale ni seconde note de point. Les autres formulaires, les moteurs, les critères, la validation et la présentation graphique des rapports restent en place. |
| 1.23 | 29/11/2026 | PMT07 : le modèle actuel des rapports est conservé. Concept 03 V8 devient le second modèle PMT. Le choix appartient à la révision, pas à la fiche. Les deux modèles lisent les données officielles. L'écart E-18 est repris par la page A4 pleine de Concept 03. |
| 1.24 | 29/11/2026 | Un rapport conserve ses intitulés et ses sections même lorsque la fiche est incomplète. La valeur absente reste vide. Le Concept 03 PMT affiche le laboratoire officiel, l'affaire RST, la demande et l'avertissement de document non validé. |
| 1.25 | 29/11/2026 | Le modèle graphique de l'annexe d'implantation reprend la page V8, en portrait et en paysage. Il est commun aux méthodes. La prévisualisation n'entre pas dans le rapport officiel. |
| 1.26 | 29/11/2026 | Un rapport imprimé reste complétable à la main. Un champ vide garde son espace. Les lignes de résultats ont une hauteur minimale de 6 mm. Les lignes vierges ne comptent pas comme des mesures. Le contenu n'est pas comprimé sur une seule page. |
| 1.27 | 29/11/2026 | La page « Plan d'implantation » fait partie du rapport : même référence, même indice, pagination continue et mêmes règles de validation. Portrait et paysage restent possibles. Elle n'est pas ajoutée sans plan réel. Les intitulés de Concept 03 restent sur la même ligne que leur valeur. Les PMT affichés ont deux décimales. Les lignes vierges ne sont plus ajoutées systématiquement. |
| 1.28 | 29/11/2026 | La page « Plan d'implantation » suit les signatures dans tous les rapports. Même référence, même indice, pagination continue, même validation et visa du validateur. Portrait ou paysage, une ou plusieurs pages, un seul document. Le plan réel viendra du module commun d'implantation. |
| 1.29 | 29/11/2026 | Système commun de signatures et de visas graphiques. PIN personnel, trois actes distincts, empreinte du contenu, gel de l'image et du profil au moment de la signature, renouvellement sélectif, contrôle du périmètre. Le PMT et Concept 03 sont la première application. |
| 1.30 | 30/11/2026 | Les actes de prévisualisation restent distincts des signatures officielles et ne modifient pas le PIN du titulaire. Les opérateurs réels viennent de l'annuaire, sans conversion des noms historiques ni compte fictif pour un externe. La rédaction exige une réalisation signée, et la validation exige aussi la signature du rédacteur désigné. |
| 1.31 | 30/11/2026 | La page d'implantation suit les deux modèles PMT, sans dessin inventé ni prévisualisation séparée. Concept 03 pagine selon la place réellement disponible. Pendant la comparaison des modèles, le choix et l'impression d'essai ne modifient pas le cycle officiel. Les règles définitives de verrouillage restent à définir. |
| 1.32 | 30/11/2026 | Concept 03 adopte la présentation approuvée : lignes de résultats à 5 mm, constat visuel sur une ligne, visas alignés et dates affichées en JJ/MM/AAAA à HH:mm. Cette base est commune aux futurs modèles. Le modèle historique, les données, les calculs et les signatures ne changent pas. Vingt points restent une capacité, pas une limite. |
| 1.33 | 30/11/2026 | Concept 03 équilibre la page : lignes de résultats à 5,5 mm et au plus 20 points par page. Un rapport de 25 points place les 20 premiers sur la première page, puis les cinq suivants avec les statistiques, la conclusion et les signatures. Le plan d'implantation suit. |
| 1.34 | 30/11/2026 | Une intervention se crée sans campagne depuis la demande et la liste des interventions. Le sélecteur retient huit familles, distinctes de la finalité et des méthodes. Les libellés historiques ne sont pas convertis. Les prestations demandées deviennent des lignes compactes et un résumé dans la préparation. L'agenda s'ouvre sur la réception ou sur une opération planifiée. |
| 1.35 | 01/12/2026 | La création et la consultation d'une intervention, ainsi que l'essai de terrain, ne dépendent plus de l'activation des anciens modules. Le contact chantier devient une zone compacte. La fiche regroupe identification, organisation, contact et consignes. La demande ouvre la préparation existante sans la déclarer non initialisée. |
| 1.36 | 01/12/2026 | La recherche d'une méthode officielle ne la propose qu'une fois. Une intervention sans campagne n'est plus présentée comme une campagne fictive. Le technicien prévu conserve l'identité officielle choisie. Le tableau PMT affiche le résultat individuel déjà calculé par le moteur. |
| 1.37 | 01/12/2026 | Le module Implantation est raccordé au seul parcours PMT. La consultation d'une intervention ne crée pas de nivellement. Le support NI s'initialise lors d'un acte explicite de plan ou de représentation, une fois par intervention. Les lignes PMT conservent leur identité et leur surface implicite. La restitution officielle entre dans la révision existante. Aucune cote n'est imposée au PMT tant que la relation altimétrique n'est pas arrêtée. |
| 1.38 | 09/12/2026 | Backlog REX & Capitalisation documenté (`REX_CAPITALISATION_BACKLOG.md`) à partir de 2026-RA-078 — Gannat. REX indépendant d'une FNC, origines multiples, actions d'amélioration suivies. Aucun développement autorisé. Les sept limites moteur sont conservées dans `docs/etudes/2026-RA-078/ACTIONS_AMELIORATION_MOTEUR.md`. |
| 1.39 | 20/12/2026 | D11 : persistance relationnelle PostgreSQL permanente des essais. L'identité terrain reste `core.feuilles_terrain` ; l'identité laboratoire reste `core.essais`. Les tables techniques de méthode s'y rattachent. Le JSON et le JSONB ne sont plus une source opérationnelle cible. Les mentions antérieures qui faisaient de `resultats_json` ou de `meta.criteres` la source officielle sont corrigées. La mise en conformité des autres modules reste progressive. |
| 1.40 | 20/12/2026 | Architecture PMT définitive : une feuille correspond à une seule surface. Les critères sont ceux de `core.pmt_fiche`. Les points sont dans `core.pmt`. Les opérateurs et équipements des feuilles terrain sont dans `core.feuille_operateurs` et `core.feuille_equipements`. |
| 1.41 | 20/12/2026 | Clôture ARCH01 : `criteria_pmt_min`, `hist_*` et `constat_*` sont retirés du stockage opérationnel après transfert. Une feuille PMT reste une surface. Les révisions figées ne sont pas réécrites. |
| 1.42 | 20/12/2026 | ARCH-TEMPS : socle DATE/TIME commun des interventions, feuilles terrain et essais. Programmation et réalisation restent distinctes. Le Planning V8-R4 n'est pas engagé. |

**Fin du référentiel.**
