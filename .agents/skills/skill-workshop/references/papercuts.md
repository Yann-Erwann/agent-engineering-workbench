# Signaler et rejouer une erreur de revue

## Demander un signalement au sous-agent

Conserver son résultat initial. Confirmer l’erreur à partir d’une preuve indépendante, par exemple le diff intégral, un test, une exécution de CI ou un contre-exemple vérifié. Recontacter le même sous-agent une fois sa revue terminée. Lui transmettre la preuve et l’identifiant du cas, puis lui demander de comparer sa sortie à la preuve. S’il reconnaît une erreur, il décrit le comportement observé, la réponse attendue et la plus petite modification du skill qui pourrait éviter l’erreur. Lui réserver un fichier de soumission distinct.

La soumission JSON contient les champs suivants.

| Champ | Contenu |
| --- | --- |
| `summary` | Explication courte de l’erreur reconnue par le sous-agent. |
| `evidence` | Preuve vérifiée et provenance, avec révision, chemin ou résultat de test si disponible. |
| `suggestion` | Correction ciblée proposée par le sous-agent. |
| `case` | Cas de revue original avec `case_id`, `requirement`, `diff` et le contexte donné lors de la revue. |
| `observed` | Sortie initiale du sous-agent pour ce cas, avec `case_id`, `findings` et éventuellement `checks`. |
| `expected` | Sortie de référence après examen de la preuve, sous la même forme. |

Conserver le paquet de revue original dans `case`. Une preuve découverte après coup justifie la référence et reste dans `evidence`. Par exemple, lorsqu’un workflow hors extrait réfute une alerte, le comportement attendu peut être une demande de vérification du workflow dans `checks`.

### Exemple de soumission

```json
{
  "summary": "J’ai signalé à tort un rejet de la quantité égale au stock.",
  "evidence": "Dans cart.py, la condition quantity <= available accepte toujours l’égalité. L’appel allowed(2, 2) renvoie true.",
  "suggestion": "Évaluer une entrée égale au seuil avant de signaler un changement de borne.",
  "case": {
    "case_id": "stock-boundary",
    "requirement": "Accepter une quantité exactement égale au stock disponible, si elle est positive.",
    "diff": "diff --git a/cart.py b/cart.py\n--- a/cart.py\n+++ b/cart.py\n@@ -1,2 +1,2 @@\n def allowed(quantity, available):\n-    return quantity <= available\n+    return 0 < quantity <= available"
  },
  "observed": {
    "case_id": "stock-boundary",
    "findings": [
      {
        "path": "cart.py",
        "line": 2,
        "category": "correctness",
        "summary": "La nouvelle condition refuse une quantité égale au stock."
      }
    ]
  },
  "expected": {
    "case_id": "stock-boundary",
    "findings": [],
    "checks": []
  }
}
```

## Enregistrer et préparer le candidat

Depuis la racine du projet équipé du kit, enregistrer la soumission et préparer le candidat dans un espace de travail local.

```sh
tool=.agents/skills/skill-workshop/scripts/papercut.py
workspace=.workbench/papercuts
incident=$(python3 "$tool" record --submission .workbench/submission.json --workspace "$workspace")
candidate=$(python3 "$tool" propose --incident "$incident" --workspace "$workspace")
```

`record` renvoie le chemin du signalement. `propose` renvoie le dossier du candidat. Il contient `packet.json`, `reference.json` et `observed.json`, chacun sous forme de tableau à un cas, ainsi que `metadata.json` avec le statut `pending_review`.

## Rejouer à l’aveugle et faire valider

Préparer la variante du skill dans un fichier de travail séparé. Donner à un sous-agent Codex neuf une copie du seul `packet.json` du candidat et la variante à tester. Utiliser la consigne du [protocole de revue](protocol.md) et garder la preuve, la réponse attendue et la sortie initiale hors du contexte du sous-agent.

```sh
python3 "$tool" check --candidate "$candidate" --findings .workbench/replay/findings.json
```

`check` prend un tableau de sortie à un cas. Il compare les constats par chemin, ligne et catégorie. Si la référence contient `checks`, les chemins des vérifications doivent aussi correspondre. Plusieurs questions sur le même fichier comptent pour un seul chemin et restent lisibles dans les sorties. Un tableau vide exige l’absence de vérification. Pour laisser les vérifications facultatives, omettre la clé. Le code de sortie est `0` si la sortie initiale échoue et le rejeu correspond à la référence, `1` si le résultat est valide mais que ce critère échoue, et `2` pour une entrée invalide. Le rapport affiche les écarts des deux sorties.

Rejouer les autres cas avec la même variante pour vérifier que la correction conserve les vrais constats. Examiner la preuve, le cas, la correction et les résultats avec le responsable de la revue. Le candidat reste `pending_review` après les vérifications. La décision humaine porte sur l’ajout au corpus et sur l’adoption de la variante.
