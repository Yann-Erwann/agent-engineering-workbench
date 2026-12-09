---
name: skill-workshop
description: "Comparer ou faire évoluer un skill Codex sur un corpus fermé, avec des sous-agents à l’aveugle et des preuves de régression. Utiliser pour un benchmark de skills ou une régression issue d’une revue."
---

# Atelier de skills Codex

Transformer l’objectif du skill en une tâche observable. Pour une revue de code, suivre le [protocole de rejeu](references/protocol.md).

1. Écrire la [spec du test](references/spec-template.md) avec la tâche, les entrées, la forme de sortie, les actions autorisées et le critère de décision. Ajouter un défaut avéré, un témoin et un cas dont les preuves sont incomplètes lorsqu’ils s’appliquent au changement. Figer les cas et leurs réponses de référence avant de lancer les agents.
2. Préparer deux modes sur les mêmes cas. Pour mesurer l’apport d’un skill, comparer une guidance vide au texte testé. Pour mesurer une correction, comparer les textes avant et après. Garder les modèles, la consigne de tâche et le périmètre de lecture identiques au sein de chaque paire.
3. Déléguer chaque passage à un sous-agent Codex neuf, sans historique hérité. Lui fournir ses propres entrées et son chemin de sortie local. Garder la référence et les sorties des autres passages hors de son contexte. Si la délégation est indisponible, préparer le paquet et signaler que le comparatif reste à exécuter.
4. Comparer les sorties aux références après les passages. Présenter les correspondances automatiques et vérifier les constats à partir des sources, en particulier les lignes équivalentes, les doublons, les défauts nouveaux et les preuves manquantes. Indiquer les cas, les répétitions, la version de skill et les mesures réellement disponibles.
5. Pour une régression confirmée, conserver le contexte, la sortie observée et la preuve dans un signalement. Préparer un nouveau cas et une modification du skill pour revue. Rejouer le nouveau cas et les cas déjà validés. Soumettre l’ajout au corpus et la modification du skill à validation humaine.

Garder le benchmark en lecture seule pour le code et les PR examinées. Écrire les cas candidats, les sorties et les rapports dans l’espace de travail prévu.
