# Enfusion-py, serveur MCP pour GDC et création de terrains

*Arma Reforger 1.9 · Workbench 1.9.0.42 · décembre 2026*

Un serveur MCP en Python pour travailler sur Arma Reforger avec Claude, ou avec tout autre client MCP. 61 outils.

## Principes

> **Uniquement des services de base.** Chaque outil fait une seule opération, bien définie et vérifiable : lire un fichier du jeu, donner le GUID d'une ressource, lister les entités d'un calque, ajouter une entité avec sauvegarde. C'est Claude qui les assemble, et cet assemblage reste visible dans la conversation.

- **Pas d'outils abstraits** du type « créer un mod complet » : ils cachent des décisions. Les `mod_create`, `prefab_create`, modèles et prompts du serveur d'origine ont été abandonnés.
- **Des descriptions exactes** : c'est d'après elles que Claude choisit l'outil.
- **Lecture et écriture séparées**, un outil par domaine.
- **Sauvegarde avant toute écriture**, hors du mod (`%LOCALAPPDATA%/enfusion-py/backups/<horodatage>_<action>/`). Une sauvegarde dans le mod serait compilée ou publiée avec lui.
- **Ne jamais tuer le Workbench.** Le serveur d'origine le tuait (`taskkill /F`) quand ses scripts n'étaient pas chargés : un travail non sauvegardé était perdu. Ici, `wb_launch` ne le lance qu'à la demande de l'utilisateur, et `wb_close` ne ferme qu'un Workbench lancé par `wb_launch`, comme la croix de sa fenêtre : c'est le Workbench qui demande d'enregistrer.
- **Ne pas redistribuer de contenu scrapé** : les données du wiki et de l'API se génèrent localement, à partir de la doc installée avec les Tools.
- **Vérifier sur les données réelles** avant de se fier à une limite chiffrée, y compris celles du wiki officiel.

## Pile technique

- SDK MCP officiel, paquet `mcp` 2.3. Dans la v2, `FastMCP` s'appelle `MCPServer` (`from mcp.server.mcpserver import MCPServer`). Transport stdio, lancement par `enfusion-mcp-py` (ou `python -m enfusion_mcp`).
- Python 3.12 en environnement virtuel, paquet installé en mode éditable (`pip install -e ".[dev]"`). Dépendances ajoutées en route : Pillow (textures), numpy (terrain).
- Tests `pytest` avec le client en mémoire du SDK (`mcp.client.Client(create_server())`) et `anyio`. Un faux serveur Net API sert aux outils Workbench. 122 tests.
- Enregistrement pour l'utilisateur, donc dans tous les projets. Claude ne peut pas modifier sa propre configuration : c'est l'utilisateur qui le fait. L'installation est décrite dans le [README](../README.md).

```
claude mcp add --scope user enfusion-py -- <venv>/Scripts/python.exe -m enfusion_mcp
```

## Familles d'outils

| Famille | Outils | Remarques |
|---|---|---|
| Jeu de base | `game_browse`, `game_read`, `asset_search`, `game_resource` | Vue fusionnée des addons core, data, rally. 251 200 chemins, 114 446 GUID. Chemins insensibles à la casse, comme le moteur. |
| Mods téléchargés | `addon_browse`, `addon_read`, `addon_search` | Lit les `.pak` des profils Workbench et jeu (versions parfois différentes). Répond à « quels mods remplacent ce chemin ? ». 400 mods indexés en moins d'une seconde. |
| Projets locaux | `project_browse`, `project_read`, `project_write`, `project_resource` | Projet désigné par l'ID de son `.gproj`. Écriture avec sauvegarde, rien n'est écrit si le contenu est identique. |
| Textures | `texture_info`, `texture_export` | Un mip en PNG, pour le regarder. |
| Terrain | `terrain_info`, `terrain_height`, `terrain_surface`, `terrain_surface_map`, `terrain_paint_shape`, `world_link` | `world_link` donne un lien `enfusion://` qui ouvre le World Editor au-dessus d'un point. |
| Wiki et API | `wiki_search`, `wiki_read`, `api_search`, `api_class`, `component_search` | Recherche et lecture séparées. 808 enums extraites des scripts du jeu. Données générées chez l'utilisateur. |
| Workbench | 32 outils `wb_*` | Gestion (statut, lancement, fermeture, installation des scripts), lecture, écriture. Voir plus bas. |
| Mod et logs | `mod_validate`, `mod_build`, `workshop_info`, `server_config`, `log_summary` | Contrôles de mod en 6 familles. Résumé d'un `console.log` avec chronologie et erreurs regroupées. |

## Workbench et Net API

- Activer la Net API dans *File > Options > General* (TCP, port 5775). Lancer le Workbench avec `-gproj <chemin>` : sinon il s'ouvre sur le choix de projet et rien ne répond.
- Les scripts serveur (Enforce Script) sont copiés dans le mod (`Scripts/WorkbenchGame/GDC_EnfusionMCP/`). Les installer et les retirer sont des outils explicites. **Les retirer avant toute publication** : `mod_validate` le signale et `mod_build` refuse.
- Préfixer ses classes et ses fonctions Net API (chez nous `GDC_EMCP_WB_…`) pour ne pas entrer en collision avec d'autres outils.
- **Les boîtes de dialogue bloquent toute la Net API** jusqu'à une réponse humaine : « Do you want to save changes? », « Reload world », et l'autorisation de script que déclenche `FileIO.FindFiles`. Il n'existe pas d'API pour savoir si un monde est modifié.
- Certaines fonctions qui semblent intégrées au Workbench sont en fait les gestionnaires des Enfusion Blender Tools. Lire leur script avant de les appeler.
- Le JSON produit par Enforce intercale des `""` entre les objets d'un tableau : à filtrer, sinon on compte des entités fantômes.
- `Game.InPlayMode()` distingue trois états (`game`, `edit`, `no_world`). Un garde-fou d'écriture doit s'en servir.
- `CreateEntityTemplate` et `RegisterResourceFile` exigent un chemin absolu, alors que l'éditeur de localisation n'accepte que le chemin relatif au projet.
- Les vrais noms d'action des menus sont dans `profile/wbSettingsDump.ini`, pas dans le wiki : par exemple *World Editor > Game > Reload Game Scripts*.
- Sous Windows, un port fermé met environ 2 s à refuser la connexion : séparer le délai de connexion du délai de réponse.

## Données du wiki et de l'API

- **API** : `enfusion-py-api-scrape` lit la doc Doxygen installée avec les Tools (`Workbench/docs`), en quelques minutes. Les enums sont extraites des scripts `.c` du jeu, que la doc publique ne définit pas. À relancer après chaque mise à jour du jeu. Les données vont dans `%LOCALAPPDATA%/enfusion-py/data`.
- **Wiki** : le site bloque les accès automatiques (défi Cloudflare, 403), y compris l'API MediaWiki. Le rafraîchissement se fait à la main : liste des pages de l'espace de noms `Arma Reforger:` (5050) enregistrée depuis le navigateur, puis *Special:Export*, puis conversion avec `enfusion-py-wiki-convert`.
- La conversion du balisage wiki demande un vrai analyseur : modèles imbriqués (raccourcis clavier, versions), code protégé (sinon `array<string>` devient `array`), tableaux en Markdown.


*Résumé du plan du projet enfusion-py, état au 5 décembre 2026.*
