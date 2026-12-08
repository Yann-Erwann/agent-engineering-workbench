# Contribuer au prototype

Les conventions de commits et de branches reprennent celles du P5.

## Commits

Un commit couvre une responsabilité cohérente et laisse le prototype exécutable. Regrouper l’implémentation avec ses vérifications et les adaptations indispensables. Séparer les changements indépendants.

Utiliser un titre en anglais au format `type(scope): describe the resulting change`, sans corps ni co-auteur. Choisir un type adapté (`feat`, `fix`, `refactor`, `perf`, `test`, `ci`, `docs`, `build`, `style` ou `chore`). Le scope désigne la partie du prototype concernée, par exemple `workshop`, `evaluation` ou `regression`.

Avant chaque commit, examiner les fichiers retenus, lancer les vérifications adaptées, contrôler `git diff --cached` et `git diff --cached --check`, puis vérifier les identités Git effectives avec `git var GIT_AUTHOR_IDENT` et `git var GIT_COMMITTER_IDENT`. Écarter les secrets et les artefacts générés.

## Branches

Utiliser `<type>/<short-description>`. Si une issue GitHub existe, utiliser `<type>/<issue-number>-<short-description>` avec son numéro réel. Avant toute fusion, vérifier les résultats de l’évaluation et faire relire les changements au corpus de référence.
