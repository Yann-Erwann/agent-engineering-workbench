---
name: skill-workshop
description: "Comparer ou faire évoluer un skill Codex avec des sous-agents à l’aveugle. Utiliser pour un benchmark de skills, un signalement d’erreur, une autocorrection de Shadow Review ou un rejeu de régression."
---

# Atelier de skills Codex

Transformer l’objectif du skill en une tâche observable. Pour une revue de code, suivre le [protocole de rejeu](references/protocol.md).

Si la tâche provient du dashboard, ouvrir sa [demande et son journal](references/dashboard.md) avant de préparer les entrées. Journaliser les actions effectivement réalisées et rattacher le rapport au même identifiant de campagne à la fin.

1. Écrire la [spec du test](references/spec-template.md) avec la tâche, les entrées, la forme de sortie, les actions autorisées et le critère de décision. Ajouter un défaut avéré, un témoin et un cas dont les preuves sont incomplètes lorsqu’ils s’appliquent au changement. Figer les cas et leurs réponses de référence avant de lancer les agents.
2. Préparer deux modes sur les mêmes cas. Pour mesurer l’apport d’un skill, comparer une guidance vide au texte testé. Pour mesurer une correction, comparer les textes avant et après. Si la tâche demande explicitement de comparer les lectures d’outils, suivre le [rejeu local en Code Mode](references/code-mode.md). Garder les modèles, la consigne de tâche et le périmètre de lecture identiques au sein de chaque paire.
3. Déléguer chaque passage à un sous-agent Codex neuf, sans historique hérité. Lui fournir ses propres entrées et son chemin de sortie local. Garder la référence et les sorties des autres passages hors de son contexte. Si la délégation est indisponible, préparer le paquet et signaler que le comparatif reste à exécuter.
4. Si la récupération automatique a été demandée, [compléter les preuves en Code Mode](references/code-mode.md#compléter-automatiquement-une-preuve-manquante) avant de finaliser les verdicts. Comparer les sorties aux références après les passages. Présenter les correspondances automatiques et vérifier les constats à partir des sources, en particulier les lignes équivalentes, les doublons, les défauts nouveaux et les preuves manquantes. Indiquer les cas, les répétitions, la version de skill et les mesures réellement disponibles.
5. Si une preuve indépendante confirme une erreur, la montrer au sous-agent qui a produit le constat. Lui demander de [signaler sa propre erreur](references/papercuts.md) et de proposer une correction ciblée. Lorsqu’une autocorrection a été demandée, exécuter la [boucle autonome](references/autocorrect.md) jusqu’à la décision et produire le rapport du dashboard. En mode manuel, rejouer les cas à l’aveugle et soumettre le candidat à validation.

Garder le benchmark en lecture seule pour le code et les PR examinées. Écrire les cas candidats, les sorties et les rapports dans l’espace de travail prévu.
