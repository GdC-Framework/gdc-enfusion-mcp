# enfusion-mcp-py

Serveur MCP en Python pour Arma Reforger / Enfusion. Il a remplacé l'ancien serveur TypeScript `enfusion-mcp`, dont l'auteur ne maintient plus le projet d'origine. Le portage est terminé et le dépôt TS a été supprimé le 07/11/2026 (historique conservé, voir PLAN.md).

**Avant toute chose, lire [PLAN.md](PLAN.md)** : objectifs, périmètre, démarche, formats déjà décodés et état d'avancement.

## Règles du projet

- **Uniquement des services de base** : chaque outil fait une seule opération, bien définie et vérifiable. Pas d'outils abstraits du type « créer un mod ». L'utilisateur doit garder la compréhension de ce qui se fait.
- Ajouter un outil à la fois, avec ses tests. Le valider sur les vraies données du jeu, et en direct dans le Workbench pour les outils `wb_*`.
- Ne jamais réinventer un format déjà décrit dans PLAN.md : partir de ce qui est documenté.
- Mettre à jour la section « État » de PLAN.md à la fin de chaque étape.
- Les commentaires du code sont en anglais ; la documentation est en français.
