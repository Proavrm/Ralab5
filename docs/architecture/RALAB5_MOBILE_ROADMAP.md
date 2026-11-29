# RaLab5 — Feuille de route mobile (MOB01 à MOB10)

**Statut :** Planifié — Non commencé.  
**Présentation :** support de présentation du RaLab5 à la DSI de NGE, prévue le 1er décembre 2026.  
**Date d'intégration :** 28 novembre 2026  
**Emplacement :** `docs/architecture/RALAB5_MOBILE_ROADMAP.md`

Ce document décrit un axe stratégique futur. Il n'autorise aucun développement, aucune modification du code et aucune modification de la base de données.

## Position dans le projet

Le chantier mobile couvre les essais de terrain et les essais de laboratoire. Il doit permettre aux techniciens de réaliser une part importante de leur activité sur smartphone ou tablette, sur chantier comme au laboratoire, dans le RaLab5 existant.

Il est planifié et n'est pas commencé. Il ne modifie pas les priorités de développement actuelles :

- la feuille de route PMT se poursuit ; PMT05 et PMT06 ne sont pas commencés ;
- les développements PL, PLD et WES déjà engagés sont conservés ;
- le Planning reste le développement transversal différé par D09.

Aucun calendrier ni budget n'est arrêté.

## Capacités visées

| Capacité | Phase |
|---|---|
| Saisie des mesures sur smartphone et tablette | MOB01, MOB02, MOB06 |
| Prise de photographies | MOB03 |
| Enregistrement de notes vocales | MOB04 |
| Travail hors connexion | MOB05 |
| Lecture intelligente des fiches minutes | MOB07 |
| Extraction des mesures avec confirmation humaine avant intégration | MOB07 |
| Identification par QR code | MOB08 |
| Intégration au Planning | MOB09 |
| Acquisition directe depuis les instruments compatibles | MOB10 |

## Feuille de route

| Référence | Développement | Objectif |
|---|---|---|
| MOB01 | Architecture commune de saisie mobile | Interface responsive, composants réutilisables, accès aux feuilles officielles. |
| MOB02 | Saisie mobile PMT | Saisie point par point, calcul immédiat, navigation rapide. |
| MOB03 | Photographies et documents | Capture et rattachement à l'essai ou au point de mesure. |
| MOB04 | Notes vocales et transcription | Enregistrement, écoute et transcription assistée avec confirmation. |
| MOB05 | Enregistrement hors connexion et synchronisation | Conservation des saisies en attente, reprise et gestion des conflits. |
| MOB06 | Saisie mobile des essais laboratoire | Interfaces adaptées à chaque méthodologie de laboratoire. |
| MOB07 | Lecture intelligente des fiches minutes | Photographie, extraction des valeurs, vérification humaine et intégration. |
| MOB08 | QR codes et identification rapide | Accès aux essais, échantillons et matériels. |
| MOB09 | Espace technicien et intégration Planning | Accès aux missions, interventions et essais depuis le mobile. |
| MOB10 | Acquisition directe depuis les instruments | Import des mesures depuis les équipements compatibles. |

Les dix phases sont conservées. Aucune n'est commencée.

## Principes permanents

- Une seule application et une seule source officielle de données par méthode : `core.essais` pour le laboratoire, `core.feuilles_terrain` pour le terrain.
- Même moteur de calcul et mêmes règles de validation, indépendamment du mode de saisie.
- Accès depuis la feuille, l'intervention, le portail Laboratoire et, ultérieurement, le Planning.
- Photographies et audio rattachés à la feuille ou au point, dans le système documentaire avec métadonnées et droits d'accès.
- Lecture de fiche minute : conserver l'original, proposer les valeurs extraites, permettre leur correction, demander une confirmation explicite avant intégration. Le RaLab5 calcule ensuite les résultats.
- Aucune écriture automatique de valeurs non confirmées ; aucune confusion entre saisie locale en attente et sauvegarde serveur confirmée.
- Sécurité, confidentialité, traçabilité et intégrité des données à valider avec la DSI.

## Positionnement

Le chantier MOB est une perspective de développement, et non une fonctionnalité déjà livrée. Le PMT constitue un premier cas d'application envisagé. Les autres méthodologies seront intégrées progressivement. La capture photo et audio est souhaitée dès la première version mobile ; la transcription, l'OCR assisté et le fonctionnement hors connexion complet feront l'objet de validations spécifiques.

L'illustration de présentation montre un espace technicien encore inexistant : activité (planning, interventions, essais, échantillons) et actions rapides (saisie des résultats, lecture d'une fiche minute, photographie, note vocale, QR code). Cette illustration n'est pas une spécification à développer.

Aucun développement MOB n'est engagé à ce stade. Les phases PMT en cours restent prioritaires. Les phases PL, PLD et WES déjà engagées restent en place. Aucun calendrier ni budget n'est arrêté.
