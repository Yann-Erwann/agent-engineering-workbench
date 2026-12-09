# Rejeu avec les skills d’origine du P5

Deux sous-agents Codex neufs ont reçu les mêmes deux lots de la comparaison initiale. Chaque sous-agent a reçu, en plus de son lot, les six `SKILL.md` fournis par l’utilisateur, leurs six descripteurs et la grille de préparation du lead technique. Le texte a été concaténé dans l’ordre des chemins, avec les chemins comme titres. Chaque sous-agent a lu l’ensemble, puis appliqué les consignes de revue pertinentes à son lot.

Les six skills sont `angular-frontend`, `api-contract`, `docker-local-environment`, `spring-backend`, `technical-lead` et `technical-review`. Le rejouage utilise les textes de l’archive, sans installer les skills ni activer leurs descripteurs dans Codex. L’empreinte SHA-256 de `skills-P5.zip` est `b028645dd8922b397a038a73b77b156126a717fc5ee118284f022fffd7a0e16e`.

Les agents ont travaillé sur les mêmes diffs et exigences, sans consulter les réponses attendues, les anciens résultats ou le reste du P5. Une consigne de skill demandant une vérification hors du paquet pouvait guider l’analyse, dans les limites de cette revue en lecture seule. La provenance et le périmètre des dix cas sont dans le [protocole initial](README.md).

```sh
python3 -m factory shadow-review \
  --reference examples/shadow-review/p5-prs/reference.json \
  --findings examples/shadow-review/p5-prs/findings-original-skills.json
```

## Résultat

| Mesure sur les dix cas | Sans skill | Skill de revue | Six skills P5 |
| --- | ---: | ---: | ---: |
| Constats émis | 8 | 8 | 7 |
| Correspondances exactes par cas, chemin, ligne et catégorie | 4 sur 5 | 2 sur 5 | 4 sur 5 |
| Défauts de référence retrouvés après examen des constats | 5 sur 5 | 5 sur 5 | 5 sur 5 |
| Remarques contredites ou couvertes ailleurs dans la PR | 2 | 2 | 1 |
| Remarque supplémentaire à confirmer sur une restauration réelle | 1 | 1 | 1 |

La différence porte sur la PR #10. Les agents avec les six skills n’ont pas signalé un lockfile manquant sur la seule foi de l’extrait. La [PR complète](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/10/files) met bien le lockfile à jour.

La remarque sur les tests de santé subsiste dans les trois modes. La [PR #18](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/18/files) couvre la panne de MySQL dans la CI, hors du paquet examiné. Le constat Grafana utilise la ligne 1160 et la référence la ligne 1136. Les deux lignes se rapportent au même panneau. La remarque sur l’historique Flyway reste à confirmer par une restauration MySQL complète.

Dans ce rejeu, les six skills ont donné une remarque injustifiée de moins et le même nombre de défauts confirmés. Une seule exécution de chaque lot ne permet pas de savoir si l’écart se reproduit. Les tokens et la durée n’ont pas été mesurés.
