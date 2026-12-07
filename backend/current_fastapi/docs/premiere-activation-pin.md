# Première activation du PIN

Une session déjà ouverte ne permet ni de créer le premier PIN, ni de remplacer un PIN existant. Le titulaire choisit toujours son PIN lui-même. L'administrateur ne le voit pas, ne le choisit pas et ne signe pas à sa place.

Le même service sert à la création et à la réinitialisation. Il n'existe pas de second circuit.

## Compte ordinaire

1. L'administrateur d'autorisations vérifie l'identité de la personne.
2. Dans Administration, Utilisateurs, l'action dépend de l'état :
   - PIN non défini : autoriser la création du PIN ;
   - PIN actif : autoriser la réinitialisation du PIN ;
   - autorisation en attente : révoquer l'autorisation.
3. Le motif est obligatoire. L'autorisation dure vingt-quatre heures, est révocable et ne sert qu'une fois.
4. L'administrateur reçoit une seule fois un code de huit lettres. Il le remet en main propre. Ce code expire au bout de quinze minutes, accepte cinq essais, et n'est pas le PIN.
5. Le titulaire saisit ce code, puis choisit et confirme son PIN de six chiffres.

Si le code expire alors que l'autorisation est encore valable, la création libre reste refusée. L'administrateur révoque l'autorisation, puis en délivre une nouvelle. Une autorisation expirée, révoquée ou déjà consommée ne rouvre pas non plus la création libre.

## Comptes administrateurs d'autorisations

Les deux administrateurs d'autorisations sont marcovrm@gmail.com et mcostapereira@nge.fr. Aucun des deux ne peut autoriser son propre PIN, même depuis sa session ouverte : le code s'afficherait sur cet écran et un tiers pourrait l'utiliser.

Le parcours est croisé et présentiel :

1. L'un vérifie l'identité de l'autre, hors de la session déjà ouverte.
2. Il autorise la création, ou la réinitialisation, depuis son propre compte.
3. Il remet le code en main propre.
4. Le titulaire définit son PIN sur sa session.
5. L'autre administrateur procède de la même façon en sens inverse lorsque les deux PIN sont à créer.

Cette règle ne modifie pas leurs autorisations de postes ni leur accès intégral.

Limite actuelle : ces deux comptes appartiennent à la même personne. Leur autorisation mutuelle ne constitue donc pas une vérification par deux personnes indépendantes. Elle empêche seulement qu’une session laissée ouverte se délivre elle-même un code. Dans le futur environnement de production, les deux rôles devront être confiés à deux personnes distinctes. Aucun accès, PIN ou autorisation n’est changé pour tenir compte de cette limite.
