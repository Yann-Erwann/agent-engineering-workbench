# Contribuer au prototype

Ces conventions encadrent les contributions au workbench.

## Commits

Un commit couvre une responsabilité cohérente et laisse le prototype exécutable. Regrouper l’implémentation avec ses vérifications et les adaptations indispensables. Séparer les changements indépendants.

Utiliser un titre en anglais au format `type(scope): describe the resulting change`, sans corps ni co-auteur. Choisir un type adapté (`feat`, `fix`, `refactor`, `perf`, `test`, `ci`, `docs`, `build`, `style` ou `chore`). Le scope désigne la partie du prototype concernée, par exemple `workshop`, `evaluation` ou `regression`.

Avant chaque commit, examiner les fichiers retenus, lancer les vérifications adaptées, contrôler `git diff --cached` et `git diff --cached --check`, puis vérifier les identités Git effectives avec `git var GIT_AUTHOR_IDENT` et `git var GIT_COMMITTER_IDENT`. Écarter les secrets et les artefacts générés.

## Branches

Utiliser `<type>/<short-description>`. Si une issue GitHub existe, utiliser `<type>/<issue-number>-<short-description>` avec son numéro réel. Avant toute fusion, vérifier les résultats de l’évaluation et faire relire les changements au corpus de référence.

## Licence et contributions externes

Le code du projet est distribué sous [AGPL-3.0-only](LICENSE), sauf indication contraire applicable à certains contenus. Le modèle de double licence est décrit dans [LICENSE-COMMERCIAL.md](LICENSE-COMMERCIAL.md).

Avant d'intégrer une contribution externe dans le périmètre destiné à une double licence, le mainteneur vérifie sa provenance, les droits détenus par le contributeur et les licences des éléments tiers. Une autorisation écrite distincte couvrant les droits nécessaires à la licence commerciale doit être obtenue lorsque ces droits ne sont pas déjà détenus. À défaut, ne pas intégrer la contribution à ce périmètre.

Une contribution, une pull request ou une signature DCO ne constitue pas à elle seule une autorisation de redistribution sous licence propriétaire. Le texte présent n'opère aucune cession de droits. Le mainteneur doit définir et valider l'accord applicable avant d'accepter des contributions nécessitant cette autorisation.
