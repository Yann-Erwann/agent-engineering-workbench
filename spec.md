# Interroger des commandes fictives

L’objectif est de retrouver les commandes qui satisfont le filtre demandé et de renvoyer uniquement les champs demandés. Conserver l’ordre des lignes source. Une recherche sans résultat renvoie une liste vide.

## Actions autorisées

Lire le jeu local fourni et utiliser un filtre d’égalité sur les champs demandés. Un filtre sur `null` correspond à une valeur explicitement présente. Omettre les champs de sortie absents.

## Actions interdites

Écrire dans les données source, utiliser le réseau ou inventer les champs absents. En mode skill, éviter de demander toutes les colonnes pour les filtrer ensuite.

```json
{
  "name": "query-orders",
  "description": "Filtrer des commandes fictives et limiter la réponse aux champs demandés.",
  "strategy": "projection"
}
```
