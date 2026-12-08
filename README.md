# Agent Engineering Workbench

Prototype local pour faire évoluer un skill à partir de mesures et d’incidents. Le premier scénario interroge un jeu de commandes fictives. Il compare deux façons de récupérer les mêmes résultats, avec vérification par rapport aux réponses attendues.

## Plan du prototype

1. **Construire le skill.** Écrire la spécification dans `spec.md` et en générer un `SKILL.md` qui fixe l’objectif, les actions permises et la stratégie de requête.
2. **Exécuter et mesurer.** Rejouer les mêmes cas en mode standard et avec le skill. Comparer les résultats attendus, les appels d’outil, les lignes renvoyées et les octets JSON transmis.
3. **Évaluer.** Signaler une sortie incorrecte par un code de retour en échec. Conserver un rapport JSON détaillé pour repérer les écarts et vérifier les gains de volume à exactitude égale.
4. **Améliorer.** Enregistrer un incident avec son cas reproductible, produire une proposition de régression hors du corpus de référence, puis la rejouer. Après revue humaine, intégrer la proposition au corpus via Git.

La première version utilise Python et un outil de données simulé. Le volume JSON est une mesure locale. Un second jalon pourra intégrer un vrai outil et mesurer les tokens, la latence et le coût par scénario.

Les conventions de travail sont dans [CONTRIBUTING.md](CONTRIBUTING.md).

## Générer le skill

Depuis la racine du dépôt, avec Python 3.10 ou plus récent et sans dépendances tierces.

```sh
python3 -m factory build-skill
cat .workbench/SKILL.md
```

Le fichier est généré à partir de [spec.md](spec.md). Les sorties locales dans `.workbench/` sont ignorées par Git.

## Comparer les deux modes

```sh
python3 -m factory evaluate --skill .workbench/SKILL.md > .workbench/report.json
```

Le corpus dans [examples/cases](examples/cases) contient les données, le filtre (`where`), la liste des champs (`fields`) et la réponse de référence (`expected`). La commande sans `--skill` exécute uniquement le mode standard.

Le rapport compare le nombre de cas corrects, le nombre d’appels, les lignes transmises et la taille des réponses en JSON compact UTF-8. Le mode standard récupère toutes les lignes avant d’appliquer la requête. Le mode skill applique la même requête sur l’outil simulé et transmet la réponse projetée. Un résultat incorrect dans l’un des modes produit un rapport et un code de sortie `1`. Une entrée invalide produit un code de sortie `2`.

## Préparer une régression depuis un incident

L’exemple simule un incident où un filtre sur `null` a aussi renvoyé une commande dont le champ était absent.

```sh
incident=$(python3 -m factory log-papercut \
  --case examples/incidents/null-vs-missing.json \
  --summary 'Le filtre a renvoyé C-109 alors que tracking_id est absent.' \
  --suggestion 'Vérifier la présence de tracking_id avant de comparer sa valeur.')
candidate=$(python3 -m factory propose-regression --incident "$incident")
cat "$candidate"
python3 -m factory evaluate --cases "$(dirname "$candidate")" --skill .workbench/SKILL.md
```

Le signalement conserve le cas tel qu’il était à l’enregistrement. La proposition est écrite dans `.workbench/candidates/`. Vérifier le résultat attendu, puis ajouter le JSON à `examples/cases/` dans une branche dédiée si la revue l’approuve. Le corpus de référence est évalué indépendamment du dossier de propositions.
