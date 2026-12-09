# Suivre une campagne dans le dashboard

## Préparer la campagne

Dans le dashboard, renseigner l’objectif, le mode, le nombre de répétitions et les PR choisies. Chaque révision est épinglée à son SHA. Télécharger la demande JSON ou transmettre l’identifiant à une session Codex dans le workbench. Les rapports d’évaluations passées peuvent aussi être importés directement depuis le dashboard.

## Traiter automatiquement la file

Lancer le worker dans un second terminal, avec le même `--workspace` que le serveur si un dossier personnalisé est utilisé.

```sh
python3 -m factory dashboard-worker
```

Utiliser une version de Codex CLI qui prend en charge `multi_agent_v2` et authentifier `codex` et `gh`. La machine doit pouvoir joindre GitHub et le service utilisé par Codex CLI. `--once` traite au plus une campagne. `--timeout` fixe le délai d’exécution en secondes, avec une valeur par défaut de 900. Une lecture GitHub en cours peut encore attendre sa réponse ou son propre délai.

Le worker réserve une demande et récupère le diff GitHub à révisions fixes. Codex lance les sous-agents en lecture seule et le tableau de bord reçoit les étapes et les erreurs. Si un reviewer demande une preuve, le worker lit les chemins demandés au SHA de la PR, écrit les résultats dans des fichiers privés et lance un nouveau passage avec ces fichiers. Un SHA devenu obsolète ou un diff hors limites déclenche un échec visible dans le journal. Une campagne interrompue peut être passée à une session manuelle ou recréée.

Le rapport automatique montre les verdicts et leurs preuves. Le mode autocorrection peut joindre des propositions de cas de régression. Le calcul des fausses alertes, des défauts manqués et les décisions de promotion restent soumis aux références et contrôles du [workflow d’autocorrection](autocorrect.md). Les paquets de travail sont temporaires et le rapport est conservé dans l’espace local ignoré par Git. Les lectures GitHub utilisent uniquement des requêtes GET.

## Exécuter avec une session Codex

Lire la demande depuis le workbench. Ajouter le même `--workspace` à chaque commande si le serveur utilise un dossier différent de `.workbench/dashboard`.

```sh
campaign=IDENTIFIANT
python3 -m factory dashboard-request --campaign "$campaign"
python3 -m factory dashboard-event --campaign "$campaign" --phase prepare \
  --detail "Révisions et critères de la campagne vérifiés."
```

Utiliser le [protocole de revue](protocol.md) pour figer les paquets et garder les références hors des entrées des sous-agents. Exécuter le [flux Code Mode](code-mode.md#compléter-automatiquement-une-preuve-manquante) ou l’[autocorrection](autocorrect.md) selon le mode de la demande. Sur chaque étape réellement effectuée, journaliser le nom du sous-agent, l’action et l’état constaté dans `--detail`. Les phases utilisables sont `prepare`, `review`, `evidence`, `replay`, `decision` et `audit`.

```sh
python3 -m factory dashboard-import --campaign "$campaign" --report PATH_TO_REPORT
```

Pour un audit après promotion, générer le rapport actualisé depuis la campagne du moteur d’autocorrection et le rattacher à la même campagne du dashboard. L’historique et la décision viennent du rapport du moteur.

## Examiner le résultat

Ouvrir les résultats pour comparer les verdicts et filtrer par dépôt. Une PR donne accès à son SHA, à ses replays et aux preuves reçues. La vue Décision affiche les contrôles d’autocorrection, la version active et les événements de la campagne. Les rapports de comparaison Code Mode présentent les preuves lues et les mesures de qualité.

Télécharger la demande ou le rapport JSON directement depuis la campagne. L’export HTML autonome conserve les rapports chargés et fonctionne dans le navigateur. Les événements Codex sont synchronisés avec l’application lorsque le serveur du workbench et la session Codex utilisent le même dossier.
