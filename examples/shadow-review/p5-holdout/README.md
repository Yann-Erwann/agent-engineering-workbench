# Shadow Review sur neuf autres PR du P5

Le [nouveau paquet](review-packet.json) contient onze cas issus de neuf PR publiques fusionnées, sans recouvrement avec les numéros de PR du [lot précédent](../p5-prs/README.md). Les [révisions et chemins](sources.json) identifient le diff Git de chaque PR. Les PR #1 et #15 sont présentées en entier. Pour les autres, le paquet retient les fichiers utiles ou des lignes ajoutées à leur emplacement d’origine.

| PR | Périmètre du cas | Référence |
| --- | --- | --- |
| [#1](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/1) | Jobs CI des deux applications et conservation des rapports | Cas témoin |
| [#4](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/4) | Seuil de couverture et présence des rapports | Cas témoin |
| [#15](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/15) | Contrôle obligatoire sur chaque PR | Cas témoin |
| [#19](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/19) | Programmation des mises à jour Dependabot | Cas témoin |
| [#26](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/26) | Types JSON vérifiés par le banc de charge Java | Une chaîne numérique ou booléenne peut satisfaire les conversions Jackson. [Remplacement par des comparaisons strictes dans la PR #28](https://github.com/Yann-Erwann/P5-developpez-application-complete/commit/4c3e0541a038b106014754548147e82abde1716a) |
| [#28](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/28) | Validation de page k6 et durée de l’échauffement | La validation de page est un cas témoin. Les 80 requêtes d’échauffement à 800 ms prennent 64 s, au-delà du [délai implicite de 60 s de k6 2.4.0](https://github.com/grafana/k6/blob/v2.4.0/internal/cmd/config.go#L320-L321). [Délai porté à 90 s dans la PR #30](https://github.com/Yann-Erwann/P5-developpez-application-complete/blob/45fa0a7a4c4a03159034107388fc74442da57d8c/back/src/test/k6/feed.js#L52-L54) |
| [#32](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/32) | Sonde de lecture et tests des alertes | Le test d’alertes est un cas témoin. Pour le parcours, une réponse avec `items: "invalid"`, `page: 0` et `size: 1` satisfait les assertions du diff. Le prédicat `exists` de Hurl vérifie que la requête renvoie une valeur. [Comportement de Hurl 8.1.0](https://github.com/Orange-OpenSource/hurl/blob/8.1.0/docs/asserting-response.md#L400) |
| [#33](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/33) | Contrat de non-nullité du statut transmis à Spring | Défaut de déclaration pour l’analyse statique. [Ajout de l’annotation dans la PR #35](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/35/files) |
| [#35](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/35) | Association des messages de validation au nom et à l’adresse e-mail | Cas témoin |

## Protocole

Le [protocole précédent](../p5-prs/repeated/README.md) est repris avec trois répétitions au lieu de quatre. Neuf sous-agents Codex neufs reçoivent chacun les onze cas, la même consigne et l’un des trois textes de guidance. L’ordre des cas tourne de trois positions d’une répétition à la suivante. L’ordre de lancement des modes tourne aussi. Les sous-agents n’ont pas accès à la référence, aux anciens résultats ou aux autres fichiers du P5.

Les trois modes sont un fichier de guidance vide, le [skill de revue du prototype](../skill.md) ou les [six skills d’origine du P5 et leurs fichiers d’appui](../p5-prs/original-skills.md). La [référence](reference.json) a été fixée avant les passages. Elle compte quatre écarts attendus. Les exigences ont été résumées pour le rejeu, à partir de la documentation, des corrections ou de contre-exemples.

Les scores exacts sont calculés par la commande `shadow-review`. Un rapprochement par mécanisme et impact regroupe les lignes équivalentes. Les doublons sont comptés à part. Les alertes contredites par le diff complet sont distinguées des observations couvertes dans un autre fichier et des observations non confirmées.

Les entrées ont été vérifiées contre Git aux révisions indiquées. La conversion JSON de la PR #26 a été reproduite avec Jackson 2.23.0. Pour la PR #28, une simulation du code historique avec des réponses de 800 ms a mesuré 64 000 ms de préparation. Le cas Hurl repose sur un contre-exemple et le comportement documenté de son assertion.

## Résultats

| Mesure cumulée sur trois passages par mode | Sans skill | Skill de revue | Six skills P5 |
| --- | ---: | ---: | ---: |
| Écarts de référence retrouvés après examen | 12 sur 12 | 12 sur 12 | 12 sur 12 |
| Correspondances sur la ligne exacte | 9 sur 12 | 9 sur 12 | 9 sur 12 |
| Fausses alertes | 0 | 0 | 0 |
| Doublons dans un passage | 0 | 4 | 0 |
| Constats bruts | 12 | 16 | 12 |

Dans les neuf passages, le timeout de préparation k6 est signalé à la déclaration des options, ligne 24. La référence pointe vers la boucle séquentielle, ligne 62. Les deux ancrages décrivent la même défaillance.

Dans deux passages avec le skill de revue, la conversion Jackson a été détaillée en trois constats portant sur le numéro de page, le booléen `hasNext` et les identifiants. Le corpus réunit ces effets en un écart de validation des types dans le même prédicat. Les quatre constats supplémentaires correspondent à ces doublons.

Aucun mode n’a signalé d’écart sur les cas témoins. Le lot précédent montrait une baisse sur l’alerte de lockfile. Ce lot ne départage pas les modes sur les fausses alertes, car aucune n’a été produite. Les résultats portent sur ces extraits et ces exigences, avec trois répétitions. Les tokens et la durée n’ont pas été mesurés. Aucun commentaire de revue n’a été publié sur le P5.

Les [constats et scores par passage](runs.json) conservent les textes bruts et leur rapprochement avec la référence.
