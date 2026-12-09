# Suivre une campagne dans le dashboard

## Préparer la campagne

Dans le dashboard, renseigner l’objectif, le mode, le nombre de répétitions et les PR choisies. Chaque révision est épinglée à son SHA. Télécharger la demande JSON ou transmettre l’identifiant à une session Codex dans le workbench. Les rapports d’évaluations passées peuvent aussi être importés directement depuis le dashboard.

## Exécuter avec Codex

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
