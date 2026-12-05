# Serveurs MCP pour Arma Reforger / Enfusion : panorama

*Relevé de novembre 2026. Les chiffres (étoiles, commits, outils) sont ceux de cette date.*

Ce document situe enfusion-py parmi les autres serveurs MCP publiés pour Arma Reforger, et dit ce qu'il leur doit ou leur emprunte comme idées.

## Famille enfusion-mcp (TypeScript / Node.js)

Lignée : `Articulated7/enfusion-mcp` → `steffenbk/enfusion-mcp-BK` → forks. enfusion-py est un portage en Python de cette famille (voir [LICENSING.md](../LICENSING.md)).

| Dépôt | Rôle | Remarques (novembre 2026) |
|---|---|---|
| [Articulated7/enfusion-mcp](https://github.com/Articulated7/enfusion-mcp) | Projet d'origine | Paquet npm `enfusion-mcp`, dernière version 0.6.1 |
| [steffenbk/enfusion-mcp-BK](https://github.com/steffenbk/enfusion-mcp-BK) | Fork de référence de la communauté | 42 étoiles, 26 forks ; index de l'API d'avant la 1.8 |
| [SyykoNT/enfusion-mcp-SyykoNT](https://github.com/SyykoNT/enfusion-mcp-SyykoNT) | Fork maintenu pour la 1.8 | Appels hérités retestés et limites documentées ; garde-fous d'écriture ; outils de mission making pour COALITION (`mission_inspect`, `mission_validate`…), désactivés par défaut |
| [MyckaelAutier/enfusion-mcp-ma](https://github.com/MyckaelAutier/enfusion-mcp-ma) | Fork 1.8 étendu | Distribué comme plugin Claude Code (serveur et *skill*) ; index de l'API reconstruit depuis la doc 1.8 ; build et compilation des mods |
| [Goldwep/enfusion-workbench-mcp](https://github.com/Goldwep/enfusion-workbench-mcp) | Dérivé autonome | Le plus grand nombre d'outils (indexation de projet, refactoring, analyse d'Enforce Script) ; notes sur la conformité au contrat de licence des outils de Bohemia |
| [Dopemodz420/Forge-X-Reforger-MCP](https://github.com/Dopemodz420/Forge-X-Reforger-MCP) | Fork | 67 outils ; index de l'API d'avant la 1.8 |

## Projets indépendants

| Dépôt | Remarques (novembre 2026) |
|---|---|
| [maxionice/arma-reforger-mcp](https://github.com/maxionice/arma-reforger-mcp) | Orienté sécurité : écritures et lancement du Workbench désactivés par défaut ; plugin Claude Code et Codex ; recherche dans l'API à partir de la doc Doxygen installée chez l'utilisateur |
| s0wingseason/enfusion-mcp | 15 outils ; ne redistribue ni le SDK ni des assets |

Aucun n'était écrit en Python.

## Ce qu'enfusion-py en retient

- **Les données de l'API et du wiki ne sont pas redistribuées.** La famille enfusion-mcp embarque ses données dans le dépôt (`data/` : index de l'API, wiki). Comme maxionice et s0wingseason, enfusion-py les fait générer chez chaque utilisateur, à partir de la doc installée avec les Arma Reforger Tools (`enfusion-py-api-scrape`) et d'un export du wiki (`enfusion-py-wiki-convert`).
- **Uniquement des services de base**, plutôt que des outils qui créent un mod complet : chaque outil fait une seule opération vérifiable.
- **Les garde-fous d'écriture** de SyykoNT et de maxionice : sauvegarde avant d'écrire, refus d'écrire dans les dossiers d'installation, Workbench jamais tué.
- **La distribution en plugin Claude Code**, sur le modèle de MyckaelAutier et maxionice : serveur préconfiguré, et *skills* qui expliquent comment enchaîner les outils.
- **Les outils de mission making** de SyykoNT sont un modèle pour d'éventuels contrôles de missions.
