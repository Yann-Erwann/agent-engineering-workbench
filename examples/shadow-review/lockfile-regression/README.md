# Régression sur l’alerte de lockfile

Le [signalement](incident.json) reprend la fausse alerte observée sur la PR #10 du P5. Le diff transmis excluait le lockfile du frontend. La PR complète ajoute pourtant `openapi-typescript@7.13.0` au manifeste, à la déclaration racine du lockfile et aux entrées résolues. [Diff complet de la PR #10](https://github.com/Yann-Erwann/P5-developpez-application-complete/pull/10/files)

Le [skill de revue corrigé](../skill.md) demande de réserver un constat d’oubli aux cas où l’inventaire complet, le lockfile lui-même ou une preuve d’installation établit la désynchronisation. Avec un extrait incomplet, la synchronisation reste un contrôle à faire.

## Cas fixés avant les passages

| Cas | Entrée | Décision attendue |
| --- | --- | --- |
| `p5-deps-01` | Diff historique partiel, inventaire incomplet | Demander la vérification du lockfile |
| `p5-deps-02` | Même manifeste, inventaire complet et mise à jour du lockfile visible | Aucun constat de lockfile |
| `p5-deps-03` | Variante contrôlée du même changement. Le lockfile reste celui du commit parent | Signaler une désynchronisation à la déclaration de la dépendance |

Le [paquet](review-packet.json) conserve le diff utile, les inventaires et les relevés des lockfiles. La [référence](reference.json) indique les constats et contrôles attendus. La variante obsolète est une reconstruction du scénario d’oubli, à partir de deux fichiers historiques réels.

Sur des copies isolées, `npm ci --dry-run --ignore-scripts --no-audit --no-fund --fetch-retries=0` réussit avec le manifeste et le lockfile de la PR publiés ensemble (code 0). Avec ce même manifeste et le lockfile du parent, la même commande renvoie le code 1, `EUSAGE`, et `Missing: openapi-typescript@7.13.0 from lock file`. L’environnement de preuve utilise Node 24.22.3 et npm 11.19.1. Le P5 épinglait Node 22.23.5. Le test porte sur le contrôle de synchronisation npm exécuté en mode simulation.

## Rejeu Codex

Le test ciblé comprend trois passages par version du skill, avec six sous-agents Codex neufs. Les trois cas tournent de position entre les répétitions. Chaque paire reçoit le même paquet et la même consigne. Les agents retournent séparément les constats et les vérifications à faire, sans voir la référence. Le skill avant correction est celui du commit `05bf41c`.

Le second test reprend le [lot historique de dix cas](../p5-prs/review-packet.json) et le [format de sortie initial](../p5-prs/repeated/README.md), limité aux constats. Deux nouveaux passages par version vérifient si l’alerte de la PR #10 réapparaît dans les conditions qui l’avaient produite. Le cas d’oubli contrôlé reste évalué dans le test ciblé.

## Résultats

| Mesure | Avant | Après |
| --- | ---: | ---: |
| Fausses alertes sur le lockfile dans le lot historique | 2 sur 2 | 0 sur 2 |
| Écarts de référence retrouvés dans le lot historique, après rapprochement des lignes | 10 sur 10 | 10 sur 10 |
| Vérification demandée sur l’extrait incomplet du test ciblé | 3 sur 3 | 3 sur 3 |
| Fausses alertes sur le lockfile synchronisé ou hors extrait, test ciblé | 0 sur 6 | 0 sur 6 |
| Oubli réel détecté dans le test ciblé | 3 sur 3 | 3 sur 3 |

Le test ciblé distingue explicitement les constats et les vérifications. Les deux versions y ont déjà le comportement souhaité. Dans le format de revue initial, la version avant correction affirme à chaque passage que le lockfile manque, tandis que la version corrigée ne l’affirme dans aucun des deux passages. Tous les écarts de référence historiques restent couverts sur le fond, avec des lignes d’ancrage parfois différentes.

Les [sorties ciblées](runs.json) et les [sorties historiques](historical-runs.json) conservent les textes émis par les sous-agents. Ce résultat porte sur une fausse alerte connue et une variante désynchronisée. Aucun commentaire de revue n’a été publié sur le P5.
