# enfusion-mcp-py

Serveur MCP en Python pour Arma Reforger / Enfusion, portage du serveur TypeScript [`enfusion-mcp`](https://github.com/Articulated7/enfusion-mcp), dont l'auteur ne maintient plus le projet. Ces consignes s'adressent à Claude quand il travaille sur ce dépôt. Installation et usage : [README.md](README.md).

**Avant toute chose, lire [PLAN.md](PLAN.md)** : objectifs, périmètre, démarche, formats déjà décodés et état d'avancement.

## Règles du projet

- **Uniquement des services de base** : chaque outil fait une seule opération, bien définie et vérifiable. Pas d'outils abstraits du type « créer un mod ». L'utilisateur doit garder la compréhension de ce qui se fait.
- Ajouter un outil à la fois, avec ses tests. Le valider sur les vraies données du jeu, et en direct dans le Workbench pour les outils `wb_*`.
- Ne jamais réinventer un format déjà décrit dans PLAN.md : partir de ce qui est documenté.
- Mettre à jour la section « État » de PLAN.md à la fin de chaque étape.
- Les commentaires du code sont en anglais ; la documentation est en français.
- **`GDC_EMCP_WB_ExecuteAction`** (`src/enfusion_mcp/workbench/debug/`) déclenche n'importe quel menu du Workbench. Avant **chaque** appel : écrire un avertissement explicite (« je m'apprête à utiliser GDC_EMCP_WB_ExecuteAction », le menu exact, la raison, ce qu'il peut modifier), demander une confirmation, et ne l'appeler qu'après un « oui » explicite, pour ce menu-là seulement. Jamais d'appel en série ni dans le même tour que la demande.
