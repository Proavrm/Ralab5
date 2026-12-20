# PMT03 — Préparation technique de la profondeur de macrotexture

**Date :** 28 novembre 2026  
**Statut :** décisions d'implémentation de la phase PMT03. Le calcul, l'évaluation des critères, les contrôles bloquants et le rapport normatif ne font pas partie de cette phase.

## Référence

NF EN 13036-1:2010 — Septembre 2010 — P 98-831-1 — Mesurage de la profondeur de macrotexture par technique volumétrique à la tache.

Le PDF AFNOR n'est pas déposé dans le dépôt. Les règles ci-dessous reprennent les principes retenus pour l'implémentation. Elles ne remplacent pas le texte normatif.

## Principe permanent

La préparation technique d'un essai se fait à la création de sa feuille, dans un modal commun adaptable à chaque méthode. Le passage par ce modal est obligatoire pour créer la feuille. Seules les informations nécessaires à la création sont obligatoires. L'annulation ne crée ni feuille, ni chrono, ni brouillon persistant.

La feuille officielle est ensuite la source unique des informations techniques, prévisionnelles et réalisées. L'intervention organise la mission et présente, sur la ligne existante de chaque feuille, le chrono, la méthode, la date prévue, le nombre prévu, le nombre réalisé et le statut opérationnel. Ces valeurs sont lues sur la feuille. Une modification ultérieure de l'intervention ne réécrit pas la feuille.

Le nombre d'essais ponctuels prévu crée autant de lignes prévisionnelles vides sur cette feuille. Il ne crée pas plusieurs feuilles. Une ligne sans profondeur ni diamètre n'est pas une mesure réalisée et n'entre pas dans les statistiques.

## Architecture

Le PMT n'est pas une méthode de portance. Il n'est pas ajouté à `PORTANCE_METHODS`. Il est la première méthode branchée sur le modal commun.

| Méthodes | Préparation actuelle | Cible |
|---|---|---|
| PMT | Modal de création, puis fiche relationnelle et lignes prévisionnelles rattachées à la feuille | En service. `resultats_json.preparation` n'est plus la source opérationnelle. |
| PL, PLD, WES | `observations.portance_preparation`, recopié vers une feuille vide | Inchangé pendant les phases 1 à 6. À la reprise, ces méthodes rejoignent le modal et la feuille comme source unique. Leur stockage JSON actuel n'est pas une source cible au sens de D11. |

`portance_preparation` reste le support actuel de PL, PLD et WES. Leur panneau, leurs données et leurs moteurs ne sont pas repris dans cette phase. La convergence n'est pas reportée indéfiniment : deux architectures de préparation ne doivent pas coexister après la reprise de ces méthodes.

L'identité officielle reste `core.feuilles_terrain`. Les tables techniques PMT, `core.pmt_fiche` et `core.pmt`, s'y rattachent. Une feuille PMT correspond à une seule surface d'essai. Une autre surface indépendante nécessite une nouvelle feuille. Aucune préparation PMT indépendante n'est maintenue dans `observations.preparation_essais`. Aucun circuit parallèle d'identité n'est recréé.

La préparation PMT décrit des données prévues (`nature_donnees: prevues`). La date prévue n'est pas la date réelle de réalisation (`meta.date_essai` reste vide à la création ; la source relationnelle de la date réelle est `core.feuilles_terrain.date_feuille`). Les mesures et les résultats calculés restent associés à la même feuille, dans les tables techniques de la méthode. L'évaluation des critères est reportée (`evaluation: reportee_pmt05`).

## Critères

Trois exigences peuvent être activées ensemble ou séparément, au niveau de la fiche PMT :

- PMT minimale par point.
- PMT moyenne minimale de la surface.
- Seuil statistique et proportion minimale des points qui respectent ce seuil.

Chaque exigence porte une source et une référence : CCTP, FTP, norme ou référentiel, exigence client, objectif interne, autre.

Une exigence absente est une chaîne vide et un indicateur inactif. Elle n'est pas une valeur zéro. Aucune conformité contractuelle n'est déclarée depuis la préparation. Les nouvelles feuilles ne reçoivent plus 0,8 mm ni 80 % comme valeurs initiales. Une feuille qui contient déjà ces critères les conserve.

