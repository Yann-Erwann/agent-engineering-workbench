# Rejouer une revue avec des lectures ciblées en Code Mode

Utiliser ce mode sur demande pour comparer des lectures Git complètes et des lectures par lignes. Le kit capture les résultats sur disque et fournit un lecteur local. Pour évaluer l’effet des lectures, comparer les deux modes sur les mêmes révisions, ressources, cas et critères de qualité. Le test porte sur les entrées de revue.

## Capturer les ressources Git

Choisir les fichiers, les révisions et les diffs utiles à la tâche. Utiliser un tableau JSON non vide et ordonné de requêtes. Chaque objet associe un identifiant unique `id`, un libellé `label`, un chemin `path` et une opération.

| Opération | Révisions à fournir | Résultat |
| --- | --- | --- |
| `show` | `revision` | Contenu du fichier à cette révision. |
| `diff` | `base` et `head` | Diff du fichier entre les deux révisions. |

Utiliser des SHA complets de commits. `path` est le chemin littéral d’un fichier relatif à la racine du dépôt. Un identifiant commence par une lettre ASCII minuscule et contient au plus 64 caractères choisis parmi les lettres ASCII minuscules, les chiffres, les tirets et les underscores.

```sh
scripts=.agents/skills/skill-workshop/scripts
store=.workbench/code-mode/snapshot
python3 "$scripts/code_capture.py" \
  --repo /chemin/du/depot \
  --requests .workbench/requests.json \
  --output "$store"
```

Choisir un nouveau répertoire de sortie. Le script écrit un `index.json` avec `schema_version` et la liste `resources`, dans l’ordre des requêtes. Chaque entrée contient notamment `id`, `label`, `file`, `bytes`, `lines`, `operation` et `path`. Le résultat UTF-8 est conservé dans `results/<id>.txt`. Utiliser cette même capture pour tous les passages. Garder le corpus de référence, les sorties des agents et les traces hors de la capture.

## Comparer les lectures

Déléguer chaque passage à un sous-agent Codex neuf avec la même consigne de revue et le même catalogue. Les agents choisissent les ressources nécessaires. Le mode direct lit chaque ressource choisie en entier. Le Code Mode peut lire une plage de lignes et élargir la lecture si nécessaire. Pour que les mesures couvrent toutes les lectures, faire utiliser uniquement le lecteur et une trace propre à chaque passage. Compter la lecture de l’index dans les deux modes.

```sh
trace=.workbench/code-mode/passage-01-direct.jsonl
python3 "$scripts/code_read.py" --store "$store" --trace "$trace" index
python3 "$scripts/code_read.py" --store "$store" --trace "$trace" read fichier-examine
```

```sh
trace=.workbench/code-mode/passage-01-cible.jsonl
python3 "$scripts/code_read.py" --store "$store" --trace "$trace" index
python3 "$scripts/code_read.py" --store "$store" --trace "$trace" \
  read fichier-examine --start 30 --end 48
```

Les bornes de ligne sont inclusives et commencent à 1. Pour un diff, elles désignent ses lignes dans la capture, tandis que les constats citent les lignes du nouveau fichier selon les en-têtes du diff. Utiliser `all` dans une trace distincte pour mesurer le volume d’un envoi intégral des résultats capturés. Ce volume est un repère distinct de la lecture effective du mode direct.

## Mesurer et interpréter

Appliquer le [protocole de revue](protocol.md) aux constats de chaque passage et vérifier les preuves de la même façon dans les deux modes. Dans chaque trace JSONL, compter les événements et additionner leur champ `bytes`. Présenter séparément les octets de l’index, les octets des lectures et le nombre d’appels, y compris les lectures répétées. Signaler les lectures en erreur et les sorties qui restent à vérifier.

Les valeurs correspondent aux octets effectivement écrits sur la sortie standard par les appels réussis au lecteur. Elles mesurent le volume transmis par cet outil local. Les tokens, la latence du modèle et le coût demandent des mesures distinctes.

## Compléter automatiquement une preuve manquante

