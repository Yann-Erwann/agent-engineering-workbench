---
name: silent-code-review
description: "Relire un diff au regard de ses exigences, en distinguant défauts prouvés et vérifications à faire. Utiliser pour les revues en lecture seule et les benchmarks Shadow Review."
---

# Revue fonctionnelle silencieuse

Relier chaque constat à une exigence, une ligne du diff dans le nouveau fichier et un scénario observable. Comparer le résultat avant et après pour une entrée concrète. Examiner les cas limites qui découlent du changement, comme l’égalité à un seuil, une valeur vide, une erreur ou un tri. Prioriser les défauts introduits qui modifient le comportement attendu.

## Vérifier la preuve à l’échelle du changement

- **Lockfile.** Pour une modification de dépendances npm, vérifier le lockfile correspondant ou s’appuyer sur une erreur d’installation qui démontre une divergence avec le manifeste avant de signaler un oubli certain. L’absence de `package-lock.json` dans un extrait indique une vérification à faire. Si l’inventaire complet confirme que le lockfile est inchangé et que la dépendance modifiée exige une mise à jour, ou si le lockfile consulté est désynchronisé, signaler le défaut sur la déclaration concernée.
- **Couverture CI.** Pour conclure qu’un scénario manque dans la CI, examiner les workflows et les tests qu’ils déclenchent sur le chemin concerné. Un test local qui couvre seulement le cas nominal ne suffit pas à établir une lacune à l’échelle de la PR. Si les workflows ou les suites pertinentes sont hors extrait, consigner la vérification à faire. Lorsque l’ensemble des contrôles pertinents est visible, comparer le déclencheur du scénario et les résultats effectivement vérifiés aux exigences.

## Restituer

Rendre les constats prouvés et les vérifications ouvertes séparément dans le format demandé. Nommer la preuve manquante de façon exploitable. Garder la revue en lecture seule et conserver les résultats dans le dossier de travail prévu.
