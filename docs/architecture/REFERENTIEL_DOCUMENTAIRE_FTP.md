# Référentiel documentaire FTP

Le référentiel FTP est une bibliothèque commune aux laboratoires autorisés. Les règles suivantes sont permanentes.

- L'extraction documentaire est intégrale. Elle recopie les intitulés, les valeurs, les unités et les conditions. Elle ne corrige pas les divergences. Une cellule vide n'est pas une valeur nulle. Une croix dans une colonne d'essai n'est ni un résultat ni la preuve qu'un rapport existe.
- Les originaux sont conservés. Les empreintes SHA-256 et les rattachements de `referentiel.document` restent le seul stockage. Un même fichier peut être rattaché à plusieurs entités sans copie physique.
- Chaque information structurée reste traçable jusqu'au document source. Les colonnes hors modèle d'un catalogue sont conservées dans `donnees_documentaires` et consultées dans le détail de la référence.
- Les documents techniques associés sont demandés et suivis. Les états sont : à vérifier, à demander, demandé, reçu, non disponible, non applicable. L'historique des demandes, relances, réponses et réceptions est conservé. L'absence d'un document ne bloque pas l'enregistrement d'une FTP ni d'une référence. La complétude n'est pas une validation technique.
- La bibliothèque est mutualisée entre les laboratoires autorisés. La recherche documentaire ne dépend pas de l'existence d'une FTP. Un catalogue n'est pas un prérequis au dépôt d'un autre document.
- L'extraction, la complétude documentaire et l'analyse technique restent séparées. Cette séparation ne crée pas d'intégration PMT, ALIZÉ ou d'une autre méthodologie.
- Les modifications non enregistrées sont protégées dans toute l'application. Fermer un écran ne publie pas une FTP, ne valide pas une importation et n'approuve aucune donnée.

Les modules futurs lisent les informations structurées et les documents associés par les services communs du référentiel : dépôt, rattachement, extraction de catalogue et dossier documentaire.
