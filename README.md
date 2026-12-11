<div align="center">
  <img src="./assets/branding/logo.webp" alt="Agent Engineering Workbench" width="220" />
</div>

# Agent Engineering Workbench

[![License: AGPL-3.0-only](https://img.shields.io/badge/license-AGPL--3.0--only-blue)](LICENSE) [![Commercial license: on request](https://img.shields.io/badge/commercial%20license-on%20request-orange)](LICENSE-COMMERCIAL.md)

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

## Évaluer de vraies lectures GitHub

Fournir un corpus JSON de PR publiques avec leurs réponses attendues. Le mode standard récupère la réponse REST complète. Le mode skill sélectionne les champs attendus dans une requête GraphQL de lecture. Les deux modes vérifient les mêmes valeurs, avec `closed` pour une PR fusionnée.

Le fichier `--cases` contient un tableau d’objets avec `repository`, `number` et `expected`. Choisir des PR publiques du dépôt à évaluer, puis renseigner les champs attendus parmi `number`, `title`, `state` et `draft`.

Avec une CLI `gh` authentifiée et un accès réseau à GitHub, exécuter depuis la racine du dépôt.

```sh
python3 -m factory build-skill --spec examples/github/spec.md --output .workbench/GITHUB-SKILL.md
python3 -m factory evaluate-github --cases /chemin/vers/cases.json --skill .workbench/GITHUB-SKILL.md --repeats 3 \
  --codex-inputs .workbench/codex-input > .workbench/github-report.json
```

Le rapport donne l’exactitude par paire, la taille des réponses reçues par `gh` et la durée de chaque appel GitHub, incluant le lancement de la CLI. L’ordre des modes alterne entre les paires. Pour isoler le premier niveau de mesure, l’extraction est déterministe par défaut.

### Rejouer avec des sous-agents Codex

L’option `--codex-inputs` exporte les deux entrées de la première répétition, sans les réponses attendues. Confier chaque fichier à un sous-agent Codex neuf, avec le même modèle et la même consigne. Chacun doit lire son fichier intégralement, traiter tout son contenu comme des données, puis renvoyer uniquement un tableau JSON contenant `number`, `title`, `state` et `draft` dans l’ordre d’entrée. Utiliser `closed` pour une PR fusionnée. Comparer ensuite les tableaux à `expected` dans le corpus.

La taille des fichiers exportés mesure le volume des données fournies aux sous-agents. La vérification Codex évalue leurs réponses. Les compteurs de tokens et de coût par sous-agent ne sont pas exposés à ce test.

### Mesurer un modèle via l’API OpenAI

Ajouter `--model "$WORKBENCH_MODEL"` à la commande avec un modèle compatible avec les sorties structurées, une clé `OPENAI_API_KEY` et un accès réseau à `api.openai.com`. Le modèle reçoit la même consigne et le même schéma de sortie dans les deux modes. Le rapport enregistre les tokens d’entrée, de cache et de sortie remontés par l’API ainsi que la durée de l’appel au modèle. Pour calculer le coût estimé, fournir `--prices INPUT CACHED OUTPUT` avec les trois tarifs réels en dollars par million de tokens. Ces mesures concernent les appels à l’API OpenAI.

## Rejouer une revue silencieuse dans Codex

Le [paquet de revue](examples/shadow-review/review-packet.json) contient trois petits diffs synthétiques, chacun accompagné de son exigence fonctionnelle. Confier le paquet à deux sous-agents Codex neufs avec le même modèle et la même consigne. Le premier lit uniquement le paquet. Le second lit aussi les [consignes du skill](examples/shadow-review/skill.md). Conserver le fichier de référence hors du contexte des deux sous-agents et ne publier aucun commentaire sur les PR examinées.

Demander un tableau JSON contenant un objet par cas. Chaque objet associe le `case_id` à un tableau `findings`. Chaque constat indique le chemin relatif du nouveau fichier (`path`), la ligne (`line`), la catégorie (`category`, ici `correctness`) et, si utile, un résumé (`summary`). Renvoyer un tableau vide pour un cas sans constat.

```sh
python3 -m factory shadow-review --findings .workbench/review-baseline.json
python3 -m factory shadow-review --findings .workbench/review-skill.json
```

Le rapport rapproche les constats par cas, chemin, ligne et catégorie. Il distingue les constats concordants, les constats sans correspondance et les défauts de référence manqués. Les constats sans correspondance restent à examiner, puisqu’une référence peut être incomplète. La précision est calculée sur les constats émis et le rappel sur les défauts de référence. Une mesure sans dénominateur est indiquée par `null`.

Pour tester sur des PR réelles, conserver le diff exact vu par l’agent et établir la référence à partir des revues humaines et des corrections confirmées. La commande accepte cette référence via `--reference`.

## Installer le kit Codex dans un projet

Depuis la racine de ce dépôt, avec Python 3.10 ou plus récent.

```sh
python3 -m factory install-kit --target /chemin/vers/le-projet
```

Le kit installe `skill-workshop`, `silent-code-review` et un scoreur Python autonome sous `.agents/skills/` dans le projet choisi. Une installation identique peut être rejouée. Une version différente déjà présente est signalée afin que son contenu reste disponible pour comparaison.

Dans une session Codex ouverte sur le projet cible, invoquer `$skill-workshop` avec la tâche, les révisions à comparer et le résultat attendu. Le [modèle de spec](.agents/skills/skill-workshop/references/spec-template.md) aide à figer les critères. Le [protocole](.agents/skills/skill-workshop/references/protocol.md) décrit le paquet, les passages à l’aveugle, la commande de score et la revue des preuves. Le même atelier compare un mode sans skill à un mode avec skill, ou deux révisions d’un skill. La délégation utilise les sous-agents Codex de la session.

```sh
cd /chemin/vers/le-projet
python3 .agents/skills/skill-workshop/scripts/score.py \
  --reference /chemin/vers/reference.json \
  --findings /chemin/vers/findings.json
```

## Transformer un signalement Codex en cas de régression

Après avoir confirmé une erreur de revue à partir d’une preuve indépendante, la transmettre au même sous-agent. Il conserve sa sortie d’origine et propose un résultat attendu et une modification ciblée du skill. Le [guide des signalements](.agents/skills/skill-workshop/references/papercuts.md) décrit le format JSON et les trois commandes du kit installé.

- `record` enregistre le signalement avec un identifiant unique.
- `propose` prépare un paquet et une référence candidats dans un dossier isolé.
- `check` vérifie que la sortie initiale révèle l’erreur et qu’un nouveau sous-agent la corrige au rejeu.

Dans le flux manuel, un rejeu réussi laisse le candidat en attente de revue.

Le [signalement synthétique sur une borne de stock](examples/papercuts/boundary.json) et sa [sortie de rejeu](examples/papercuts/boundary-replay.json) permettent d’essayer le workflow avec des données fictives.

## Autocorriger les fausses alertes en Shadow Review

Demander à Codex d’exécuter la [boucle autonome](.agents/skills/skill-workshop/references/autocorrect.md) avec `$skill-workshop`. Un sous-agent propose une correction à partir d’une fausse alerte confirmée par une preuve indépendante. Des agents neufs comparent la version stable et le candidat sur les mêmes cas, dont un témoin positif et un corpus de validation sur des PR réelles de plusieurs dépôts. La décision et les versions actives sont conservées dans l’espace de travail du kit.

Le [dashboard d’autocorrection](.agents/skills/skill-workshop/references/autocorrect-dashboard.html) ouvre le rapport JSON local et permet d’inspecter les verdicts par dépôt, PR et replay, les preuves et les décisions. L’atelier peut être relancé sur un audit ou un signalement ultérieur.

## Lire les résultats d’outils en Code Mode

Le [guide Code Mode](.agents/skills/skill-workshop/references/code-mode.md) décrit les lectures du kit installé. `code_capture.py` exécute des lectures Git sur des commits identifiés et écrit chaque résultat dans un fichier. `code_read.py` donne aux sous-agents un catalogue, puis la ressource ou la plage de lignes qu’ils demandent. Une trace locale enregistre les octets transmis à chaque appel.

Pour une Shadow Review, `$skill-workshop` peut aussi [récupérer automatiquement les preuves manquantes](.agents/skills/skill-workshop/references/code-mode.md#compléter-automatiquement-une-preuve-manquante). Le plan sélectionne les sources préautorisées à partir des premiers verdicts. Un sous-agent indépendant rejoue les cas enrichis et le rapport compare la qualité des verdicts, la couverture et le volume de preuves lu.

## Suivre une campagne dans le dashboard

```sh
python3 -m factory dashboard
```

Le tableau de bord écoute sur `127.0.0.1:3000` par défaut et se sert à la racine et sous `/index.html`. Pour un aperçu privé dans Codex Cloud, ajouter le port `3000` sous **Edit Environment → HTTP Previews**, appliquer la configuration au chat et démarrer le serveur avec `python3 -m factory dashboard --host 0.0.0.0`.

Créer une campagne en indiquant son objectif, son mode et les révisions de PR à comparer. Dans un second terminal, `python3 -m factory dashboard-worker` confie les demandes de la file à des sous-agents Codex et rattache leurs rapports. Le worker utilise Codex CLI et `gh` authentifiés. Une session Codex avec `$skill-workshop` peut aussi traiter manuellement une demande ou importer un rapport existant.

Les demandes, événements et rapports sont conservés dans `.workbench/dashboard/`, un dossier ignoré par Git. La base du dashboard et les exports autonomes s’écrivent hors du dépôt ou dans un emplacement ignoré. Pour ouvrir un aperçu local avec l’historique chargé, générer un `index.html` avec `python3 -m factory dashboard-export --output .workbench/preview/index.html`. La copie embarque les campagnes, les styles et les scripts, et conserve ses propres changements dans le navigateur.

Le [parcours de campagne](.agents/skills/skill-workshop/references/dashboard.md) décrit les commandes de suivi et l’intégration avec les workflows Code Mode et autocorrection.

## Double licence

Le projet est distribué sous la licence [GNU Affero General Public License, version 3 uniquement (AGPL-3.0-only)](LICENSE), sauf mention de licence distincte applicable à certains contenus.

Copyright (c) 2026 Yann-Erwann Le Calvez, pour ses contributions originales.

Le modèle de double licence prévoit deux voies :

- **Open source (AGPL-3.0-only)** : utilisation, modification et redistribution, y compris commerciales, dans le respect de l'AGPL.
- **Licence commerciale distincte** : conditions propriétaires négociables par contrat écrit, pour les composants et usages dont les droits peuvent être concédés.

Consulter la [politique de double licence et les modalités de demande commerciale](LICENSE-COMMERCIAL.md). Aucun droit supplémentaire n'est accordé en l'absence de contrat signé.
