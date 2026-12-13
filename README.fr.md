[English](https://github.com/Yann-Erwann/agent-engineering-workbench#user-content-english) · <strong id="user-content-francais">Français</strong>

<div align="center">
  <img src="./assets/branding/logo.png" alt="Agent Engineering Workbench" width="400" />
</div>

# Agent Engineering Workbench

[![License: AGPL-3.0-only](https://img.shields.io/badge/license-AGPL--3.0--only-blue)](LICENSE) [![Commercial license: on request](https://img.shields.io/badge/commercial%20license-on%20request-orange)](LICENSE-COMMERCIAL.md)

**Comment réduire les fausses alertes sans manquer de vrais défauts ?** Agent Engineering Workbench est un prototype local qui compare deux versions d’une consigne de revue de code. Il rejoue les mêmes cas, confronte les verdicts à des preuves indépendantes et indique si la nouvelle consigne peut remplacer la version stable.

## Démonstration · La revue de code à deux agents

https://github.com/user-attachments/assets/72e645e6-26d8-49ba-85ca-5ee3eee29ca6

*2 min 46 · Français · Voix générée par IA avec Cedar · Interface du projet et données fictives*

Un client commande les cinq derniers articles en stock. La boutique doit accepter la commande. **L’agent de revue** soupçonne un refus. **L’agent de vérification** consulte le code et le résultat du test. Le test montre que la commande est acceptée. C’est une fausse alerte.

L’agent propose de préciser son *skill*, le fichier qui décrit ses consignes de revue. Il devra vérifier le cas où la quantité demandée est égale au stock avant de signaler un défaut. Le code de la boutique reste inchangé.

| Résultat sur quatre cas fictifs | Consigne initiale | Consigne proposée |
| --- | ---: | ---: |
| Fausses alertes | 2 | 0 |
| Détections de défauts connus | 4 | 4 |
| Défauts connus manqués | 0 | 0 |

Les quatre détections correspondent à **deux défauts repérés lors de deux passages**. Dans un autre cas, la boutique refuse réellement la commande à tort. Les deux versions de l’agent le signalent.

**Décision de la démonstration — maintien en observation.** Les tests locaux sont concluants. La validation sur des pull requests (PR) réelles dans au moins deux dépôts reste à faire. La consigne stable reste active.

[Rejouer un exemple en local](#rejouer-un-exemple-en-local) · [Lancer une campagne](#lancer-une-campagne) · [Comprendre la décision](#comprendre-la-décision) · [Explorer les autres outils](#explorer-les-autres-outils)

## Rejouer un exemple en local

Cet essai nécessite **Python 3.10 ou plus récent** et un terminal Unix (macOS, Linux ou WSL). Après avoir cloné le dépôt, vous pouvez vérifier le cas de stock hors ligne, sans compte ni appel à un modèle.

```sh
git clone https://github.com/Yann-Erwann/agent-engineering-workbench.git
cd agent-engineering-workbench
```

Depuis la racine du dépôt, installez le kit dans un dossier temporaire. Cette étape fournit notamment le module de comparaison `score.py`.

```sh
demo=$(mktemp -d)
python3 -m factory install-kit --target "$demo"
tool="$demo/.agents/skills/skill-workshop/scripts/papercut.py"

incident=$(python3 "$tool" record \
  --submission examples/papercuts/boundary.json --workspace "$demo/cases")
candidate=$(python3 "$tool" propose \
  --incident "$incident" --workspace "$demo/cases")
python3 "$tool" check --candidate "$candidate" \
  --findings examples/papercuts/boundary-replay.json
```

Le résultat attendu est `"status": "pass"`. Le programme compare le [signalement initial](examples/papercuts/boundary.json) et le [rejeu fourni](examples/papercuts/boundary-replay.json) à la réponse attendue. Seul le signalement initial contient la fausse alerte. Le cas reste en attente de revue (`pending_review`). Cet essai reproduit un seul cas et ne modifie aucune consigne active.

## Lancer une campagne

Le tableau de bord fonctionne en local. Pour traiter automatiquement les PR, il faut aussi **Git**, **GitHub CLI** (`gh`) et **Codex CLI** (`codex`). Authentifiez `gh` et `codex` avant de lancer le traitement. Codex doit prendre en charge `multi_agent_v2` et la machine doit pouvoir joindre GitHub et le service utilisé par Codex.

**Premier terminal** — démarrez le tableau de bord depuis la racine du dépôt.

```sh
python3 -m factory dashboard
```

**Second terminal** — depuis la même racine, démarrez le service qui traite la file des campagnes.

```sh
python3 -m factory dashboard-worker
```

1. Ouvrez [le tableau de bord local](http://127.0.0.1:3000) et cliquez sur **Nouvelle campagne**.
2. Donnez un nom à la campagne et formulez l’objectif. Par exemple, « Réduire les fausses alertes sans manquer les commandes refusées à tort ».
3. Choisissez **Autocorrection · avant / après** et le nombre de répétitions par variante. Le mode **Code Mode · récupération de preuves** permet aussi de mesurer l’effet d’un complément de contexte sur les verdicts.
4. Pour chaque PR, indiquez le dépôt `propriétaire/nom`, son numéro et le SHA complet de son dernier commit. Cliquez sur **Préparer la campagne**.
5. Suivez les étapes dans **Parcours**. Consultez **Résultats**, **Preuves** et **Décision** pour examiner les constats et les contrôles disponibles.

Le service vérifie la révision GitHub, lance les sous-agents en lecture seule et récupère les fichiers demandés pour les vérifications complémentaires. **Le rapport rejoint automatiquement la campagne.** Le bouton **Importer** sert à rattacher un rapport déjà disponible. Les agents ne publient aucun commentaire sur les PR examinées.

> Le rapport automatique contient les verdicts et leurs preuves. Son état initial est `unscored`. Pour compter les fausses alertes et statuer sur une correction, il faut une référence indépendante et le protocole d’évaluation ci-dessous.

Le [guide du tableau de bord](.agents/skills/skill-workshop/references/dashboard.md) détaille les options `--once`, `--timeout`, l’exécution dans une session Codex et l’export HTML.

## Comprendre la décision

Dans une session Codex ouverte sur ce dépôt, demandez à `$skill-workshop` d’exécuter le [protocole d’autocorrection](.agents/skills/skill-workshop/references/autocorrect.md). Une preuve indépendante doit d’abord confirmer l’incident. L’agent propose alors une modification ciblée de ses consignes.

La comparaison utilise les mêmes cas, le même modèle et le même budget pour les deux versions. Chaque passage est confié à un nouvel agent qui ignore les réponses de référence et les sorties des autres passages. Le nombre de sous-agents dépend donc des cas et des répétitions. La vidéo présente les deux rôles de revue et de vérification.

| Décision | Ce qui la déclenche | Effet sur les revues suivantes |
| --- | --- | --- |
| Rejet | La nouvelle consigne produit une fausse alerte confirmée ou manque un défaut connu. | La consigne stable reste active. |
| Observation | Aucun motif de rejet, mais il manque une preuve ou un contrôle. | La proposition reste disponible pour une nouvelle campagne. |
| Activation | Tous les contrôles réussissent et la version de départ est toujours active. | Le moteur applique la nouvelle consigne. |

Pour activer la correction, il faut notamment reproduire la fausse alerte initiale, détecter un défaut distinct servant de témoin et vérifier des PR inédites, avec et sans défaut, dans au moins deux dépôts réels. Les verdicts doivent être concluants.

Après activation, si un audit confirme une fausse alerte ou un défaut manqué, le moteur rétablit la version précédente tant que la consigne concernée est encore active. Le journal conserve la décision et son motif.

## Explorer les autres outils

<details>
<summary><strong>Installer les deux skills Codex dans un autre projet</strong></summary>

```sh
python3 -m factory install-kit --target /chemin/vers/le-projet
```

Le dossier cible doit déjà exister. Le kit y installe `skill-workshop`, `silent-code-review` et le comparateur Python sous `.agents/skills/`. Une installation identique peut être rejouée. L’installation s’arrête si un skill existant diffère.

Dans Codex, ouvrez le projet cible et indiquez à `$skill-workshop` la tâche, les révisions et le résultat attendu. Le [modèle de spécification](.agents/skills/skill-workshop/references/spec-template.md) aide à définir les critères de réussite.

</details>

<details>
<summary><strong>Comparer une revue avec et sans skill</strong></summary>

Le [paquet de revue](examples/shadow-review/review-packet.json) contient trois petits diffs synthétiques, chacun accompagné de son exigence fonctionnelle. Confier le paquet à deux sous-agents Codex neufs avec le même modèle et la même consigne. Le premier lit uniquement le paquet. Le second lit aussi les [consignes du skill](examples/shadow-review/skill.md). Conserver le fichier de référence hors du contexte des deux sous-agents et ne publier aucun commentaire sur les PR examinées.

Demander un tableau JSON contenant un objet par cas. Chaque objet associe le `case_id` à un tableau `findings`. Chaque constat indique le chemin relatif du nouveau fichier (`path`), la ligne (`line`), la catégorie (`category`, ici `correctness`) et, si utile, un résumé (`summary`). Renvoyer un tableau vide pour un cas sans constat.

```sh
python3 -m factory shadow-review --findings .workbench/review-baseline.json
python3 -m factory shadow-review --findings .workbench/review-skill.json
```

Le rapport rapproche les constats par cas, chemin, ligne et catégorie. Il distingue les constats concordants, les constats sans correspondance et les défauts de référence manqués. Les constats sans correspondance restent à examiner, puisqu’une référence peut être incomplète. La précision est calculée sur les constats émis et le rappel sur les défauts de référence. Une mesure sans dénominateur est indiquée par `null`.

Pour tester sur des PR réelles, conserver le diff exact vu par l’agent et établir la référence à partir des revues humaines et des corrections confirmées. La commande accepte cette référence via `--reference`.

Le [protocole de revue](.agents/skills/skill-workshop/references/protocol.md) décrit le format des entrées et les passages à l’aveugle. Le [guide des signalements](.agents/skills/skill-workshop/references/papercuts.md) explique comment transformer une erreur confirmée en cas de régression.

</details>

<details>
<summary><strong>Mesurer le volume de données transmis par un outil simulé</strong></summary>

Le [scénario de commandes fictives](spec.md) mesure l’effet d’un filtrage effectué directement par l’outil. Le mode standard récupère toutes les lignes avant de les filtrer. Le skill demande uniquement les lignes et les champs utiles.

```sh
python3 -m factory build-skill
python3 -m factory evaluate --skill .workbench/SKILL.md
```

Avec les [trois cas fournis](examples/cases), les deux modes rendent trois réponses correctes. L’outil renvoie **677 octets** en mode standard et **151 octets** avec le skill. Cette mesure porte sur du JSON compact en UTF-8. Les tokens, le coût et la latence d’un modèle se mesurent séparément.

Sans `--skill`, la commande évalue uniquement le mode standard. Une réponse incorrecte donne le code de sortie `1`. Une entrée invalide donne le code `2`.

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

</details>

<details>
<summary><strong>Comparer des lectures GitHub et mesurer les appels à un modèle</strong></summary>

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

</details>

<details>
<summary><strong>Suivre les preuves lues et exporter le tableau de bord</strong></summary>

Le [guide Code Mode](.agents/skills/skill-workshop/references/code-mode.md) décrit la capture des données Git à une révision précise, les lectures ciblées et le rejeu avec les preuves manquantes. La trace locale indique le volume d’octets transmis à chaque appel.

Les demandes, les événements et les rapports sont conservés dans `.workbench/dashboard/`, ignoré par Git. Pour créer un aperçu autonome avec l’historique chargé, exécutez la commande suivante.

```sh
python3 -m factory dashboard-export --output .workbench/preview/index.html
```

L’export contient les rapports. Vérifiez leur contenu avant de le partager. L’aperçu conserve ses propres changements dans le navigateur.

Dans Codex Cloud, pour afficher le tableau de bord en direct, ajoutez le port `3000` aux **HTTP Previews** de l’environnement, appliquez la configuration au fil, puis lancez `python3 -m factory dashboard --host 0.0.0.0`.

</details>

## Contribuer

Consultez les [conventions du projet](CONTRIBUTING.md) et lancez la suite de tests depuis la racine.

```sh
python3 -m unittest discover -s tests
```

## Double licence

Le projet est distribué sous la licence [GNU Affero General Public License, version 3 uniquement (AGPL-3.0-only)](LICENSE), sauf mention de licence distincte applicable à certains contenus.

Copyright (c) 2026 Yann-Erwann Le Calvez, pour ses contributions originales.

Le modèle de double licence prévoit deux voies :

- **Open source (AGPL-3.0-only)** : utilisation, modification et redistribution, y compris commerciales, dans le respect de l'AGPL.
- **Licence commerciale distincte** : conditions propriétaires négociables par contrat écrit, pour les composants et usages dont les droits peuvent être concédés.

Consulter la [politique de double licence et les modalités de demande commerciale](LICENSE-COMMERCIAL.md). Aucun droit supplémentaire n'est accordé en l'absence de contrat signé.
