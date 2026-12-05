# Scripts de mise au point (non installés)

> **Attention.** `GDC_EMCP_WB_ExecuteAction` peut déclencher **n'importe quel menu** du Workbench, y compris supprimer ou enregistrer. Le Workbench ne demande aucune confirmation. Ne l'installez que pour une mise au point ponctuelle, sur un mod de test, et retirez-le ensuite.

Les scripts de ce dossier **ne sont pas** copiés par `wb_handlers_install`, qui ne prend que ceux de `../handlers/`. Ils servent ponctuellement à la mise au point du serveur, jamais en usage courant.

## `GDC_EMCP_WB_ExecuteAction.c`

Il déclenche une action de menu du World Editor, désignée par son chemin, par exemple `Plugins,Settings,Reload WB Scripts`. Le 07/11/2026, il a servi à trouver le chemin exact du rechargement des scripts Workbench, repris ensuite par `wb_reload(scripts="workbench")`.

Il peut déclencher **n'importe quel** menu (tout sélectionner, supprimer, enregistrer…). C'est pourquoi l'outil `wb_execute_action` n'a pas été porté, et que ce script n'est pas installé avec les autres.

**La protection est côté IA.** Avant chaque appel, Claude doit écrire un avertissement explicite, qui dit qu'il s'apprête à utiliser cette fonction, quel menu exact il va déclencher, pourquoi, et ce que ce menu peut modifier. Il doit ensuite demander une confirmation, et n'appeler la fonction qu'après un « oui » explicite de l'utilisateur, pour ce menu-là seulement. Un accord ne vaut ni pour un autre menu, ni pour une série. Cette règle figure dans le [`CLAUDE.md`](../../../../CLAUDE.md) de ce dépôt, qui ne vaut que quand Claude travaille dans ce dépôt. Si vous installez ce script pour l'utiliser depuis un autre projet, ajoutez la même règle aux consignes de votre IA (par exemple votre `CLAUDE.md` global).

Le Workbench, lui, n'arrête rien : il écrit seulement chaque demande et son résultat dans sa console (`[GDC_EnfusionMCP] ExecuteAction requested…`, puis `[GDC_EnfusionMCP] Action executed…`), pour qu'on puisse retrouver ce qui a été déclenché.

### Utilisation

1. Installer les scripts habituels dans le mod de test : `wb_handlers_install`.
2. Copier **à la main** `GDC_EMCP_WB_ExecuteAction.c` dans `<mod>/Scripts/WorkbenchGame/GDC_EnfusionMCP/`.
3. Lancer le Workbench sur ce mod. S'il tournait déjà avec les scripts GDC_EnfusionMCP chargés, `wb_reload(scripts="workbench")` suffit.
4. Avertir l'utilisateur et obtenir sa confirmation (voir plus haut), puis appeler la fonction depuis Python :

   ```python
   from enfusion_mcp.workbench.client import NetApi
   NetApi().handler("GDC_EMCP_WB_ExecuteAction", {"menuPath": "Plugins,Settings,Reload WB Scripts"})
   ```

5. À la fin, retirer le tout avec `wb_handlers_remove`, qui supprime le dossier `GDC_EnfusionMCP` entier, ce script compris.