La norme ne fixe pas de seuil universel d'acceptation du revêtement.

## Création

Le modal reprend le contexte déjà connu : affaire, demande, campagne, intervention, chantier, date prévue et technicien. Une information absente reste vide. Aucun seuil 0,8 mm ou 80 % n'est proposé.

À la confirmation, le serveur enregistre la préparation et les lignes prévisionnelles directement dans la feuille. Le nombre prévu est limité à 200 lignes pour éviter une création accidentelle. Un nombre inférieur à quatre reste accepté : la recommandation du §5.4 n'est pas bloquante.

La préparation se modifie dans le même modal, y compris après des résultats. Cette modification explicite change les données prévues et ne réécrit pas la réalisation. Une sauvegarde ordinaire de la feuille continue de conserver la préparation stockée dès qu'une mesure existe. Augmenter le nombre prévu ajoute des lignes vides. Le diminuer ne retire qu'une ligne finale sans mesure, observation, implantation ni document. Une feuille historique sans préparation n'en reçoit pas pour être affichée : sa date réelle sert alors de date prévue à l'écran.

Les douze feuilles PMT existantes et leurs 197 points ne sont pas migrés. Aucune préparation n'était enregistrée dans `observations.preparation_essais` au moment du retrait du panneau d'intervention.

## Recommandation du §5.4

Au moins quatre essais ponctuels par surface, le même opérateur, des points choisis au hasard. Le texte est affiché et enregistré avec `blocage: false`. Un nombre prévu inférieur à quatre n'empêche pas l'enregistrement.

Les positions prévues restent G, A et D. Leur rattachement au système commun d'implantation n'est pas développé dans cette phase. Seule la référence d'un plan déjà existant peut être choisie.

## Principes conservés pour les phases suivantes

Ces points sont documentés. Le moteur, le rapport et les contrôles bloquants ne sont pas modifiés dans PMT03.

### Matériel — §4

Billes de verre calibrées, au moins 90 % de la masse entre 0,18 et 0,25 mm. Cylindre calibré d'au moins 25 000 mm³, avec la tolérance du §4.2. Disque araseur conforme au §4.3. Brosse souple. Protection contre le vent. Règle graduée. Balance recommandée.

Le parc est interrogé par le rôle `macrotexture`. Aucun matériel fictif n'est créé. PMT06 classe les quatre kits existants et lit la situation à la date de l'essai, sans nouveau blocage et sans reprendre le volume de mesure.

### Réalisation — §5

Surface homogène, propre et sèche. Absence de singularités locales susceptibles d'affecter la mesure. Matériau sec. Au moins quatre diamètres mesurés par tache, régulièrement répartis. Diamètre moyen calculé. Au moins quatre essais ponctuels recommandés par surface.

### Calcul — §6

PMT = 4V / (π × Dm²). V est le volume utilisé en mm³, Dm le diamètre moyen en mm, PMT la profondeur moyenne de texture en mm.

Le volume utilisé doit être traçable pour chaque mesure. Une profondeur saisie ne doit pas modifier le volume général de la feuille. Cette règle est appliquée par le moteur `pmt-macrotexture-1`, documenté dans `PMT04_MESURES.md`.

### Domaine — §3 et annexe A

La plage de 0,25 à 5 mm est exprimée en PMP. Elle n'est pas un seuil automatique de rejet des valeurs PMT.

### Fidélité — §9

Les valeurs de répétabilité, de reproductibilité et d'incertitude de la méthode sont à conserver comme référence. L'incertitude n'est pas appliquée automatiquement aux critères d'acceptation contractuels.

### Rapport — §8

PMT07 vérifiera les informations obligatoires, notamment le volume utilisé par point, le diamètre moyen, la PMT individuelle et la moyenne de la surface contrôlée.

## Hors de cette phase

PMT04 n'est pas commencée. Les moteurs PL, PLD, WES et PMT, les rapports et les écarts E-20, E-21 et E-22 ne sont pas repris.
