# Revue silencieuse sur l’historique du P5

Le [paquet](review-packet.json) reprend des diffs exacts de fichiers sélectionnés dans des commits publics du P5. Les exigences ont été résumées pour fournir le contexte de revue. Les agents reçoivent uniquement le paquet, et éventuellement le skill. Garder cette page et la [référence](reference.json) hors de leur contexte.

| Cas | Diff examiné | Vérification de référence |
| --- | --- | --- |
| `p5-feed-control` | [Ajout du fil personnalisable](https://github.com/Yann-Erwann/P5-developpez-application-complete/commit/f4f398c577faaea14cbe201d5809599264d299e0) | [Le correctif inclut le texte visible dans le nom accessible et adapte les assertions Cypress](https://github.com/Yann-Erwann/P5-developpez-application-complete/commit/fd4a561e10d60848dd85a1d4be98039d4c952f66). |
| `p5-generated-key` | [Ajout de l’inscription des comptes](https://github.com/Yann-Erwann/P5-developpez-application-complete/commit/341ecb8544ff08c18f5a23d605febeb98a42fdb5) | [Le correctif détecte une clé absente et lève une exception de lecture explicite](https://github.com/Yann-Erwann/P5-developpez-application-complete/commit/036e24394d2698c52c7dc80a37516811b41cb7f5). |
| `p5-multiline-test` | [Le test Cypress saisit plusieurs retours à la ligne](https://github.com/Yann-Erwann/P5-developpez-application-complete/commit/5857fa85f15c631782b94eff7a4d7ee06706d308) | Cas témoin. Pour l’exigence examinée, le diff ajoute un deuxième retour à la ligne et utilise `replaceAll` pour saisir les deux. |

La référence est établie à partir des corrections de code intégrées et du comportement visible dans le diff témoin. Ce rejeu rétrospectif porte sur un fichier par commit, sans reconstituer la revue complète de chaque PR.

```sh
python3 -m factory shadow-review \
  --reference examples/shadow-review/p5/reference.json \
  --findings .workbench/review-p5-baseline.json
python3 -m factory shadow-review \
  --reference examples/shadow-review/p5/reference.json \
  --findings .workbench/review-p5-skill.json
```
