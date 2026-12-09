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
