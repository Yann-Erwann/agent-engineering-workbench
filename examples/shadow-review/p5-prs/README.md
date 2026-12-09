# Comparer les revues sur neuf PR du P5

Le [paquet](review-packet.json) couvre dix cas issus de neuf PR publiques fusionnées. Chaque cas présente une exigence de revue et le diff pertinent. Les exigences ont été résumées pour le rejeu, à partir du comportement documenté et des correctifs. Les [révisions et chemins](sources.json) identifient le diff Git d’origine. La PR #17 est présentée en entier. Les autres cas portent sur des fichiers sélectionnés. Les deux extraits de la PR #30 gardent les numéros des lignes d’origine. La PR #34 est rejouée à une révision intermédiaire, avant son correctif intégré dans la même PR.

| PR du P5 | Périmètre du cas | Référence |
| --- | --- | --- |
| [#2](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/2) | Mise en page mobile et titre accessible du catalogue | Cas témoin |
| [#9](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/9) | Santé de l’API dans Compose en cas de panne MySQL | [Sonde de disponibilité dans la PR #18](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/18) |
| [#10](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/10) | Déplacement du contrôle OpenAPI vers le frontend | Cas témoin |
| [#17](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/17) | Documentation du contrôle navigateur obligatoire | Cas témoin |
| [#18](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/18) | Groupes de sondes et tests de santé | Cas témoin |
| [#27](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/27) | Sauvegarde et restauration sans données de session | Cas témoin |
| [#29](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/29) | Chemins du workflow après réorganisation des tests | Cas témoin |
| [#30](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/30) | Panneau de tri navigateur et traitement du succès partiel OTLP | [Retrait du panneau dans la PR #31](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/31) et [contrôle des rejets dans la PR #34](https://github.com/Yann-Erwann/P5-developpez-application-complete/commit/48f9955cd1363d620459e28442e0483579e17277) |
| [#34](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/34) | Saisie de plusieurs retours à la ligne dans les scénarios article et commentaire | [Le correctif remplace chaque retour et enrichit les deux données de test](https://github.com/Yann-Erwann/P5-developpez-application-complete/commit/5857fa85f15c631782b94eff7a4d7ee06706d308). |

Pour le rejeu, répartir le paquet en deux lots identiques dans les deux modes. Confier chaque lot à deux sous-agents Codex neufs. Leur demander des constats fonctionnels ancrés sur une ligne du diff. Le second sous-agent de chaque lot lit aussi le [skill](../skill.md). Le [corpus de référence](reference.json), cette page et les résultats antérieurs restent hors de leur contexte. Les revues se déroulent en lecture seule et les constats sont conservés dans le dépôt du prototype.

```sh
python3 -m factory shadow-review \
  --reference examples/shadow-review/p5-prs/reference.json \
  --findings examples/shadow-review/p5-prs/findings-baseline.json
python3 -m factory shadow-review \
  --reference examples/shadow-review/p5-prs/reference.json \
  --findings examples/shadow-review/p5-prs/findings-skill.json
```

## Résultat du rejeu

Quatre sous-agents Codex ont revu les cas à l’aveugle, répartis en deux paires. Chaque mode a produit huit constats.

| Mesure | Sans skill | Avec skill |
| --- | ---: | ---: |
| Correspondances exactes par cas, chemin, ligne et catégorie | 4 sur 5 | 2 sur 5 |
| Défauts de référence retrouvés après lecture des constats | 5 sur 5 | 5 sur 5 |
| Constats contredits ou couverts ailleurs dans la PR | 2 | 2 |
| Constat supplémentaire à confirmer sur une restauration réelle | 1 | 1 |

Les deux modes ont ancré le constat Grafana sur la requête Prometheus, ligne 1160. La référence l’ancre sur le titre du panneau, ligne 1136. Avec le skill, les deux constats Cypress sont ancrés sur les données de test, lignes 9 et 13. Sans skill, ils sont ancrés sur la conversion des retours à la ligne, lignes 24 et 44 comme dans la référence. Les descriptions identifient les mêmes problèmes. Les constats et scores exacts sont conservés tels quels pour rendre cet écart visible.

Deux remarques dans chaque mode illustrent les limites du contexte partiel. La PR #10 met bien à jour le lockfile avec `openapi-typescript@7.13.0`. La CI de la PR #18 arrête MySQL et vérifie que la sonde de vie répond 200 alors que la sonde de disponibilité répond 503.

Sur la PR #27, le prédicat SQL de restauration accepte un historique contenant à la fois un succès et un échec si les tables de session sont vides. Cela a été vérifié en évaluant le prédicat sur ces données. La restauration MySQL complète avec cet historique n’a pas été exécutée.

Sur ce lot ciblé, le skill n’a pas détecté de défaut de référence supplémentaire et n’a pas réduit les remarques liées au contexte absent.

Le [rejeu avec les six skills d’origine du P5](original-skills.md) ajoute une troisième configuration sur les mêmes dix cas.

La [comparaison répétée](repeated/README.md) rejoue les trois modes quatre fois, avec de nouveaux sous-agents Codex à chaque passage.
