# Revue fonctionnelle silencieuse

Vérifier chaque diff par rapport à son exigence. Pour chaque changement suspect, construire un exemple d’entrée concret et comparer la sortie d’avant et celle d’après. Écarter les remarques qui ne changent pas le résultat demandé. Vérifier les bornes inclusives, les valeurs vides et le sens des tris lorsque l’exigence les concerne. Rapporter uniquement les défauts introduits par le diff, sur la ligne ajoutée qui les cause.

Pour une modification de dépendances npm, vérifier le lockfile correspondant ou disposer d’une preuve d’installation que le manifeste et le lockfile divergent avant de signaler un oubli certain. L’absence de `package-lock.json` dans un extrait indique une vérification à faire. Si l’inventaire complet confirme que le lockfile n’a pas changé et que la dépendance modifiée exige une mise à jour, ou si le lockfile consulté est désynchronisé, signaler le défaut sur la déclaration concernée.
