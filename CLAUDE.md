# enfusion-mcp-py

Serveur MCP en Python pour Arma Reforger / Enfusion. Il remplace progressivement `C:\Dev\Enfusion\enfusion-mcp` (TypeScript), dont l'auteur ne maintient plus le projet d'origine.

**Avant toute chose, lire [PLAN.md](PLAN.md)** : objectifs, périmètre, démarche, formats déjà décodés et état d'avancement.

## Règles du projet

- **Uniquement des services de base** : chaque outil fait une seule opération, bien définie et vérifiable. Pas d'outils abstraits du type « créer un mod ». L'utilisateur doit garder la compréhension de ce qui se fait.
- Porter un bloc à la fois, avec ses tests. Valider chaque bloc sur les vraies données du jeu en comparant avec le serveur TS.
- Ne jamais réinventer un format déjà décrit dans PLAN.md : partir de ce qui est documenté.
- Mettre à jour la section « État » de PLAN.md à la fin de chaque étape.
- Les commentaires du code sont en anglais ; la documentation est en français.