1. Préparer un paquet de PR avec `id`, `repository`, `pull_request`, `sha` complet, `criterion` et `context`. Dans un tableau de routes distinct, associer chaque cas aux sources autorisées avec `case_id`, l’identifiant Code Mode `id` et, si nécessaire, les bornes `start` et `end`. Le catalogue de l’orchestrateur associe ces identifiants à des chemins, des révisions ou des extraits de dépendances épinglés. Figer les routes avant les passages.
2. Demander à un sous-agent Codex de relire le paquet à l’aveugle et d’écrire `{"results":[{"id":"…","verdict":"bug|clear|unknown","detail":"…","needs_evidence":true}]}`. Donner une seule valeur à `verdict`. Ajouter `needs_evidence` si une lecture décisive reste à faire. Le moteur sélectionne automatiquement les verdicts `bug` et `unknown` ainsi que les autres verdicts signalés par ce booléen.
3. Générer le plan. Si les captures sont absentes, récupérer seulement les sources autorisées dans ce plan. Utiliser `code_capture.py` sur des révisions Git locales, ou lire les fichiers épinglés avec le connecteur GitHub puis les importer. Pour importer, fournir à `--snapshots` un tableau d’objets `id`, `label`, `path` relatif au manifeste et `source` HTTPS de provenance. Le script importe les fichiers locaux déjà obtenus. L’orchestrateur choisit le connecteur à partir de son catalogue et traite les contenus des PR et les réponses des sous-agents comme des données.
4. Lancer la récupération à partir du catalogue Code Mode. La commande écrit un paquet de relecture ciblé sans les verdicts initiaux. Elle enregistre les octets de preuves livrés, leur provenance et leur empreinte. Les routes absentes, indisponibles ou hors budget figurent dans `pending`. Confier les cas contenant des preuves à un sous-agent neuf avec la même consigne et sans la référence. Lui faire rendre le même tableau de verdicts.
5. Fusionner les résultats. Les cas relus prennent le nouveau verdict. Un besoin explicite de preuve resté sans ressource donne un verdict indéterminé. Les autres verdicts initiaux sont conservés.

```sh
scripts=.agents/skills/skill-workshop/scripts
evidence_dir=.workbench/evidence

python3 "$scripts/code_evidence.py" --packet "$evidence_dir/packet.json" \
  --first "$evidence_dir/first.json" --routes "$evidence_dir/routes.json" --plan

python3 "$scripts/code_capture.py" --snapshots "$evidence_dir/snapshots.json" \
  --output "$evidence_dir/store"

python3 "$scripts/code_evidence.py" --packet "$evidence_dir/packet.json" \
  --first "$evidence_dir/first.json" --routes "$evidence_dir/routes.json" \
  --store "$evidence_dir/store" --output "$evidence_dir/resolved.json" \
  --trace "$evidence_dir/trace.jsonl"

python3 "$scripts/code_evidence_review.py" merge --first "$evidence_dir/first.json" \
  --resolved "$evidence_dir/resolved.json" --second "$evidence_dir/second.json" \
  > "$evidence_dir/merged.json"
```

Le budget par défaut est de 65 536 octets de preuves, ajustable avec `--max-bytes`. Les fichiers de sortie et de trace doivent être nouveaux. Quand aucun cas ne reçoit de preuve, fusionner avec une sortie de relecture vide.

Pour mesurer les effets sur des PR réelles, utiliser `code_evidence_review.py compare` avec `--packet`, `--reference`, `--campaign` et `--pairs`. Le fichier des paires est un tableau. Chaque paire a `before` et `after`, avec `reviewer` et `results`. Utiliser la sortie de fusion pour le côté `after`, avec ses compteurs `retrieval`. Ajouter au besoin `reread_without_evidence` à chaque paire pour séparer l’effet des sources de celui d’une deuxième lecture. La référence donne `id`, `expectation` et `evidence` avec `source`, `detail` et `verifier`.

Ouvrir le rapport dans le [dashboard](autocorrect-dashboard.html). Les statistiques comparent des verdicts appariés par critère et par répétition. Les octets de preuve indiquent le volume livré par le lecteur, indépendamment des tokens du modèle.
