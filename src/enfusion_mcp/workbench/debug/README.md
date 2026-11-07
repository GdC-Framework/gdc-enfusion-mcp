# Scripts de mise au point (non installés)

Les scripts de ce dossier **ne sont pas** copiés par `wb_handlers_install`, qui ne prend que ceux de `../handlers/`. Ils servent ponctuellement à la mise au point du serveur, jamais en usage courant.

## `EMCP_WB_ExecuteAction.c`

Il déclenche une action de menu du World Editor, désignée par son chemin, par exemple `Plugins,Settings,Reload WB Scripts`. Le 07/11/2026, il a servi à trouver le chemin exact du rechargement des scripts Workbench, repris ensuite par `wb_reload(scripts="workbench")`.

Il peut déclencher **n'importe quel** menu (tout sélectionner, supprimer, enregistrer…). C'est pourquoi l'outil `wb_execute_action` n'a pas été porté, et que ce script n'est pas installé avec les autres. Il ne s'exécute jamais en silence :

- chaque demande est écrite dans la console du Workbench (`[EnfusionMCP] ExecuteAction requested…`), avec sa suite : refusée ou exécutée ;
- une boîte de dialogue du Workbench affiche le chemin du menu. L'action n'a lieu que si l'utilisateur clique sur **Execute**. **Cancel**, qui est le bouton par défaut, ou la fermeture de la boîte la refuse, et le client reçoit une erreur.

### Utilisation

1. Installer les scripts habituels dans le mod de test : `wb_handlers_install`.
2. Copier **à la main** `EMCP_WB_ExecuteAction.c` dans `<mod>/Scripts/WorkbenchGame/EnfusionMCP/`.
3. Lancer le Workbench sur ce mod. S'il tournait déjà avec les scripts EnfusionMCP chargés, `wb_reload(scripts="workbench")` suffit.
4. Appeler la fonction depuis Python, avec un délai assez long pour laisser le temps de répondre à la boîte de dialogue :

   ```python
   from enfusion_mcp.workbench.client import NetApi
   NetApi().handler("EMCP_WB_ExecuteAction", {"menuPath": "Plugins,Settings,Reload WB Scripts"}, timeout=300)
   ```

5. Confirmer, ou refuser, dans le Workbench.
6. À la fin, retirer le tout avec `wb_handlers_remove`, qui supprime le dossier `EnfusionMCP` entier, ce script compris.
